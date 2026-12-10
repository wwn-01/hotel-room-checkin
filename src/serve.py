import os
from pathlib import Path

import uvicorn

BASE = Path(__file__).resolve().parent

# 公网部署：云端无法访问本机 localhost:11434 的 Ollama 服务，
# 因此公网包默认以 DEMO_MODE 运行——保留完整页面、权限与交互，
# 问答走正式资料的本地检索演示，不调用任何外部大模型接口。
# 本地下载源码、启动 Ollama 后，将 DEMO_MODE=false 即启用真实 RAG 智能体。
os.environ.setdefault("DEMO_MODE", "true")
os.environ.setdefault("HOTEL_DB_PATH", str(BASE / "data" / "demo.sqlite3"))
os.environ.setdefault("HOTEL_SEED_PATH", str(BASE / "data" / "demo-seed.json"))
os.environ.setdefault("HOTEL_OFFICIAL_DIR", str(BASE / "knowledge" / "official"))

port = int(os.environ.get("PORT", "8000"))
# WorkBuddy 云端部署从 src/ 目录启动，app.py 位于该目录，故使用相对导入目标
uvicorn.run("app:app", host="0.0.0.0", port=port)
