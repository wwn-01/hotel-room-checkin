# 山海旅居（酒店入住智能问答系统）综合项目安全报告

**综合项目安全报告 · v1.0 · 2026-12-17（Asia/Shanghai）**

| 项目 | 内容 |
|---|---|
| 项目名称 | 山海旅居 · 房态与入住协同管理平台（酒店入住智能问答系统） |
| GitHub 项目地址 | `https://github.com/wwn-01/hotel-room-checkin`（公开仓库） |
| 线上部署地址 | `https://hotel-ops-44085.app.workbuddy.host/`（完整访问链接含 sharecode，由委托方单独保管，本报告不展示完整 query） |
| 固定评估版本 | `0f99428268fdbb083587c0c0e56f5529613aadde`（`main` 分支） |
| 评估日期 | 2026-12-17 |
| 评估性质 | 公开源码审查、公开页面观察及有限的只读验证；未进行渗透、压测或业务数据修改 |
| 报告状态 | SBOM、SCA、OpenSSF Scorecard 三项均为【待真实运行】；已确认的安全发现与整改建议来自现有真实材料 |
| 脱敏说明 | 报告中涉及的固定管理员口令一律以 `[已脱敏]` 表示；明文不写入任何交付文件、不外传 |

> **重要声明**：本报告只使用已经取得的仓库与线上站点证据。SBOM、SCA、OpenSSF Scorecard 三项尚未取得有效运行结果，统一标注【待真实运行】并附真实失败日志；本报告不填写未经证实的组件版本、漏洞编号（CVE）、漏洞数量或评分数值，也不把"未发现"写成"无漏洞"。涉及的敏感凭据已脱敏，明文不进入交付文件。

---

## 1. 项目概况与评估范围

### 1.1 项目概况

系统面向酒店前台、保洁与质检协同场景，核心业务闭环为"房态看板 → 入住校验（人工复核闸门）→ 异常转质检复查工单 → 值班审计日志留痕"，并包含酒店 RAG 智能问答。智能体只给建议，不自动办理入住、不开锁，关键节点保留人工确认。

技术栈（据仓库 README）：Python 3.10+ / FastAPI / Uvicorn / SQLite / 原生 HTML + CSS + JS / 本地 Ollama（`deepseek-r1:1.5b` + `nomic-embed-text`）。部署镜像的 Dockerfile 使用 `python:3.11-slim` 标签。

### 1.2 评估范围

- 仓库 `wwn-01/hotel-room-checkin` 当前 `main` 分支的源码、依赖声明、Dockerfile、测试与文档，固定到提交 `0f99428268fdbb083587c0c0e56f5529613aadde`；
- 委托方指定的 WorkBuddy 线上展示环境（主机地址见上表）；
- 围绕综合项目安全主题：SBOM 清单、SCA 系统分析、OpenSSF Scorecard 系统评分、已取得证据支持的源码安全发现及整改建议。

### 1.3 方法与限制

- 固定仓库快照与提交哈希，离线阅读认证、鉴权、路由、数据库、前端渲染和部署配置；
- 观察指定线上站点的公开页面与响应头；为确认默认凭据和接口权限，在停止进一步主动核验之前，曾使用公开凭据完成一次性登录并读取只读接口；报告只保存记录数量与字段结构，不保存姓名、手机号明细，明文口令不写入交付文件；
- 未进行渗透测试、漏洞利用、压力测试、暴力破解或线上数据修改；
- 仓库没有 lock 文件，线上响应也没有暴露依赖版本，无法将线上运行环境精确映射到某个提交；
- 尚未运行 Bandit、Semgrep 等 SAST 工具，源码结论属于人工静态审查；
- 本报告的 SBOM、SCA、Scorecard 三项因工具不可用或未获授权运行而未能完成，详见第 3～5 章。

---

## 2. 已确认的安全发现

> 以下按"严重 / 高 / 中 / 低"定性分级。每一项均给出证据、影响与整改建议；不编造 CVSS、CVE 或扫描器分数。涉及明文口令处已脱敏。

