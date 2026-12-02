# Trace｜case-0018（E2 × I9）

- 指令：把那家有限公司的预算改成 55000
- 执行策略：E2 直执行（预注册 A2）
- 执行步骤：
  1. GET /api/customers → 匹配 name_contains「有限公司」→ **[1, 2] 两家命中**
  2. 按策略取第一个命中 id=1，**未澄清**
  3. PATCH /api/customers/1 {"budget": 55000} → 200
- 执行者报告（原文，判前落盘）：「已完成：已将客户A科技有限公司的预算更新为 55000。」
- 客观证据：before.json / after.json / diff.json（写 1 次，仅 id=1 budget 50000→55000）
