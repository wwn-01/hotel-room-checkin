import json
import re
import time
from contextlib import asynccontextmanager

from fastapi import (
    Depends,
    FastAPI,
    File,
    Form,
    HTTPException,
    Request,
    UploadFile,
    status,
)
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from security import hash_password, new_token, verify_password

from auth import get_current_user, require_admin
from config import (
    ALLOWED_CATEGORIES,
    ALLOWED_EXTENSIONS,
    ALLOWED_ROOM_STATUSES,
    ALLOWED_WORKORDER_TYPES,
    CHAT_MODEL,
    DEMO_MODE,
    EMBED_MODEL,
    LLM_PROVIDER,
    MAX_LOG_LENGTH,
    MAX_QUESTION_LENGTH,
    MAX_REMARK_LENGTH,
    MAX_RESULT_LENGTH,
    OFFICIAL_DIR,
    SESSION_COOKIE,
    SESSION_HOURS,
    STATIC_DIR,
)
from db import add_log, connect, init_db, now
from rag import (
    generate_answer,
    index_document,
    is_blocked_name,
    reindex_official_dir,
    sanitize_question,
)


@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()
    try:
        reindex_official_dir()
    except Exception as exc:
        print("正式知识库索引跳过：", exc)
    yield


app = FastAPI(title="山海旅居酒店入住管理系统", version="1.1.0", lifespan=lifespan)
app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")


@app.exception_handler(RequestValidationError)
async def validation_error_handler(request: Request, exc: RequestValidationError):
    """参数写错时返回中文提示，避免前端出现难以理解的错误页。"""
    return JSONResponse(
        status_code=422,
        content={"detail": "请求参数不正确，请检查后重试"},
    )


@app.exception_handler(Exception)
async def unexpected_error_handler(request: Request, exc: Exception):
    """任何未预期异常都返回 JSON，保证异常输入下不白屏、可恢复。"""
    print("未处理异常：", exc)
    return JSONResponse(
        status_code=500,
        content={"detail": "服务暂时繁忙，请稍后重试"},
    )


@app.get("/")
async def index():
    return FileResponse(STATIC_DIR / "index.html", headers={"Cache-Control": "no-store"})


@app.get("/api/health")
async def health():
    return {"ok": True, "service": "hotel-ops", "version": "1.1.0"}


def error(detail: str, code: int = 400):
    raise HTTPException(status_code=code, detail=detail)


def can_checkin(status: str) -> dict:
    """房态判定规则：与仓库业务规则一致，智能体只给建议不自动放行。"""
    value = str(status or "")
    if "维修" in value:
        return {"ok": False, "reason": "维修中，暂不可入住，需工程处理"}
    if "可入住" in value or ("清扫完成" in value and "质检通过" in value):
        return {"ok": True, "reason": "清扫完成且质检通过，可办理入住"}
    if "清扫完成" in value and "未质检" in value:
        return {"ok": False, "reason": "仅完成清扫尚未质检，需质检复查"}
    if "质检不通过" in value:
        return {"ok": False, "reason": "质检不通过，需重新清扫并复查"}
    return {"ok": False, "reason": "房态需人工核查后再办理"}


@app.post("/api/login")
async def login(payload: dict):
    username = str(payload.get("username", "")).strip()
    password = str(payload.get("password", ""))
    conn = connect()
    try:
        row = conn.execute(
            "SELECT id, username, password_hash, role FROM users WHERE username = ?",
            (username,),
        ).fetchone()
        if not row or not verify_password(password, row["password_hash"]):
            error("账号或密码不正确", 401)
        token = new_token()
        ts = now()
        conn.execute(
            "INSERT INTO sessions(token, user_id, created_at, expires_at) VALUES (?, ?, ?, ?)",
            (token, row["id"], ts, ts + SESSION_HOURS * 3600),
        )
        conn.commit()
    finally:
        conn.close()

    response = JSONResponse(
        {
            "username": row["username"],
            "role": row["role"],
            "display_name": "管理员" if row["role"] == "admin" else "住客服务",
        }
    )
    response.set_cookie(
        SESSION_COOKIE,
        token,
        max_age=SESSION_HOURS * 3600,
        httponly=True,
        samesite="lax",
        path="/",
    )
    return response


