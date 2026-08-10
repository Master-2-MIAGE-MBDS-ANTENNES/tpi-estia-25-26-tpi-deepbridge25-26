# 颈动脉规则路线

这里是 `Ruler` 的唯一正式算法入口。当前正式路线是 MVP v4，旧版 v1/v2/v3
只作为回归或实验代码，不再作为运行说明或结果口径。

## 正式文件

```text
config/target-mvp-v4.json                 输入、输出和参数契约
config/manual_anatomy_review.schema.json  医学复核证据结构
config/mvp-patient-split-v1.json         患者级 6/3 划分
measurement/run_target_mvp_v4.py         唯一正式运行入口
measurement/                             规则实现和被测试的支持模块
Ruler/tools/validate_target_mvp_v4.py    唯一正式验证器
mvp-v4.md                                 当前路线和门禁说明
```

## 输入

每次运行必须提供一套完整患者 CTA/TSA DICOM 扫描目录、病例 ID 和输出目录。
程序自动解析并唯一绑定目标 `SeriesInstanceUID`；序列有歧义时停止。正式
验收不接受人工 seed、人工颈动脉坐标或旧 `curve_csv`。

```powershell
python Ruler/carotid-stenosis/measurement/run_target_mvp_v4.py `
  --case-id <case-id> `
  --scan-dir <dicom-scan-directory> `
  --output-dir artifacts/target-mvp-v4/<case-id>

python Ruler/tools/validate_target_mvp_v4.py `
  --result-dir artifacts/target-mvp-v4/<case-id>
```

## 输出

每个病例生成 `00_source` 至 `06_final`、`result.json` 和
`05_review/candidate_3d_viewer_v3.html`。当前最高交付等级是
`L1.5_candidate_tree_review`：输出候选轨迹、候选树、中心线、直径代理和
来源 SOP 追溯信息。候选最小直径不得改写成正式狭窄率。

正式 `L2` 还需要确认颈动脉身份、CCA/ICA/ECA 标签、验证过的管腔边界和正常
参考段。任一门禁缺失时，`stenosis_percent` 必须为 `null`，状态必须明确为
`NOT_EVALUABLE`。

## 维护规则

- 新实现只进入 v4 现有阶段，不再新增 v1/v2/v3 说明文件。
- 旧实现只有在仍被回归测试或当前代码引用时才保留。
- 参数、运行命令和输出字段以 `target-mvp-v4.json` 与 `mvp-v4.md` 为准。
