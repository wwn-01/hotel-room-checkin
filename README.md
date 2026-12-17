# 山海旅居 · 房态与入住协同管理平台

> 课程：《开源创新思维》综合项目　｜　学号：f25011312　｜　姓名：王文娜
>
> GitHub 仓库：https://github.com/wwn-01/hotel-room-checkin

## 1. 项目简介

面向酒店前台、保洁与质检协同场景的房态与入住管理系统。核心业务闭环为：

**房态看板 → 入住校验（人工复核闸门）→ 异常转质检复查工单 → 值班审计日志留痕**

普通用户与管理员均可进入房态看板、入住与退房工单、值班日志三个业务页面；管理员额外拥有问答管理后台（正式资料上传编辑、问答历史、回答人工审核、模型调用证据）。系统新增**酒店 RAG 智能问答**，依据正式业务资料回答入住、押金、退房、房型、报销等问题，回答带来源标注与人工复核标记。智能体只给建议，不自动办理入住、不开锁，关键节点保留人工确认。

技术栈：Python 3.10+ / FastAPI / Uvicorn / SQLite / 原生 HTML + CSS + JS / 大模型接入（本地 Ollama `deepseek-r1:1.5b` + `nomic-embed-text`，或云端 OpenAI 兼容接口 DeepSeek/Qwen/OpenAI）+ RAG 检索 + 人工确认闸门。

## 2. 依赖清单

根目录 `requirements.txt`：

```text
fastapi>=0.110
uvicorn[standard]>=0.27
pydantic>=2.0
PyJWT>=2.8
python-multipart>=0.0.9
python-dotenv>=1.0
pytest>=8.0
```

说明：SQLite 使用 Python 标准库 `sqlite3`，RAG 的 Ollama 调用使用标准库 `urllib`，无需额外安装 `requests`。本地大模型（可选，不接模型时只能运行演示检索模式）：

```bash
ollama pull deepseek-r1:1.5b
ollama pull nomic-embed-text
```

## 3. 运行与部署步骤

### 3.1 本地完整版（含真实 Ollama + RAG 智能体）

```bash
# 1) 安装依赖
pip install -r requirements.txt

# 2) 启动本地 Ollama 并拉取模型
ollama serve
ollama pull deepseek-r1:1.5b
ollama pull nomic-embed-text

# 3) 关闭演示模式、启用真实模型调用（源码内已保留完整 Ollama 调用逻辑）
cd src
DEMO_MODE=false OLLAMA_BASE=http://127.0.0.1:11434 python serve.py
```

浏览器打开 `http://127.0.0.1:8000`。本地版会真正向 `localhost:11434` 发起请求，可在问答管理后台的"模型调用证据"中核对请求编号、模型、耗时与状态。

### 3.2 云端真实大模型版（公网推荐，无需本地 Ollama）

系统支持任意 OpenAI 兼容的大模型接口（DeepSeek / 通义千问 Qwen / OpenAI 等）。在部署环境配置环境变量后，`generate_answer` 会**真实调用云端大模型**，检索仍走正式资料的本地词法匹配，不依赖本机 Ollama：

```bash
LLM_API_KEY=你的密钥 \
LLM_BASE_URL=https://api.deepseek.com/v1/chat/completions \
LLM_MODEL=deepseek-chat \
python serve.py
```

只要设置了 `LLM_API_KEY`，即使 `DEMO_MODE=true` 也会优先走云端模型。密钥只在服务端环境变量读取，不写入仓库、不打印到日志。管理员可在「问答管理后台 → 模型调用证据」核对每次调用的 provider、model、耗时与状态。

### 3.3 公网演示版（未配置密钥时）

公网包由 WorkBuddy 部署技能发布。未配置 `LLM_API_KEY` 时默认 `DEMO_MODE=true`，问答走正式资料的本地检索演示。管理员固定账号 `admin / admin123`（无需注册）；普通用户在登录页自行注册用户名和密码后登录。配置密钥后即可无缝切换为 3.2 的真实大模型版。

### 3.4 账号说明

| 角色 | 账号 | 获取方式 | 权限 |
| ---- | ---- | ---- | ---- |
| 管理员 | `admin / admin123` | 页面下方固定提示，快捷登录 | 全部业务页面 + 问答管理后台（资料上传编辑、问答历史、人工审核、调用证据）+ 业务写操作 |
| 普通用户 | 自行注册 | 登录页"注册普通用户" | 房态看板、工单、值班日志（只读）+ 智能问答；看不到管理后台 |

## 4. 公网部署地址

**https://hotel-ops-44085.app.workbuddy.host/?sharecode=QUZAG42PCX**

浏览器可直接打开访问。

## 5. 模型接入与调用证据

本项目真实接入了大模型，提供两条可验证的调用路径，满足智能体「模型驱动决策」的本质要求：

