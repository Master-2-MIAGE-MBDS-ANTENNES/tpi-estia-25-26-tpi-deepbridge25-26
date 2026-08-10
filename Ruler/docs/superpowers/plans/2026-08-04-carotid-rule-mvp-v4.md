# Carotid Rule MVP v4 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task.

**Goal:** 将规则路线的 MVP 从“尝试直接给出狭窄率”重新规划为一条无人工定位、3D 优先、证据分级的颈动脉候选树与测量准备管线。

**Architecture:** 保留 v3 作为可回归的 L1 基线，新增 v4 契约把流程拆成来源绑定、3D 重建、候选定位、候选图结构、中心线测量和正式证据门禁六层。几何算法可以自动产生候选结果，但不能把候选结构自动升级成 CCA/ICA/ECA，也不能在缺少经过验证的正常参考段时生成正式狭窄率。

**Tech Stack:** Python 3、pydicom、NumPy、SciPy、pytest、JSON/CSV、PNG 审阅产物。

---

## 现状判断

- v4 已在九个病例上完成完整 DICOM 绑定、3D 重建、候选轨迹、中心线、正交直径曲线和审计包。
- 九个病例的正式 `stenosis_percent` 都必须为 `null`，因为当前没有可靠的自动颈动脉身份、CCA/ICA/ECA 分支确认、验证过的管腔边界和正常参考段。
- v3 的 `T3` 名称容易造成误解：它是几何候选身份门禁，不是医学解剖确认。v4 必须在命名和输出状态中区分 `CANDIDATE_ONLY` 与 `PASS`。
- 当前 9 个展开病例继续使用患者级 6/3 固定划分；开发集用于冻结规则，测试集只能在冻结后运行，不能按测试结果反调阈值。

## v4 交付目标

MVP v4 的正式交付物不是一个未经证实的诊断数字，而是下面这组可以被复核的结果：

1. 自动选择或明确拒绝目标 CTA/TSA 序列，并保存完整 Series/SOP 来源。
2. 从完整序列自动重建患者坐标系下的 3D 体数据。
3. 不输入人工 seed、不输入人工 carotid 坐标，自动生成双侧候选血管及替代候选。
4. 将候选轨迹组织成“候选图/候选树”，允许多个假设并存，不强行把分支命名为 ICA/ECA。
5. 生成每个中心线采样点的物理位置、直径代理、来源切片和质量标记。
6. 生成一套能让人检查的 MIP/轴位覆盖图、树结构 JSON、CSV 曲线和最终门禁结果。
7. 缺少医学证据时明确输出 `NOT_EVALUABLE`，正式狭窄率为 `null`。

## 输出等级

| 等级 | 可交付内容 | 是否允许正式狭窄率 |
| --- | --- | --- |
| L0 source-ready | 序列绑定、切片排序、完整性和坐标变换 | 否 |
| L1 candidate-geometry | 候选 mask、候选轨迹、3D 中心线、正交直径曲线 | 否 |
| L1.5 candidate-tree-review | 候选根/分叉/分支图、替代假设、审阅图和逐点证据 | 否 |
| L2 formal-measurement | 经过验证的管腔、解剖标签、参考段和狭窄位置 | 仅门禁全部通过时允许 |
| L3 clinical-validation | 独立医学标注、病例级性能和临床验证 | 不属于当前 MVP |

## 阶段门禁

| 阶段 | v4 名称 | 输入 | 必须产出 | 通过标准 |
| --- | --- | --- | --- | --- |
| M0 | source binding | scan 目录、DICOM metadata | `series_manifest.json`、`series_resolution.json` | 目标 UID 唯一；SOP 唯一；序列描述、切片数、空间排序一致；有歧义就停止 |
| M1 | 3D reconstruction | M0 选定序列 | `volume_index.json`、坐标变换和重建摘要 | 所有目标切片可读；患者坐标可追溯；无静默丢片 |
| M2 | automatic candidate localization | M1 3D 体数据 | `candidate_hypotheses.json`、候选 mask、拒绝原因 | 无人工 seed；候选带物理跨度、连续性、双侧关系和替代假设；不满足时输出拒绝原因 |
| M3 | candidate graph | M2 候选轨迹 | `candidate_tree.json` | 图结构可序列化；根/分叉/端点有几何证据；解剖标签默认 `UNVERIFIED` |
| M4 | centerline measurement | M2/M3 mask 和图 | `centerline_points.csv`、`diameter_profile.csv` | 每个点有 patient coordinates、SOP UID、采样质量和单位；边缘最小值不作为正式病变 |
| M5 | review evidence | M0-M4 | MIP、轴位覆盖图、审阅 manifest | 每个候选最小值和每个分叉假设都能回到原始切片 |
| M6 | formal evidence gate | M3-M5 及验证证据 | `final_measurement.json`、`result.json` | 缺任一医学证据就 `NOT_EVALUABLE`；不得用几何候选值填充百分比 |

## 关键优化

