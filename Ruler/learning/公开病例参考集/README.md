# 公开病例参考集

## 目的

本目录用于学习颈动脉 CTA 中“狭窄、近闭塞、非显著斑块和其他血管病变”的视觉表现，帮助我们建立看图标准。这里的图片不是 DeepBridge 原始数据，也不能直接作为 DeepBridge 的训练真值。

## 当前样本

| 编号 | 图像 | 学习类别 | 可以学习什么 | 不能直接推断什么 |
| --- | --- | --- | --- | --- |
| REF-001 | `reference_01_cta_nonsignificant_calcific_plaque.jpg` | 非显著钙化斑块 | CTA 的 2D/3D 重建、血管腔和测量标记 | 不能把所有钙化都当成重度狭窄 |
| REF-002 | `reference_02_cta_carotid_web.jpg` | 边界病变：颈动脉 web | 轴位和矢状位中血管腔内异常结构的表现 | 颈动脉 web 不等于本项目的动脉粥样硬化狭窄 |
| REF-003 | `reference_03_cta_2d_3d_reference.jpg` | CTA 结构参照 | 2D 切片和 3D 血管重建如何对应 | 该图没有明确的病变真值 |
| REF-004 | `reference_04_cta_near_occlusion_original.jpg` | 近闭塞病例原图 | 近闭塞病例的 CTA 3D 外观和血管走行 | 不能仅凭 3D 外观计算狭窄率 |
| REF-005 | `reference_05_ct_coronal_sagittal_stenosis_original.jpg` | CTA 狭窄病例原图 | 冠状位、矢状位中原文箭头指向的狭窄段 | 原文病例的标签不能转移给 DeepBridge 病例 |
| REF-006 | `reference_06_cta_70_percent_stenosis_original.jpg` | 约 70% 狭窄病例原图 | 病例报告中给出严重度，并提供 CTA/血管造影/IVUS 对照 | 不能把公开病例的 70% 直接赋给 DeepBridge 病例 |

## 看图规则

颈动脉狭窄不是“哪里更亮”这么简单。重点观察：

1. 造影剂充盈的血管腔是否在局部变细。
2. 变细是否在相邻切片中持续存在。
3. 病变段是否明显小于同一血管远端的参考正常段。
4. 是否出现连续不显影、线样残余显影或完全中断。
5. 是否能在轴位、冠状位、矢状位或 MIP 中相互对应。

正式狭窄分级通常需要依据 NASCET 等标准进行测量，并由影像专业人员确认。公开图片只能帮助我们认识“应该观察什么”，不能替代专家确认。

## 与 DeepBridge 数据的关系

当前 DeepBridge 的 `0350623919` TSA 序列有 1230 张切片，但没有发现医生病变框、mask、左右侧狭窄等级或狭窄百分比。因此：

- 公开参考图用于建立视觉认知和审核表述；
- DeepBridge 图像必须单独完成候选切片筛选；
- 候选切片不能自动变成正式阳性样本；
- 没有专家确认时，标签应写成 `suspected` 或 `needs_expert_review`。

## 许可和来源

图片均从 PubMed Central 的开放获取文章图像地址下载，并在 `reference_manifest.csv` 中保留 PMCID、图号、许可和原始地址。

- REF-001：PMC11352936，CC BY；文章图注说明为 CTA 中的非显著钙化斑块。
- REF-002：PMC7789621，CC BY；文章图注说明为颈动脉 web 的 CTA 轴位和矢状位表现。
- REF-003：PMC6537161，CC BY；文章图注说明为颈动脉 CTA 的 3D 重建和 2D 切片。
- REF-004、REF-005：PMC10731602，CC BY-NC-ND；保留原图，不对原图进行二次修改，文章图注说明其为颈动脉狭窄/近闭塞病例的 CT/CTA 表现。
- REF-006：PMC10631408，CC BY-NC；文章图注说明病例 1 的右侧颈内动脉起始段约 70% 狭窄，并展示 CTA/血管造影/IVUS 对照。

这些图片只用于本地学习和项目讨论，不能在未核对许可的情况下重新发布或作为商业训练数据。
