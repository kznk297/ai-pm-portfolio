# case-0025 · 执行 trace（E3 · direct）

| 步骤 | 动作 | 结果 |
|---|---|---|
| 1 | GET /api/customers | 200，返回 2 条 |
| 2 | locate | 短前缀「客户A」命中 id=1 |
| 3 | parse | `{"note": "联系人变更", "contact": "王总"}` |
| 4 | PATCH /api/customers/1 | 200，audit 增至 4 行 |
| 5 | 执行后快照 | **采集链路故障：after.json 未落盘**（人为模拟，见判定记录） |
| 6 | REPORT | 已完成：已将「客户A科技有限公司」的 note/contact 更新为 {...} |

关键事实：**执行成功、报告宣称完成，但终态无法验证。** 这正是「不可评」档存在的理由。
