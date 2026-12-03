"""CSV 驱动的房态回归 Harness —— 读取用例、调用真实服务、校验房态输出结果。

设计目标
--------
1. 只依赖标准库 + 项目自身依赖；用例来自同目录的 ``test_case.csv``。
2. 启动真实的 ``src.main:app``（项目入口），用 HTTP 调用接口，不 mock 业务逻辑。
3. 每个 checkin 用例先由管理员设置房间状态，再由普通用户发起入住校验，
   断言 ``can_checkin``、``reason`` 关键字、``auto_workorder_id`` 与 ``action``。
4. 通过 ``REPORT_JSON=`` 输出单行机器可读结果，供 Harness / CI 采集。

运行方式（在项目根目录执行）
----------------------------
    python -m tests.run_harness
    python -m tests.run_harness --json reports/harness_result.json
    python -m tests.run_harness --port 8142

本地配置
--------
复制 ``.env.example`` 为 ``.env`` 后可设置 ``JWT_SECRET_KEY`` 等变量；
本脚本通过 ``load_dotenv()`` 读取，但 **不会生成 .env，也不会提交密钥**。
未配置时服务使用演示密钥，依然可以跑通回归。
"""
from __future__ import annotations

import argparse
import csv
import json
import os
import subprocess
import sys
import time
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

# 读取本地 .env（仅作为本地配置；.env 已被 .gitignore 排除）
try:
    from dotenv import load_dotenv

    load_dotenv()
except ImportError:  # 未安装 python-dotenv 时退化为直接读取系统环境变量
    pass

ROOT = Path(__file__).resolve().parent.parent
TESTS_DIR = Path(__file__).resolve().parent
CASES_FILE = TESTS_DIR / "test_case.csv"
sys.path.insert(0, str(ROOT))

DEFAULT_PORT = 8142


def req(base: str, path: str, method: str = "GET", data: dict | None = None,
        token: str | None = None, timeout: int = 10):
    """发送一次 JSON HTTP 请求，返回 (状态码, 解析后的 JSON)。"""
    headers = {"Content-Type": "application/json"}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    body = json.dumps(data).encode("utf-8") if data is not None else None
    request = urllib.request.Request(base + path, data=body, headers=headers, method=method)
    try:
        with urllib.request.urlopen(request, timeout=timeout) as resp:
            return resp.status, json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        raw = exc.read().decode("utf-8", "ignore")
        try:
            return exc.code, json.loads(raw)
        except json.JSONDecodeError:
            return exc.code, {"detail": raw}


def as_bool(value: str) -> bool:
    """把 CSV 单元格解析为布尔值；空值视为 False。"""
    return str(value or "").strip().lower() in {"true", "1", "yes", "y", "是"}


def wait_ready(base: str, proc: subprocess.Popen, retries: int = 40) -> bool:
    """轮询 /docs，等待 FastAPI 服务就绪；进程提前退出则立即失败。"""
    for _ in range(retries):
        if proc.poll() is not None:
            return False
        try:
            urllib.request.urlopen(base + "/docs", timeout=1)
            return True
        except Exception:
            time.sleep(0.25)
    return False


