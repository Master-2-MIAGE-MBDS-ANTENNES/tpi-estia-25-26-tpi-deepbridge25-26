# Mature Vessel Reconstruction v1

## 选择的开源方案

- `3D Slicer` / `ITK`: CT/DICOM 导入、交互式分割、种子和专家复核。
- `VMTK 1.5.0`: Frangi vesselness、血管表面重建和基于最大内切球半径的中心线计算。
- `VTK 9.6.2`: VTI/VTP 交换、Marching/Flying Edges、表面平滑和减面。
- `Three.js`: 将成熟几何与原有候选网络放入同一个 HTML 复核界面。

参考入口：

- https://github.com/vmtk/vmtk
- https://www.slicer.org/
- https://vtk.org/
- https://threejs.org/

## 当前主管线

```text
volume.npz + volume_index.json
  -> 3D Slicer/ITK 或既有候选掩膜作为输入证据
  -> VMTK Frangi vesselness
  -> HU 范围 + 证据走廊约束
  -> VTK FlyingEdges3D 三角网格
  -> WindowedSinc 表面平滑
  -> 减面副本（仅供中心线计算）
  -> VMTK centerlines
  -> mature_model.json（主几何）
  -> Three.js HTML（表面主模型 + 可选 CT 背景 + 候选轨迹叠加）
```

运行入口：`Ruler/tools/build_vmtk_mature_candidate_model.py`

当前默认 HTML 模型使用 `07_mature_model/vmtk_target`。候选网络和 CCA/ICA/ECA 轨迹只作为 VMTK 的输入证据与审阅叠加层，不再作为主要三维几何。全网络模型位于 `07_mature_model/vmtk`，用于候选范围审计。

### 显示职责

- VMTK 完整三角网格表面：主模型，用于观察管状形态、连通性和空间走向；减面副本只用于提高中心线计算稳定性。
- VMTK 中心线：主模型的走向辅助，用于观察分支和连续性。
- 骨骼/全量扫描结构：保留为淡色空间参考，不要求当前阶段剔除。
- HU 点云和候选节点：默认隐藏或弱化，仅在需要追查输入证据时打开。
- CCA/ICA/ECA 与其他动脉候选：叠加标记，不代表已经完成医学身份确认。

## 当前边界

- `VMTK_CENTERLINES_BUILT` 只表示几何中心线成功提取，不表示 CCA、ICA、ECA 医学身份已经确认。
- vesselness 和 HU 仍依赖 CTA 对比度、层厚、噪声和人工种子；没有人工种子时不能保证自动识别正确动脉。
- 当前 HTML 中的 VMTK 表面是“成熟几何候选层”，原有灰色动脉候选网络仍需人工/专家复核。
- 狭窄率和直径只有在专家确认血管身份、分割边界和参考段后才可进入标准化医学预估结果。

## 多视角证据复核

`Ruler/tools/render_vmtk_multiview_evidence.py` 固定输出前、后、左、右、上、下和斜视 7 个视角，并生成 `contact_sheet.png` 与 `multiview_manifest.json`。HTML 复核页同步提供相同方向的视角菜单和当前视角 PNG 导出，用于逐角度比较血管候选的连通性、分叉关系和空间位置。

多视角是同一几何模型的互补证据，不是 7 次独立识别；它不能把候选自动升级为 CCA、ICA 或 ECA 的医学确诊。最终身份仍需结合原始 CT 切片和人工/专家复核记录。

## 原生审阅 UI

`Ruler/tools/vmtk_native_qt_viewer.py` 是独立的 PySide6 + VTK 原生桌面审阅器，不依赖 HTML 或 Three.js。默认加载 `07_mature_model/vmtk` 的全量候选表面和中心线，并支持 CTA `.vti` 参考层、固定视角、图层开关和 PNG 导出。

Qt 依赖已安装在 `.venv-vmtk`：`PySide6-Essentials 6.11.1`。

启动命令：

```powershell
.venv-vmtk\Scripts\python.exe Ruler/tools/vmtk_native_qt_viewer.py
```

也可以直接运行：`Ruler/tools/start_vmtk_native_qt_viewer.cmd`。
