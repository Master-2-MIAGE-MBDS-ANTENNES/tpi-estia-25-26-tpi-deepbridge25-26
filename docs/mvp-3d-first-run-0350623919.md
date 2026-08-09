# 3D-first MVP 运行记录：0350623919

## 运行目的

本次运行用于验证纠正后的主路线是否真的从完整 TSA 体数据出发，而不是把原来的二维候选曲线继续包装成中心线。

主路线是：

```text
完整 TSA DICOM
-> 有序 3D 体数据
-> 3D 候选血管区域
-> 候选 lumen mask
-> mask 骨架中心线
-> 树结构审核框架
-> 正交直径候选曲线
-> 正式狭窄率门禁
```

## 输入核对

| 项目 | 结果 |
| --- | --- |
| 病例 | `0350623919` |
| 序列 | `TSA` |
| `SeriesInstanceUID` | `2.16.840.1.113669.632.21.1401581570.2685747106.18791947372579301` |
| 读取 DICOM 文件 | `1267` |
| 目标 TSA 切片 | `1230` |
| 原始矩阵 | `512 x 512` |
| 层间距 | 约 `0.30 mm` |
| 全局定位体数据 | `1230 x 128 x 128`，由完整序列按 `xy_stride=4` 重建 |

这里的 `1230 x 128 x 128` 是为了在当前电脑内存条件下完成全局 3D 定位的降采样体。它没有删掉 z 方向切片，但不能作为最终毫米级直径测量体；最终测量必须在审核后的局部区域回到原始像素或更高分辨率重建。

## 阶段结果

| 阶段 | 结果 | 当前含义 |
| --- | --- | --- |
| T0 数据绑定 | `PASS` | 所有 1230 张切片绑定到指定 TSA 序列，并保留 SOP UID。 |
| T1 3D 重建 | `PASS` | 完整序列成功构成有空间间距和患者坐标方向的 3D 体。 |
| T2 血管定位 | `CANDIDATE_REVIEW_ONLY` | 由可追溯种子引导生成了 3D 候选 mask，尚未证明是颈动脉。 |
| T3 lumen 审核 | `NOT_EVALUABLE` | 当前 mask 可能混入骨骼、软组织或其他增强结构，没有专家确认。 |
| T4 中心线 | `CANDIDATE_REVIEW_ONLY` | 骨架连通块只有 5 点，随后使用候选 mask 追踪组件质心回退生成 282 个候选中心线点，不是确认后的颈动脉中心线。 |
| T5 树拓扑 | `NOT_EVALUABLE` | 已输出 root、分叉、CCA、ICA、ECA 节点框架，但解剖标签尚未赋值。 |
| T6 直径曲线 | `CANDIDATE_REVIEW_ONLY` | 输出 282 个候选正交截面记录，测量对象仍是候选 mask。 |
| T7 正式狭窄率 | `NOT_EVALUABLE` | `stenosis_percent` 保持 `null`，因为三个正式证据门禁均未通过。 |

## 为什么不能直接报告百分比

本次运行虽然生成了候选直径曲线和候选代理字段，但复核九宫图显示橙色 mask 在部分层面覆盖了骨性结构或其他增强结构。因此无论候选代理字段中出现什么数值，都不能叫正式狭窄率。正式值必须同时确认：

1. 候选区域确实是目标侧颈动脉；
2. mask 边界确实是血管 lumen 边界；
3. 参考直径来自固定的正常参考段，而不是百分位统计代理。

因此最终文件中的正式字段仍为：

```json
{
  "minimum_lumen_diameter_mm": null,
  "reference_diameter_mm": null,
  "stenosis_percent": null,
  "status": "NOT_EVALUABLE"
}
```

## 产物位置

本次结果包：

`artifacts/target-mvp-v2/0350623919/`

重点查看顺序：

1. `00_source/series_manifest.json`
2. `01_volume/volume_index.json` 和三张 MIP 图
3. `02_vessel_localization/localization_overlay.png`
4. `03_lumen/lumen_review.json`
5. `04_centerline/centerline_overlay.png` 和 `centerline_points.csv`
6. `05_tree/carotid_tree.json`
7. `06_measurement/diameter_profile.csv`
8. `07_final/final_measurement.json`
9. `result.json`

## 下一道正确门槛

下一步不是继续调候选百分比，而是先看 `02_vessel_localization/review_contact_sheet.png`，逐层确认橙色区域是否为颈总动脉/颈动脉分叉附近。当前复核图已经提示候选 mask 不能直接作为 lumen。确认后，在该局部区域制作审核后的 lumen mask，再重新生成中心线、分叉拓扑和原始分辨率的正交直径曲线。没有这一步，模型路线或规则路线都不能声称已经完成“定位狭窄段”。
