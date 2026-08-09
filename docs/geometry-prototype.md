# 几何候选原型运行记录

## 当前状态

本阶段已经完成一个单病例、单 TSA 序列的可追溯几何候选原型。输出状态固定为：

```text
geometry_candidate_only
not_medical_annotation
```

它用于验证 DICOM 读取、空间排序、HU 转换、候选点生成和结果留痕，不是正式医学测量，也不是训练好的颈动脉狭窄模型。

## 输入

教学病例：`0350623919`

目标序列：`TSA`

目标 `SeriesInstanceUID`：

```text
2.16.840.1.113669.632.21.1401581570.2685747106.18791947372579301
```

脚本位置：

```text
rules/carotid-stenosis/measurement/carotid_geometry_prototype.py
```

运行时必须显式提供一个解压后的检查目录和精确的 `SeriesInstanceUID`。脚本不会把同一检查中的 `AW electronic film`、剂量报告等其他序列混入目标序列。

## 本次运行结果

完整 TSA 序列：

- 检查目录内看到 1267 个 DICOM 文件；
- 精确匹配 TSA 后得到 1230 张切片；
- 矩阵 `512 x 512`；
- 像素间距约 `0.505859 mm`；
- 切片位置范围约 `-231.75 mm` 到 `136.95 mm`；
- 中位空间步长约 `0.30 mm`。

颈部聚焦运行使用显式空间窗口 `-120 mm` 到 `20 mm`，得到 467 张切片。这个窗口是针对教学病例预览做的工程性聚焦，不是自动识别出的医学解剖边界。

## 输出

本地结果目录：

```text
artifacts/geometry-prototype/0350623919/tsa-neck-focus/
```

其中：

- `dicom_series_manifest.json`：切片路径、排序位置、像素间距和空间索引；
- `candidate_geometry.csv`：每张切片的图像左/右候选中心、面积、等效直径和候选分数；
- `candidate_contact_sheet.png`：聚焦窗口中的关键切片及候选点叠加图；
- `axial_mip_preview.png`、`coronal_mip_preview.png`、`sagittal_mip_preview.png`：聚焦窗口的预览图；
- `case_result.json`：机器可读汇总；
- `LIMITATIONS.md`：限制和后续边界。

## 如何解释结果

`image_left` 和 `image_right` 只是图像坐标两侧，不等于患者的左侧和右侧。候选点是高 HU 连通区域经过位置、面积和连续性规则筛出的点，可能落在骨、血管、心脏或其他增强结构上。

等效直径来自二维阈值区域面积：

```text
2 * sqrt(区域面积 * 像素面积 / pi)
```

因此，结果中的 `relative_diameter_drop_proxy_percent` 只能作为候选曲线的变化提示，不能称为狭窄率，也不能替代 NASCET 或 ECST。

## 下一步

1. 用候选预览在 3D Slicer 或 OHIF 中人工确认颈总动脉、分叉、颈内动脉和疑似最窄位置。
2. 将人工确认结果写入独立的 review label，不覆盖原始候选 CSV。
3. 在确认的血管区域上建立分割 mask，再提取中心线和正交截面。
4. 只有在分割、中心线和参考段都可复核后，才实现正式的 NASCET/ECST 计算。
5. 监督学习应使用经过医学审核的标签；当前候选结果不能直接作为训练标签。
