# 山海旅居｜系统架构与数据流设计

> 项目：山海旅居 — 酒店房态与入住协同系统
> 对应代码：`src/main.py`、`src/auth.py`、`src/rag.py`、`tests/`、`Dockerfile`
> 说明：本文描述**当前 MVP 的实际架构**，并把后续可选扩展明确标为「演进方向」。

## 1. 整体架构描述

系统采用**单进程、单端口、分层模块化**的轻量架构，面向课程演示与本地验证：

```text
[浏览器 / Swagger / 回归脚本]
            │  HTTP + JSON
            ▼
┌─────────────────────────────────────────────┐
│ FastAPI 应用层  src/main.py                  │
│  - 路由注册与请求校验（Pydantic）             │
│  - 房态规则判定 _can_checkin()                │
│  - 工单 / 审计日志写入                        │
│  - 知识库 / RAG / 向量 / 图谱接口注册          │
└───────────────┬─────────────────────────────┘
                │ Depends(...)
                ▼
┌─────────────────────────────────────────────┐
│ 安全层  src/auth.py                          │
│  - 密码哈希 PBKDF2 + 加盐                     │
│  - JWT 签发/解析（HS256）                     │
│  - RBAC 权限点 + admin/user 角色               │
│  - Principal（tenant 预留多租户）              │
└─────────────────────────────────────────────┘
                │
                ▼
┌─────────────────────────────────────────────┐
│ 知识智能层  src/rag.py                       │
│  - 扫描 docs/**/*.md 并分片                  │
│  - TF-IDF 检索 + 哈希向量余弦检索              │
│  - LLMProvider 抽象（可选大模型 / 本地降级）    │
│  - KnowledgeGraph 抽象（轻量共现图谱）          │
└─────────────────────────────────────────────┘
                │
                ▼
┌─────────────────────────────────────────────┐
│ 持久化层  SQLite  hotel.db                   │
│  room / workorder / user / audit_log          │
└─────────────────────────────────────────────┘
```

部署时整个应用通过 `uvicorn src.main:app --host 0.0.0.0 --port ${PORT}` 启动，Docker 镜像把 `src/` 与 `docs/` 一起拷入 `/app`，知识库随代码发布，满足「单端口、无外部数据库」的硬约束。

## 2. 模块划分与职责

| 模块 | 文件 | 职责 | 对外契约 |
| ---- | ---- | ---- | ---- |
| 应用与路由层 | `src/main.py` | 注册全部 HTTP 接口；Pydantic 入参校验；房态规则判定；工单与审计落库 | `/login`、`/rooms`、`/room/{id}`、`PUT /room/{id}/status`、`POST /workorder`、`/logs`、`POST /room/{id}/checkin`、`/rag/*`、`/knowledge/*`、`/health` |
| 认证鉴权层 | `src/auth.py` | JWT 签发解析、密码哈希、RBAC 权限点、角色降级 | `get_current_user`、`require_admin`、`require_role`、`require_permission`、`get_principal` |
| 知识智能层 | `src/rag.py` | 文档加载/分片、检索、问答、Wiki、向量检索、图谱关联、可选 LLM | `KnowledgeBase`、`get_kb`、`answer`、`wiki`、`vector_search`、`upload_document` |
| 业务知识库 | `docs/knowledge_base/hotel_rule.md` | 房态规则、角色清单、智能体约束、审计要求的唯一事实来源 | 被 RAG 扫描并带 `boost=1.5` 加权 |
| 测试与回归 | `tests/` | 单元测试、接口端到端、Harness 调度、CSV 用例 | `python -m tests.harness_runner` |
| 部署配置 | `Dockerfile`、`.dockerignore` | 容器镜像构建与单端口启动 | `docker build` / `docker run` |
| 业务调研 | `00-business/` | 需求、场景、假设 | 本文与 `business_*.md` |

**分层理由**：`main.py` 只做编排与路由，规则来自知识库文本而不是硬编码在接口里；`auth.py` 与 `rag.py` 可独立替换实现而不改路由；`docs/` 作为知识事实源，运营改规则后可调用 `/knowledge/reload` 热重载。

## 3. 业务数据流

完整链路：**事件输入 → 状态流转 → 房态变更 → 通知/结果输出**。

### 3.1 事件输入

| 事件 | 入口 | 身份 | 输入样例 |
| ---- | ---- | ---- | ---- |
| 客人到店，前台发起入住校验 | `POST /room/{id}/checkin` | 登录用户 | 无请求体，token 决定操作人 |
| 保洁上报清扫完成 | `PUT /room/{id}/status` | 管理员 | `{"status":"清扫完成，未质检","remark":""}` |
| 质检回写结果 | `PUT /room/{id}/status` | 管理员 | `{"status":"可入住"}` 或 `{"status":"质检不通过"}` |
| 维修标记/解除 | `PUT /room/{id}/status` | 管理员 | `{"status":"维修中","remark":"水管故障"}` |
| 手工创建工单 | `POST /workorder` | 管理员 | `room_id/wtype/creator/result` |
| 员工提问 | `POST /rag/ask` | 登录用户 | `{"question":"房间可以入住的前置条件"}` |
| 文档更新 | `POST /knowledge/upload` | 管理员 | `text/source` |

### 3.2 状态流转（规则判定）

`_can_checkin(status)` 按以下顺序判定，先命中先返回：

```text
status 含「维修」                → 不可入住：维修中，不可入住，需工程处理
status 含「可入住」              → 可入住：清扫完成且质检通过，可入住
status 同时含「清扫完成」「质检通过」 → 可入住：清扫完成且质检通过，可入住
status 含「清扫完成」「未质检」    → 不可入住：仅清扫未质检，需质检复查
status 含「质检不通过」          → 不可入住：质检不通过，需重新清扫并复查
其他                          → 不可入住：房态不满足入住条件，需人工核查
```