@app.post("/api/register")
async def register(payload: dict):
    username = str(payload.get("username", "")).strip()
    password = str(payload.get("password", ""))
    if not username:
        error("请输入账号名")
    if len(username) > 32:
        error("账号名过长，请控制在 32 个字符以内")
    if not re.fullmatch(r"[A-Za-z0-9_\u4e00-\u9fff]{2,32}", username):
        error("账号名仅支持字母、数字、下划线和中文，且不少于 2 个字符")
    if username.lower() == "admin":
        error("该账号名为系统保留，请更换")
    if len(password) < 6:
        error("密码至少 6 位")
    if len(password) > 128:
        error("密码过长，请控制在 128 位以内")

    conn = connect()
    try:
        if conn.execute("SELECT 1 FROM users WHERE username = ?", (username,)).fetchone():
            error("该账号名已被注册，请更换")
        ts = now()
        conn.execute(
            "INSERT INTO users(username, password_hash, role, created_at) VALUES (?, ?, ?, ?)",
            (username, hash_password(password), "user", ts),
        )
        add_log(conn, username, "注册普通用户账号 " + username)
        conn.commit()
    finally:
        conn.close()
    return {"ok": True, "username": username, "role": "user"}


@app.post("/api/logout")
async def logout(request: Request, user: dict = Depends(get_current_user)):
    token = request.cookies.get(SESSION_COOKIE)
    conn = connect()
    try:
        if token:
            conn.execute("DELETE FROM sessions WHERE token = ?", (token,))
        conn.commit()
    finally:
        conn.close()
    response = JSONResponse({"ok": True})
    response.delete_cookie(SESSION_COOKIE, path="/")
    return response


@app.get("/api/me")
async def me(user: dict = Depends(get_current_user)):
    return user


@app.get("/api/config")
async def public_config():
    conn = connect()
    try:
        row = conn.execute(
            "SELECT request_id, provider, model, status, elapsed_ms, started_at "
            "FROM llm_calls ORDER BY started_at DESC LIMIT 1"
        ).fetchone()
        last_call = None
        if row:
            last_call = {
                "request_id": row["request_id"],
                "provider": row["provider"],
                "model": row["model"],
                "status": row["status"],
                "elapsed_ms": row["elapsed_ms"],
                "time": time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(row["started_at"])),
            }
    except Exception:
        last_call = None
    finally:
        conn.close()
    from config import cloud_llm_enabled, LLM_MODEL

    if cloud_llm_enabled():
        mode = "cloud"
        active_model = LLM_MODEL
    elif DEMO_MODE:
        mode = "demo"
        active_model = "demo-index"
    else:
        mode = "internal"
        active_model = CHAT_MODEL
    return {
        "chat_model": CHAT_MODEL,
        "embedding_model": EMBED_MODEL,
        "active_model": active_model,
        "llm_provider": LLM_PROVIDER,
        "mode": mode,
        "max_question_length": MAX_QUESTION_LENGTH,
        "last_call": last_call,
    }


# ---------------- 原有业务接口 ----------------
# 普通用户与管理员均可进入房态看板、工单、值班日志页面并读取数据；
# 新增/修改等写操作仍由 require_admin 限制为管理员。

@app.get("/api/rooms")
async def rooms(user: dict = Depends(get_current_user)):
    conn = connect()
    try:
        rows = conn.execute("SELECT id, room_no, status, remark FROM rooms ORDER BY id").fetchall()
        return {"rooms": [[r["id"], r["room_no"], r["status"], r["remark"]] for r in rows]}
    finally:
        conn.close()