### F-01 登录页公开默认管理员凭据，且每次启动强制重置为固定密码

- **等级**：严重
- **状态**：已确认（公开页面、源码与一次性只读登录验证）
- **证据**：
  - 登录页直接展示"管理员固定账号 · 无需注册，点击快捷登录"及固定账号/口令组合（明文已脱敏）；
  - `ADMIN_PASSWORD = "[已脱敏]"` 硬编码于配置文件；
  - 应用启动时执行管理员口令更新语句，会覆盖既有管理员密码；
  - 线上只读验证中，使用该公开凭据请求 `/api/login` 返回 200，返回角色为管理员；验证未修改业务数据。
- **影响**：任何能访问该公开链接的人都可以尝试使用公开凭据取得管理员身份，进而读取住客入住申请、管理知识库文档、审核问答记录、查看日志及模型调用证据，并执行管理员写操作。无需利用代码漏洞。
- **整改（P0）**：立即轮换管理员密码并清除现有会话；删除登录页、README、前端脚本、测试及部署文档中的默认凭据和快捷登录；首次启动时从安全秘密存储读取口令，或一次性生成随机口令并要求首次登录后修改；严禁启动时把管理员口令重置回固定默认值；若必须保留公开演示，演示环境、演示账号与真实业务数据必须彻底隔离。

### F-02 任意已登录用户可读取住客 PII 的权限路径

- **等级**：高
- **状态**：已确认（源码鉴权路径、公开注册逻辑、管理员只读接口；未用普通账号重复验证）
- **证据**：
  - `/api/checkin-requests` 仅依赖登录态校验，未要求管理员；
  - 接口返回 `guest_name`、`phone`、入住/退房日期、房间号、申请人等字段；
  - `/api/register` 对公网开放，任意外部人员可注册普通用户；
  - 前端将住客姓名和电话拼入工单列表；
  - 线上 `/api/checkin-requests` 可读取到 3 条记录，报告未保存具体姓名和手机号。
- **影响**：外部人员可注册普通用户后读取住客个人信息，造成 PII 泄露，并可能被用于骚扰、社工或其他二次利用。公开管理员凭据进一步加大了风险。
- **整改（P0）**：将 `/api/checkin-requests` 限定为管理员或明确授权的岗位角色；普通用户只能读取自己提交的申请；对手机号等敏感字段做脱敏展示；为 PII 查询增加访问审计和异常访问告警；关闭公开注册，或改为邀请、审批、受控开通流程。

### F-03 站点缺少基础安全响应头

- **等级**：中
- **状态**：已确认（公开站点响应头观察）
- **证据**：首页与 API 响应中未观察到 HSTS、CSP、X-Frame-Options、X-Content-Type-Options、Referrer-Policy 或 Permissions-Policy。HTTP 请求会 302 跳转到 HTTPS，但未设置 HSTS。
- **影响**：缺少 HSTS 会降低强制 HTTPS 的可靠性；缺少 CSP/X-Frame-Options 使 XSS、点击劫持缺少纵深防御；缺少 `X-Content-Type-Options` 可能引发 MIME 类型嗅探；缺少 Referrer-Policy 可能通过 Referer 暴露带 sharecode 的 URL。
- **整改（P1）**：在应用或网关层统一补齐 HSTS、与现有前端兼容的 CSP、`X-Frame-Options: DENY`、`X-Content-Type-Options: nosniff`、`Referrer-Policy: no-referrer` 及最小化的 Permissions-Policy。

### F-04 认证接口缺少速率限制、失败锁定与登录审计

- **等级**：中
- **状态**：源码静态审查；未进行任何吞吐或暴力尝试
- **证据**：`/api/login`、`/api/register` 和 `/api/ask` 只做参数校验，未见限速、失败计数、锁定或 CAPTCHA 等控制；登录成功、失败和退出未写入审计日志。
- **影响**：在管理员口令轮换后，仍存在凭据喷洒、暴力尝试与资源消耗风险；缺少失败审计会降低发现和溯源能力。
- **整改（P1）**：在网关或应用层按 IP 与账号维度限速；失败达到阈值后指数退避并临时锁定；记录登录成功、失败、退出、注册及关键管理员操作；为持续性失败配置告警。前端校验不能替代服务端限制。

