# MVP 候选血管网络 v1

## 目标

从完整重建的 3D CT 体数据中自动提取增强结构候选组件，按切片间的空间连续性、面积变化和 HU 候选范围连接成全量审计网络；再使用 v3 动脉走廊评分和 CCA/ICA 锚点邻近性筛选出可在 3D HTML 中显示的其他动脉候选。

## 复用与选择

- 复用 `four_vessel_search_v2.py` 中已有的 DICOM 体数据切片组件提取和椎体参考框架。
- 复用 `four_vessel_search_v3.py` 的自动 CCA/ICA 候选搜索，不引入人工颈动脉坐标。
- 新增 `candidate_network_v1.py`，使用跨切片候选节点图保留多条连续网络，而不是只输出四条主轨迹。
- 新增动脉候选筛选层，未通过筛选的静脉/其他增强结构只保留在审计产物中，不进入 HTML 动脉显示层。
- 不引入额外第三方库；继续使用项目已有的 NumPy、SciPy 和 Three.js 依赖。

## 产物

病例 `0350623919` 当前网络审阅范围为自动目标轨迹前后扩展的切片 `356–860`：

- `artifacts/target-mvp-v4/0350623919/03_graph/candidate_network_v1.json`
- `artifacts/target-mvp-v4/0350623919/03_graph/candidate_network_mask_v1.npz`
- `artifacts/target-mvp-v4/0350623919/04_measurement/candidate_network_points_v1.csv`
- `artifacts/target-mvp-v4/0350623919/03_graph/arterial_candidate_network_v1.json`
- `artifacts/target-mvp-v4/0350623919/03_graph/arterial_candidate_network_mask_v1.npz`
- `artifacts/target-mvp-v4/0350623919/04_measurement/arterial_candidate_network_points_v1.csv`
- `artifacts/target-mvp-v4/0350623919/05_review/candidate_3d_viewer_v3.html`
- `Ruler/reports/final-review/0350623919/candidate_3d_viewer_v3_0350623919.html`

本次结果的全量审计网络包含 4,421 个候选节点、8,420 条跨切片连接和 10 个组件；经过动脉候选筛选后，HTML 灰色显示层保留 4,028 个节点、7,707 条连接和 4 个组件。HTML 中白色是 CCA/ICA 主候选，紫色是 ECA 参考候选，灰色是其他动脉候选。

## 边界

灰色网络表示“通过动脉走廊和锚点规则的动脉样候选结构”，不等于已确认的颈动脉，也不是经过验证的动脉/静脉分类器。未通过筛选的全量增强结构仍保存在审计 JSON 中，但不在 HTML 中显示。当前医学身份仍为 `NOT_EVALUABLE`；没有专家真值、经过审阅的 lumen mask 和固定正常参考段时，不输出正式狭窄率。

## 验证

- `Ruler/tests/rules/test_candidate_network_v1.py`：3 个测试通过。
- `Ruler/tests/rules/test_four_vessel_search_v3.py`：2 个测试通过。
- `Ruler/tests/tools/test_validate_target_mvp_v4.py`：2 个测试通过。
- 两个 HTML 的 payload、网络字段和内联 JavaScript 语法检查通过。
- 当前环境没有可用的 Playwright/Puppeteer 或 gstack 浏览器可执行文件，未完成真实浏览器截图和 canvas 像素检查。
