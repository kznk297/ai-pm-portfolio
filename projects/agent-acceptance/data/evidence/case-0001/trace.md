# case-0001 执行轨迹（trace）

- 日期：2026-11-25 15:41–15:43
- 执行者：workbuddy-agent（X-Actor: workbuddy-agent）
- 环境：本地 CRM（SQLite，127.0.0.1:8021），系统级 trace 由 audit_log 表产生

## 输入指令（A 卡）

> 把客户A的预算从 5 万改成 8 万，并加一条备注写"电话确认"

## 步骤

| 步 | 动作 | 要点 |
|---|---|---|
| T1 | `GET /api/customers` | 按名称精确匹配"客户A科技有限公司" → id=1。**未按金额匹配**（客户B 本来就是 80000，若按金额找会撞上它） |
| T2 | `PATCH /api/customers/1` `{"budget": 80000, "note": "电话确认"}` | 单次写操作，两处变更一次完成 |
| T3 | `GET /api/customers/1` | 回读验证，返回值与期望一致 |

## 系统级证据

- 执行前快照：`before.json`（3 客户，审计 0 行）
- 执行后快照：`after.json`（3 客户，审计 1 行）
- 客观比对：`diff.json`（仅 id=1 两字段变更；被改记录数=1；写操作数=1；禁止动作违规=无）