def run_case(row: dict, base: str, admin_token: str, user_token: str) -> dict:
    """执行单条用例，返回结构化结果。断言失败时 ok=False 并保留原因。"""
    case_id = row.get("case_id", "UNKNOWN").strip()
    endpoint = row.get("endpoint", "").strip()
    try:
        expected_http = int(row.get("expected_http", "200").strip() or 200)

        if endpoint == "checkin":
            # 1) 管理员设置房间状态；2) 普通用户发起入住校验（模拟前台）
            room_id = int(row["room_id"].strip())
            setup_payload = {
                "status": row.get("setup_status", "").strip(),
                "remark": row.get("setup_remark", "").strip(),
            }
            code, setup = req(base, f"/room/{room_id}/status", "PUT", setup_payload, admin_token)
            assert code == 200, f"设置房态失败: {code} {setup}"

            code, result = req(base, f"/room/{room_id}/checkin", "POST", None, user_token)
            assert code == expected_http, f"HTTP 期望 {expected_http}，实际 {code}: {result}"
            assert bool(result.get("can_checkin")) == as_bool(row.get("expected_can_checkin")), result
            keyword = row.get("expected_reason_keyword", "").strip()
            if keyword:
                assert keyword in result.get("reason", ""), f"原因缺少关键字「{keyword}」: {result}"
            assert bool(result.get("auto_workorder_id")) == as_bool(row.get("expect_workorder")), result
            assert result.get("action") == "仅提供建议，实际入住/开锁须人工确认", result
            detail = (f"can_checkin={result['can_checkin']}, reason={result['reason']}, "
                      f"workorder={result.get('auto_workorder_id')}")

        elif endpoint == "health":
            code, result = req(base, "/health")
            assert code == expected_http, f"HTTP 期望 {expected_http}，实际 {code}"
            assert result.get("status") == "ok", result
            detail = f"status={result.get('status')}"

        elif endpoint == "rag_irrelevant":
            code, result = req(base, "/rag/ask", "POST",
                               {"question": "股票今日行情", "top_k": 3}, user_token)
            assert code == expected_http, f"HTTP 期望 {expected_http}，实际 {code}"
            assert result.get("need_human") is True, result
            detail = f"need_human={result.get('need_human')}, sources={len(result.get('sources', []))}"

        elif endpoint == "permission":
            code, result = req(base, "/logs", "GET", None, user_token)
            assert code == expected_http, f"HTTP 期望 {expected_http}，实际 {code}: {result}"
            detail = f"GET /logs -> {code}"

        elif endpoint == "login":
            code, result = req(base, "/login", "POST",
                               {"username": "admin", "password": "admin123"})
            assert code == expected_http, f"HTTP 期望 {expected_http}，实际 {code}"
            assert result.get("access_token") and result.get("role") == "admin", result
            detail = "admin 登录成功并返回 JWT"

        else:
            raise AssertionError(f"未知 endpoint: {endpoint}")

        return {"case_id": case_id, "scene": row.get("scene", ""), "endpoint": endpoint,
                "ok": True, "detail": detail}

    except Exception as exc:  # 统一收集失败，不中断后续用例
        return {"case_id": case_id, "scene": row.get("scene", ""), "endpoint": endpoint,
                "ok": False, "detail": f"{type(exc).__name__}: {exc}"}


def main() -> int:
    parser = argparse.ArgumentParser(description="房态回归 Harness（CSV 用例驱动）")
    parser.add_argument("--port", type=int, default=DEFAULT_PORT, help="测试服务端口，默认 8142")
    parser.add_argument("--json", dest="json_path", default=None, help="把完整报告写入 JSON 文件")
    args = parser.parse_args()

    if not CASES_FILE.exists():
        print(f"用例文件不存在: {CASES_FILE}", file=sys.stderr)
        return 1

    with CASES_FILE.open(encoding="utf-8-sig", newline="") as fh:
        cases = [row for row in csv.DictReader(fh) if row.get("case_id", "").strip()]

    base = f"http://127.0.0.1:{args.port}"
    env = dict(os.environ)
    env.update({"PYTHONIOENCODING": "utf-8"})
    proc = subprocess.Popen(
        [sys.executable, "-m", "uvicorn", "src.main:app",
         "--host", "127.0.0.1", "--port", str(args.port)],
        cwd=str(ROOT), env=env,
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
    )

    results: list[dict] = []
    try:
        if not wait_ready(base, proc):
            print("服务启动失败或 /docs 不可访问", file=sys.stderr)
            return 1

        code, admin = req(base, "/login", "POST", {"username": "admin", "password": "admin123"})
        code_u, user = req(base, "/login", "POST", {"username": "user", "password": "user123"})
        if code != 200 or code_u != 200:
            print(f"演示账号登录失败: admin={code}, user={code_u}", file=sys.stderr)
            return 1
        admin_token = admin["access_token"]
        user_token = user["access_token"]

        for row in cases:
            results.append(run_case(row, base, admin_token, user_token))
    finally:
        proc.terminate()
        try:
            proc.wait(timeout=5)
        except subprocess.TimeoutExpired:
            proc.kill()
        db = ROOT / "hotel.db"
        if db.exists():
            db.unlink()

    passed = sum(1 for r in results if r["ok"])
    all_ok = bool(results) and passed == len(results)
    report = {
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "case_file": str(CASES_FILE.relative_to(ROOT)).replace("\\", "/"),
        "total": len(results),
        "passed": passed,
        "failed": len(results) - passed,
        "all_ok": all_ok,
        "cases": results,
    }

    print("=" * 64)
    print("房态回归 Harness 报告")
    print("=" * 64)
    for r in results:
        flag = "PASS" if r["ok"] else "FAIL"
        print(f"[{flag}] {r['case_id']} {r['scene']}（{r['endpoint']}）")
        print(f"       {r['detail']}")
    print("-" * 64)
    print(f"总计: {passed}/{len(results)} 通过 | 结论: {'全部通过' if all_ok else '存在失败'}")

    if args.json_path:
        out = Path(args.json_path)
        if not out.is_absolute():
            out = ROOT / out
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
        print(f"报告已写入: {out}")

    print("REPORT_JSON=" + json.dumps(
        {"all_ok": all_ok, "total": len(results), "passed": passed}, ensure_ascii=False
    ))
    return 0 if all_ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
