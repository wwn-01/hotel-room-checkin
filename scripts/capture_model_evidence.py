"""模型调用证据采集脚本（可复现）。

用途：向本地 Ollama 发起一次真实的 RAG 问答调用，把请求、模型、耗时、
回答与来源写入 docs/evidence/模型调用证据.json，作为"模型接入"的可核对证据。
脚本不依赖任何第三方库，只使用标准库 urllib/sqlite3。

运行前置：
    ollama serve
    ollama pull deepseek-r1:1.5b
    ollama pull nomic-embed-text

运行：
    python scripts/capture_model_evidence.py

说明：脚本会用独立的临时 SQLite 库，不污染演示数据，也不写入任何密钥。
"""
import json
import os
import sys
import tempfile
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SRC = ROOT / "src"
EVIDENCE_DIR = ROOT / "docs" / "evidence"
EVIDENCE_JSON = EVIDENCE_DIR / "模型调用证据.json"
EVIDENCE_MD = EVIDENCE_DIR / "模型调用证据.md"

sys.path.insert(0, str(SRC))

# 真实模型模式：关闭演示检索，使用本地 Ollama
os.environ["DEMO_MODE"] = "false"
os.environ.pop("LLM_API_KEY", None)  # 证据采集固定走本地模型，避免误用云端密钥
os.environ["OLLAMA_BASE"] = os.environ.get("OLLAMA_BASE", "http://127.0.0.1:11434")

tmpdir = tempfile.mkdtemp(prefix="hotel-evidence-")
os.environ["HOTEL_DB_PATH"] = str(Path(tmpdir) / "evidence.sqlite3")

from config import CHAT_MODEL, EMBED_MODEL, LLM_PROVIDER, OLLAMA_BASE  # noqa: E402
from db import init_db  # noqa: E402
import rag  # noqa: E402

QUESTIONS = ["押金怎么收", "退房时间是几点", "什么情况下可以办理入住"]


def main() -> None:
    init_db()
    rag.reindex_official_dir()

    records = []
    for q in QUESTIONS:
        started = time.time()
        result = rag.generate_answer(q, username="evidence-bot")
        records.append({
            "question": q,
            "request_id": result["meta"]["request_id"],
            "provider": result["meta"]["provider"],
            "model": result["meta"]["model"],
            "status": result["meta"]["status"],
            "elapsed_ms": result["meta"]["elapsed_ms"],
            "answer": result["answer"],
            "sources": result["sources"],
            "need_review": result["need_review"],
        })

    ok = sum(1 for r in records if r["status"] == "ok")
    payload = {
        "captured_at": datetime.now(timezone(timedelta(hours=8))).isoformat(),
        "note": "由 scripts/capture_model_evidence.py 对本地 Ollama 发起真实调用生成，非人工填写",
        "environment": {
            "provider": LLM_PROVIDER,
            "ollama_base": OLLAMA_BASE,
            "chat_model": CHAT_MODEL,
            "embedding_model": EMBED_MODEL,
        },
        "real_model_calls": ok,
        "total_questions": len(records),
        "calls": records,
    }
    EVIDENCE_DIR.mkdir(parents=True, exist_ok=True)
    EVIDENCE_JSON.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8"
    )

    lines = [
        "# 模型调用证据（自动生成）",
        "",
        "> 本文件由 `scripts/capture_model_evidence.py` 自动生成，记录对本地 Ollama 的真实模型调用，",
        "> 不人工填写。运行 `python scripts/capture_model_evidence.py` 可重新采集。",
        "",
        f"- 采集时间：{payload['captured_at']}",
        f"- 提供方：{LLM_PROVIDER}",
        f"- 对话模型：`{CHAT_MODEL}`",
        f"- 向量模型：`{EMBED_MODEL}`",
        f"- 模型地址：`{OLLAMA_BASE}`",
        f"- 真实调用成功：{ok}/{len(records)} 次",
        "",
        "## 调用记录",
        "",
    ]
    for r in records:
        lines += [
            f"### 问题：{r['question']}",
            "",
            f"- 请求编号（request_id）：`{r['request_id']}`",
            f"- 模型：`{r['model']}`　状态：`{r['status']}`　耗时：{r['elapsed_ms']} ms",
            f"- 引用来源：{'、'.join(r['sources']) if r['sources'] else '无'}",
            f"- 需人工复核：{r['need_review']}",
            "",
            "回答：",
            "",
            f"> {r['answer']}",
            "",
        ]
    EVIDENCE_MD.write_text("\n".join(lines), encoding="utf-8")

    print(f"[ok] 真实模型调用 {ok}/{len(records)} 次")
    print(f"[ok] 证据写入：{EVIDENCE_JSON.relative_to(ROOT)}")
    print(f"[ok] 证据写入：{EVIDENCE_MD.relative_to(ROOT)}")
    if ok == 0:
        print("[warn] 未取得任何成功调用，请确认 Ollama 已启动且模型已拉取", file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()
