# MVP v4 九病例最终评估

## 评估范围

- 数据集：`chu_nice_2020_2021`
- 病例总数：9 个患者级病例
- 划分：6 个 development，3 个 held-out test
- 运行入口：`Ruler/carotid-stenosis/measurement/run_target_mvp_v4.py`
- 结果根目录：`artifacts/target-mvp-v4/<case_id>`
- 输入约束：不使用人工 seed、人工颈动脉坐标或旧 `curve_csv`

## 汇总结果

| 指标 | 结果 |
| --- | --- |
| 自动序列解析唯一 `PASS` | 9/9 |
| 完整 3D 体数据和来源绑定 | 9/9 |
| 自动候选定位 | 9/9 生成候选审阅包 |
| 候选图结构 | 9/9 为 `candidate_forest` |
| `tree_candidate` | 0/9 |
| `L1.5_candidate_tree_review` | 9/9 |
| 正式 `L2_formal_measurement` | 0/9 |
| 正式 `stenosis_percent` 非空 | 0/9 |
| 技术验证器通过 | 9/9 |
| 医学正式测量可评估 | 0/9 |

## 每例结论

九个病例的 `result.json` 均满足：

```text
release_level: L1.5_candidate_tree_review
candidate_status: PASS
formal_status: NOT_EVALUABLE
stenosis_percent: null
```

九例共同缺少：

```text
confirmed_carotid_anatomy
confirmed_cca_ica_eca_labels
validated_normal_reference_segment
```

候选图中存在持续接近、重叠跨度和像素间距等几何证据，但这些证据只能支持
`BRANCH_CANDIDATE` 或候选森林，不能自动确认真实颈动脉树、CCA/ICA/ECA，也不能确认狭窄位置。

## MVP 是否完成

**MVP-A 已完成。** 当前规则路线已经可以在九个病例上自动完成：

```text
目标序列解析
-> 完整 3D 重建
-> 双侧候选搜索
-> 候选图/候选森林
-> 中心线和直径代理
-> MIP/轴位审阅图
-> DICOM/SOP 追溯
```

**MVP-B 尚未开始，因为证据门禁未满足。** 不能把 `candidate_minimum_diameter_mm`
改名成狭窄直径，也不能据此计算正式百分比。

## 下一步的唯一有效工作

下一轮应优先获得或构建医学证据，而不是继续调几何阈值：

1. 对候选图确认颈动脉身份和左右侧。
2. 标记 CCA、分叉、ICA、ECA 的节点或区间。
3. 获得经过验证的 lumen mask 或等价管腔边界。
4. 固定正常参考段选择规则。
5. 在冻结证据上运行正交截面测量并计算正式 `stenosis_percent`。

在这些证据到位之前，当前版本的正式交付应标记为“自动候选树审阅版”，而不是“已完成狭窄率检测”。