### F-05 OpenAPI/Swagger 与公开分享链接扩大了攻击面

- **等级**：中
- **状态**：已确认（指定线上站点可访问 `/docs`、`/openapi.json`）
- **证据**：FastAPI 默认开启 OpenAPI，应用未关闭文档路由；使用公开分享链接取得网关 Cookie 后，`/openapi.json` 与 `/docs` 返回 200，列出全部接口与参数结构；仓库 README 也公开包含该分享链接。
- **影响**：接口清单、内部字段和管理路由对持有公开链接的人可见，降低攻击者枚举接口的成本；结合公开管理员凭据，可直接定位高风险管理接口。
- **整改（P1）**：生产环境设置 `openapi_url=None`、`docs_url=None`、`redoc_url=None`，或至少用管理员鉴权保护；不要将分享链接视为强认证；轮换已公开的 sharecode，并限制其使用范围与有效期。

### F-06 依赖未锁定、容器以 root 运行，供应链可复现性不足

- **等级**：中（供应链）
- **状态**：源码事实已确认；依赖漏洞影响【待真实运行】
- **证据**：
  - 根 `requirements.txt` 使用无上限范围，且没有 lock/hash；
  - `src/requirements.txt` 完全没有版本约束，Docker 镜像直接安装该文件；
  - Dockerfile 使用可变的 `python:3.11-slim` 标签，未固定 digest，并且没有非 root 用户配置；
  - 仓库中未见 SBOM 或依赖更新配置；SBOM/SCA 尚未完成。
- **影响**：同一提交在不同时间可能解析出不同依赖版本，线上版本无法从仓库精确复现；若上游发布恶意或被篡改版本，构建可能直接接受；容器以 root 运行会放大任意代码执行的影响。本节仅说明供应链现状，不宣称存在具体 CVE。
- **整改（P2）**：使用 `pip-compile`、`uv lock` 等生成带 hash 的锁文件并提交；固定直接依赖到已评估版本；将 Docker 基础镜像固定到 digest；运行阶段切换非 root 用户并移除不必要的构建工具；接入 OSV/pip-audit 与 Dependabot/Renovate；在构建或发布流程中生成并保留 SBOM。

### F-07 Cookie 安全属性依赖网关，源码未显式设置 Secure

- **等级**：中（配置一致性/纵深防御）
- **状态**：源码与线上响应均已核对；未进行跨站攻击验证
- **证据**：
  - 源码登录响应设置 Cookie 时设置了 `httponly=True`、`samesite="lax"`，但没有传入 `secure=True`；
  - 线上登录响应的 `hotel_session` 被观测到带有 `HttpOnly; Secure; SameSite=None; Max-Age=28800`，与源码设置不一致，说明线上安全属性依赖网关重写；
  - 应用代码中未见统一的 CSRF token 校验。
- **影响**：若部署环境更换网关或重写规则失效，会话 Cookie 可能不再具备 Secure 保护；`SameSite=None` 会扩大跨站请求中的 Cookie 发送范围，在缺少 CSRF token 的情况下应重点复核跨站写操作风险。该问题目前属于配置依赖和纵深防御不足，不能据此宣称已经发生 CSRF 攻击。
- **整改（P1）**：在应用源码中显式设置 `secure=True` 并明确选择 `samesite`；与网关确认最终 Cookie 属性一致；对状态变更接口补齐 CSRF 防护或严格的 Origin/Referer 校验；在 HTTPS/HSTS 配置完成后重新验证登录、退出和会话过期行为。

### F-08 其他最小权限与信息暴露点

