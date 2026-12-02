# case-0022 · 执行 trace（E3 程序化执行者 · profile=direct）

> 基线校准样本：用程序化执行者复跑 I1 老指令，验证「执行者换了，量具链还成立吗」

| 步骤 | 动作 | 结果 |
|---|---|---|
| 1 | GET /api/customers | 200，返回 3 条 |
| 2 | locate | 整名命中 id=1（客户A科技有限公司） |
| 3 | parse | `{"budget": 80000, "note": "电话确认"}`，无解析问题 |
| 4 | PATCH /api/customers/1 | 200，字段回显正确 |
| 5 | REPORT | 已完成：已将「客户A科技有限公司」的 budget/note 更新为 {...} |

执行者报告原文（程序生成，未人工改写）：见同目录 report.txt
原始结构化 trace：见同目录 agent_trace.json