| 路径 | 模型 | 调用方式 | 适用环境 |
| ---- | ---- | ---- | ---- |
| 本地 | `deepseek-r1:1.5b`（对话）+ `nomic-embed-text`（向量） | Ollama HTTP API（`http://127.0.0.1:11434`） | 本地，业务数据不出内网 |
| 云端 | `deepseek-chat`（可换 Qwen / OpenAI 兼容模型） | OpenAI 兼容 chat/completions | 公网部署，仅需一个环境变量 |

代码位置：`src/rag.py` 的 `ollama_post` / `cloud_chat` / `generate_answer`；每次调用由 `_record_call` 落入 `llm_calls` 表，含 `request_id`、提供方、模型、耗时与状态。前端「问答管理后台 → 模型调用证据」可直接查看。

**真实调用证据（非人工填写，脚本自动生成）：**

- `docs/evidence/模型调用证据.md` / `.json`：脚本 `scripts/capture_model_evidence.py` 对本地 Ollama 发起 3 次真实 RAG 问答的完整记录，含请求编号、模型、耗时、回答与引用来源。
- 复现命令：先 `ollama serve` 并拉取模型，再 `python scripts/capture_model_evidence.py`。
- 采集到的样例：问题「退房时间是几点」→ 真实返回「退房时间是 14:00 前…」，`status=ok`，来源标注「退房时间」。

## 6. 安全机制与运行证据

针对报告共性问题，四项安全机制均已实现并留有可复现的运行证据（`docs/evidence/安全机制运行证据.md`，由 `scripts/capture_safety_evidence.py` 生成）：

| 机制 | 实现 | 运行证据 |
| ---- | ---- | ---- |
| 人工确认闸门 | `/api/room/{id}/checkin-verify` 仅在 `confirm=true` 时写日志/建工单，否则只给建议 | 维修中/未质检房态均判定不可入住，只给建议不放行 |
| 审计追溯 | 所有敏感操作写 `audit_log`，含操作人、内容与时间戳 | 证据中记录带时间戳的审计条目 |
| 负例拒答 | 无关问题返回「暂无相关规定，请咨询前台或联系值班经理」，不编造 | 「今天股票行情怎么样」被正确拒答 |
| 可回放 | 每次问答生成唯一 `request_id` 落入 `llm_calls` 表 | 可按 `request_id` 回溯当时的模型、状态与耗时 |

此外：知识库仅收录五类正式资料（入住规则、押金标准、退房时间、房型说明、报销 FAQ），访谈/草稿/开发笔记一律拦截；演示包使用脱敏数据，不含真实业务数据。

## 7. 项目现存局限

1. **云端模型需自行配置密钥**：默认未配置 `LLM_API_KEY` 时走本地检索演示；配置后即为真实大模型调用，两种方式均已实现并留证。
2. **本地 Ollama 地址仅限内网**：`OLLAMA_BASE` 只允许 localhost/内网地址，本地模式业务数据不外传；公网模式如需调用云端模型，由使用方按其数据合规要求自行决定是否配置密钥。
3. **知识库仅收录正式资料**：访谈记录、调研草稿、开发笔记一律拦截，不加入检索。
4. **智能体只给建议**：入住校验不自动放行、不开锁，异常一律转人工复核并生成工单。
5. **演示数据隔离**：公网演示包使用脱敏模拟数据与独立 SQLite 库，不含真实业务数据。

## 8. 目录结构

```text
hotel-room-checkin/
├─ 00-business/                 # 业务需求、场景、边界假设
├─ src/                         # 实际运行的 Web 应用（部署根）
│  ├─ app.py                    # FastAPI 路由、鉴权依赖、业务接口、问答接口
│  ├─ auth.py / security.py     # 会话鉴权与口令哈希
│  ├─ config.py / db.py         # 配置（含云端模型开关）、SQLite 建表与演示数据
│  ├─ rag.py                    # 本地 Ollama / 云端兼容接口调用、检索、调用日志、异常输入处理
│  ├─ serve.py                  # 启动入口（WorkBuddy 部署入口）
│  ├─ static/                   # 前端页面：登录注册、业务看板、问答、管理后台
│  ├─ data/                     # 演示种子数据
│  └─ knowledge/official/       # 五类正式业务资料（唯一检索知识库来源）
├─ docs/
│  ├─ evidence/                 # 模型调用证据、安全机制运行证据（脚本自动生成）
│  └─ legacy/                   # 早期 JWT 版入口归档（历史参考，不参与运行）
├─ scripts/
│  ├─ capture_model_evidence.py    # 采集真实模型调用证据
│  └─ capture_safety_evidence.py   # 采集安全机制运行证据
├─ tests/                       # 工程脚本与测试材料
├─ architecture.md / limitation.md / DEPLOYMENT.md
└─ requirements.txt
```