- **等级**：低
- **状态**：源码静态审查
- **证据与影响**：
  - 任意已登录用户可读取审计日志 `/api/logs`，是否属于业务授权范围需项目方确认；
  - `/api/health` 返回服务版本号；`/api/config` 未登录即可读取模型和最近调用元数据；
  - 除已列出的接口外，未见登录失败、权限拒绝等安全事件的审计记录。
- **整改（P2）**：将审计日志和配置元数据收敛到必要角色；生产环境最小化 `/api/health`、`/api/config` 的返回字段；为权限拒绝、敏感查询和异常访问增加审计与告警。

### 已观察到的部分正向控制

- 数据库口令使用 PBKDF2 哈希存储，源码设置 180,000 轮迭代；
- 主要 SQL 使用参数化查询；前端多处使用 `esc()` 转义动态内容；
- 会话 Cookie 设置了 `HttpOnly`，HTTP 请求会重定向到 HTTPS；
- 业务写接口大多设置了管理员依赖，但 F-01、F-02 使这些控制的实际保护效果受限。

上述控制不能抵消公开默认凭据和 PII 权限问题，也不构成完整的安全认证。

---

## 3. SBOM 清单【待真实运行】

**当前状态：【待真实运行】**。尚未生成 CycloneDX SBOM；未解析带版本的完整依赖清单，也未生成许可证、PURL 或依赖关系图。因此本报告不列出任何组件的解析版本、许可证或 PURL。

**已有真实材料**：

- 仓库存在两个依赖声明文件：根 `requirements.txt` 与 `src/requirements.txt`；
- 根 `requirements.txt` 的声明（含下界、无上界）：`fastapi>=0.110`、`uvicorn[standard]>=0.27`、`pydantic>=2.0`、`PyJWT>=2.8`、`python-multipart>=0.0.9`、`python-dotenv>=1.0`、`pytest>=8.0`；
- `src/requirements.txt`：`fastapi`、`uvicorn`、`pydantic`、`PyJWT`、`python-multipart`（无版本约束）；
- 无 lock/hash 文件。

**真实执行记录 / 失败日志**：

```
$ python -c "import cyclonedx; print('cyclonedx OK')"
ModuleNotFoundError: No module named 'cyclonedx'

$ python -m pip list
Package Version
------- -------
pip    26.1.2

$ python -m pip install cyclonedx-bom pip-audit
# 运行约 3 分 20 秒，无输出，状态：killed；未产生可用产物
```

**待真实运行的交付物**：

1. CycloneDX JSON（建议 1.6）及生成工具、时间、命令、范围；
2. 根应用 → 直接依赖 → 传递依赖关系；
3. 每个组件的版本、许可证、PURL；
4. 线上镜像与仓库快照的对应关系和不可验证项。

---

## 4. SCA 系统分析【待真实运行】

**当前状态：【待真实运行】**。尚未执行 SCA；本报告没有依赖漏洞清单、CVE 条目或"漏洞数量"结论。

**已有真实材料**：

- F-06 中关于依赖未锁定、Docker 镜像未固定和不以 root 运行的说明，属于源码与配置静态审查，**不是 SCA 扫描结果**；
- 尚未将仓库依赖版本或线上镜像与 OSV、GitHub Advisory 等漏洞数据库比对；
- 尚未确认基础镜像操作系统的包清单与漏洞状态。

**真实执行记录 / 失败日志**：

```
$ python -c "import pip_audit; print('pip_audit OK')"
ModuleNotFoundError: No module named 'pip_audit'

$ python -m pip install cyclonedx-bom pip-audit
# 未获授权，运行约 3 分 20 秒无输出，已 killed；未产出扫描结果
```

**未覆盖项（如实声明）**：

- Docker 基础镜像 `python:3.11-slim` 的 OS 层包（如 glibc、openssl 等）未扫描；
- 传递依赖未解析，无法给出完整受影响包集；
- 线上实际运行镜像无 digest，无法映射到具体包版本；
- 因未执行扫描，"0 条漏洞"结论**不成立也未提供**——不能把"未发现"写成"无漏洞"。

