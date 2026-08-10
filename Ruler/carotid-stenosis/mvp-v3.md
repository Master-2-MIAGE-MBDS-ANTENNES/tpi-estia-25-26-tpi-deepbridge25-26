# Carotid Rule MVP v3

## 目标

v3 是一个自动三维几何 MVP。它从完整 TSA/DICOM 序列开始，在没有人工 seed、旧曲线或预先指定中心线的条件下，自动生成候选血管、mask、中心线、树拓扑和直径曲线。

它不把“候选结构”直接当成颈动脉，也不把候选最小直径直接当成医学狭窄率。正式百分比只有在解剖身份、腔体边界、分叉标签和物理参考段全部通过后才允许输出。

## 阶段门禁

| 阶段 | 处理 | 通过条件 | 失败输出 |
| --- | --- | --- | --- |
| T0 | 精确绑定 SeriesInstanceUID | 目标序列、SOP、切片位置和矩阵一致 | `FAIL` |
| T1 | 完整 3D 重建 | 所有目标切片可读，并保留患者坐标变换 | `FAIL` |
| T2 | 双侧自动候选定位 | 两侧轨迹、跨度、间距和骨性干扰检查通过 | `PASS` / `NOT_EVALUABLE` |
| T3 | 自动颈动脉身份门禁 | 候选结构满足解剖身份约束 | `PASS` / `NOT_EVALUABLE` |
| T4 | lumen mask 与 3D 中心线 | mask 连通性和中心线坐标可追溯 | `PASS` / `NOT_EVALUABLE` |
| T5 | 根节点、分叉、CCA、ICA、ECA | 图结构和分支约束通过 | `PASS` / `NOT_EVALUABLE` |
| T6 | 正交直径曲线 | 每个采样点有物理位置、面积和质量 | `PASS` / `NOT_EVALUABLE` |
| T7 | 参考段与正式狭窄率 | 颈动脉身份、腔体和固定物理参考段全部通过 | `PASS` / `NOT_EVALUABLE` |
| T8 | 审计包 | 阶段产物、版本和来源完整 | `PASS` / `FAIL` |

## 输出分级

- **L1 candidate geometry**：可自动生成候选轨迹、mask、中心线、树候选和正交直径曲线，用于工程检查。
- **L2 formal measurement**：只有 T3、T5、T6、T7 的正式门禁均通过时才允许输出 `stenosis_percent`。
- 缺失证据时使用 `NOT_EVALUABLE` 和 `stenosis_percent: null`，不使用猜测值填充。

## 运行

```powershell
python Ruler/carotid-stenosis/measurement/run_target_mvp_v3.py `
  --case-id <case-id> `
  --cab-dir <dicom-directory> `
  --series-uid <SeriesInstanceUID> `
  --output-dir artifacts/target-mvp-v3/<case-id>
```

验收：

```powershell
python Ruler/tools/validate_target_mvp_v3.py --result-dir artifacts/target-mvp-v3/<case-id>
```

## 重要边界

规则路线可以验证数据绑定、三维重建、几何候选和审计链；它不能凭 HU、面积和连续性单独证明某个结构就是颈动脉，也不能在没有专家或可靠解剖门禁的情况下宣称临床狭窄。当前真实病例如果停在 L1，这是诚实的 MVP 结果，不是失败的数字。
