# DeepBridge 阶段性成果报告

日期：2026-07-14  
分支：`yongxin`  
当前最新相关提交：`0189c93 Add target-side half-crop MIL ablation`

## 1. 当前阶段目标

本阶段的目标不是直接做一个医学上可用的诊断系统，而是验证：

1. DICOM 原始影像中是否存在能被模型学习到的侧别相关表征；
2. 当前项目标签是否足以支撑一个可训练、可观察、可迭代的 baseline；
3. 在小样本、标签非医生认证的前提下，哪些建模方式能稳定提升结果；
4. 后续实验能否按照消融实验原则推进：一次只改变一个变量。

因此，当前模型输出只能作为技术 baseline 和表征学习实验结果，不能作为医学诊断结论。

## 2. 数据与标签情况

当前主要使用的数据来源是项目内已有 DICOM 影像与 Excel 元数据：

- Excel 元数据：`dataset/dataset_chu_nice_2020_2021/BaseCarotideAnonymis俥.xlsx`
- 标签来源：`artifacts/full-scan-ai-review-v1/full_scan_ai_review_labels.csv`
- side-aware 标签输出：
  - `artifacts/side-aware-labels-v1/side_aware_labels.csv`
  - `artifacts/side-aware-labels-v1/side_binary_long_labels.csv`
  - `artifacts/side-aware-labels-v1/left_binary_training_labels.csv`
  - `artifacts/side-aware-labels-v1/right_binary_training_labels.csv`

当前 side-aware 标签的构造方式是：把一个 scan 拆成 left / right 两个目标侧，分别做二分类。标签不是医生认证标签，而是项目阶段性标签，适合做表征学习实验，不适合直接解释为医学真值。

标签统计：

| 项目 | 数量 |
| --- | ---: |
| 总行数 | 152 |
| 原始侧别标签：疑似左侧信号 | 46 |
| 原始侧别标签：疑似右侧信号 | 50 |
| 原始侧别标签：无明确侧别信号 | 56 |
| Left 二分类 positive | 46 |
| Left 二分类 negative | 106 |
| Right 二分类 positive | 50 |
| Right 二分类 negative | 102 |

当前主要实验先集中在 right side，因为已有 right-side baseline 更完整，便于做连续对比。

## 3. Baseline 策略

我们已经明确不把早期的三切片/人工候选切片 CNN 当作正式 baseline。它只能说明 DICOM 读取、HU 转换、GPU 训练、checkpoint、监控这些工程链路可以跑通。

当前正式 baseline 方向是：

- 读取 raw DICOM；
- 使用成熟的预训练视觉模型，而不是完全自写的小 CNN；
- 使用 patient-level cross validation；
- 输出完整监控文件、预测文件和可复现指标；
- 保持消融实验纪律：一次只改变一个变量。

目前主要比较过的方向包括：

- 2D slice-level MIL；
- 3D volume ResNet；
- ImageNet / Kinetics / RadImageNet 等预训练来源；
- mean / max / attention pooling；
- high-confidence 标签子集；
- ensemble；
- feature sanity baseline。

当前最稳定、最可解释的主线仍然是 2D slice-level MIL。

## 4. 当前模型结构

当前最好的一版模型是：

`outputs/training/slice-mil-right-full-5fold-mean-targethalf-v1`

模型结构：

```text
DICOM series
  -> 读取 DICOM pixel array
  -> 转换为 HU: pixel * RescaleSlope + RescaleIntercept
  -> 中央身体区域 crop
  -> target-side half crop
  -> HU window: [-100, 700]
  -> 归一化到 [0, 1]
  -> resize 到 160 x 160
  -> 单通道复制为 3 通道
  -> 每个 series 均匀采样 16 张 slice
  -> ResNet18 ImageNet pretrained encoder
  -> 每张 slice 得到 512 维特征
  -> mean pooling 聚合 16 张 slice 的特征
  -> Linear(512 -> 2)
  -> negative / positive 二分类
```

关键配置：