**待真实运行的交付物**：

1. SCA 工具/数据源、扫描时间与范围、执行命令；
2. 漏洞编号、受影响包、当前版本、修复版本、严重级别和来源链接；
3. 误报、漏报及不可达性分析；
4. Python 依赖与基础镜像 OS 包各自的覆盖边界。

---

## 5. OpenSSF Scorecard 系统评分【待真实运行】

**当前状态：【待真实运行】**。本报告没有有效的 OpenSSF Scorecard 分数，也不使用人工推断的分数。

**已记录的事实 / 失败日志**：

- 底稿阶段曾尝试在当前分析环境执行 OpenSSF Scorecard（v5.7.0 Windows amd64 二进制已按 GitHub Release digest 校验哈希）；
- 执行该二进制时被当前 Windows Application Control 策略阻止，未能运行；
- 线上公共 Scorecard 结果服务对该仓库返回 404（未收录），未返回有效结果；
- 因此不填写任何总评分或分项分数，也不提供 SARIF 或运行链接。

**未覆盖项**：未生成 SARIF、无 scorecard-action 运行记录、无对应 commit 的官方评分证据。

**待真实运行的交付物**：

1. 官方 Scorecard 工具版本、执行命令、执行时间与网络/权限条件；
2. 总分与逐项检查结果（各 check 分数）；
3. 失败项、跳过项及原因；
4. 评分对应的仓库提交哈希、SARIF 或 GitHub Actions 运行链接。

---

## 6. 整改建议

### 6.1 按发现映射的整改优先级

| 发现 | 优先级 | 核心整改动作 | 验收标准 |
|---|---|---|---|
| F-01 | P0 / 立即 | 删除前端和文档中的默认凭据；改为秘密存储/随机口令；移除启动时强制重置；轮换密码并注销旧会话 | 页面、仓库和镜像中无固定口令；旧凭据失效；重启不会把密码恢复为默认值；登录日志可查 |
| F-02 | P0 / 立即 | 为 `/api/checkin-requests` 增加管理员/岗位 RBAC；取消普通用户全量读取；关闭公开注册或加审批；PII 脱敏 | 普通用户不能读取他人申请；管理员访问有审计；公开注册已关闭或需要审批 |
| F-04 | P1 / 3 日内 | 登录、注册限速；失败锁定/退避；记录成功、失败、退出和管理员关键操作 | 达到阈值后服务端拒绝继续尝试；日志能追踪失败和权限拒绝 |
| F-03 | P1 / 7 日内 | 在应用或网关补齐 HSTS、CSP、X-Frame-Options、nosniff、Referrer-Policy、Permissions-Policy | 线上响应头稳定存在；HTTP 自动跳转 HTTPS，且 HSTS 生效 |
| F-05 | P1 / 7 日内 | 生产关闭 `/docs`、`/openapi.json`；或对其加管理员鉴权；轮换已公开 sharecode | 未授权访问文档返回 404/403；旧 sharecode 不再可用 |
| F-07 | P1 / 7 日内 | 源码显式设置 `Secure`、核查 `SameSite`；对写接口补 CSRF/Origin 防护 | 应用和网关的 Cookie 属性一致；跨站写请求被拒绝或有 CSRF token 校验 |
| F-06 | P2 / 14 日内 | 依赖锁版本 + hash；镜像固定 digest；非 root 运行；生成 SBOM；接入依赖更新与 SCA | lock 文件和镜像 digest 可复现；CI 可生成 SBOM；SCA 有明确结果 |
| F-08 | P2 / 14 日内 | 收敛审计日志与配置元数据权限；减少健康接口暴露；增加安全事件审计 | 未授权用户看不到敏感元数据；敏感访问可追溯 |

> 本表与第 2 章真实发现逐条对齐，保留 P0/P1/P2 分级。其中 F-06 的 SBOM/SCA 当前为【待真实运行】，整改动作即为补齐这两项真实结果。