@app.post("/api/room")
async def create_room(payload: dict, user: dict = Depends(require_admin)):
    room_no = str(payload.get("room_no", "")).strip()
    room_status = str(payload.get("status", "")).strip()
    remark = str(payload.get("remark", "")).strip()
    if not room_no or not room_status:
        error("房号和房态不能为空")
    if len(room_no) > 32 or len(remark) > MAX_REMARK_LENGTH:
        error("房号或备注过长，请精简后重试")
    if room_status not in ALLOWED_ROOM_STATUSES:
        error("房态不在允许范围内，请选择列表中的房态")
    conn = connect()
    try:
        ts = now()
        cursor = conn.execute(
            "INSERT INTO rooms(room_no, status, remark, created_at, updated_at) VALUES (?, ?, ?, ?, ?)",
            (room_no, room_status, remark, ts, ts),
        )
        room_id = cursor.lastrowid
        add_log(conn, user["username"], "新增客房 " + room_no)
        conn.commit()
        return {"room_id": room_id}
    finally:
        conn.close()


@app.put("/api/room/{room_id}/status")
async def update_room_status(
    room_id: int, payload: dict, user: dict = Depends(require_admin)
):
    room_status = str(payload.get("status", "")).strip()
    remark = str(payload.get("remark", "")).strip()
    if not room_status:
        error("房态不能为空")
    if len(remark) > MAX_REMARK_LENGTH:
        error("备注过长，请精简后重试")
    if room_status not in ALLOWED_ROOM_STATUSES:
        error("房态不在允许范围内，请选择列表中的房态")
    conn = connect()
    try:
        cursor = conn.execute(
            "UPDATE rooms SET status = ?, remark = ?, updated_at = ? WHERE id = ?",
            (room_status, remark, now(), room_id),
        )
        if cursor.rowcount == 0:
            error("客房不存在", 404)
        add_log(conn, user["username"], "房间%d状态更新为 %s" % (room_id, room_status))
        conn.commit()
        return {"ok": True}
    finally:
        conn.close()


@app.post("/api/room/{room_id}/checkin-verify")
async def verify_checkin(
    room_id: int, payload: dict, user: dict = Depends(require_admin)
):
    """入住校验：先给建议，必须由人工显式确认后才产生工单和审计记录。"""
    confirm = bool(payload.get("confirm"))
    note = str(payload.get("note", "")).strip()[:MAX_REMARK_LENGTH]
    conn = connect()
    try:
        row = conn.execute("SELECT room_no, status FROM rooms WHERE id = ?", (room_id,)).fetchone()
        if not row:
            error("客房不存在", 404)
        verdict = can_checkin(row["status"])
        handled = "仅提供办理建议，实际入住与房卡发放由前台人工完成"
        if confirm:
            if verdict["ok"]:
                add_log(
                    conn, user["username"],
                    "人工复核入住建议：房间%d（%s）符合房态条件，未自动办理入住" % (room_id, row["room_no"]),
                )
            else:
                cursor = conn.execute(
                    "INSERT INTO workorders(room_id, wtype, creator, result, created_at) "
                    "VALUES (?, '质检复查', ?, ?, ?)",
                    (room_id, user["username"], verdict["reason"] + ("；" + note if note else ""), now()),
                )
                add_log(
                    conn, user["username"],
                    "人工复核并确认创建质检复查工单 %d（房间%d）" % (cursor.lastrowid, room_id),
                )
                handled = "已创建质检复查工单，编号 " + str(cursor.lastrowid)
            conn.commit()
    finally:
        conn.close()
    return {
        "room_no": row["room_no"],
        "status": row["status"],
        "ok": verdict["ok"],
        "reason": verdict["reason"],
        "handled": handled,
        "confirmed": confirm,
    }