| 配置项 | 当前值 |
| --- | --- |
| 输入 | raw DICOM slices |
| 目标侧 | right |
| 标签文件 | `artifacts/side-aware-labels-v1/side_binary_long_labels.csv` |
| 数据行数 | 152 |
| 类别分布 | negative 102 / positive 50 |
| 预训练模型 | TorchVision ResNet18 ImageNet weights |
| pooling | mean |
| spatial crop | `target_side_half` |
| slice selection | uniform |
| num slices | 16 |
| image size | 160 |
| max source slices | 64 |
| normalization | none |
| fine-tuning | full encoder |
| loss | weighted cross entropy |
| optimizer | AdamW |
| learning rate | 1e-4 |
| weight decay | 1e-4 |
| scheduler | ReduceLROnPlateau |
| early stopping | patience 5 |
| validation | patient-level stratified 5-fold CV |
| device | CUDA |
| GPU | NVIDIA GeForce RTX 4060 Laptop GPU |

这里的 `target_side_half` 是本阶段的新消融变量。它的含义是：先做原来的中央身体 crop，然后沿 x 方向切成左右两半，只保留当前训练目标侧对应的一半图像。这样做的目的不是人工 ROI 标注，而是加入一个很弱的 side-aware spatial prior，减少无关区域。

## 5. 训练与监控产物

每一折训练都会保存：

- `best_model.pt`
- `summary.json`
- `history.csv`
- `training_monitoring.json`
- `training_monitoring_report.md`
- `loss_accuracy_curves.svg`
- `train_predictions.csv`
- `val_predictions.csv`
- `train_roc_curve.csv`
- `val_roc_curve.csv`
- `train_roc_curve.svg`
- `val_roc_curve.svg`
- `cv_train.csv`
- `cv_val.csv`

这些文件保证实验可复盘、可观察、可比较。当前比较表：

- `outputs/training/baseline_comparison.csv`
- `outputs/training/baseline_comparison.md`

## 6. 当前主要结果

### 6.1 当前最好结果：target-side half crop

输出目录：

`outputs/training/slice-mil-right-full-5fold-mean-targethalf-v1`

5-fold 聚合结果：

| 指标 | 数值 |
| --- | ---: |
| Confusion matrix | `[[83,19],[19,31]]` |
| Positive precision | 0.620 |
| Positive recall | 0.620 |
| Positive F1-score | 0.620 |
| Specificity negative | 0.814 |
| Balanced accuracy | 0.717 |
| ROC AUC mean | 0.778 |

每折结果：

| Fold | Val rows | Positive F1 | Balanced accuracy | ROC AUC | Best epoch |
| --- | ---: | ---: | ---: | ---: | ---: |
| 1 | 31 | 0.667 | 0.760 | 0.781 | 2 |
| 2 | 30 | 0.700 | 0.775 | 0.835 | 7 |
| 3 | 29 | 0.167 | 0.524 | 0.711 | 1 |
| 4 | 34 | 0.870 | 0.911 | 0.913 | 7 |
| 5 | 28 | 0.444 | 0.591 | 0.649 | 5 |

### 6.2 与上一版 selected baseline 对比

上一版 selected baseline：

`outputs/training/slice-mil-right-full-5fold-mean-finetune-v2`

| 实验 | spatial crop | F1 positive | Balanced accuracy | ROC AUC mean | Confusion matrix |
| --- | --- | ---: | ---: | ---: | --- |
| `slice-mil-right-full-5fold-mean-finetune-v2` | center | 0.584 | 0.696 | 0.710 | `[[89,13],[24,26]]` |
| `slice-mil-right-full-5fold-mean-targethalf-v1` | target_side_half | 0.620 | 0.717 | 0.778 | `[[83,19],[19,31]]` |

变化：

- Positive recall: 0.520 -> 0.620
- Positive F1: 0.584 -> 0.620
- Balanced accuracy: 0.696 -> 0.717
- ROC AUC mean: 0.710 -> 0.778
- False negative: 24 -> 19
- False positive: 13 -> 19

解释：target-side half crop 提高了模型对 positive 的召回能力，也提高了 ROC AUC，但代价是 false positive 增加。它说明 side-aware spatial prior 有价值，但不能说明当前 crop 方向一定完全符合真实解剖方向。

## 7. 当前结论

1. 当前 DICOM 输入链路已经可用。  
   模型可以从 raw DICOM 读取、HU 转换、采样 slice、GPU 训练、输出监控与预测结果。

