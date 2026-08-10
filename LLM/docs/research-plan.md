# DeepBridge 研究计划

## 背景

DeepBridge 的长期目标是处理患者的 DICOM / CTA 数据，并最终回答三个医学问题：

1. 患者是否存在颈动脉狭窄；
2. 狭窄程度有多严重；
3. 应该推荐哪类处理方式：手术、药物治疗，或暂不处理。

从往届项目来看，主要有两条路线：

- 影像读取与可视化路线：读取 DICOM，探索数据，构建可视化软件，后来转向 C# / CUDA，以提升大体积 CT 数据的处理和显示性能；
- AI 路线：尝试提取颈动脉，并进一步判断病变严重程度，但因为标注体系和监督学习流程没有真正建立起来，结果并不稳定。

因此，本年度不应直接宣称已经可以训练完整的狭窄检测模型。当前更合理的研究目标是补齐原始 DICOM 数据和监督学习数据集之间缺失的环节。

## 当前数据情况

本地数据集位于：

```text
dataset/dataset_chu_nice_2020_2021
```

原始扫描压缩包位于：

```text
dataset/dataset_chu_nice_2020_2021/scan
```

为审计和后续处理解压出的 DICOM 副本位于：

```text
artifacts/dataset-governance/db_audit_dcm
```

该目录是本地分析产物，不应提交到 git。

### DICOM 数据审计

审计脚本为：

```text
LLM/dataset_governance_audit.py
```

审计输出文件为：

```text
artifacts/dataset-governance/cab_listing_counts.csv
artifacts/dataset-governance/cab_listing_summary.json
artifacts/dataset-governance/metadata_audit_summary.json
artifacts/dataset-governance/metadata_series_manifest.csv
```

当前已验证的数据规模如下：

| 项目 | 数量 |
| --- | ---: |
| CAB 压缩包 | 150 |
| CAB 内原始 DICOM 条目 | 138,008 |
| 可正常读取的 DICOM 文件 | 138,008 |
| CT DICOM 文件 | 138,007 |
| 非 CT DICOM 文件 | 1 |
| 唯一 CT 患者数 | 148 |
| 唯一 CT series / scan 数 | 192 |
| 重复 SOPInstanceUID 带来的多余文件 | 2,435 |
| 清洗后唯一 CT DICOM 估计数 | 135,572 |
| 完全缺失 SliceLocation 的 series | 30 |
| 单文件 series | 26 |

这些结果复现了 2022-2023 往届项目的数据治理结论：

```text
清洗前：150 patients / 204 scans / 138,008 DICOM
清洗后：148 patients / 192 scans / 135,572 DICOM
```

原始数量和清洗后数量的差异可以解释为：

```text
138,008 raw DICOM
- 1 个非 CT 的 SR 文件
- 2,435 个重复 SOPInstanceUID 多余文件
= 135,572 个唯一 CT DICOM 文件
```

### Series 类型

metadata manifest 中最常见的 series description 包括：

| Series description | 数量 |
| --- | ---: |
| TSA | 74 |
| TSAO | 39 |
| ANGIO TSA | 13 |
| Carotides | 6 |
| Angio Carotides | 4 |
| TSA CD | 4 |

这些 series 很可能是后续颈动脉 CTA 分析的优先候选。

完全缺失 `SliceLocation` 的 series 大多不像可用的 3D CTA 体数据。它们的描述主要包括：

| Series description | 数量 |
| --- | ---: |
| ComparisonAutoAtlasMatching | 19 |
| Rapport dose. | 6 |
| Screen save | 2 |
| AW electronic film | 2 |
| Reformatted | 1 |

这些 series 应该从主 CTA 管线中排除，除非后续有特殊理由需要单独检查。

### 临床登记表

Excel 表位于：

```text
dataset/dataset_chu_nice_2020_2021/BaseCarotideAnonymis*.xlsx
```

已转换出的 CSV 文件为：

```text
artifacts/dataset-analysis/BaseCarotideAnonymis_TOUT.csv
artifacts/dataset-analysis/BaseCarotideAnonymis_code_index.csv
```

已验证结构如下：

| 项目 | 数量 |
| --- | ---: |
| 行数 | 651 |
| 列数 | 24 |
| `CODES` 非空行 | 150 |
| 唯一扫描 code | 150 |
| 能匹配到 CAB 的扫描 code | 149 |
| 未精确匹配 CAB 的扫描 code | 1 |

该 Excel 更像临床登记表和手术结局表，包含年龄、性别、是否有症状、手术方式、shunt、arterio、并发症、备注和扫描 code 等信息。

目前没有发现可直接用于训练狭窄检测模型的影像级标注，例如：

- 颈动脉 mask；
- 狭窄中心点；
- 左右侧病变标记；
- NASCET 狭窄百分比；
- 管腔直径；
- bounding box；
- segmentation ground truth。

Excel 中存在一些潜在的临床 outcome label，但它们不是直接的狭窄影像标注：

| 字段 | 在有扫描 code 的行中的阳性数量 |
| --- | ---: |
| `cplication J30` | 13 |
| `cplction N (stroke + periph)` | 8 |
| `AIT/AVC` | 5 |
| `Anomalie` | 3 |
| `cplction C ` | 2 |

这些字段可以支持探索性的临床结局预测，但不足以直接训练一个监督式颈动脉狭窄检测模型。

## 关键限制

