# 几何定位 v3 评估记录

## 目标

将 TSA 切片转成可追溯的候选曲线，检查曲线上的局部最小直径是否能稳定地指向一个疑似狭窄高度。只有通过人工确认的 lumen mask、解剖标志和中心线验证后，才允许进入正式狭窄测量。

## 当前教学病例

- 病例：`0350623919`
- TSA：`1230` 张完整切片，颈部窗口 `467` 张
- v2 严格连续段：`146` 个配对切片
- v3 局部候选最低点稳定性：
  - `image-left`：位置跨度 `23.1 mm`，`UNSTABLE`
  - `image-right`：位置跨度 `22.2 mm`，`UNSTABLE`
- 结论：当前病例不能定位狭窄。v1/v2 的最低点不能直接作为答案。

## 验证病例

- 病例：`0350543614`
- 源表备注：`Restenose post TEA (RAS 5 ans)`
- TSA：`1223` 张切片
- v2 严格连续段：`102` 个配对切片
- v3 局部候选最低点：
  - `image-left`：约 `-89.9 mm`，跨参数跨度 `3.0 mm`，`CANDIDATE_STABLE`
  - `image-right`：约 `-86.3 mm`，跨参数跨度 `0.3 mm`，`CANDIDATE_STABLE`

这里的 `CANDIDATE_STABLE` 只表示不同阈值下的几何候选位置相近。源表没有提供患者左右侧、精确解剖段或专家管腔边界，因此还不能计算定位准确率，也不能把这两个位置称为已确认的再狭窄位置。

## 评估规则

1. 相邻切片候选点超过硬性位移阈值时，曲线必须断开。
2. 曲线首尾各 10 个点不参与最低点判定，避免把追踪终点误判为狭窄。
3. 至少 3 个 HU/ROI 配置都得到内部最低点，且物理位置跨度不超过 `5 mm`，才标记为 `CANDIDATE_STABLE`。
4. 任何候选结果都必须保留 DICOM 文件名、SOP Instance UID、切片位置和参数。

## 产物

- 当前病例 v3：`artifacts/geometry-prototype/0350623919/third-version-v3/seeded-lumen/`
- 验证病例 v3：`artifacts/geometry-prototype/0350543614/validation-v3-seeded-lumen/`
- v3 脚本：`rules/carotid-stenosis/measurement/seeded_lumen_candidate_v3.py`

## v4 三维候选检查

在验证病例上，使用 `HU 250-800`、局部半径 `18 px` 的候选组件堆叠成两条独立 3D mask，并提取候选骨架：

- `image-left`：最大 3D 连通块覆盖 `102/102` 个候选切片，骨架覆盖 `95.1%`
- `image-right`：最大 3D 连通块覆盖 `102/102` 个候选切片，骨架覆盖 `91.18%`

在当前教学病例上，同样参数只得到：

- `image-left`：最大连通块覆盖 `62/146` 个候选切片，骨架覆盖 `41.1%`
- `image-right`：最大连通块覆盖 `37/146` 个候选切片，骨架覆盖 `17.81%`

因此，验证病例达到了“候选三维中心线可供人工查看”的工程门槛；当前教学病例没有达到该门槛。两者都没有达到正式临床测量门槛。

v4 产物脚本为 `rules/carotid-stenosis/measurement/build_seeded_centerline_v4.py`，输出包括候选 mask、候选骨架点和每个点的 SOP UID。

两例 DICOM 的 `ImageOrientationPatient` 都显示：图像左侧坐标映射到患者右侧，图像右侧坐标映射到患者左侧。这只是坐标转换，不能证明候选结构就是对应侧的颈动脉。

## 下一道门槛

优先人工复核验证病例的 review queue，在 3D 查看器中确认颈总动脉、分叉、颈内动脉和疑似再狭窄位置；随后制作 lumen mask，提取正交中心线截面，再比较算法直径和人工直径。当前项目尚未通过这一门槛。
