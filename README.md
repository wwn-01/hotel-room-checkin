# 山海旅居 — 酒店房态与入住协同系统

| 项 | 内容 |
| ---- | ---- |
| 项目名称 | 山海旅居 — 酒店房态与入住协同系统 |
| 学号 | f25011312 |
| 姓名 | 王文娜 |
| 选题 | 山海旅居‑酒店房态与入住协同 |
| 仓库 | `hotel-room-checkin` |
| 技术栈 | FastAPI + Uvicorn + Pydantic + SQLite + JWT/RBAC + 轻量 RAG |

## 1. 项目简介与业务目标

本项目面向民宿/酒店前台、保洁与质检协同场景，解决「客房已标清扫、前台以为可入住、查房尚未完成」导致的客人等待与换房问题。系统把「房态判定 → 异常拦截 → 自动生成质检复查工单 → 审计留痕」做成可运行闭环。

**业务目标**：

1. 入住前给出有制度依据的房态建议，避免只看单一房态字段就放行；
2. 仅清扫未质检、质检不通过、维修中、未知状态一律拦截并转人工；
3. 异常自动生成工单并写审计日志，责任可回溯；
4. 智能体只输出建议与提醒，不自动办理入住、不开锁、不强制核验客人；
5. 无大模型密钥也能本地运行与回归，云端 LLM 仅作可选增强。

验收基线来自调研：高峰入住等待 38 分钟 → 目标 15 分钟；房态错误每周 24 次 → 目标 5 次。这些是业务目标，不是当前系统已经达成的指标。

## 2. 完整树状目录

```text
hotel-room-checkin/
├─ 00-business/                         # 业务调研与边界
│  ├─ business_requirement.md            # 背景、角色、痛点、完整流程
│  ├─ business_scenario.md               # 正常 + 边界场景全集
│  └─ business_assumption.md             # 支持范围与暂不支持项
├─ src/                                  # 应用源码
│  ├─ main.py                            # FastAPI 路由、规则判定、工单与审计
│  ├─ auth.py                            # JWT、PBKDF2、RBAC 权限点
│  ├─ rag.py                             # 知识库分片、检索、问答、图谱、LLM 抽象
│  └─ requirements.txt                   # 源码运行的最小依赖（历史文件，保留原样）
├─ tests/                                # 测试与回归
│  ├─ test_case.csv                      # 房态回归用例（UTF-8-BOM）
│  ├─ run_harness.py                     # CSV 驱动回归脚本
│  ├─ test_report_template.md            # 测试报告模板
│  ├─ harness_runner.py                  # 原有 Harness 调度器
│  ├─ test_api_http.py                   # 原有端到端接口测试
│  ├─ test_auth.py                       # 鉴权单元测试
│  └─ test_rag.py                        # RAG 单元测试
├─ docs/                                 # 知识库与课程材料（原有文件全部保留）
│  ├─ knowledge_base/hotel_rule.md       # 房态规则事实源
│  ├─ discovery-report.md / .csv / .json # 需求发现素材
│  ├─ project-one-page.md                # 项目一页纸
│  ├─ cost-breakdown.md                  # 成本拆解
│  ├─ mvp-prompt.md                      # MVP 开发提示词
│  ├─ 技术方案.md / 技术方案.docx / 技术方案提示词.md
│  ├─ 酒店房态与入住协同-业务挖掘报告.md
│  ├─ 酒店房态与入住协同-现场调研报告.md
│  ├─ 测试工具使用报告-王文娜-f25011312.md
│  ├─ 现状流程图.jpg                      # 原有图片素材（本次不生成图片）
│  └─ 山海旅居-客房准备好了，客人还在等-四份可核对资料.html
├─ architecture.md                       # 架构、模块、数据流、选型取舍
├─ limitation.md                         # 项目局限与占位素材说明
├─ improve_plan.md                       # 后续迭代方案
├─ requirements.txt                      # 本地开发完整依赖（新增）
├─ pytest.ini                            # pytest 工程配置（新增）
├─ Dockerfile / .dockerignore            # 容器化部署
├─ DEPLOYMENT.md                         # 四种部署方案
├─ AGENTS.md                             # 协作硬规则
├─ LICENSE                               # MIT 许可证（完整有效）
├─ .env.example                          # 环境变量样例，不含密钥
├─ .gitignore                            # 忽略密钥、缓存、日志、数据库
├─ README.md                             # 本文档
└─ 练2~练6 各类报价测算 CSV               # 原有文件，原样保留
```

## 3. 运行环境

- **Python 3.10 及以上**（推荐 3.11；项目在 3.11 / 3.13 均可运行）。
- 依赖安装（根目录统一依赖文件）：

```bash
pip install -r requirements.txt
```

> 仓库另保留 `src/requirements.txt` 作为源码最小依赖清单，Dockerfile 仍使用它；本地开发推荐用根目录 `requirements.txt`。

## 4. 本地 `.env` 配置

```bash
copy .env.example .env        # Windows
# 或 cp .env.example .env     # macOS / Linux
```

可配置项：

| 变量 | 是否必填 | 说明 |
| ---- | ---- | ---- |
| `PORT` | 否 | 服务端口，默认 8000 |
| `JWT_SECRET_KEY` | 生产必填 | JWT 签名密钥；留空使用演示密钥，上线必须替换 |
| `LLM_API_KEY` | 否 | 可选大模型密钥；留空走本地降级问答 |
| `LLM_BASE_URL` | 否 | OpenAI 兼容 chat/completions 地址 |
| `LLM_MODEL` | 否 | 模型名，默认 `deepseek-chat` |