2. Side-aware 二分类比三分类更适合当前阶段。  
   它把问题拆成 left/right 两个目标侧，和老师之前建议的“分侧看”更一致。

3. 完全端到端但没有空间先验的模型表现有限。  
   原始 center crop 的 ResNet18 mean-MIL 可以学到非随机信号，但 positive recall 不高。

4. 加入轻量 side-aware spatial prior 后有提升。  
   target-side half crop 在只改变一个变量的前提下提升了 F1、balanced accuracy 和 ROC AUC。

5. 模型仍不稳定。  
   Fold 3 明显较差，说明数据量、标签噪声、扫描差异、病灶位置差异仍然是主要问题。

6. 当前实验不是医学结论。  
   标签不是医生认证标签，模型不能用于诊断。当前价值是证明技术路线与实验框架可以继续迭代。

## 8. 已知限制

1. 标签不是医生标注。  
   当前标签来自项目阶段性 review 与侧别规则，只能用于研究实验。

2. 数据量小。  
   5-fold 每折验证集只有约 28 到 34 行，指标波动不可避免。

3. right side 结果比 left side 更完整。  
   left side 后续需要按同样规范补齐实验。

4. target-side half crop 仍需要方向验证。  
   当前 DICOM 左右方向可能受 patient orientation、图像显示方向等因素影响。下一步必须跑 `contralateral_side_half` 作为对照。

5. mean pooling 可能稀释局部病灶信号。  
   狭窄可能只在少数 slice 出现，mean pooling 不一定是最合理的聚合方式。

## 9. 下一步消融计划

后续必须继续遵守“一次只改一个变量”。

建议顺序：

1. 跑 `contralateral_side_half` 对照实验。  
   目的：确认 target-side half crop 的提升是否真的来自目标侧区域，而不是裁剪/方向带来的偶然效果。

2. 在确认 crop 有效后，再测试 attention pooling。  
   固定其它参数，只把 `pooling=mean` 改为 `pooling=attention`。

3. 再测试 top-k MIL 或 max/top-k pooling。  
   目的：减少 mean pooling 对局部病灶信号的稀释。

4. 再测试 slice 数量。  
   例如 16 -> 32，但必须在同一 crop 和 pooling 设置下单独比较。

5. 再测试 encoder 冻结策略。  
   例如 full fine-tune vs train-last-block-only vs frozen encoder。

6. 最后再考虑更复杂的预训练或 self-supervised 方案。  
   例如 DINO/MAE 风格自监督预训练、医学影像 foundation encoder 等。但这些应该放在更基础的消融完成之后。

## 10. 当前阶段可以对外表述的版本

可以这样描述当前成果：

> 我们已经建立了一套可复现的 DICOM side-aware 二分类 baseline。模型直接读取 DICOM，使用 ImageNet 预训练 ResNet18 作为 slice encoder，并用 MIL 方式聚合多张 slice。在 patient-level 5-fold cross validation 下，原始 center crop baseline 达到 positive F1 0.584、balanced accuracy 0.696、ROC AUC 0.710。随后我们做了一个单变量消融实验，只把输入改成 target-side half crop，其余训练配置不变，结果提升到 positive F1 0.620、balanced accuracy 0.717、ROC AUC 0.778。这说明轻量 side-aware 空间先验可能对小样本 DICOM 表征学习有帮助，但结果仍有 fold 波动，且标签不是医生认证，因此目前只能作为技术 baseline 和后续研究方向。

## 11. 关键文件

代码：

- `LLM/training/train_side_binary_slice_mil.py`
- `LLM/training/run_side_binary_slice_mil_kfold.py`
- `LLM/training/compare_kfold_baselines.py`

文档：

- `LLM/docs/training-baseline-results.md`
- `LLM/training/README.md`
- `LLM/reports/deepbridge_experiment_report_zh.html`

当前最好实验：

- `outputs/training/slice-mil-right-full-5fold-mean-targethalf-v1/`

上一版 selected baseline：

- `outputs/training/slice-mil-right-full-5fold-mean-finetune-v2/`

比较表：

- `outputs/training/baseline_comparison.csv`
- `outputs/training/baseline_comparison.md`

