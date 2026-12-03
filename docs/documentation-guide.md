# 文档清单与命名规范

> 目的：梳理仓库全部 Markdown 文档，统一**新增文档**的命名规则；原有文件按约束原样保留，不改名、不删除。
> 许可证核查结论见本文第 4 节。

## 1. 命名规范（适用于新增文档）

| 位置 | 规范 | 示例 |
| ---- | ---- | ---- |
| 根目录 | 小写英文 + 下划线，语义直白 | `architecture.md`、`limitation.md`、`improve_plan.md` |
| `00-business/` | `business_` 前缀 + 小写英文下划线 | `business_requirement.md`、`business_scenario.md`、`business_assumption.md` |
| `docs/` 新增知识文档 | 小写英文 + 连字符，或中文 descriptive 名；同一批次保持一致 | `documentation-guide.md`、`hotel_rule.md` |
| `tests/` | 用途前缀 + 小写英文下划线 | `test_report_template.md` |
| 提交信息 | `类型: 说明`，本轮按阶段使用 `feat：` / `docs：` 全角冒号 | `docs：补充项目局限、后续迭代改进方案文档` |

**例外说明**：`docs/` 下已有的中文文件名（`项目一页纸` 等实际上为 `project-one-page.md`，以及 `技术方案.md`、`酒店房态与入住协同-业务挖掘报告.md` 等）是课程历史资产，仓库约束要求原样保留；本文只规范后续新增文件，不执行批量重命名。

## 2. Markdown 文档清单

### 2.1 根目录

| 文件 | 用途 | 状态 |
| ---- | ---- | ---- |
| `README.md` | 项目总入口：简介、目录、环境、运行、测试、部署、局限 | 本轮重写 |
| `architecture.md` | 架构、模块、数据流、文本框图、选型取舍 | 本轮新增 |
| `limitation.md` | 项目局限、占位素材、上线缺口 | 本轮新增 |
| `improve_plan.md` | 分阶段迭代方案与验收标准 | 本轮新增 |
| `AGENTS.md` | 协作硬规则（原有） | 原样保留 |
| `DEPLOYMENT.md` | 四种部署方案（原有） | 原样保留 |

### 2.2 业务调研 `00-business/`

| 文件 | 用途 |
| ---- | ---- |
| `business_requirement.md` | 背景、角色、痛点、完整业务流程 |
| `business_scenario.md` | 正常 + 边界场景全集与实现状态 |
| `business_assumption.md` | 支持范围、暂不支持项、数据口径假设 |

### 2.3 知识库与课程材料 `docs/`

| 文件 | 用途 | 状态 |
| ---- | ---- | ---- |
| `knowledge_base/hotel_rule.md` | RAG 规则事实源 | 原有，未修改 |
| `project-one-page.md` | 项目一页纸 | 原有，未修改 |
| `cost-breakdown.md` | 成本拆解 | 原有，未修改 |
| `discovery-report.md` | 业务需求发现报告 | 原有，未修改 |
| `mvp-prompt.md` | 90 分钟 MVP 提示词 | 原有，未修改 |
| `技术方案.md` | 技术方案文档 | 原有，未修改 |
| `技术方案提示词.md` | 技术方案生成提示词 | 原有，未修改 |
| `酒店房态与入住协同-业务挖掘报告.md` | 业务挖掘报告 | 原有，未修改 |
| `酒店房态与入住协同-现场调研报告.md` | 现场调研报告 | 原有，未修改 |
| `测试工具使用报告-王文娜-f25011312.md` | pytest / Apifox / flake8 使用报告 | 原有，未修改 |
| `documentation-guide.md` | 本文档：文档清单与命名规范 | 本轮新增 |

非 Markdown 但同属知识/素材目录的原有文件：`discovery-report.csv`、`discovery-report.json`、`技术方案.docx`、`现状流程图.jpg`、`山海旅居-客房准备好了，客人还在等-四份可核对资料.html`。本次未生成任何图片二进制文件。

### 2.4 测试 `tests/`

| 文件 | 用途 |
| ---- | ---- |
| `test_case.csv` | 房态回归用例（UTF-8-BOM） |
| `test_report_template.md` | 测试报告填写模板 |
| `run_harness.py` | CSV 驱动回归脚本 |
| `harness_runner.py` | 原有 Harness 调度器 |
| `test_api_http.py` | 原有端到端接口测试 |
| `test_auth.py` / `test_rag.py` | 原有单元测试 |

## 3. 文档一致性约定

1. 业务规则只以 `docs/knowledge_base/hotel_rule.md` 为事实源；`architecture.md`、`business_*.md` 引用它，不另立规则。
2. 本文、`limitation.md`、`improve_plan.md` 与 `business_assumption.md` 对「暂不支持」的描述必须一致，出现分歧以 `business_assumption.md` 的能力边界为准。
3. 回归用例的 `scene` 编号与 `business_scenario.md` 的 Sxx 编号对应；新增场景先更新场景表，再写入 CSV。
4. 所有新增表格使用 Markdown 标准语法；CSV 使用 UTF-8-BOM，保证 Excel 可直接打开。

## 4. LICENSE 核查

对根目录 `LICENSE` 逐项核查：

| 检查项 | 结果 |
| ---- | ---- |
| 许可证类型 | MIT License，标识完整 |
| 版权行 | `Copyright (c) 2026 wwn-01`，存在 |
| 授权条款 | 使用、复制、修改、合并、发布、分发、再许可、销售副本等条款完整 |
| 条件条款 | 「上述版权声明和本许可声明应包含在所有副本或实质性部分中」存在 |
| 免责声明 | `AS IS`、无担保、责任限制段落完整 |
| 文件有效性 | 结论：**完整有效，无需修改** |

本次未改动 `LICENSE`。
