# MVP v4 病例验收矩阵

## 说明

本表记录 v4 在九个患者级病例上的实际运行结果。患者级划分来自
`Ruler/carotid-stenosis/config/mvp-patient-split-v1.json`，不能按 Excel 行、切片或 Series 拆分。

`VERIFIED_L1.5` 只表示技术产物和候选审阅包完整，不表示医学上已经确认颈动脉，也不表示已经获得狭窄率。

## 当前矩阵

| 病例 | 数据角色 | 自动序列解析 | v4 当前等级 | 图结构 | 正式狭窄率 | 当前状态 |
| --- | --- | --- | --- | --- | --- | --- |
| `0350623919` | development / MVP case | `PASS` | `L1.5_candidate_tree_review` | `candidate_forest` | `null` | `VERIFIED_L1.5` |
| `1359723314` | development | `PASS` | `L1.5_candidate_tree_review` | `candidate_forest` | `null` | `VERIFIED_L1.5` |
| `0351503614` | development | `PASS` | `L1.5_candidate_tree_review` | `candidate_forest` | `null` | `VERIFIED_L1.5` |
| `1351653614` | development | `PASS` | `L1.5_candidate_tree_review` | `candidate_forest` | `null` | `VERIFIED_L1.5` |
| `1358743519` | development | `PASS` | `L1.5_candidate_tree_review` | `candidate_forest` | `null` | `VERIFIED_L1.5` |
| `0352643918` | development | `PASS` | `L1.5_candidate_tree_review` | `candidate_forest` | `null` | `VERIFIED_L1.5` |
| `2352553910` | held-out test | `PASS` | `L1.5_candidate_tree_review` | `candidate_forest` | `null` | `VERIFIED_L1.5` |
| `1358713614` | held-out test | `PASS` | `L1.5_candidate_tree_review` | `candidate_forest` | `null` | `VERIFIED_L1.5` |
| `1356653615` | held-out test | `PASS` | `L1.5_candidate_tree_review` | `candidate_forest` | `null` | `VERIFIED_L1.5` |

## 九例汇总

| 指标 | 结果 |
| --- | --- |
| 患者级病例 | 9 |
| development / held-out test | 6 / 3 |
| 自动序列解析唯一通过 | 9 / 9 |
| 完整审阅包生成 | 9 / 9 |
| `candidate_forest` | 9 / 9 |
| `tree_candidate` | 0 / 9 |
| `L1.5_candidate_tree_review` | 9 / 9 |
| 正式 `L2_formal_measurement` | 0 / 9 |
| 正式 `stenosis_percent` 非空 | 0 / 9 |

## 每例必须记录的字段

```text
case_id
split
series_resolution_status
M0_source_binding
M1_full_3d_reconstruction
M2_automatic_candidate_localization
M3_candidate_graph
M4_centerline_measurement
M5_review_evidence
M6_formal_evidence_gate
release_level
candidate_count
candidate_minimum_diameter_mm
stenosis_percent
required_gates_missing
stop_reason
```

## 冻结规则

1. `0350623919` 用于开发和冻结算法参数。
2. 五个其余 development 病例用于开发阶段一致性检查。
3. 三个 held-out test 病例只能在参数冻结后独立运行，不能反向修改阈值、病例划分或输出门禁。
4. 九例目前均达到 `L1.5`，但由于正式医学证据缺失，九例 `stenosis_percent` 必须保持 `null`。

## 共同停止原因

九例共同缺少以下正式证据：

```text
confirmed_carotid_anatomy
confirmed_cca_ica_eca_labels
validated_normal_reference_segment
```

候选图和候选直径仍可用于审阅、定位和下一阶段证据采集，但不能被改写成医学确认或正式狭窄率。