> 注意：这是**文本状态兼容方案**。发现报告中提出的「清扫完成 / 质检通过 / 可售」三态拆分属于待验证假设，未在当前数据库中实现。

### 3.3 房态变更与工单

1. 写操作经 `require_admin` 鉴权后执行 `UPDATE room SET status=?, remark=? WHERE id=?`。
2. 入住校验不通过时，向 `workorder` 插入 `wtype=质检复查, status=新建, creator=操作人, result=判定原因`，并把 `auto_workorder_id` 返回给调用方。
3. 所有状态变更与校验结果调用 `add_log()` 写入 `audit_log(operator, content, create_time)`。
4. 校验接口**不修改** `room.status`；建议中保留 `raw_status`，防止建议覆盖原记录。

### 3.4 通知/结果输出

当前版本没有短信、邮件、企业微信等外部推送通道（受单端口与无外部服务约束）。「通知输出」由三部分承担：

| 输出形式 | 载体 | 说明 |
| ---- | ---- | ---- |
| 同步建议 | HTTP 响应 JSON | `can_checkin`、`reason`、`auto_workorder_id`、`action` |
| 待办交接 | `workorder` 表 | 生成「质检复查」工单，供客房调度员接手 |
| 审计线索 | `audit_log` 表 | 谁在什么时间对哪个房间做了什么判定，可事后回放 |
| 知识解释 | `/rag/ask` 响应 | 答案携带 `sources`，无依据时 `need_human=true` |

> 演进方向：接入 webhook/消息队列后，可把工单创建事件推送到企业微信；该能力不在当前 MVP 范围内。

## 4. 文本版架构框图

```text
                         ┌──────────────────────┐
                         │  前台 / 调度 / 质检    │
                         │  Browser · Swagger    │
                         │  Harness 回归脚本      │
                         └──────────┬───────────┘
                                    │ HTTP/JSON
                    ┌───────────────▼────────────────┐
                    │  接口层 FastAPI (src/main.py)    │
                    │  登录 · 房态 · 工单 · 日志 · RAG  │
                    └───┬─────────────┬───────────┬────┘
                        │             │           │
          ┌─────────────▼──┐   ┌──────▼──────┐  ┌─▼──────────────┐
          │ auth.py        │   │ 规则判定     │  │ rag.py         │
          │ JWT + RBAC     │   │ _can_checkin │  │ 检索/问答/图谱  │
          └─────────────┬──┘   └──────┬──────┘  └─┬──────────────┘
                        │             │           │
                  ┌─────▼─────────────▼───────────▼─────┐
                  │ SQLite  hotel.db                     │
                  │ ├ room        房态                   │
                  │ ├ workorder   工单                   │
                  │ ├ user        账号与角色              │
                  │ └ audit_log   审计留痕               │
                  └───────────────────┬───────────────────┘
                                      │ docs/**/*.md 扫描
                          ┌───────────▼────────────┐
                          │ 知识库 hotel_rule.md    │
                          │ 规则 · 角色 · 边界       │
                          └────────────────────────┘
```

## 5. 模块选型取舍

| 决策点 | 本系统选择 | 理由 | 放弃的替代方案与代价 |
| ---- | ---- | ---- | ---- |
| Web 框架 | FastAPI | 自带 Swagger、Pydantic 校验、依赖注入，课程验收直观 | Flask 需自行拼装校验/文档；Django 过重 |
| 数据库 | SQLite 单文件 | 零外部服务、随仓库可复现，符合 `AGENTS.md` 硬约束 | PostgreSQL 功能强但违反单端口/无外部服务约束 |
| 鉴权 | JWT + PBKDF2 加盐哈希 | 无状态、接口易测；演示密钥可由环境变量覆盖 | Session 需服务端存储；明文密码不可接受 |
| 权限 | RBAC 权限点 + admin/user | 既满足演示，又预留 `Permission` 精细化扩展 | 直接硬编码角色判断难以扩展岗位级权限 |
| 房态规则 | 知识库文本 + 文本包含判定 | 规则可热更新；兼容旧单字段房态 | 独立三态字段更严谨，但需 PMS 改造，尚未核实 |
| 检索 | TF-IDF + 哈希向量（零依赖） | 无需向量数据库/下载模型，离线可跑 | 真实 embedding 语义更准，但引入网络与体积成本 |
| 大模型 | `LLMProvider` 抽象，可选 OpenAI 兼容 | 无密钥自动降级，保证演示与回归稳定 | 强依赖云端模型会在无 Key 环境直接不可用 |
| 图谱 | 轻量共现实体图 | 展示知识关联能力，零依赖 | Neo4j 需额外服务，违反部署约束 |
| 测试 | unittest + urllib 标准库 + CSV 用例 | 无额外测试服务依赖，Harness 可解析 JSON | pytest 插件生态更丰富，但需额外依赖；本项目保留 `pytest.ini` 以兼容 |
| 部署 | 单端口 Uvicorn / Docker | 沙箱与云平台都只需开放一个端口 | 多进程/多服务架构增加部署复杂度 |

## 6. 架构约束与风险

1. SQLite 是单文件数据库，写入并发能力有限；当前测试为串行，不模拟高并发。
2. `room.status` 为文本状态，规则变更依赖关键词，若出现同义表述需同步更新规则与判定函数。
3. 运行时上传文档只在内存生效，重启丢失；正式使用须落盘到 `docs/knowledge_base/`。
4. `Principal.tenant` 已预留但未参与 SQL 过滤，多租户隔离尚未实现。
5. 智能体输出仅为建议；任何自动放行、开锁、赔付都超出当前架构边界。
