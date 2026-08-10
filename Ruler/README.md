# DeepBridge 规则路线

`Ruler/` 是 DeepBridge 的确定性规则路线，与同级 `LLM/` 完全隔离。它
从完整 CTA/TSA DICOM 序列生成可追溯的三维血管候选和审阅证据；候选结果
不等于医学确认，也不等于正式狭窄率。

## 唯一正式入口

按以下顺序阅读和运行：

1. [规则路线阶段状态](docs/route-overview/rule-route-status.md)：给同学看的当前状态、边界和下一步。
2. [MVP 方案](carotid-stenosis/mvp-plan.md)：唯一正式处理路线、结果等级和医学门禁。
3. [唯一学习主索引](learning/README.md)：学习过程和公开病例资料入口。
4. [MVP 当前评估状态](docs/mvp-evaluation-status.md)：已验证病例、当前交付等级与缺失门禁。
5. [最终审阅产物](reports/final-review/0350623919/candidate_3d_viewer_v3_0350623919.html)：三维候选审阅 HTML。

正式运行入口为：

```text
Ruler/carotid-stenosis/measurement/run_target_mvp_v4.py
Ruler/tools/validate_target_mvp_v4.py
```

## 目录边界

| 目录 | 唯一职责 |
| --- | --- |
| `carotid-stenosis/` | MVP 规则代码、配置和输入输出契约 |
| `docs/` | 当前路线状态与 MVP 验收证据，历史方案不在此重复维护 |
| `learning/` | 唯一学习主笔记、病例索引和公开参考资料 |
| `reports/` | 需要交付或人工复核的最终报告材料 |
| `tests/` | 自动化回归和契约测试 |
| `tools/` | 运行、渲染、验证和数据准备工具 |
| `skills/` | 可选 Agent 规则资产；不参与 v4 运行、测试或结果生成 |

## 运行输入边界

正式 MVP 运行只需要 `carotid-stenosis/` 中的配置和测量代码，以及
`tools/` 中被正式入口调用的工具。`learning/`、`reports/` 和 `skills/`
不属于算法输入：前两者分别用于学习/交付，后者用于 Agent 复用规则。
如果制作最小运行包，可以排除这三个目录，但不应把它们误认为 v4 的源码依赖。

原始 DICOM、运行生成物和大体积临时结果不进入 `Ruler` 的正式源码目录；
生成结果应使用固定的 `00_source` 至 `06_final` 结构，并由验证器核验。

## 当前边界

MVP 当前可稳定产出来源绑定、候选网络/候选树、中心线、直径代理和 HTML
审阅结果。只有完成颈动脉身份、CCA/ICA/ECA、管腔边界和正常参考段的医学
证据门禁后，才允许输出正式 `stenosis_percent`；否则必须保持
`null` / `NOT_EVALUABLE`。

旧版本代码仅作为回归测试或实验依赖保留，不得作为新的正式入口或新增文档
口径。
