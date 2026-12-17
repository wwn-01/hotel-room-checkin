import ipaddress
import os
import socket
from pathlib import Path
from urllib.parse import urlparse

BASE_DIR = Path(__file__).resolve().parent
DATA_DIR = BASE_DIR / "data"
STATIC_DIR = BASE_DIR / "static"
OFFICIAL_DIR = Path(os.environ.get("HOTEL_OFFICIAL_DIR", str(BASE_DIR / "knowledge" / "official")))
# 固定管理员账号密码（页面下方明文提示，快捷登录使用）
ADMIN_USERNAME = "admin"
ADMIN_PASSWORD = "admin123"

DB_PATH = Path(os.environ.get("HOTEL_DB_PATH", str(DATA_DIR / "hotel.sqlite3")))
SEED_PATH = Path(os.environ.get("HOTEL_SEED_PATH", str(DATA_DIR / "seed.json")))

DEMO_MODE = os.environ.get("DEMO_MODE", "").lower() in {"1", "true", "yes", "on"}

# 云端 OpenAI 兼容大模型接口（可选，默认关闭）。
# 配置 LLM_API_KEY 后，公网部署无需本地 Ollama 也能真实调用大模型，
# 从而让"模型接入"在任何环境都可验证；未配置时完全走本地逻辑，行为不变。
LLM_API_KEY = os.environ.get("LLM_API_KEY", "").strip()
LLM_BASE_URL = os.environ.get(
    "LLM_BASE_URL", "https://api.deepseek.com/v1/chat/completions"
).strip()
LLM_MODEL = os.environ.get("LLM_MODEL", "deepseek-chat").strip()


def cloud_llm_enabled() -> bool:
    """是否配置了可用的云端模型接口。密钥、地址、模型三者齐全才算启用。"""
    return bool(LLM_API_KEY and LLM_BASE_URL and LLM_MODEL)


def is_internal_ip(address: str) -> bool:
    try:
        ip = ipaddress.ip_address(address)
    except ValueError:
        return False
    return ip.is_private or ip.is_loopback or ip.is_link_local


def validate_ollama_base(value: str) -> str:
    parsed = urlparse(value)
    if parsed.scheme not in {"http", "https"} or not parsed.hostname:
        raise ValueError("模型地址必须是 http/https URL")
    host = parsed.hostname.lower()
    if host == "localhost" or host.endswith((".local", ".internal", ".lan")):
        try:
            infos = socket.getaddrinfo(host, None)
        except OSError as exc:
            raise ValueError("内网模型域名无法解析") from exc
        if not infos or not all(is_internal_ip(info[4][0]) for info in infos):
            raise ValueError("模型域名未解析到内网地址")
        return value
    if not is_internal_ip(host):
        raise ValueError("模型地址必须是内网 IP、localhost 或内网域名")
    return value


OLLAMA_BASE = validate_ollama_base(
    os.environ.get("OLLAMA_BASE", "http://127.0.0.1:11434")
)
CHAT_MODEL = "deepseek-r1:1.5b"
EMBED_MODEL = "nomic-embed-text"
if cloud_llm_enabled():
    LLM_PROVIDER = "云端 OpenAI 兼容接口"
elif not DEMO_MODE:
    LLM_PROVIDER = "本地 Ollama"
else:
    LLM_PROVIDER = "演示检索（未调用大模型）"

MAX_QUESTION_LENGTH = 500
MAX_LOG_LENGTH = 500
MAX_REMARK_LENGTH = 200
MAX_RESULT_LENGTH = 500
ALLOWED_ROOM_STATUSES = {
    "清扫完成，未质检", "可入住", "维修中", "质检不通过", "清扫完成，质检通过",
}
ALLOWED_WORKORDER_TYPES = {"入住", "退房", "质检复查"}

SESSION_COOKIE = "hotel_session"
SESSION_HOURS = 8

# 知识库只允许五类正式业务资料；访谈记录、调研草稿、开发笔记一律不入库
ALLOWED_CATEGORIES = [
    "入住规则",
    "押金标准",
    "退房时间",
    "房型说明",
    "报销相关FAQ",
]

BLOCK_PATTERNS = [
    "访谈", "调研", "草稿", "draft", "笔记", "note",
    "调试", "debug", "日志", "log", "harness", "dev",
    "tmp", "临时", "开发",
]

ALLOWED_EXTENSIONS = {".md", ".txt"}

CHUNK_SIZE = 600
CHUNK_OVERLAP = 100
TOP_K = 3
MIN_SCORE = 0.18
