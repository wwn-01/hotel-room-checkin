import json
import os
import sqlite3
import time

from config import ADMIN_PASSWORD, DATA_DIR, DB_PATH, SEED_PATH
from security import hash_password


def now() -> float:
    return time.time()


def connect() -> sqlite3.Connection:
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(DB_PATH, timeout=10)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def init_db() -> None:
    conn = connect()
    try:
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS users (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                username TEXT NOT NULL UNIQUE,
                password_hash TEXT NOT NULL,
                role TEXT NOT NULL,
                created_at REAL NOT NULL
            );
            CREATE TABLE IF NOT EXISTS sessions (
                token TEXT PRIMARY KEY,
                user_id INTEGER NOT NULL,
                created_at REAL NOT NULL,
                expires_at REAL NOT NULL,
                FOREIGN KEY(user_id) REFERENCES users(id)
            );
            CREATE TABLE IF NOT EXISTS rooms (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                room_no TEXT NOT NULL UNIQUE,
                status TEXT NOT NULL,
                remark TEXT NOT NULL DEFAULT '',
                created_at REAL NOT NULL,
                updated_at REAL NOT NULL
            );
            CREATE TABLE IF NOT EXISTS audit_log (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                operator TEXT NOT NULL,
                content TEXT NOT NULL,
                created_at REAL NOT NULL
            );
            CREATE TABLE IF NOT EXISTS workorders (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                room_id INTEGER NOT NULL,
                wtype TEXT NOT NULL,
                creator TEXT NOT NULL,
                result TEXT NOT NULL DEFAULT '',
                created_at REAL NOT NULL,
                FOREIGN KEY(room_id) REFERENCES rooms(id)
            );
            -- 普通用户提交的入住申请（生成一条入住工单记录，管理员可查看）
            CREATE TABLE IF NOT EXISTS checkin_requests (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                guest_name TEXT NOT NULL,
                phone TEXT NOT NULL,
                checkin_date TEXT NOT NULL,
                checkout_date TEXT NOT NULL,
                room_no TEXT NOT NULL,
                applicant TEXT NOT NULL,
                created_at REAL NOT NULL
            );
            CREATE TABLE IF NOT EXISTS documents (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                title TEXT NOT NULL,
                category TEXT NOT NULL,
                content TEXT NOT NULL,
                version TEXT NOT NULL DEFAULT '1.0',
                status TEXT NOT NULL DEFAULT 'approved',
                source TEXT NOT NULL DEFAULT 'official',
                created_at REAL NOT NULL,
                updated_at REAL NOT NULL
            );
            CREATE TABLE IF NOT EXISTS doc_chunks (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                doc_id INTEGER NOT NULL,
                chunk_index INTEGER NOT NULL,
                content TEXT NOT NULL,
                embedding TEXT NOT NULL,
                created_at REAL NOT NULL,
                FOREIGN KEY(doc_id) REFERENCES documents(id) ON DELETE CASCADE
            );
            CREATE TABLE IF NOT EXISTS qa_history (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                username TEXT NOT NULL,
                question TEXT NOT NULL,
                answer TEXT NOT NULL,
                sources TEXT NOT NULL,
                score REAL NOT NULL DEFAULT 0,
                review_status TEXT NOT NULL DEFAULT 'none',
                reviewer_id INTEGER,
                reviewer_note TEXT NOT NULL DEFAULT '',
                reviewed_at REAL,
                created_at REAL NOT NULL,
                FOREIGN KEY(user_id) REFERENCES users(id)
            );
            CREATE TABLE IF NOT EXISTS llm_calls (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                username TEXT NOT NULL DEFAULT '',
                request_id TEXT NOT NULL,
                provider TEXT NOT NULL,
                model TEXT NOT NULL,
                question_preview TEXT NOT NULL DEFAULT '',
                answer_preview TEXT NOT NULL DEFAULT '',
                started_at REAL NOT NULL,
                elapsed_ms INTEGER NOT NULL DEFAULT 0,
                status TEXT NOT NULL,
                error TEXT NOT NULL DEFAULT ''
            );
            CREATE INDEX IF NOT EXISTS idx_chunks_doc ON doc_chunks(doc_id);
            CREATE INDEX IF NOT EXISTS idx_history_created ON qa_history(created_at DESC);
            CREATE INDEX IF NOT EXISTS idx_logs_created ON audit_log(created_at DESC);
            CREATE INDEX IF NOT EXISTS idx_llm_calls_created ON llm_calls(started_at DESC);
            """
        )

        # 管理员固定账号 admin / admin123（不提供注册，仅在登录页快捷登录）
        admin_pwd = os.environ.get("HOTEL_ADMIN_PASSWORD", ADMIN_PASSWORD)
        user_pwd = os.environ.get("HOTEL_USER_PASSWORD", "Guest@2026")
        if conn.execute("SELECT COUNT(*) FROM users").fetchone()[0] == 0:
            ts = now()
            conn.executemany(
                "INSERT INTO users(username, password_hash, role, created_at) VALUES (?, ?, ?, ?)",
                [
                    ("admin", hash_password(admin_pwd), "admin", ts),
                    ("user", hash_password(user_pwd), "user", ts),
                ],
            )
        else:
            # 每次启动把管理员口令校正为固定值，保证快捷登录始终可用；
            # 普通演示账号仅在显式设置环境变量时更新，避免覆盖。
            conn.execute(
                "UPDATE users SET password_hash = ? WHERE username = 'admin'",
                (hash_password(admin_pwd),),
            )
            if os.environ.get("HOTEL_USER_PASSWORD"):
                conn.execute(
                    "UPDATE users SET password_hash = ? WHERE username = 'user'",
                    (hash_password(user_pwd),),
                )

        if conn.execute("SELECT COUNT(*) FROM rooms").fetchone()[0] == 0 and SEED_PATH.exists():
            seed = json.loads(SEED_PATH.read_text(encoding="utf-8"))
            ts = now()
            conn.executemany(
                "INSERT INTO rooms(room_no, status, remark, created_at, updated_at) VALUES (?, ?, ?, ?, ?)",
                [(r[1], r[2], r[3] or "", ts, ts) for r in seed.get("rooms", [])],
            )
            conn.executemany(
                "INSERT INTO audit_log(operator, content, created_at) VALUES (?, ?, ?)",
                [(l[1], l[2], l[3]) for l in seed.get("logs", [])],
            )
            for log in seed.get("logs", []):
                if "工单" in log[2]:
                    room_id = 1
                    conn.execute(
                        "INSERT INTO workorders(room_id, wtype, creator, result, created_at) VALUES (?, ?, ?, ?, ?)",
                        (room_id, "入住", log[1], log[2], log[3]),
                    )
        conn.commit()
    finally:
        conn.close()


def add_log(conn: sqlite3.Connection, operator: str, content: str) -> None:
    conn.execute(
        "INSERT INTO audit_log(operator, content, created_at) VALUES (?, ?, ?)",
        (operator, content, now()),
    )


def add_llm_call(
    conn: sqlite3.Connection,
    username: str,
    request_id: str,
    provider: str,
    model: str,
    question: str,
    answer: str,
    started_at: float,
    elapsed_ms: int,
    status: str,
    error: str = "",
) -> int:
    """记录一次问答的模型调用证据（请求编号、提供方、模型、耗时、结果）。"""
    cursor = conn.execute(
        """
        INSERT INTO llm_calls(
            username, request_id, provider, model, question_preview, answer_preview,
            started_at, elapsed_ms, status, error
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            username or "",
            request_id,
            provider,
            model,
            str(question or "")[:160],
            str(answer or "")[:160],
            started_at,
            int(elapsed_ms),
            status,
            str(error or "")[:300],
        ),
    )
    conn.commit()
    return cursor.lastrowid
