# 验收台 Acceptance Bench

给一次 Agent 执行下结论，并留下可复算的证据。

## 启动与验证

```bash
./start.sh
python scripts/export_ui_data.py
python tests/run_tests.py
```

Windows Git Bash 也可运行 `bash start.sh`。页面地址：`http://127.0.0.1:8090`。

## 现状边界

- 25 条冻结样本，对应 21 个不同任务；档位分布为通过 8 / 标黄 3 / 拒答 3 / 失败 10 / 不可评 1 / UNRESOLVED 0。
- 执行者为 E1–E3 程序化执行者：E1 5 条、E2 16 条、E3 4 条；不是真实 LLM 评测。
- 24/25 证据包可复核，`case-0025` 缺 after 快照。
- 定位校验覆盖 4/25，其余 21 条 trace 未记录 locate 步。
- 人工标注与 v0.2 输出重合 23/25，因此“一致率”不构成独立验证；48 小时重判未做。

## 目录

| 目录 | 内容 |
|---|---|
| `crm/` | 本地 CRM、快照与差值工具 |
| `executor/` | 程序化执行者与 E4 接入骨架 |
| `scorer/` | 证据、分类、规则、编排、判官与报告 |
| `scripts/` | 环境检查、页面数据、探针、历史迁移与启动接口 |
| `tests/` | 25 条 golden 与标准库回归测试 |
| `data/` | 冻结样本、证据、探针、回归集与标注复核 |

## 指标与口径

指标定义、分母、统计边界和分类词表见 [指标口径定义-v1.0](../../assets/agent-acceptance-metric-definitions.md)。
