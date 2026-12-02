# 王家怡 · AI 产品经理作品集

面向 AI Agent 质量治理与 9-12 岁学习场景，展示产品判断、原型、评测、验收与工程协作。

**在线地址**：<https://kznk297.github.io/ai-pm-portfolio/>

## 在线入口

| 入口 | 地址 |
|---|---|
| 作品集首页 | <https://kznk297.github.io/ai-pm-portfolio/> |
| Agent 验收台（案例说明） | <https://kznk297.github.io/ai-pm-portfolio/projects/agent-acceptance.html> |
| Agent 验收台（可交互原型，25 条冻结证据） | <https://kznk297.github.io/ai-pm-portfolio/projects/agent-acceptance/build/index.html> |
| AI 家教（案例说明） | <https://kznk297.github.io/ai-pm-portfolio/projects/ai-tutor.html> |
| 简历 PDF | <https://kznk297.github.io/ai-pm-portfolio/assets/resume.pdf> |

## 项目

| 项目 | 我的角色 | 仓库内位置 |
|---|---|---|
| Agent 验收台 | 产品负责人（原创项目） | 案例 `projects/agent-acceptance.md` · 原型 `projects/agent-acceptance/build/` · 源码 `projects/agent-acceptance/` |
| AI 家教 · BloomTutor 二次产品化 | 产品设计（开源二创） | 案例 `projects/ai-tutor.md` · PRD `assets/ai-tutor-prd.docx` · 能力验收表 `assets/ai-tutor-acceptance.xlsx` |
| 电商与 HarmonyOS 质量项目 | 业务梳理 / 需求评审 | `projects/quality-projects.md` |

## 产品亮点

- **Agent 验收台**：把「Agent 说已完成」拆成证据层、确定性规则、六档结论与人工兜底；用留出集实验（开发集 21/21 → 留出集 1/4 → 0/3）证明补洞式加规则不收敛，据此重构为三层判定，并把规则条数封顶 16 条（新增必删旧）。
- **AI 家教**：基于 MIT 开源 BloomTutor 重做 9-12 岁数学学习闭环，覆盖诊断、分层提示、未见变式与家长证据；把指标从「答对率」换成「独立完成率」。
- **工程协作**：软件测试背景，能写验收标准、定位 bad case、验证权限与异常恢复。

## 事实边界

- Agent 项目的 25 条基线样本由 E1-E3 程序化执行者产生，**不是真实 LLM 评测**；真实模型接入方案已定稿，尚未执行真实模型跑批。
- 样本内漏放 0/25、误拦 0/25；按 rule of three，95% 上界约 12%，不外推总体。2 条与人工标注不一致，复核后确认为系统判对。
- 24/25 条证据包可复核（case-0025 缺变更与审计切片）；定位口径校验覆盖 4/25，属于已知缺口。
- AI 家教明确为 MIT 开源项目的二次产品化，保留上游归属；没有虚构真实儿童效果数据。
- 静态页只托管冻结证据；`POST /api/accept` 现场验收需要在本地运行。

## 本地预览

```bash
cd portfolio
python -m http.server 8080
```

打开 <http://127.0.0.1:8080/>。静态预览下「现场验一条」会自动降级为只读，并显示 `STATIC PREVIEW` 徽标。

## 本地跑真实验收（可选）

```bash
cd projects/agent-acceptance
bash start.sh          # 启动 CRM(8021) + 验收台(8090)
```

打开 <http://127.0.0.1:8090>，此时「现场验一条」可用：`POST /api/accept` → reset → 执行 → 前后快照 → 证据生成 → 规则判定。

## 发布到 GitHub Pages

仓库已包含 `.github/workflows/pages.yml`，推到 `main` 即自动部署：

1. 新建仓库 `kznk297/ai-pm-portfolio`（公开）。
2. 在仓库根目录执行 `git init -b main && git add . && git commit -m "init portfolio"`。
3. `git remote add origin https://github.com/kznk297/ai-pm-portfolio.git && git push -u origin main`。
4. Settings → Pages → Source 选择 **GitHub Actions**，等待 `Deploy portfolio to GitHub Pages` 完成。
5. 访问 <https://kznk297.github.io/ai-pm-portfolio/>。

## 开源归属

AI 家教项目基于 MIT 开源的 [BloomTutor](https://github.com/Li-Evan/BloomTutor) 进行二次产品设计，原作者为 Li Zhengping。完整许可见 [第三方声明](THIRD_PARTY_NOTICES.md)。
