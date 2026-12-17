import os
from pathlib import Path

import uvicorn

BASE = Path(__file__).resolve().parent

# 公网部署默认以 DEMO_MODE 运行（保留完整页面、权限与交互，问答走本地检索）。
# 两种启用真实模型调用的方式：
#   1) 云端：配置 LLM_API_KEY（OpenAI 兼容接口，如 DeepSeek/Qwen/OpenAI），
#      generate_answer 会优先走云端大模型，无需本地 Ollama；
#   2) 本地：设置 DEMO_MODE=false 并启动本机 Ollama（deepseek-r1:1.5b）。
# 注意：配置 LLM_API_KEY 时即使 DEMO_MODE 为 true 也会真实调用云端模型。
os.environ.setdefault("DEMO_MODE", "true")
os.environ.setdefault("HOTEL_DB_PATH", str(BASE / "data" / "demo.sqlite3"))
os.environ.setdefault("HOTEL_SEED_PATH", str(BASE / "data" / "demo-seed.json"))
os.environ.setdefault("HOTEL_OFFICIAL_DIR", str(BASE / "knowledge" / "official"))

port = int(os.environ.get("PORT", "8000"))
# WorkBuddy 云端部署从 src/ 目录启动，app.py 位于该目录，故使用相对导入目标
uvicorn.run("app:app", host="0.0.0.0", port=port)