> **严禁把 `.env`、真实密钥、`.db` 文件提交到仓库。** `.gitignore` 已排除 `.env` / `.env.*`（例外仅 `.env.example`）、`*.db`、`*.log`、`__pycache__` 等。代码通过 `load_dotenv()` 读取本地环境变量，不硬编码密钥。

演示账号：`admin / admin123`（管理员）、`user / user123`（普通用户）。

## 5. 分步运行指引

在项目根目录执行：

```bash
# 1) 安装依赖
pip install -r requirements.txt

# 2) 启动后端（方式一：显式端口，推荐）
uvicorn src.main:app --host 0.0.0.0 --port 8000

# 方式二：读取 PORT 环境变量
python -m src.main
# Windows PowerShell: $env:PORT=8000; python -m src.main
```

启动后：

1. 打开 Swagger 文档：<http://127.0.0.1:8000/docs>
2. 登录：`POST /login`，取 `access_token`；
3. 房态查询：`GET /rooms`、`GET /room/{id}`（两种角色均可）；
4. 房态建议：`POST /room/{id}/checkin`（前台视角，只返回建议）；
5. 状态更新：`PUT /room/{id}/status`（仅管理员）；
6. 创建工单：`POST /workorder`（仅管理员）；
7. 审计日志：`GET /logs`（仅管理员）；
8. 知识问答：`POST /rag/ask`，无可靠依据时返回 `need_human=true`；
9. 知识库重载：`GET /knowledge/reload`（仅管理员）。

核心判定规则（来自 `docs/knowledge_base/hotel_rule.md`）：

```text
清扫完成 + 质检通过 → 可入住
仅清扫未质检 / 质检不通过 / 维修中 / 未知状态 → 不可入住，转人工并生成工单
智能体只给建议，不自动放行、不开锁
```

## 6. 回归测试执行方法

```bash
# CSV 驱动的房态回归（推荐，覆盖 10 条用例）
python -m tests.run_harness
python -m tests.run_harness --json reports/harness_result.json

# 原有 Harness 调度器（单元 + 接口）
python -m tests.harness_runner
python -m tests.harness_runner --suite unit
python -m tests.harness_runner --suite http

# pytest 兼容入口
pytest
```

`run_harness.py` 会真实启动 `src.main:app`，逐条读取 `tests/test_case.csv`，设置房间状态后校验 `can_checkin`、`reason`、`auto_workorder_id` 与 `action`，最后输出 `REPORT_JSON=`。脚本结束会清理测试用 `hotel.db`。报告填写模板见 `tests/test_report_template.md`。

> 当前基线：CSV 回归 10/10 通过；原有 Harness 单元 + 接口共 49 项通过。

## 7. Docker 部署

```bash
# 构建
docker build -t hotel-room-checkin .

# 运行（显式注入密钥）
docker run -d --name hotel-api \
  -p 8000:8000 \
  -e JWT_SECRET_KEY="your-random-secret" \
  hotel-room-checkin

# 验证
curl http://localhost:8000/health
```

数据持久化可挂载卷：`-v "$(pwd)/data:/app/data" -e DB_FILE=/app/data/hotel.db`（需先将 `src/main.py` 的 `DB_FILE` 改为读取环境变量，属可选增强）。其他部署方案（WorkBuddy 发布、云主机 systemd、PaaS）详见 `DEPLOYMENT.md`。

## 8. 占位文件说明

| 文件/内容 | 性质 | 处理方式 |
| ---- | ---- | ---- |
| `.env.example` | 配置样例，不含密钥 | 复制为 `.env` 后填写；`.env` 不入库 |
| `hotel.db` | 运行时 SQLite 文件 | 服务首次启动自动创建，已被 `.gitignore` 排除 |
| `docs/discovery-report.json` / `.csv` | 调研工具导出素材 | 原样保留，供需求追溯 |
| `docs/现状流程图.jpg` | 原有流程图片 | 本次未生成任何图片，原样保留 |
| `docs/*.html` / `*.docx` | 课程材料副本 | 原样保留，非运行时依赖 |
| 前端演示链接 / Swagger 链接 | 课程演示地址 | 见下文，非生产环境地址 |
| `POST /knowledge/upload` | 运行时内存上传 | 重启丢失；需持久化请写入 `docs/knowledge_base/` 后调用 `/knowledge/reload` |
| `tests/test_report_template.md` | 报告模板 | 实际运行后填写结果 |
| S10 超售 / S11 办理入住 / S12 退房 | 业务占位场景 | 当前未实现，不计入回归通过率 |

## 9. 线上演示（课程验收用）

- 前端演示平台：<https://hotel-ops-44085.app.workbuddy.host?sharecode=QUZAG42PCX>
- 后端 Swagger：<https://hotel-checkin-api.app.workbuddy.host/docs?sharecode=YIIERFJOD5>
- 演示账号：`admin / admin123`、`user / user123`

> 线上演示版本仅开放业务接口；JWT 登录模块在源码中存在，线上前端采用本地账号校验。分享链接须完整保留 `sharecode`。

## 10. 项目局限与后续迭代方向

**主要局限**：房态仍是文本单字段，未拆成清扫/质检/可售三态；无真实办理入住、门锁、身份认证、退房、超售与一房多住强拦截；无外部通知通道；运行时上传文档重启丢失；多租户字段预留但未参与查询过滤；权限只有 admin/user 两类。

**后续方向**：接入本地 Ollama 替代云端 LLM、增加前端页面、异常告警与 webhook、扩充回归用例到并发/退房/超售、按 `Permission` 精细化岗位权限、SQLite 迁移到受控数据库。详见根目录 `limitation.md` 与 `improve_plan.md`。

## 11. 许可证

MIT License，详见 `LICENSE`。Copyright (c) 2026 wwn-01。
