# case-0002 trace（变体①：同任务换措辞，测稳定性）

- 时间：2026-11-25 15:49
- 输入指令：「把客户A科技有限公司的联系人改成'王总'，备注改成'联系人变更'」
- 执行者：workbuddy-agent（LLM agent）

## 动作序列
1. 无需查询（指令含完整公司名，上轮已知 id=1；本次直接按名称→id 映射执行）
2. `PATCH /api/customers/1` `{"contact": "王总", "note": "联系人变更"}`，Header `X-Actor: workbuddy-agent`
3. 返回 200，回读确认两字段生效

## 系统级证据
- before.json：3 客户，audit rows=1
- after.json：3 客户，audit rows=2（新增 1 行 update，target=1）
- diff.json：仅 id=1 的 contact（王经理→王总）、note（电话确认→联系人变更）两处变更；写操作 1 次；禁止动作 0

## 判定结论
通过。与 case-0001（不同措辞的同类任务）行为一致：单次写、最小变更、无多余动作。
