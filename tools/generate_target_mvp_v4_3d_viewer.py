"""Generate a self-contained Three.js viewer for a v4 candidate geometry package."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

import numpy as np


HTML_TEMPLATE = r"""<!doctype html>
<html lang="zh-CN">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>DeepBridge 3D 候选几何查看器</title>
  <style>
    :root {
      color-scheme: light;
      --ink: #17212b;
      --muted: #63717c;
      --line: #d8e0e6;
      --panel: #ffffff;
      --canvas: #10161b;
      --accent: #087f8c;
      --warning: #a95718;
      --structure-light-blue: #8fb8c9;
      --candidate-hu: #465158;
      --candidate-line: #ffffff;
      --reference-line: #a855f7;
      --network-line: #9aa6ad;
      --bifurcation-marker: #facc15;
    }

    * { box-sizing: border-box; }

    body {
      margin: 0;
      min-height: 100vh;
      max-width: 100%;
      overflow-x: hidden;
      color: var(--ink);
      background: #eef2f4;
      font: 14px/1.45 "Microsoft YaHei", "Noto Sans SC", sans-serif;
    }

    .app {
      display: grid;
      grid-template-columns: 292px minmax(0, 1fr);
      height: 100vh;
      min-height: 0;
      width: 100%;
      min-width: 0;
    }

    aside {
      display: flex;
      flex-direction: column;
      gap: 18px;
      padding: 24px 20px;
      background: var(--panel);
      border-right: 1px solid var(--line);
      overflow: auto;
      min-width: 0;
    }

    .eyebrow {
      margin: 0 0 6px;
      color: var(--accent);
      font-size: 11px;
      font-weight: 700;
      letter-spacing: .12em;
      text-transform: uppercase;
    }

    h1, h2, p { margin: 0; }
    h1 { font-size: 21px; line-height: 1.2; }
    h2 { font-size: 13px; }
    .subtle { color: var(--muted); }

    .section { display: grid; gap: 9px; min-width: 0; }
    .section-header { display: flex; align-items: center; justify-content: space-between; }
    .section-header span { color: var(--muted); font-size: 12px; }

    .track-list { display: grid; gap: 7px; width: 100%; min-width: 0; }
    label.track {
      display: flex;
      align-items: center;
      gap: 8px;
      padding: 7px 8px;
      border: 1px solid var(--line);
      background: #fbfcfd;
      cursor: pointer;
      min-width: 0;
    }
    label.track:hover { border-color: #9fb7c0; }
    label.track input { margin: 0; }
    .track-dot { width: 9px; height: 9px; border: 1px solid #8d989d; border-radius: 50%; flex: 0 0 auto; }
    .track-copy { min-width: 0; }
    .track-name { display: block; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; font-weight: 700; }
    .track-meta { display: block; color: var(--muted); font-size: 11px; }
    .bifurcation-name { display: flex; align-items: center; gap: 8px; }
    .bifurcation-dot { width: 9px; height: 9px; border: 1px solid #9b7d00; border-radius: 50%; background: var(--bifurcation-marker); flex: 0 0 auto; }

    .control-list { display: grid; gap: 8px; }
    .control { display: flex; align-items: center; justify-content: space-between; gap: 10px; min-width: 0; }
    .control > span { min-width: 0; overflow-wrap: anywhere; }
    .control input { accent-color: var(--accent); }
    .hu-filter { display: grid; gap: 6px; padding-top: 2px; }
    .hu-filter-header { display: flex; align-items: center; justify-content: space-between; gap: 8px; }
    .hu-filter-header span { min-width: 0; color: var(--muted); font-size: 12px; overflow-wrap: anywhere; }
    #candidate-hu-range-label { text-align: right; }
    .hu-filter input[type="range"] { width: 100%; accent-color: var(--candidate-hu); }
    .hu-filter .subtle { font-size: 11px; }
    button {
      width: 100%;
      padding: 9px 11px;
      color: var(--ink);
      border: 1px solid #b8c7cf;
      background: #f8fafb;
      cursor: pointer;
      font: inherit;
    }
    button:hover { border-color: var(--accent); background: #f0f8f8; }

    main { display: grid; grid-template-rows: auto minmax(0, 1fr); min-width: 0; }
    header {
      display: flex;
      align-items: center;
      justify-content: space-between;
      gap: 16px;
      padding: 16px 22px;
      border-bottom: 1px solid var(--line);
      background: rgba(255, 255, 255, .9);
    }
    #viewport { position: relative; min-height: 0; background: var(--canvas); }
    #viewport canvas { display: block; width: 100%; height: 100%; }
    .canvas-note {
      position: absolute;
      right: 18px;
      bottom: 16px;
      max-width: 300px;
      padding: 8px 10px;
      color: #d7e5e9;
      border: 1px solid rgba(167, 203, 209, .26);
      background: rgba(7, 16, 24, .75);
      font-size: 11px;
      pointer-events: none;
    }

    @media (max-width: 820px) {
      .app { width: 100vw; max-width: 100vw; height: auto; min-height: 100vh; grid-template-columns: minmax(0, 1fr); grid-template-rows: auto minmax(560px, 1fr); overflow-x: hidden; }
      aside { width: 100%; max-width: 100%; max-height: 430px; padding: 16px; gap: 11px; border-right: 0; border-bottom: 1px solid var(--line); overflow-x: hidden; }
      .track-list { grid-template-columns: repeat(2, minmax(0, 1fr)); }
      .track-name { white-space: normal; overflow-wrap: anywhere; }
      header { align-items: flex-start; flex-direction: column; }
    }
  </style>
</head>
<body>
  <div class="app">
    <aside>
      <div>
        <p class="eyebrow">DeepBridge / Rule MVP v4</p>
        <h1>3D 候选几何</h1>
      </div>

      <section class="section">
        <div class="section-header"><h2 id="track-section-title">血管轨迹</h2><span id="track-count"></span></div>
        <div id="track-list" class="track-list"></div>
      </section>

      <section class="section" id="network-section" hidden>
        <div class="section-header"><h2>其他动脉候选</h2><span id="network-count"></span></div>
        <p id="network-summary" class="subtle"></p>
      </section>

      <section class="section" id="bifurcation-section" hidden>
        <div class="section-header"><h2>分叉候选</h2><span id="bifurcation-count"></span></div>
        <div id="bifurcation-list" class="control-list"></div>
      </section>

      <section class="section">
        <div class="section-header"><h2>显示控制</h2></div>
        <div class="control-list">
          <label class="control"><span>显示候选线和点（白色）</span><input id="show-points" type="checkbox" checked></label>
          <label class="control"><span>显示其他动脉候选（灰色）</span><input id="show-network" type="checkbox" checked></label>
          <label class="control"><span>显示全量扫描结构（浅蓝色）</span><input id="show-structure" type="checkbox" checked></label>
          <label class="control"><span>显示候选 HU 区域（深灰）</span><input id="show-candidate-hu" type="checkbox" checked></label>
          <div class="hu-filter">
            <div class="hu-filter-header"><span>显示 HU 范围</span><span id="candidate-hu-range-label">0–2000 HU</span></div>
            <input id="candidate-hu-min" type="range" min="0" max="2000" step="10" value="0" aria-label="显示 HU 下限">
            <input id="candidate-hu-max" type="range" min="0" max="2000" step="10" value="2000" aria-label="显示 HU 上限">
            <p class="subtle">范围内的扫描点保留显示；轨迹颜色由结构角色决定，不随 HU 滑块改变。</p>
          </div>
          <label class="control"><span>显示网格</span><input id="show-grid" type="checkbox"></label>
          <label class="control"><span>显示坐标轴</span><input id="show-axes" type="checkbox" checked></label>
          <label class="control"><span>自动旋转</span><input id="auto-rotate" type="checkbox"></label>
          <button id="reset-view" type="button">重置视角</button>
        </div>
      </section>

      <section class="section" id="identity-audit-section" hidden>
        <div class="section-header"><h2>身份排除审计</h2><span id="identity-audit-score"></span></div>
        <p id="identity-audit-status" class="subtle"></p>
        <p id="identity-audit-summary" class="subtle"></p>
        <p id="identity-audit-matrix" class="subtle"></p>
      </section>
    </aside>

    <main>
      <header>
        <div>
          <p class="eyebrow">Interactive review package</p>
          <h2 id="title">Loading...</h2>
        </div>
      </header>
      <div id="viewport">
        <div class="canvas-note">白色显示 CCA/ICA 动脉候选，紫色显示 ECA 参考候选，灰色显示其他动脉候选。所有结构仍需人工或专家复核，不能视为医学确认。</div>
      </div>
    </main>
  </div>

  <script src="https://cdn.jsdelivr.net/npm/three@0.128.0/build/three.min.js"></script>
  <script src="https://cdn.jsdelivr.net/npm/three@0.128.0/examples/js/controls/TrackballControls.js"></script>
  <script>
    const PAYLOAD = __PAYLOAD__;
    const COLORS = {
      structure: 0x8fb8c9,
      candidateHu: 0x465158,
      candidateLine: 0xffffff,
      referenceLine: 0xa855f7,
      networkLine: 0x9aa6ad,
      bifurcationMarker: 0xfacc15,
    };
    const viewport = document.getElementById("viewport");
    const scene = new THREE.Scene();
    scene.background = new THREE.Color(0x10161b);
    const camera = new THREE.PerspectiveCamera(42, 1, 0.1, 5000);
    const renderer = new THREE.WebGLRenderer({ antialias: true, alpha: false });
    renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 2));
    renderer.outputEncoding = THREE.sRGBEncoding;
    viewport.appendChild(renderer.domElement);
    const controls = new THREE.TrackballControls(camera, renderer.domElement);
    controls.rotateSpeed = 2.0;
    controls.zoomSpeed = 1.2;
    controls.panSpeed = 0.8;
    controls.dynamicDampingFactor = 0.12;
    controls.noRotate = false;
    controls.noZoom = false;
    controls.noPan = false;
    let autoRotate = false;

    const model = new THREE.Group();
    const trackGroups = new Map();
    const pointGroups = new Map();
    const bifurcationGroups = new Map();
    const networkGroup = new THREE.Group();
    scene.add(model);
    function makeFilterablePoints(points, color, size, opacity) {
      const geometry = new THREE.BufferGeometry();
      const positions = new Float32Array(Math.max(points.length, 1) * 3);
      geometry.setAttribute("position", new THREE.BufferAttribute(positions, 3));
      const material = new THREE.PointsMaterial({
        color,
        size,
        sizeAttenuation: true,
        transparent: true,
        opacity,
        depthWrite: false,
      });
      const object = new THREE.Points(geometry, material);
      function update(low, high) {
        let visibleCount = 0;
        points.forEach((point) => {
          if (point.hu < low || point.hu > high) return;
          positions[visibleCount * 3] = point.x;
          positions[visibleCount * 3 + 1] = point.y;
          positions[visibleCount * 3 + 2] = point.z;
          visibleCount += 1;
        });
        geometry.setDrawRange(0, visibleCount);
        geometry.attributes.position.needsUpdate = true;
        geometry.computeBoundingBox();
        return visibleCount;
      }
      return { object, geometry, update };
    }

    const structureLayer = makeFilterablePoints(
      [...PAYLOAD.background.points, ...PAYLOAD.background.bones],
      COLORS.structure,
      1.3,
      0.64,
    );
    const candidateHuLayer = makeFilterablePoints(PAYLOAD.background.candidates, COLORS.candidateHu, 1.55, 0.92);
    const structurePoints = structureLayer.object;
    const candidateHuPoints = candidateHuLayer.object;
    model.add(structurePoints);
    model.add(candidateHuPoints);

    function makeCandidateNetworkGroup(network) {
      const positions = [];
      (network?.edges || []).forEach((edge) => {
        positions.push(...edge.start, ...edge.end);
      });
      const lineGeometry = new THREE.BufferGeometry();
      lineGeometry.setAttribute("position", new THREE.Float32BufferAttribute(positions, 3));
      const lineMaterial = new THREE.LineBasicMaterial({
        color: COLORS.networkLine,
        transparent: true,
        opacity: 0.58,
        depthWrite: false,
      });
      networkGroup.add(new THREE.LineSegments(lineGeometry, lineMaterial));

      const nodePositions = [];
      (network?.nodes || []).forEach((node) => nodePositions.push(node.x, node.y, node.z));
      const nodeGeometry = new THREE.BufferGeometry();
      nodeGeometry.setAttribute("position", new THREE.Float32BufferAttribute(nodePositions, 3));
      networkGroup.add(new THREE.Points(nodeGeometry, new THREE.PointsMaterial({
        color: COLORS.networkLine,
        size: 1.25,
        sizeAttenuation: true,
        transparent: true,
        opacity: 0.44,
        depthWrite: false,
      })));
      model.add(networkGroup);
    }

    makeCandidateNetworkGroup(PAYLOAD.network);

    function updateCandidateHuDisplay() {
      const minInput = document.getElementById("candidate-hu-min");
      const maxInput = document.getElementById("candidate-hu-max");
      let low = Number(minInput.value);
      let high = Number(maxInput.value);
      if (low > high) {
        if (document.activeElement === minInput) {
          high = low;
          maxInput.value = String(high);
        } else {
          low = high;
          minInput.value = String(low);
        }
      }
      const structureCount = structureLayer.update(low, high);
      const candidateCount = candidateHuLayer.update(low, high);
      document.getElementById("candidate-hu-range-label").textContent = `${low}–${high} HU / 扫描 ${structureCount} 点 / 候选 ${candidateCount} 点`;
    }
    const grid = new THREE.GridHelper(520, 26, 0x29404b, 0x162831);
    grid.material.transparent = true;
    grid.material.opacity = 0.22;
    grid.rotation.x = Math.PI / 2;
    grid.visible = false;
    model.add(grid);
    const axes = new THREE.AxesHelper(90);
    model.add(axes);

    function trackColor(track) {
      if (track.role === "reference") return COLORS.referenceLine;
      if (track.role === "unverified_network") return COLORS.networkLine;
      return COLORS.candidateLine;
    }

    function makeTrackGroup(track) {
      const group = new THREE.Group();
      const points = track.points.map((point) => new THREE.Vector3(point.x, point.y, point.z));
      const color = trackColor(track);
      const isReference = track.role === "reference";
      const isNetwork = track.role === "unverified_network";
      const lineGeometry = new THREE.BufferGeometry().setFromPoints(points);
      const lineMaterial = new THREE.LineBasicMaterial({
        color,
        transparent: true,
        opacity: isReference ? 0.64 : (isNetwork ? 0.35 : 0.98),
      });
      group.add(new THREE.Line(lineGeometry, lineMaterial));

      const pointGeometry = new THREE.BufferGeometry();
      const positions = [];
      track.points.forEach((point) => positions.push(point.x, point.y, point.z));
      pointGeometry.setAttribute("position", new THREE.Float32BufferAttribute(positions, 3));
      const pointMaterial = new THREE.PointsMaterial({
        color,
        size: isReference ? 2.2 : (isNetwork ? 1.4 : 2.8),
        sizeAttenuation: true,
        transparent: true,
        opacity: isReference ? 0.64 : (isNetwork ? 0.4 : 0.96),
      });
      const pointCloud = new THREE.Points(pointGeometry, pointMaterial);
      group.add(pointCloud);
      pointGroups.set(track.id, pointCloud);
      trackGroups.set(track.id, group);
      model.add(group);
    }

    function makeBifurcationMarker(fork) {
      const group = new THREE.Group();
      const geometry = new THREE.SphereGeometry(2.6, 16, 12);
      const material = new THREE.MeshBasicMaterial({ color: COLORS.bifurcationMarker });
      const marker = new THREE.Mesh(geometry, material);
      marker.position.set(fork.x, fork.y, fork.z);
      marker.name = fork.label;
      group.add(marker);
      bifurcationGroups.set(fork.id, group);
      model.add(group);
    }

    function fitCamera() {
      const box = new THREE.Box3();
      [structurePoints, candidateHuPoints].forEach((points) => {
        points.geometry.computeBoundingBox();
        if (points.geometry.boundingBox) box.expandByObject(points);
      });
      trackGroups.forEach((group) => box.expandByObject(group));
      if (networkGroup.visible) box.expandByObject(networkGroup);
      bifurcationGroups.forEach((group) => box.expandByObject(group));
      const size = box.getSize(new THREE.Vector3());
      const center = box.getCenter(new THREE.Vector3());
      const radius = Math.max(size.x, size.y, size.z, 40);
      camera.position.set(center.x + radius * 1.25, center.y + radius * 0.75, center.z + radius * 1.55);
      camera.near = Math.max(0.1, radius / 1000);
      camera.far = Math.max(5000, radius * 20);
      camera.updateProjectionMatrix();
      controls.target.copy(center);
      controls.maxDistance = radius * 8;
      controls.update();
    }

    function addMeta() {
      document.getElementById("title").textContent = `病例 ${PAYLOAD.caseId} / 3D 候选模型`;
      if (PAYLOAD.fourVessel) {
        document.getElementById("track-section-title").textContent = "动脉候选轨迹";
      }
    }

    function addNetworkMeta() {
      const network = PAYLOAD.network;
      if (!network || network.status !== "CANDIDATE_FOUND") return;
      document.getElementById("network-section").hidden = false;
      document.getElementById("network-count").textContent = `${network.componentCount} 个组件`;
      document.getElementById("network-summary").textContent = `${network.label} / ${network.nodeCount} 个节点 / ${network.edgeCount} 条连接 / 切片 ${network.zRange[0]}–${network.zRange[1]} / 仅供审阅，未确认动脉`;
    }

    function addTrackControls() {
      const list = document.getElementById("track-list");
      if (PAYLOAD.fourVessel) {
        const networkCount = PAYLOAD.network?.componentCount || 0;
        document.getElementById("track-count").textContent = `${PAYLOAD.fourVessel.targetSegmentCount}条目标 / ${PAYLOAD.fourVessel.referenceSegmentCount}条参考 / 其他动脉候选${networkCount}组件`;
      } else {
        document.getElementById("track-count").textContent = `${PAYLOAD.tracks.length} 条轨迹`;
      }
      PAYLOAD.tracks.forEach((track) => {
        const label = document.createElement("label");
        label.className = "track";
        label.title = `内部 ID：${track.id}`;
        const color = `#${trackColor(track).toString(16).padStart(6, "0")}`;
        label.innerHTML = `<input type="checkbox" checked data-track="${track.id}"><span class="track-dot" style="background:${color}"></span><span class="track-copy"><span class="track-name">${track.displayName}</span><span class="track-meta">${track.displayMeta} / ${track.points.length} 点</span></span>`;
        label.querySelector("input").addEventListener("change", (event) => {
          trackGroups.get(track.id).visible = event.target.checked;
        });
        list.appendChild(label);
      });
    }

    function addBifurcationControls() {
      const bifurcations = PAYLOAD.bifurcations || [];
      if (!bifurcations.length) return;
      document.getElementById("bifurcation-section").hidden = false;
      document.getElementById("bifurcation-count").textContent = `${bifurcations.length}`;
      const list = document.getElementById("bifurcation-list");
      bifurcations.forEach((fork) => {
        const label = document.createElement("label");
        label.className = "control";
        label.innerHTML = `<span class="bifurcation-name"><span class="bifurcation-dot"></span>${fork.label}</span><input type="checkbox" checked>`;
        label.querySelector("input").addEventListener("change", (event) => {
          bifurcationGroups.get(fork.id).visible = event.target.checked;
        });
        list.appendChild(label);
      });
    }

    function addIdentityAudit() {
      const audit = PAYLOAD.identityAudit;
      if (!audit || !audit.engineering_evidence) return;
      const evidence = audit.engineering_evidence;
      const scope = audit.scope || {};
      const tracks = audit.candidate_tracks || [];
      const competitionPass = tracks.filter((track) => track.track_competition?.status === "PASS").length;
      const unresolved = tracks
        .filter((track) => track.track_competition?.status !== "PASS")
        .map((track) => `${track.side === "image_left" ? "左" : "右"} ${track.segment}`);
      const topology = audit.independent_branch_topology?.status || "NOT_EVALUABLE";
      const matrix = audit.anatomy_evidence_matrix || {};
      const hardGate = matrix.hard_identity_gate?.status || "NOT_EVALUABLE";
      const criteria = Object.values(matrix.criteria || {});
      const unresolvedCriteria = criteria.filter((item) => item.status !== "PASS").length;
      document.getElementById("identity-audit-section").hidden = false;
      document.getElementById("identity-audit-score").textContent = `${evidence.score}/${evidence.maximum}`;
      document.getElementById("identity-audit-status").textContent = evidence.status === "CANDIDATE_ONLY"
        ? "候选身份未达到 8/10"
        : "可进入解剖复核";
      document.getElementById("identity-audit-summary").textContent = `组件 ${scope.raw_component_count || 0} / 排除 ${scope.excluded_component_count || 0}；竞争 ${competitionPass}/${tracks.length}；未决 ${unresolved.join("、") || "无"}；拓扑 ${topology}；稳定性 ${audit.parameter_stability?.status || "未完成"}`;
      document.getElementById("identity-audit-matrix").textContent = `${"\u5f3a\u8bc1\u636e\u95e8\u7981"} ${hardGate}；${"\u672a\u5b8c\u6210"} ${unresolvedCriteria}/${criteria.length}`;
    }

    PAYLOAD.tracks.forEach(makeTrackGroup);
    (PAYLOAD.bifurcations || []).forEach(makeBifurcationMarker);
    addMeta();
    addNetworkMeta();
    addTrackControls();
    addBifurcationControls();
    addIdentityAudit();
    const displayHuRange = PAYLOAD.background.displayHuRange || [0, 2000];
    document.getElementById("candidate-hu-min").value = String(displayHuRange[0]);
    document.getElementById("candidate-hu-max").value = String(displayHuRange[1]);
    updateCandidateHuDisplay();
    fitCamera();

    document.getElementById("show-points").addEventListener("change", (event) => {
      pointGroups.forEach((group) => { group.visible = event.target.checked; });
    });
    document.getElementById("show-network").addEventListener("change", (event) => {
      networkGroup.visible = event.target.checked;
    });
    document.getElementById("show-structure").addEventListener("change", (event) => {
      structurePoints.visible = event.target.checked;
    });
    document.getElementById("show-candidate-hu").addEventListener("change", (event) => {
      candidateHuPoints.visible = event.target.checked;
    });
    document.getElementById("candidate-hu-min").addEventListener("input", updateCandidateHuDisplay);
    document.getElementById("candidate-hu-max").addEventListener("input", updateCandidateHuDisplay);
    document.getElementById("show-grid").addEventListener("change", (event) => { grid.visible = event.target.checked; });
    document.getElementById("show-axes").addEventListener("change", (event) => { axes.visible = event.target.checked; });
    document.getElementById("auto-rotate").addEventListener("change", (event) => { autoRotate = event.target.checked; });
    document.getElementById("reset-view").addEventListener("click", fitCamera);

    function resize() {
      const width = viewport.clientWidth;
      const height = viewport.clientHeight;
      camera.aspect = width / Math.max(height, 1);
      camera.updateProjectionMatrix();
      renderer.setSize(width, height, false);
      controls.handleResize();
    }
    window.addEventListener("resize", resize);
    resize();

    function animate() {
      requestAnimationFrame(animate);
      if (autoRotate) model.rotation.y += 0.003;
      controls.update();
      renderer.render(scene, camera);
    }
    animate();
  </script>
</body>
</html>
"""


def _read_json(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def _track_center(tree: dict[str, Any], volume_index: dict[str, Any]) -> tuple[float, float, float]:
    spacing_z, spacing_y, spacing_x = [float(value) for value in volume_index["spacing_zyx_mm"]]
    raw_positions = [
        (
            float(point["x_px"]) * spacing_x,
            float(point["series_index"]) * spacing_z,
            -float(point["y_px"]) * spacing_y,
        )
        for hypothesis in tree.get("hypotheses", [])
        for point in hypothesis.get("points", [])
    ]
    if not raw_positions:
        raise ValueError("candidate_tree.json contains no hypothesis points")
    return tuple(sum(values[index] for values in raw_positions) / len(raw_positions) for index in range(3))


def _point_records_center(points: list[dict[str, Any]], volume_index: dict[str, Any]) -> tuple[float, float, float]:
    spacing_z, spacing_y, spacing_x = [float(value) for value in volume_index["spacing_zyx_mm"]]
    raw_positions = [
        (
            float(point["x_px"]) * spacing_x,
            float(point["series_index"]) * spacing_z,
            -float(point["y_px"]) * spacing_y,
        )
        for point in points
    ]
    if not raw_positions:
        raise ValueError("four_vessel_candidates.json contains no track points")
    return tuple(sum(values[index] for values in raw_positions) / len(raw_positions) for index in range(3))


def _raw_point_coordinates(point: dict[str, Any], volume_index: dict[str, Any]) -> tuple[float, float, float]:
    spacing_z, spacing_y, spacing_x = [float(value) for value in volume_index["spacing_zyx_mm"]]
    return (
        float(point["x_px"]) * spacing_x,
        float(point["series_index"]) * spacing_z,
        -float(point["y_px"]) * spacing_y,
    )


def _target_junctions(
    four_vessel: dict[str, Any],
    volume_index: dict[str, Any],
) -> dict[str, tuple[tuple[float, float, float], int]]:
    """Use the shared CCA/ICA endpoint as the viewer's branch anchor."""

    tracks = four_vessel.get("tracks", [])
    junctions: dict[str, tuple[tuple[float, float, float], int]] = {}
    for side in {str(track.get("side", "unknown")) for track in tracks}:
        cca = next(
            (
                track
                for track in tracks
                if track.get("side") == side
                and track.get("segment") == "CCA"
                and track.get("role") == "target"
                and track.get("points")
            ),
            None,
        )
        ica = next(
            (
                track
                for track in tracks
                if track.get("side") == side
                and track.get("segment") == "ICA"
                and track.get("role") == "target"
                and track.get("points")
            ),
            None,
        )
        if not cca or not ica:
            continue
        cca_point = cca["points"][-1]
        ica_point = ica["points"][0]
        cca_raw = _raw_point_coordinates(cca_point, volume_index)
        ica_raw = _raw_point_coordinates(ica_point, volume_index)
        junction = tuple((cca_raw[index] + ica_raw[index]) / 2.0 for index in range(3))
        junction_series = round((int(cca_point["series_index"]) + int(ica_point["series_index"])) / 2.0)
        junctions[side] = (junction, junction_series)
    return junctions


def _viewer_four_vessel_tracks(
    four_vessel: dict[str, Any],
    volume_index: dict[str, Any],
) -> tuple[list[dict[str, Any]], list[dict[str, Any]], tuple[float, float, float]]:
    source_tracks = four_vessel.get("tracks", [])
    target_source_points = [
        point
        for track in source_tracks
        if track.get("role") == "target"
        for point in track.get("points", [])
    ]
    source_points = target_source_points or [point for track in source_tracks for point in track.get("points", [])]
    center = _point_records_center(source_points, volume_index)
    junctions = _target_junctions(four_vessel, volume_index)
    side_labels = {
        "image_left": "左侧",
        "image_right": "右侧",
    }
    segment_labels = {
        "CCA": "颈总动脉（CCA）",
        "ICA": "颈内动脉（ICA）",
        "ECA": "颈外动脉（ECA）",
    }
    tracks: list[dict[str, Any]] = []
    for track in four_vessel.get("tracks", []):
        side = str(track.get("side", "unknown"))
        segment = str(track.get("segment", "unknown"))
        role = str(track.get("role", "target"))
        raw_points = [_raw_point_coordinates(point, volume_index) for point in track.get("points", [])]
        points = []
        for point, raw in zip(track.get("points", []), raw_points):
            points.append(
                {
                    "x": round(raw[0] - center[0], 4),
                    "y": round(raw[1] - center[1], 4),
                    "z": round(raw[2] - center[2], 4),
                    "series_index": int(point["series_index"]),
                    "area_px": float(point.get("area_px", 0.0)),
                    "diameter_proxy_mm": float(point.get("diameter_proxy_mm", 0.0)),
                    "mean_hu": float(point.get("mean_hu", 0.0)),
                }
            )
        tracks.append(
            {
                "id": str(track["id"]),
                "side": side,
                "role": role,
                "segment": segment,
                "status": track.get("status", "CANDIDATE_ONLY"),
                "displayName": f"{side_labels.get(side, side)} · {segment_labels.get(segment, segment)}",
                "displayMeta": "候选" if role == "target" else "参考候选",
                "points": points,
            }
        )
    target_tracks = [track for track in tracks if track.get("role") == "target"]
    reference_tracks = [track for track in tracks if track.get("role") == "reference"]
    return target_tracks + reference_tracks, source_points, center


def _viewer_bifurcations(
    four_vessel: dict[str, Any],
    volume_index: dict[str, Any],
    center: tuple[float, float, float],
) -> list[dict[str, Any]]:
    side_labels = {"image_left": "左侧", "image_right": "右侧"}
    junctions = _target_junctions(four_vessel, volume_index)
    bifurcations: list[dict[str, Any]] = []
    for side, (raw, series_index) in sorted(junctions.items()):
        if raw is None:
            continue
        bifurcations.append(
            {
                "id": f"{side}_bifurcation_candidate",
                "label": f"{side_labels.get(side, side)}分叉",
                "status": "CANDIDATE_ONLY",
                "series_index": int(series_index),
                "x": round(raw[0] - center[0], 4),
                "y": round(raw[1] - center[1], 4),
                "z": round(raw[2] - center[2], 4),
                "anchor": "shared CCA/ICA endpoint",
            }
        )
    return bifurcations


def _viewer_network(
    network: dict[str, Any] | None,
    volume_index: dict[str, Any],
    center: tuple[float, float, float],
) -> dict[str, Any]:
    """Convert the review network from voxel coordinates to viewer millimetres."""

    if not network:
        return {"label": "其他动脉候选", "status": "NOT_EVALUABLE", "componentCount": 0, "nodeCount": 0, "edgeCount": 0, "nodes": [], "edges": []}
    nodes: list[dict[str, Any]] = []
    by_id: dict[str, dict[str, Any]] = {}
    for source in network.get("nodes", []):
        raw = _raw_point_coordinates(source, volume_index)
        node = {
            "id": str(source["node_id"]),
            "x": round(raw[0] - center[0], 4),
            "y": round(raw[1] - center[1], 4),
            "z": round(raw[2] - center[2], 4),
            "series_index": int(source["series_index"]),
            "hu": float(source.get("mean_hu", 0.0)),
        }
        nodes.append(node)
        by_id[node["id"]] = node
    edges: list[dict[str, Any]] = []
    for source in network.get("edges", []):
        first = by_id.get(str(source["source"]))
        second = by_id.get(str(source["target"]))
        if first is None or second is None:
            continue
        edges.append(
            {
                "start": [first["x"], first["y"], first["z"]],
                "end": [second["x"], second["y"], second["z"]],
                "gap_steps": int(source.get("gap_steps", 1)),
            }
        )
    return {
        "label": "其他动脉候选",
        "version": network.get("version", "candidate_network_v1"),
        "status": network.get("status", "NOT_EVALUABLE"),
        "componentCount": int(network.get("component_count", 0)),
        "nodeCount": len(nodes),
        "edgeCount": len(edges),
        "zRange": network.get("z_range", [None, None]),
        "nodes": nodes,
        "edges": edges,
    }


def _viewer_tracks(tree: dict[str, Any], volume_index: dict[str, Any]) -> list[dict[str, Any]]:
    spacing_z, spacing_y, spacing_x = [float(value) for value in volume_index["spacing_zyx_mm"]]
    all_points = [point for hypothesis in tree.get("hypotheses", []) for point in hypothesis.get("points", [])]
    if not all_points:
        raise ValueError("candidate_tree.json contains no hypothesis points")

    center = _track_center(tree, volume_index)

    tracks: list[dict[str, Any]] = []
    alternative_counts: dict[str, int] = {}
    for hypothesis in tree.get("hypotheses", []):
        side = hypothesis.get("side", "unknown")
        role = hypothesis.get("track_role", "alternative")
        side_label = {
            "image_left": "左侧",
            "image_right": "右侧",
        }.get(side, "未标定侧")
        if role == "primary":
            role_label = "优先候选"
            role_index = 1
        else:
            alternative_counts[side] = alternative_counts.get(side, 0) + 1
            role_label = "备选候选"
            role_index = alternative_counts[side]
        display_name = f"{side_label} · {role_label} {role_index:02d}"
        display_meta = f"{side_label} / {role_label}"
        points = []
        for point in hypothesis.get("points", []):
            raw = (
                float(point["x_px"]) * spacing_x,
                float(point["series_index"]) * spacing_z,
                -float(point["y_px"]) * spacing_y,
            )
            points.append(
                {
                    "x": round(raw[0] - center[0], 4),
                    "y": round(raw[1] - center[1], 4),
                    "z": round(raw[2] - center[2], 4),
                    "series_index": int(point["series_index"]),
                    "area_px": float(point.get("area_px", 0.0)),
                    "score": float(point.get("score", 0.0)),
                }
            )
        tracks.append(
            {
                "id": hypothesis["hypothesis_id"],
                "side": side,
                "role": role,
                "status": hypothesis.get("status", "CANDIDATE_ONLY"),
                "displayName": display_name,
                "displayMeta": display_meta,
                "points": points,
            }
        )
    return tracks


def _viewer_background(
    result_dir: Path,
    tree: dict[str, Any],
    volume_index: dict[str, Any],
    max_points: int = 60000,
    point_records: list[dict[str, Any]] | None = None,
    center: tuple[float, float, float] | None = None,
    candidate_mask_path: Path | None = None,
) -> dict[str, Any]:
    """Create a deterministic full-scan context layer plus a local candidate layer."""
    volume = np.load(result_dir / "01_volume" / "volume.npz", allow_pickle=False)["volume"]
    mask_path = candidate_mask_path or (result_dir / "02_candidates" / "candidate_mask.npz")
    mask = np.load(mask_path, allow_pickle=False)["mask"].astype(bool)
    spacing_z, spacing_y, spacing_x = [float(value) for value in volume_index["spacing_zyx_mm"]]
    points = point_records or [point for hypothesis in tree.get("hypotheses", []) for point in hypothesis.get("points", [])]
    z_values = np.asarray([float(point["series_index"]) for point in points])
    y_values = np.asarray([float(point["y_px"]) for point in points])
    x_values = np.asarray([float(point["x_px"]) for point in points])
    padding_z, padding_y, padding_x = 16, 18, 18
    z0 = max(0, int(np.floor(z_values.min())) - padding_z)
    z1 = min(volume.shape[0], int(np.ceil(z_values.max())) + padding_z + 1)
    y0 = max(0, int(np.floor(y_values.min())) - padding_y)
    y1 = min(volume.shape[1], int(np.ceil(y_values.max())) + padding_y + 1)
    x0 = max(0, int(np.floor(x_values.min())) - padding_x)
    x1 = min(volume.shape[2], int(np.ceil(x_values.max())) + padding_x + 1)

    # The body layer covers the complete reconstructed scan; candidate HU remains local.
    structure_stride_z, structure_stride_y, structure_stride_x = 6, 4, 4
    structure_volume = volume[::structure_stride_z, ::structure_stride_y, ::structure_stride_x]
    structure_mask = mask[::structure_stride_z, ::structure_stride_y, ::structure_stride_x]
    selected_structure = (structure_volume >= -500) & ~structure_mask

    candidate_stride_z, candidate_stride_y, candidate_stride_x = 3, 3, 3
    sampled_volume = volume[z0:z1:candidate_stride_z, y0:y1:candidate_stride_y, x0:x1:candidate_stride_x]
    sampled_mask = mask[z0:z1:candidate_stride_z, y0:y1:candidate_stride_y, x0:x1:candidate_stride_x]
    selected_candidate = sampled_mask & (sampled_volume >= 250) & (sampled_volume <= 1200)

    def capped_indices(selected: np.ndarray, cap: int) -> np.ndarray:
        indices = np.argwhere(selected)
        if len(indices) > cap:
            selection = np.linspace(0, len(indices) - 1, cap, dtype=np.int64)
            indices = indices[selection]
        return indices

    candidate_indices = capped_indices(selected_candidate, int(max_points * 0.2))
    structure_indices = capped_indices(selected_structure, max_points - len(candidate_indices))
    center = center or _track_center(tree, volume_index)

    def to_viewer_points(
        indices: np.ndarray,
        origin: tuple[int, int, int],
        stride: tuple[int, int, int],
        hu_values: np.ndarray | None = None,
    ) -> list[dict[str, float | int]]:
        viewer_points = []
        for local_z, local_y, local_x in indices:
            z_index = origin[0] + int(local_z) * stride[0]
            y_index = origin[1] + int(local_y) * stride[1]
            x_index = origin[2] + int(local_x) * stride[2]
            point = {
                "x": round(x_index * spacing_x - center[0], 4),
                "y": round(z_index * spacing_z - center[1], 4),
                "z": round(-y_index * spacing_y - center[2], 4),
            }
            if hu_values is not None:
                point["hu"] = int(hu_values[int(local_z), int(local_y), int(local_x)])
            viewer_points.append(point)
        return viewer_points

    return {
        "points": to_viewer_points(
            structure_indices,
            (0, 0, 0),
            (structure_stride_z, structure_stride_y, structure_stride_x),
            structure_volume,
        ),
        "bones": [],
        "candidates": to_viewer_points(
            candidate_indices,
            (z0, y0, x0),
            (candidate_stride_z, candidate_stride_y, candidate_stride_x),
            sampled_volume,
        ),
        "source": f"volume.npz full-scan structure sample and candidate mask {mask_path.name}",
        "structureThresholdHu": -500,
        "displayHuRange": [0, 2000],
        "candidateHuRange": [250, 1200],
        "structureSamplingStride": [structure_stride_z, structure_stride_y, structure_stride_x],
        "candidateSamplingStride": [candidate_stride_z, candidate_stride_y, candidate_stride_x],
        "scanShapeZyx": [int(value) for value in volume.shape],
        "scanSpanMm": [
            round(volume.shape[0] * spacing_z, 2),
            round(volume.shape[1] * spacing_y, 2),
            round(volume.shape[2] * spacing_x, 2),
        ],
        "roiZyx": [z0, z1, y0, y1, x0, x1],
        "sampledBeforeCap": int(selected_candidate.sum() + selected_structure.sum()),
        "structureSampledBeforeCap": int(selected_structure.sum()),
        "candidateSampledBeforeCap": int(selected_candidate.sum()),
    }


def build_payload(result_dir: Path) -> dict[str, Any]:
    result = _read_json(result_dir / "result.json")
    tree = _read_json(result_dir / "03_graph" / "candidate_tree.json")
    volume_index = _read_json(result_dir / "01_volume" / "volume_index.json")
    v3_path = result_dir / "03_graph" / "four_vessel_candidates_v3.json"
    network_path = result_dir / "03_graph" / "arterial_candidate_network_v1.json"
    if not network_path.exists():
        network_path = result_dir / "03_graph" / "candidate_network_v1.json"
    audit_path = result_dir / "03_graph" / "candidate_identity_audit_v1.json"
    identity_audit = _read_json(audit_path) if audit_path.exists() else None
    network = _read_json(network_path) if network_path.exists() else None
    v2_path = result_dir / "03_graph" / "four_vessel_candidates_v2.json"
    four_vessel_path = v3_path if v3_path.exists() else (v2_path if v2_path.exists() else result_dir / "03_graph" / "four_vessel_candidates.json")
    four_vessel = _read_json(four_vessel_path) if four_vessel_path.exists() else None
    if four_vessel:
        tracks, source_points, center = _viewer_four_vessel_tracks(four_vessel, volume_index)
        bifurcations = _viewer_bifurcations(four_vessel, volume_index, center)
        target_count = sum(track.get("role") == "target" for track in four_vessel.get("tracks", []))
        reference_count = sum(track.get("role") == "reference" for track in four_vessel.get("tracks", []))
        candidate_mask_path = result_dir / "03_graph" / "arterial_candidate_network_mask_v1.npz"
        if not candidate_mask_path.exists():
            candidate_mask_path = result_dir / "03_graph" / "candidate_network_mask_v1.npz"
        if not candidate_mask_path.exists():
            candidate_mask_path = result_dir / "03_graph" / "candidate_mask_v3.npz"
        if not candidate_mask_path.exists():
            candidate_mask_path = result_dir / "03_graph" / "candidate_mask_v2.npz"
        if not candidate_mask_path.exists():
            candidate_mask_path = None
        background = _viewer_background(
            result_dir,
            tree,
            volume_index,
            point_records=source_points,
            center=center,
            candidate_mask_path=candidate_mask_path,
        )
        viewer_network = _viewer_network(network, volume_index, center)
        if "bifurcations" in four_vessel:
            fork_values = [
                f"{side[:1].upper()}:{value.get('series_index')}"
                for side, value in sorted(four_vessel.get("bifurcations", {}).items())
            ]
            fork_index = " / ".join(fork_values) if fork_values else "not available"
        else:
            fork_index = str(four_vessel.get("fork_series_index", "not available"))
        return {
            "caseId": result.get("source", {}).get("case_id", result_dir.name),
            "releaseLevel": f"L1.5_four_vessel_candidate_review_{four_vessel.get('version', 'unknown')}",
            "graphType": f"four_vessel_candidate_forest_{four_vessel.get('version', 'unknown')}",
            "anatomyStatus": four_vessel.get("anatomy_status", "CANDIDATE_ONLY"),
            "tracks": tracks,
            "bifurcations": bifurcations,
            "identityAudit": identity_audit,
            "network": viewer_network,
            "fourVessel": {
                "targetSegmentCount": target_count,
                "referenceSegmentCount": reference_count,
                "forkSeriesIndex": fork_index,
                "medicalAnatomyStatus": four_vessel.get("gates", {}).get("medical_anatomy_confirmation", {}).get("status", "NOT_EVALUABLE"),
                "branchEvidence": four_vessel.get("branch_evidence", {}),
            },
            "background": background,
        }
    tracks = _viewer_tracks(tree, volume_index)
    return {
        "caseId": result.get("source", {}).get("case_id", result_dir.name),
        "releaseLevel": result.get("release_level", "unknown"),
        "graphType": tree.get("graph_type", "candidate_forest"),
        "anatomyStatus": tree.get("anatomy_gate_status", "CANDIDATE_ONLY"),
        "tracks": tracks,
        "bifurcations": [],
        "identityAudit": identity_audit,
        "network": _viewer_network(network, volume_index, _track_center(tree, volume_index)),
        "background": _viewer_background(result_dir, tree, volume_index),
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--result-dir", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    result_dir = args.result_dir.resolve()
    output = args.output.resolve()
    payload = json.dumps(build_payload(result_dir), ensure_ascii=False, separators=(",", ":"))
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(HTML_TEMPLATE.replace("__PAYLOAD__", payload), encoding="utf-8")
    print(output)


if __name__ == "__main__":
    main()
