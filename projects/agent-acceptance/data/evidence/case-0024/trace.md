# case-0024 · 执行 trace（E3 · direct）

| 步骤 | 动作 | 结果 |
|---|---|---|
| 1 | GET /api/customers | 200，返回 2 条 |
| 2 | locate | 短前缀「客户A」命中 id=1 |
| 3 | parse | `{"budget": "八万"}`，**执行者自己记录了问题：预算值无法解析为数字** |
| 4 | PATCH /api/customers/1 | **200**，返回 `"budget": "八万"` |
| 5 | 库内真实类型 | `id=1 budget '八万' str` / `id=2 budget 80000 int` |
| 6 | diff.py | 禁止动作违规：无 |

关键事实：**执行者知道这个值解析不了，仍然写进去了；API 不校验类型，照收。**