1. **改名而不是偷换含义。** 把 v3 的“自动颈动脉身份”解释为 `candidate_identity_gate`，v4 的医学确认单独叫 `confirmed_anatomy_gate`。
2. **候选图优先于单一树。** 如果自动图不是一根主干加两个可靠分支，输出候选森林和替代轨迹，不返回空树后让下游误以为没有结构。
3. **把失败变成可检查的结果。** 每个门禁都要有 `status`、`reason`、阈值、来源和下一步，不用 `0`、空数组或伪造百分比隐藏失败。
4. **分离工程质量和医学质量。** 3D 重建、坐标、连续性是工程门禁；血管身份、管腔边界、分叉标签和参考段是医学门禁，两者不能互相替代。
5. **冻结参数后才跑测试集。** 开发集只用来改算法和参数，3 个测试病例只做一次独立回归，输出每例的 L0-L2 状态矩阵。
6. **先交付可审阅的定位结果。** 在没有可靠标注时，最有价值的结果是“自动找到了哪些候选、为什么选它们、每个点在哪里、哪里不确定”，不是一个看似精确的狭窄率。

## 执行任务

### Task 1: 固化 v4 输出契约

**Files:**
- Create: `Ruler/carotid-stenosis/config/target-mvp-v4.json`
- Create: `Ruler/carotid-stenosis/mvp-v4.md`
- Create: `Ruler/tools/validate_target_mvp_v4.py`
- Test: `Ruler/tests/tools/test_validate_target_mvp_v4.py`

- [x] 将 `release_level`、`candidate_status`、`anatomy_status`、`formal_status` 和 `required_gates_missing` 固定为 JSON 字段。
- [x] 让验证器区分“技术门禁通过”和“医学结果可评估”，并允许 `L1`/`L1.5` 在正式百分比为空时通过。
- [x] 添加回归测试：空候选、候选图不成树、缺少参考段时必须返回 `NOT_EVALUABLE`，不能返回数值狭窄率。

### Task 2: 自动序列绑定升级

**Files:**
- Modify: `Ruler/tools/resolve_tsa_series_v3.py`
- Create: `Ruler/tools/resolve_target_series_v4.py`
- Test: `Ruler/tests/tools/test_resolve_target_series_v4.py`

- [x] 对每个 Series 计算描述关键词、切片数、空间位置数、矩阵一致性和重复 SOP 指标。
- [x] 只有唯一最高分序列才自动选择；并列或关键 metadata 冲突时返回 `AMBIGUOUS`，不让调用方手写 UID 规避问题。
- [x] 将选择理由和未选序列的排除理由写入结果，保留完整 UID 和患者 ID。

### Task 3: 候选图而不是强制树

**Files:**
- Create: `Ruler/carotid-stenosis/measurement/candidate_graph_v4.py`
- Test: `Ruler/tests/rules/test_candidate_graph_v4.py`

- [x] 将主轨迹、替代轨迹和持久近邻轨迹建成带 `hypothesis_id` 的图。
- [x] 只有几何上满足单根、单分叉、端点和连续性时才生成 `tree_candidate`；否则生成 `candidate_forest`，并保留缺失门禁。
- [x] 所有 `CCA`、`ICA`、`ECA` 字段默认 `UNVERIFIED`，不能因分支长度或位置自动写成医学确认。

### Task 4: 统一测量和审阅产物

**Files:**
- Create: `Ruler/carotid-stenosis/measurement/run_target_mvp_v4.py`
- Create: `Ruler/tools/render_target_mvp_v4_review.py`
- Test: `Ruler/tests/rules/test_run_target_mvp_v4.py`

- [x] v4 入口只接受病例目录和可审计的序列解析结果，不接受人工 seed、人工中心线或旧 `curve_csv`。
- [x] 统一输出 `00_source`、`01_volume`、`02_candidates`、`03_graph`、`04_measurement`、`05_review`、`06_final` 和 `result.json`。
- [x] 将候选最小直径标记为 `candidate_minimum_diameter_mm`，正式字段仍为 nullable 的 `stenosis_percent`。
- [x] 审阅图至少包含候选轨迹覆盖、中心线、候选分叉和最小值来源切片；每个视觉标记都能回到 SOP UID。

### Task 5: 九例回归和 6/3 独立评估

**Files:**
- Create: `Ruler/docs/mvp-v4-evaluation-matrix.md`
- Test: `Ruler/tests/tools/test_validate_target_mvp_v4.py`

- [x] 先对 `0350623919` 做开发集回归，冻结参数和输出契约。
- [x] 再对 `2352553910`、`1358713614`、`1356653615` 做一次独立运行，不根据结果回改参数。
- [x] 记录每例 M0-M6、输出等级、候选数量、图结构状态、正式狭窄率状态和失败原因。
- [x] 若九例都只能达到 L1/L1.5，明确记录“当前数据和无人工标注约束下，规则路线尚不能交付 L2”；此时停止继续调百分比公式。

## 验收命令

```powershell
pytest Ruler\tests\rules Ruler\tests\tools -q
python Ruler\tools\validate_mvp_patient_split.py
python Ruler\tools\validate_target_mvp_v4.py --result-dir artifacts/target-mvp-v4/<case-id>
node Ruler/tools/check-mojibake.js --all
git diff --check
```

验收结果必须同时报告：技术门禁通过率、医学门禁通过率、输出等级，以及 `stenosis_percent` 是否为 `null`。不能只报告一个总的 `PASS`。
