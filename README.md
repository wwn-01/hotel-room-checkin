# 山海旅居 · 房态与入住协同管理平台

> 课程：《开源创新思维》综合项目　｜　学号：f25011312　｜　姓名：王文娜
>
> GitHub 仓库：https://github.com/wwn-01/hotel-room-checkin

## 1. 项目简介

面向酒店前台、保洁与质检协同场景的房态与入住管理系统。核心业务闭环为：

**房态看板 → 入住校验（人工复核闸门）→ 异常转质检复查工单 → 值班审计日志留痕**

普通用户与管理员均可进入房态看板、入住与退房工单、值班日志三个业务页面；管理员额外拥有问答管理后台（正式资料上传编辑、问答历史、回答人工审核、模型调用证据）。系统新增**酒店 RAG 智能问答**，依据正式业务资料回答入住、押金、退房、房型、报销等问题，回答带来源标注与人工复核标记。智能体只给建议，不自动办理入住、不开锁，关键节点保留人工确认。

技术栈：Python 3.10+ / FastAPI / Uvicorn / SQLite / 原生 HTML + CSS + JS / 本地 Ollama（`deepseek-r1:1.5b` + `nomic-embed-text`）。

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

### 3.2 公网演示版（WorkBuddy 部署）

公网包由 WorkBuddy 部署技能发布，默认 `DEMO_MODE=true`，仅演示页面、权限与交互，不调用任何大模型接口。管理员固定账号 `admin / admin123`（无需注册）；普通用户在登录页自行注册用户名和密码后登录。

### 3.3 账号说明

| 角色 | 账号 | 获取方式 | 权限 |
| ---- | ---- | ---- | ---- |
| 管理员 | `admin / admin123` | 页面下方固定提示，快捷登录 | 全部业务页面 + 问答管理后台（资料上传编辑、问答历史、人工审核、调用证据）+ 业务写操作 |
| 普通用户 | 自行注册 | 登录页"注册普通用户" | 房态看板、工单、值班日志（只读）+ 智能问答；看不到管理后台 |

## 4. 公网部署地址

**https://hotel-ops-44085.app.workbuddy.host/?sharecode=QUZAG42PCX**

浏览器可直接打开访问。

## 5. 项目现存局限

1. **完整智能体能力需要本地部署 Ollama**：WorkBuddy 云端环境无法访问本机 `localhost:11434` 的 Ollama 服务，因此公网版本只实现完整页面 UI、权限与交互界面，问答走正式资料的本地检索演示，**未真正调用大模型**。完整真实的 Ollama + RAG 智能体调用能力完整保留在源码内，需下载 GitHub 代码到本地、启动本地 Ollama（`DEMO_MODE=false`）才可完整运行。
2. **禁止公网 / 境外大模型接口**：源码仅对接本地 Ollama，业务数据不向外网传输；`OLLAMA_BASE` 只允许配置内网地址或 localhost。
3. **知识库仅收录正式资料**：检索库只导入入住规则、押金标准、退房时间、房型说明、报销相关 FAQ 五类正式业务资料；访谈记录、调研草稿、开发笔记一律拦截，不加入检索。
4. **智能体只给建议**：入住校验不自动放行、不开锁，异常一律转人工复核并生成工单。
5. **演示数据隔离**：公网演示包使用脱敏模拟数据与独立 SQLite 库，不含真实业务数据。

## 6. 目录结构

```text
hotel-room-checkin/
├─ 00-business/                 # 业务需求、场景、边界假设
├─ src/                         # 实际运行的 Web 应用（部署根）
│  ├─ app.py                    # FastAPI 路由、鉴权依赖、业务接口、问答接口
│  ├─ auth.py / security.py     # 会话鉴权与口令哈希
│  ├─ config.py / db.py         # 配置、SQLite 建表与演示数据
│  ├─ rag.py                    # 本地 Ollama 调用、检索、模型调用日志、异常输入处理
│  ├─ serve.py                  # 启动入口（WorkBuddy 部署入口）
│  ├─ static/                   # 前端页面：登录注册、业务看板、问答、管理后台
│  ├─ data/                     # 演示种子数据
│  └─ knowledge/official/       # 五类正式业务资料（唯一检索知识库来源）
├─ docs/                        # 业务调研、架构、课程材料（原始素材保留）
│  └─ legacy/                   # 早期 JWT 版入口归档（历史参考，不参与运行）
├─ tests/                       # 原有工程脚本与材料（保留）
├─ architecture.md / limitation.md / DEPLOYMENT.md
└─ requirements.txt
```