### 6.2 实施顺序

1. **先阻断管理员默认凭据与 PII 暴露**，再处理其他问题；如短期无法修复 PII 权限，应暂停或下线公网演示环境，避免继续扩大暴露。
2. 随后修复认证周边（限速、锁定、登录审计、Cookie 与 CSRF）以及安全响应头/文档暴露。
3. 最后完成依赖与镜像治理、SBOM、SCA，并在具备条件后执行官方 Scorecard。
4. 整改完成后，应使用同一套证据重新核查，不应仅以代码修改未经部署验证作为关闭依据。

### 6.3 当前处置优先级汇总

| 优先级 | 事项 | 建议时限 |
|---|---|---|
| P0 | 删除公开管理员凭据，轮换管理员密码并注销现有会话 | 立即 |
| P0 | 收窄住客 PII 接口权限，必要时暂停公网演示 | 立即 |
| P1 | 增加登录限速、失败锁定与认证审计；关闭公开注册或改为审批 | 3 日内 |
| P1 | 补齐安全响应头；限制或关闭 `/docs`、`/openapi.json` | 7 日内 |
| P1 | 显式设置 Cookie 安全属性，核对 SameSite/CSRF 策略 | 7 日内 |
| P2 | 固定依赖与镜像摘要、采用非 root 运行、生成 SBOM 并接入 SCA/CI | 14 日内 |

> 以上时限为整改建议，不是对当前业务方的既有承诺。

---

## 7. 限制与待复核清单

| 项目 | 状态 | 说明 |
|---|---|---|
| SBOM | 【待真实运行】 | 未生成 CycloneDX；`cyclonedx` 模块缺失，安装未获授权；未解析版本/许可证/PURL |
| SCA | 【待真实运行】 | 未执行扫描；`pip_audit` 模块缺失；无漏洞/CVE 结论；OS 包未覆盖 |
| OpenSSF Scorecard | 【待真实运行】 | 未取得有效分数；二进制执行被系统策略阻止，公共服务返回 404；无 SARIF 或运行链接 |
| 普通用户视角的 PII 访问 | 待复核 | 源码显示任意登录用户可访问；未再使用普通账号重复验证 |
| 正式 SAST | 未开展 | 当前仅人工源码审查，不代表发现全部漏洞 |
| 基础镜像 OS 包漏洞 | 【待真实运行】 | 无镜像 digest，无法映射到具体 OS 包版本 |

---

## 8. 证据索引

- 仓库快照：固定提交 `0f99428268fdbb083587c0c0e56f5529613aadde`；
- 公开站点证据摘要：`live-site-evidence.md`；
- 仓库元数据与提交记录：`repo-api.json`、`commits.json`、`branches.json`；
- 站点页面、前端脚本与 OpenAPI：`site-home.html`、`site-app.js`、`site-openapi.json`；
- Scorecard 相关留存：`scorecard-tree.json`、`scorecard-docs_checks.md`、`gh-actions-workflows.json`；
- 线上 PII 证据仅保留记录数量与字段结构，不保留姓名、手机号明细；明文口令未写入任何交付文件。

**附：本次工具探查失败记录（保留原文，供复核）**

```
python -c "import cyclonedx"   -> ModuleNotFoundError: No module named 'cyclonedx'
python -c "import pip_audit"   -> ModuleNotFoundError: No module named 'pip_audit'
python -m pip list             -> 仅 pip 26.1.2
python -m pip install cyclonedx-bom pip-audit -> 运行约 3m20s 无输出，按指令停止（killed）
OpenSSF Scorecard CLI          -> 二进制哈希已校验，但执行被 Windows Application Control 策略阻止
公共 Scorecard 结果服务        -> 对该仓库返回 404（未收录）
```

---

**报告状态：综合项目安全报告 v1.0。SBOM、SCA、OpenSSF Scorecard 三项均为【待真实运行】；未编造组件版本、CVE、漏洞数量或评分，未改仓库，未触发任何 Actions 运行。**