根据老师的说明，当前 dataset 中所有患者都存在不同程度的疾病，并且都接受过手术。

因此，这批数据不适合训练以下任务：

```text
健康 vs 患病
是否需要手术
```

更现实的目标是：

```text
在已患病 / 已手术患者中：
识别相关颈动脉侧别，描述病变严重程度，并为评分建立结构化依据。
```

## 建议研究方向

推荐路线为：

```text
CTA series 筛选
-> 聚焦预览图生成
-> 标注流程建设
-> 监督学习 baseline
-> 后续 segmentation / measurement model
```

这样既保留最终的医学目标，又先解决当前最缺失的前提：有质量的 label。

### 第一阶段：CTA Series 筛选

目标：识别哪些 series 适合做颈动脉分析。

输入：

- `metadata_series_manifest.csv`；
- DICOM metadata，例如 `SeriesDescription`、`SliceLocation`、spacing、thickness、slice count。

规则：

- 优先选择可能是 CTA 的描述，例如 `TSA`、`TSAO`、`ANGIO TSA`、`Carotides`、`Angio Carotides`；
- 要求存在可用的 `SliceLocation` 或其他可靠的空间排序依据；
- 排除 dose report、screen save、atlas matching、electronic film、过短的非体数据 series；
- 每个被排除的 series 都要记录排除原因。

预期输出：

```text
artifacts/dataset-governance/cta_series_candidates.csv
```

建议字段：

```text
patient_id
series_uid
series_description
dicom_count
pixel_spacing
slice_thickness
spacing_between_slices
candidate_status
exclusion_reason
```

### 第二阶段：聚焦预览图生成

目标：避免直接展示完整原始体数据，因为这会导致信息过载，不利于观察颈动脉。

对于每个入选 CTA series，生成紧凑的 review artifacts：

- 关键 axial slices；
- coronal 和 sagittal MIP；
- 颈部区域 MIP；
- 可选的左右侧 crop；
- metadata summary。

预期输出：

```text
artifacts/previews/<patient_id>/<series_uid>/
```

这一阶段可以使用 GPU 加速体数据读取、resampling、MIP、MPR 和交互式预览。即使暂时不训练模型，GPU 对大体积 CT 数据处理仍然有实际意义。

### 第三阶段：标注流程

目标：创建真正可以用于监督学习的 label。

项目不应要求非医学背景学生手动诊断狭窄。更合理的方式是准备好预览图和标注表，让老师、医生或领域专家高效填写或校验 label。

建议标注 schema：

```text
patient_id
series_uid
preview_path
left_stenosis_grade
right_stenosis_grade
lesion_side
usable_for_training
reviewer
comment
```

建议 label 值：

```text
none
mild
moderate
severe
occlusion
unknown
```

如果后续可以获得精确狭窄百分比，再增加：

```text
left_stenosis_percent
right_stenosis_percent
measurement_method
```

预期输出：

```text
artifacts/annotations/carotid_stenosis_labels.csv
```

该文件最初只是模板。只有经过医学审阅后，才可以作为训练数据。

### 第四阶段：监督学习 Baseline

目标：在拥有 label 后，构建第一个监督学习 baseline。

第一版模型应该简单、可解释、可审计：

- 输入：生成的预览图、关键切片、MIP 图，或简单 radiomics / 几何特征；
- 输出：左右侧严重程度分类，或病变侧别；
- baseline：传统机器学习模型，或小型 CNN 分类器；
- metrics：per-side accuracy、balanced accuracy、severe stenosis sensitivity、confusion matrix。

在标注量不足时，不建议一开始就上大型 3D segmentation model。

### 第五阶段：分割与测量

当 label 和 review 流程稳定后，再推进 DeepBridge 的原始目标：

```text
ROI localization
-> carotid lumen segmentation
-> centerline extraction
-> diameter / area profile
-> NASCET-like stenosis score
-> viewer overlay and report
```

可选工具：

- MONAI；
- nnU-Net；
- 在许可证和数据兼容的前提下使用预训练 carotid 或 vessel segmentation model；
- 使用 classical vesselness / thresholding 方法作为候选区域生成 baseline。

## 不建议做的事

在 label 不存在前，不应声称已经完成监督式狭窄检测模型。

不应使用该 dataset 训练 `healthy vs diseased`，因为所有患者都已患病且接受过手术。

不应把完整原始 3D 渲染作为主要检查方式。必须先筛选相关 CTA series，并生成聚焦的颈动脉视图。

不应提交 DICOM 数据、患者导出文件、生成的 mask 或模型权重。

## 近期下一步

1. 基于 `metadata_series_manifest.csv` 生成 `cta_series_candidates.csv`。
2. 为高置信度 CTA series 生成预览图。
3. 创建 annotation CSV 模板。
4. 找老师或医学专家 review 一小部分样本。
5. 根据第一批 reviewed labels 定义初始监督学习 baseline。

## 成功标准

下一个有价值的 milestone 不是完整医学 AI 系统，而是一个可复现的监督学习准备管线：

- 每个 patient scan 都能关联到一个入选 CTA series，或有明确排除原因；
- 每个入选 series 都有聚焦预览图；
- 每个预览图在 annotation CSV 中都有对应行；
- 已审阅 label 和未审阅 metadata 明确分离；
- 一旦有 reviewed labels，就可以训练第一个监督学习 baseline。
