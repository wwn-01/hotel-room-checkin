# 房态回归测试报告模板

> 使用方式：运行 `python -m tests.run_harness --json reports/harness_result.json` 后，把实际结果填入下表。
> 本报告模板与 `tests/test_case.csv` 一一对应；未实现场景不纳入通过率统计。

## 1. 基本信息

| 项 | 内容 |
| ---- | ---- |
| 项目 | 山海旅居 — 酒店房态与入住协同系统 |
| 学号 / 姓名 | f25011312 / 王文娜 |
| 执行日期 | YYYY-MM-DD |
| 执行环境 | Python 3.10+ / Windows 或 Linux / 本地 SQLite |
| 用例文件 | `tests/test_case.csv` |
| 执行命令 | `python -m tests.run_harness` |
| 机器可读报告 | `reports/harness_result.json`（可选，由 `--json` 生成） |

## 2. 用例执行结果

| 用例编号 | 场景 | 优先级 | 入口 | 预期 | 实际 | 结论 |
| ---- | ---- | ---- | ---- | ---- | ---- | ---- |
| TC001 | S01 可入住房间校验 | P0 | checkin | can_checkin=true，无工单 | 待填写 | 待填写 |
| TC002 | S01 清扫加质检通过 | P0 | checkin | can_checkin=true，无工单 | 待填写 | 待填写 |
| TC003 | S02 仅清扫未质检 | P0 | checkin | can_checkin=false，生成工单 | 待填写 | 待填写 |
| TC004 | S03 质检不通过 | P0 | checkin | can_checkin=false，生成工单 | 待填写 | 待填写 |
| TC005 | S04 维修中拦截 | P0 | checkin | can_checkin=false，生成工单 | 待填写 | 待填写 |
| TC006 | S05 未知状态转人工 | P1 | checkin | can_checkin=false，生成工单 | 待填写 | 待填写 |
| TC007 | S18 健康检查 | P1 | health | 200，status=ok | 待填写 | 待填写 |
| TC008 | S15 无关问题转人工 | P1 | rag_irrelevant | need_human=true | 待填写 | 待填写 |
| TC009 | S16 普通用户越权 | P1 | permission | 403 | 待填写 | 待填写 |
| TC010 | S01 登录换取令牌 | P0 | login | 200，返回 admin JWT | 待填写 | 待填写 |

## 3. 汇总

| 指标 | 结果 |
| ---- | ---- |
| 用例总数 | 待填写（应为 10） |
| 通过数 | 待填写 |
| 失败数 | 待填写 |
| 通过率 | 待填写 |
| Harness 总闸门 `all_ok` | 待填写（true / false） |

## 4. 失败用例分析

| 用例编号 | 失败现象 | 原因定位 | 处理动作 | 复测结果 |
| ---- | ---- | ---- | ---- | ---- |
| 待填写 | 待填写 | 待填写 | 待填写 | 待填写 |

## 5. 边界说明

- S10 超售、S11 办理入住/发卡、S12 退房在当前版本未实现，不计入通过率，详见 `limitation.md`。
- 问答类用例只校验结构化字段（`need_human`、`sources`），不要求逐字匹配自然语言。
- 回归脚本会在结束时删除测试用 `hotel.db`，不会保留运行期数据。
- 若配置了本地 `.env`，脚本通过 `load_dotenv()` 读取；`.env` 不得提交到仓库。

## 6. 结论

> 示例：本轮回归 10/10 通过，房态判定、异常拦截、自动工单、权限校验与降级问答均符合预期。未实现场景已列入 `improve_plan.md`，不作为本次验收通过项。