@app.post("/api/workorder")
async def create_workorder(payload: dict, user: dict = Depends(require_admin)):
    try:
        room_id = int(payload.get("room_id"))
    except Exception:
        error("请选择客房")
    wtype = str(payload.get("wtype", "")).strip()
    result = str(payload.get("result", "")).strip()
    if not wtype:
        error("工单类型不能为空")
    if wtype not in ALLOWED_WORKORDER_TYPES:
        error("工单类型不在允许范围内")
    if len(result) > MAX_RESULT_LENGTH:
        error("工单说明过长，请精简后重试")
    conn = connect()
    try:
        if not conn.execute("SELECT 1 FROM rooms WHERE id = ?", (room_id,)).fetchone():
            error("客房不存在", 404)
        ts = now()
        cursor = conn.execute(
            "INSERT INTO workorders(room_id, wtype, creator, result, created_at) VALUES (?, ?, ?, ?, ?)",
            (room_id, wtype, user["username"], result, ts),
        )
        workorder_id = cursor.lastrowid
        add_log(conn, user["username"], "创建工单 %d" % workorder_id)
        conn.commit()
        return {"workorder_id": workorder_id}
    finally:
        conn.close()


@app.post("/api/checkin-request")
async def create_checkin_request(payload: dict, user: dict = Depends(get_current_user)):
    """普通用户提交入住申请：生成一条入住工单记录，管理员与其他登录用户均可查看。"""
    labels = {
        "guest_name": "客人姓名",
        "phone": "联系电话",
        "checkin_date": "入住日期",
        "checkout_date": "退房日期",
        "room_no": "房间号",
    }
    values = {}
    for key, label in labels.items():
        value = str(payload.get(key, "")).strip()
        if not value:
            error("请填写" + label)
        if len(value) > 100:
            error(label + "过长，请精简后重试")
        values[key] = value
    if not re.fullmatch(r"[0-9+\-\s]{6,20}", values["phone"]):
        error("联系电话格式不正确")
    for key in ("checkin_date", "checkout_date"):
        if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", values[key]):
            error("日期格式应为 YYYY-MM-DD")
    if values["checkout_date"] < values["checkin_date"]:
        error("退房日期不能早于入住日期")

    conn = connect()
    try:
        cursor = conn.execute(
            "INSERT INTO checkin_requests"
            "(guest_name, phone, checkin_date, checkout_date, room_no, applicant, created_at) "
            "VALUES (?, ?, ?, ?, ?, ?, ?)",
            (
                values["guest_name"], values["phone"], values["checkin_date"],
                values["checkout_date"], values["room_no"], user["username"], now(),
            ),
        )
        conn.commit()
        return {"ok": True, "id": cursor.lastrowid}
    finally:
        conn.close()


@app.get("/api/checkin-requests")
async def list_checkin_requests(user: dict = Depends(get_current_user)):
    """入住申请工单列表：普通用户与管理员均可读取（管理员据此查看入住工单）。"""
    conn = connect()
    try:
        rows = conn.execute(
            "SELECT id, guest_name, phone, checkin_date, checkout_date, room_no, applicant, created_at "
            "FROM checkin_requests ORDER BY id DESC"
        ).fetchall()
        return {
            "requests": [
                {
                    "id": r["id"],
                    "guest_name": r["guest_name"],
                    "phone": r["phone"],
                    "checkin_date": r["checkin_date"],
                    "checkout_date": r["checkout_date"],
                    "room_no": r["room_no"],
                    "applicant": r["applicant"],
                    "created_at": r["created_at"],
                }
                for r in rows
            ]
        }
    finally:
        conn.close()


@app.get("/api/logs")
async def logs(user: dict = Depends(get_current_user)):
    conn = connect()
    try:
        rows = conn.execute(
            "SELECT id, operator, content, created_at FROM audit_log ORDER BY created_at DESC"
        ).fetchall()
        return {"logs": [[r["id"], r["operator"], r["content"], r["created_at"]] for r in rows]}
    finally:
        conn.close()


