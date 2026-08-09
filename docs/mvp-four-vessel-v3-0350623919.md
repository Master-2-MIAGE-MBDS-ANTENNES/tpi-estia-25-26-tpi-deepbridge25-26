# 0350623919 四血管自动定位 v3 审阅记录

## 本轮目标

针对 v2 把外侧大面积结构误选为颈动脉候选的问题，从真实 TSA 体数据中自动寻找四条目标轨迹，并额外保留两条 ECA 分支参考轨迹：

- 图像左侧 CCA 候选
- 图像右侧 CCA 候选
- 图像左侧 ICA 候选
- 图像右侧 ICA 候选
- 图像左侧 ECA 参考候选
- 图像右侧 ECA 参考候选

本轮没有输入人工 seed 或人工颈动脉坐标。

## v3 处理逻辑

```text
完整 3D TSA 体数据
  -> 从骨性结构自动估计椎体参考框架
  -> HU 连通组件提取
  -> 使用相对椎体的内侧位置、前后位置、面积、形状和 HU 评分
  -> 双侧小型增强结构配对并进行连续追踪
  -> 在双侧旁支证据最强的位置确定自动分叉候选
  -> 从 CCA 父节点沿物理位移受限的连续路径追踪 ICA
  -> 删除跨切片发生异常跳跃的轨迹片段
  -> 输出四条白色目标候选轨迹和两条紫色 ECA 参考候选轨迹
```

## 当前结果

结果文件：`artifacts/target-mvp-v4/0350623919/03_graph/four_vessel_candidates_v3.json`

| 轨迹 | 切片范围 | 物理跨度代理 | 状态 |
| --- | ---: | ---: | --- |
| image-left CCA candidate | 436-620 | 55.2 mm | `CANDIDATE_FOUND` |
| image-right CCA candidate | 436-620 | 55.2 mm | `CANDIDATE_FOUND` |
| image-left ICA candidate | 620-780 | 48.0 mm | `CANDIDATE_FOUND` |
| image-right ICA candidate | 620-760 | 42.0 mm | `CANDIDATE_FOUND` |
| image-left ECA reference | 620-628 | 2.4 mm | `REFERENCE_ONLY` |
| image-right ECA reference | 620-636 | 4.8 mm | `REFERENCE_ONLY` |

技术证据：

- 四条目标轨迹数量门禁：`PASS`，数量为 4。
- 双侧动脉走廊配对：`PASS`，配对点数为 68。
- 自动分叉候选：切片 `620`，发现双侧旁支证据。
- 物理连续性门禁：`PASS`，最大相邻点位移约 `5.01 px`。
- ECA 分支来源：左右两侧均从同一切片 `620` 的分叉候选旁支搜索，没有复用 ICA 或强行平移轨迹。
- 分叉转向对称性：`PASS`，左侧 ICA/ECA 转向角为 `43.26° / 31.97°`，差值 `11.29°`；右侧为 `24.21° / 39.50°`，差值 `15.29°`，均低于 `30°` 门限。
- ECA 几何状态：`CANDIDATE_ONLY`。左侧仅 3 点、右侧仅 5 点，跨度不足，因此保留为紫色参考，不伪造长轨迹。
- 人工 seed：未使用。

## 需要保留的边界

当前可以说：算法已经从真实体数据中找到四条具有连续性、位置关系和 HU/面积证据的自动动脉目标候选轨迹，并找到两条来自同一分叉候选的 ECA 紫色参考候选。

这里的“转向差值通过”只表示左右分支相对 CCA 主干的几何约束满足当前规则；它不能单独证明 ECA/ICA 的医学身份。两侧 ICA 与 ECA 的直接夹角分别为 `35.07°` 和 `63.64°`，该指标不等同于相对 CCA 主干的转向差，仍需在完整连续轨迹和专家标注下复核。

当前不能把它表述为医学确认，因为尚未完成专家确认的管腔边界、CCA/ICA 解剖标签和正式参考段。`diameter_proxy_mm` 仍然是等效面积直径代理，不是正交于中心线的真实管径；正式狭窄率仍应保持为空。

## 审阅产物

- `artifacts/target-mvp-v4/0350623919/05_review/four_vessel_search_v3_key_slices.png`
- `artifacts/target-mvp-v4/0350623919/05_review/four_vessel_local_v3_review.png`
- `artifacts/target-mvp-v4/0350623919/05_review/candidate_3d_viewer_v3.html`
- `artifacts/target-mvp-v4/0350623919/04_measurement/four_vessel_points_v3.csv`