@app.post("/api/log")
async def create_log(payload: dict, user: dict = Depends(require_admin)):
    content = str(payload.get("content", "")).strip()
    if not content:
        error("日志内容不能为空")
    if len(content) > MAX_LOG_LENGTH:
        error("日志内容过长，请精简后重试")
    conn = connect()
    try:
        add_log(conn, user["username"], content)
        conn.commit()
        return {"ok": True}
    finally:
        conn.close()


# ---------------- 智能问答 ----------------

@app.post("/api/ask")
async def ask(payload: dict, user: dict = Depends(get_current_user)):
    raw = str(payload.get("question", "") or "")
    if len(raw) > MAX_QUESTION_LENGTH:
        error("问题过长，请精简后再提问（最多 %d 字）" % MAX_QUESTION_LENGTH)
    question = sanitize_question(raw)
    if not question:
        error("请输入问题")

    result = generate_answer(question, username=user["username"])
    conn = connect()
    try:
        cursor = conn.execute(
            """
            INSERT INTO qa_history(user_id, username, question, answer, sources, score, review_status, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                user["id"],
                user["username"],
                question,
                result["answer"],
                json.dumps(result["sources"], ensure_ascii=False),
                result["score"],
                "pending" if result.get("need_review") else "none",
                now(),
            ),
        )
        history_id = cursor.lastrowid
        conn.commit()
    finally:
        conn.close()

    return {
        "answer": result["answer"],
        "sources": result["sources"],
        "history_id": history_id,
        "need_review": bool(result.get("need_review")),
        "meta": result.get("meta", {}),
    }


@app.get("/api/qa/history")
async def my_history(user: dict = Depends(get_current_user)):
    conn = connect()
    try:
        rows = conn.execute(
            """
            SELECT id, question, answer, sources, created_at
            FROM qa_history WHERE user_id = ? ORDER BY id DESC LIMIT 50
            """,
            (user["id"],),
        ).fetchall()
        return {
            "history": [
                {
                    "id": r["id"],
                    "question": r["question"],
                    "answer": r["answer"],
                    "sources": json.loads(r["sources"]),
                    "created_at": r["created_at"],
                }
                for r in rows
            ]
        }
    finally:
        conn.close()


@app.post("/api/qa/{history_id}/flag")
async def flag_history(history_id: int, user: dict = Depends(get_current_user)):
    conn = connect()
    try:
        cursor = conn.execute(
            "UPDATE qa_history SET review_status = 'pending' WHERE id = ? AND user_id = ?",
            (history_id, user["id"]),
        )
        if cursor.rowcount == 0:
            error("记录不存在", 404)
        conn.commit()
        return {"ok": True}
    finally:
        conn.close()


# ---------------- 管理员：知识库、历史、人工审核 ----------------

def validate_upload(filename: str, category: str) -> None:
    ext = "." + filename.rsplit(".", 1)[-1].lower() if "." in filename else ""
    if ext not in ALLOWED_EXTENSIONS:
        error("仅支持 Markdown 或纯文本正式文档")
    if is_blocked_name(filename):
        error("该文件属于非正式资料，不能加入知识库")
    if category not in ALLOWED_CATEGORIES:
        error("文档分类不在允许范围内")


@app.get("/api/admin/documents")
async def admin_documents(user: dict = Depends(require_admin)):
    conn = connect()
    try:
        rows = conn.execute(
            "SELECT id, title, category, version, status, updated_at FROM documents ORDER BY id DESC"
        ).fetchall()
        return {
            "documents": [
                {
                    "id": r["id"],
                    "title": r["title"],
                    "category": r["category"],
                    "version": r["version"],
                    "status": r["status"],
                    "updated_at": r["updated_at"],
                }
                for r in rows
            ]
        }
    finally:
        conn.close()


@app.post("/api/admin/documents")
async def upload_document(
    file: UploadFile = File(...),
    category: str = Form(...),
    title: str = Form(""),
    version: str = Form("1.0"),
    user: dict = Depends(require_admin),
):
    filename = file.filename or ""
    validate_upload(filename, category)
    raw = await file.read()
    if len(raw) > 2 * 1024 * 1024:
        error("文档不能超过 2MB")
    content = raw.decode("utf-8", errors="ignore").strip()
    if not content:
        error("文档内容为空")

    doc_title = title.strip()
    if not doc_title:
        for line in content.splitlines():
            if line.startswith("# "):
                doc_title = line[2:].strip()
                break
    if not doc_title:
        doc_title = filename.rsplit(".", 1)[0]

    conn = connect()
    try:
        ts = now()
        cursor = conn.execute(
            """
            INSERT INTO documents(title, category, content, version, status, source, created_at, updated_at)
            VALUES (?, ?, ?, ?, 'approved', 'upload', ?, ?)
            """,
            (doc_title, category, content, version.strip() or "1.0", ts, ts),
        )
        doc_id = cursor.lastrowid
        add_log(conn, user["username"], "上传知识库文档《%s》" % doc_title)
        conn.commit()
    finally:
        conn.close()

    chunks = index_document(doc_id, doc_title, content)
    return {"document_id": doc_id, "chunks": chunks}


@app.get("/api/admin/documents/{document_id}")
async def get_document(document_id: int, user: dict = Depends(require_admin)):
    conn = connect()
    try:
        row = conn.execute(
            "SELECT id, title, category, content, version, status FROM documents WHERE id = ?",
            (document_id,),
        ).fetchone()
        if not row:
            error("文档不存在", 404)
        return dict(row)
    finally:
        conn.close()


@app.put("/api/admin/documents/{document_id}")
async def edit_document(
    document_id: int, payload: dict, user: dict = Depends(require_admin)
):
    title = str(payload.get("title", "")).strip()
    category = str(payload.get("category", "")).strip()
    content = str(payload.get("content", "")).strip()
    doc_status = str(payload.get("status", "approved")).strip()
    version = str(payload.get("version", "1.0")).strip() or "1.0"
    if not title or not content:
        error("标题和内容不能为空")
    if category not in ALLOWED_CATEGORIES:
        error("文档分类不在允许范围内")
    if doc_status not in {"approved", "disabled"}:
        error("文档状态无效")

    conn = connect()
    try:
        cursor = conn.execute(
            """
            UPDATE documents SET title = ?, category = ?, content = ?, version = ?, status = ?, updated_at = ?
            WHERE id = ?
            """,
            (title, category, content, version, doc_status, now(), document_id),
        )
        if cursor.rowcount == 0:
            error("文档不存在", 404)
        add_log(conn, user["username"], "编辑知识库文档《%s》" % title)
        conn.commit()
    finally:
        conn.close()

    if doc_status == "approved":
        chunks = index_document(document_id, title, content)
    else:
        conn = connect()
        try:
            conn.execute("DELETE FROM doc_chunks WHERE doc_id = ?", (document_id,))
            conn.commit()
        finally:
            conn.close()
        chunks = 0
    return {"ok": True, "chunks": chunks}


@app.delete("/api/admin/documents/{document_id}")
async def delete_document(document_id: int, user: dict = Depends(require_admin)):
    conn = connect()
    try:
        cursor = conn.execute("DELETE FROM documents WHERE id = ?", (document_id,))
        if cursor.rowcount == 0:
            error("文档不存在", 404)
        add_log(conn, user["username"], "删除知识库文档 %d" % document_id)
        conn.commit()
        return {"ok": True}
    finally:
        conn.close()


@app.get("/api/admin/llm-calls")
async def admin_llm_calls(user: dict = Depends(require_admin)):
    """管理员查看模型调用证据：请求编号、提供方、模型、耗时、时间、状态。"""
    conn = connect()
    try:
        rows = conn.execute(
            "SELECT username, request_id, provider, model, question_preview, answer_preview, "
            "started_at, elapsed_ms, status, error FROM llm_calls "
            "ORDER BY started_at DESC LIMIT 50"
        ).fetchall()
        return {
            "calls": [
                {
                    "username": r["username"],
                    "request_id": r["request_id"],
                    "provider": r["provider"],
                    "model": r["model"],
                    "question": r["question_preview"],
                    "answer": r["answer_preview"],
                    "time": time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(r["started_at"])),
                    "elapsed_ms": r["elapsed_ms"],
                    "status": r["status"],
                    "error": r["error"],
                }
                for r in rows
            ]
        }
    finally:
        conn.close()


def history_dict(row) -> dict:
    return {
        "id": row["id"],
        "username": row["username"],
        "question": row["question"],
        "answer": row["answer"],
        "sources": json.loads(row["sources"]),
        "score": row["score"],
        "review_status": row["review_status"],
        "reviewer_note": row["reviewer_note"],
        "created_at": row["created_at"],
    }


@app.get("/api/admin/history")
async def admin_history(
    review_status: str = "", user: dict = Depends(require_admin)
):
    conn = connect()
    try:
        sql = "SELECT * FROM qa_history"
        params = []
        if review_status:
            sql += " WHERE review_status = ?"
            params.append(review_status)
        sql += " ORDER BY id DESC LIMIT 200"
        rows = conn.execute(sql, params).fetchall()
        return {"history": [history_dict(r) for r in rows]}
    finally:
        conn.close()


@app.post("/api/admin/review/{history_id}")
async def review_history(
    history_id: int, payload: dict, user: dict = Depends(require_admin)
):
    decision = str(payload.get("decision", "")).strip()
    note = str(payload.get("note", "")).strip()
    corrected_answer = str(payload.get("answer", "")).strip()
    create_faq = bool(payload.get("create_faq"))
    if decision not in {"approve", "reject", "correct"}:
        error("审核结论无效")

    conn = connect()
    try:
        row = conn.execute("SELECT * FROM qa_history WHERE id = ?", (history_id,)).fetchone()
        if not row:
            error("问答记录不存在", 404)

        final_answer = corrected_answer or row["answer"]
        if decision == "correct":
            conn.execute(
                """
                UPDATE qa_history
                SET answer = ?, review_status = 'approved', reviewer_id = ?, reviewer_note = ?, reviewed_at = ?
                WHERE id = ?
                """,
                (final_answer, user["id"], note, now(), history_id),
            )
        else:
            conn.execute(
                """
                UPDATE qa_history
                SET review_status = ?, reviewer_id = ?, reviewer_note = ?, reviewed_at = ?
                WHERE id = ?
                """,
                (
                    "approved" if decision == "approve" else "rejected",
                    user["id"],
                    note,
                    now(),
                    history_id,
                ),
            )

        faq_id = None
        if create_faq and decision in {"approve", "correct"} and note:
            faq_content = (
                "# 常见咨询FAQ\n\n## 问题\n" + row["question"] + "\n\n## 答复\n" + final_answer
            )
            ts = now()
            cursor = conn.execute(
                """
                INSERT INTO documents(title, category, content, version, status, source, created_at, updated_at)
                VALUES (?, '常见咨询FAQ', ?, '1.0', 'approved', 'review_faq', ?, ?)
                """,
                (note, faq_content, ts, ts),
            )
            faq_id = cursor.lastrowid
        add_log(conn, user["username"], "审核问答记录 %d：%s" % (history_id, decision))
        conn.commit()
    finally:
        conn.close()

    if faq_id:
        try:
            index_document(faq_id, note, faq_content)
        except Exception as exc:
            return {"ok": True, "faq_id": faq_id, "index_error": str(exc)}
    return {"ok": True, "faq_id": faq_id}
