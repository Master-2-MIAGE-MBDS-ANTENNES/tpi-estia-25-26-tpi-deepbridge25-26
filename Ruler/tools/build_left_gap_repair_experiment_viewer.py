"""Build a standalone comparison viewer for the left CCA-ICA gap experiment."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np

from build_three_route_comparison_viewer import (
    cropped_surface_payload,
    patient_point,
    read_json,
    viewer_point,
)


def vmtk_surface_payload(model: dict, center: tuple[float, float, float]) -> dict:
    points = model.get("surface", {}).get("points", [])
    converted = []
    for index in range(0, len(points), 3):
        converted.extend(viewer_point(tuple(float(value) for value in points[index:index + 3]), center))
    return {"points": [round(float(value), 5) for value in converted], "triangles": model.get("surface", {}).get("triangles", [])}


def html_payload(data: dict) -> str:
    encoded = json.dumps(data, ensure_ascii=False, separators=(",", ":"))
    return f'''<!doctype html>
<html lang="zh-CN">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>image left CCA->ICA pointsrepairreviewexperiment</title>
  <style>
    :root {{ color-scheme:light; --ink:#18242b; --muted:#66757c; --line:#dbe4e7; }}
    * {{ box-sizing:border-box; }} body {{ margin:0; color:var(--ink); background:#eef3f4; font:14px/1.45 "Microsoft YaHei","Noto Sans SC",sans-serif; }}
    .app {{ min-height:100vh; display:grid; grid-template-columns:340px 1fr; }} aside {{ padding:22px; background:#fff; border-right:1px solid var(--line); overflow:auto; }}
    main {{ min-width:0; background:#09131a; }} h1 {{ font-size:21px; margin:0 0 8px; }} h2 {{ font-size:15px; margin:22px 0 8px; }} p {{ color:var(--muted); margin:7px 0; }}
    .card {{ padding:12px; margin:10px 0; border-left:4px solid var(--color); background:#f7fafb; }} .row {{ display:flex; gap:8px; align-items:center; margin:9px 0; }}
    button {{ padding:8px 10px; border:1px solid #b8c7cf; background:#fff; cursor:pointer; font:inherit; }} button:hover {{ border-color:#087f8c; }}
    #viewport {{ width:100%; height:100vh; min-height:680px; position:relative; }} canvas {{ display:block; width:100%; height:100%; }}
    .note {{ padding:10px; margin-top:12px; border:1px solid #f1d7a5; background:#fff8e8; color:#784c13; }} .status {{ margin-top:12px; color:#b9e5ea; }}
  </style>
</head>
<body>
  <div class="app">
    <aside>
      <h1>image left CCA->ICA pointsrepairreview</h1>
      <p>onlyreviewcase 0350623919 reviewimage leftreview 23.727 mm review.resultcandidate,notmedical confirmation.</p>
      <h2>candidate review</h2>
      <label class="card" style="--color:#42d3ff"><input id="cta-toggle" type="checkbox" checked> CTA/HU localcandidate</label>
      <label class="card" style="--color:#ff9f68"><input id="vmtk-toggle" type="checkbox" checked> VMTK vesselness candidate</label>
      <div class="row"><button id="reset">Resetreview</button><button id="both">reviewShow</button></div>
      <h2>reviewgate</h2>
      <div id="metrics"></div>
      <div class="note">ifreviewfailedgate,manualreview,cannotreviewModelmodel.</div>
      <p class="status" id="status">Loadingcandidate...</p>
    </aside>
    <main><div id="viewport"></div></main>
  </div>
  <script src="three.min.js"></script>
  <script src="TrackballControls.js"></script>
  <script>
    const DATA = {encoded};
    const viewport = document.getElementById('viewport');
    const scene = new THREE.Scene(); scene.background = new THREE.Color(0x09131a);
    const camera = new THREE.PerspectiveCamera(42, 1, 0.1, 5000);
    const renderer = new THREE.WebGLRenderer({{antialias:true,powerPreference:'high-performance'}}); renderer.setPixelRatio(Math.min(devicePixelRatio || 1,2)); viewport.appendChild(renderer.domElement);
    const controls = new THREE.TrackballControls(camera, renderer.domElement); controls.rotateSpeed=2.2; controls.zoomSpeed=1.1; controls.panSpeed=.55;
    const root = new THREE.Group(); scene.add(root); const objects = {{}};
    scene.add(new THREE.HemisphereLight(0xb9e5ea,0x16212b,1.7)); const key=new THREE.DirectionalLight(0xffffff,1.5); key.position.set(160,220,240); scene.add(key);
    function surfaceObject(surface,color,opacity) {{ const geometry=new THREE.BufferGeometry(); geometry.setAttribute('position',new THREE.Float32BufferAttribute(surface.points,3)); geometry.setIndex(surface.triangles); geometry.computeVertexNormals(); const mesh=new THREE.Mesh(geometry,new THREE.MeshStandardMaterial({{color,transparent:true,opacity,roughness:.62,metalness:.01,flatShading:false,side:THREE.DoubleSide}})); root.add(mesh); return mesh; }}
    objects.cta=surfaceObject(DATA.candidates.cta.surface,0x42d3ff,.64); objects.vmtk=surfaceObject(DATA.candidates.vmtk.surface,0xff9f68,.52);
    function setVisible(id,value) {{ objects[id].visible=value; }}
    document.getElementById('cta-toggle').addEventListener('change',e=>setVisible('cta',e.target.checked)); document.getElementById('vmtk-toggle').addEventListener('change',e=>setVisible('vmtk',e.target.checked));
    document.getElementById('both').addEventListener('click',()=>{{ for(const id of ['cta','vmtk']) {{ objects[id].visible=true; document.getElementById(id+'-toggle').checked=true; }} }});
    function reset() {{ const box=new THREE.Box3().setFromObject(root); const size=box.getSize(new THREE.Vector3()); const center=box.getCenter(new THREE.Vector3()); const radius=Math.max(size.x,size.y,size.z)*.65; camera.position.set(center.x,center.y+radius*.2,center.z+radius*2.2); camera.lookAt(center); controls.target.copy(center); controls.update(); }}
    document.getElementById('reset').addEventListener('click',reset); reset();
    function resize() {{ const box=viewport.getBoundingClientRect(); renderer.setSize(Math.max(1,box.width),Math.max(1,box.height),false); camera.aspect=box.width/box.height; camera.updateProjectionMatrix(); controls.handleResize(); }} window.addEventListener('resize',resize); resize();
    const metric = DATA.metrics; document.getElementById('metrics').innerHTML = `<div class="card" style="--color:#42d3ff"><b>CTA/HU:${{metric.cta.status}}</b><br>enhanced HU ratio:${{metric.cta.enhancedHuFraction}}<br>centerline reviewcoverage:${{metric.cta.centerlineCorridorFraction}}<br>review:${{metric.cta.detourRatio}}</div><div class="card" style="--color:#ff9f68"><b>VMTK:${{metric.vmtk.status}}</b><br>Frangi review:${{metric.vmtk.keptVoxels}}<br>VMTK surfacepoints:${{metric.vmtk.surfacePoints}}<br>VMTK Centerlinespoints:${{metric.vmtk.centerlinePoints}}</div>`;
    document.getElementById('status').textContent='reviewlocal candidateLoaded;Please review,isreviewgate.';
    function animate() {{ requestAnimationFrame(animate); controls.update(); renderer.render(scene,camera); }} animate();
  </script>
</body>
</html>'''


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--result-dir", type=Path, required=True)
    parser.add_argument("--experiment-dir", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    result_dir = args.result_dir.resolve()
    experiment_dir = args.experiment_dir.resolve()
    output = args.output.resolve()
    volume = np.load(result_dir / "01_volume" / "volume.npz", allow_pickle=False)["volume"]
    index = read_json(result_dir / "01_volume" / "volume_index.json")
    spacing = tuple(float(value) for value in index["spacing_zyx_mm"])
    origin = tuple(float(value) for value in index["patient_coordinate_origin_mm"])
    center = patient_point((volume.shape[0]-1)/2, (volume.shape[1]-1)/2, (volume.shape[2]-1)/2, spacing, origin)
    cta_mask = np.load(experiment_dir / "cta_hu_repair_mask.npz", allow_pickle=False)["mask"].astype(bool)
    cta_surface = cropped_surface_payload(cta_mask, spacing, origin, center)
    vmtk_model = read_json(experiment_dir / "vmtk" / "mature_model.json")
    cta_manifest = read_json(experiment_dir / "cta_hu_repair_manifest.json")
    vmtk_manifest = read_json(experiment_dir / "vmtk" / "mature_model_manifest.json")
    payload = {
        "caseId": result_dir.name,
        "candidates": {"cta": {"surface": cta_surface}, "vmtk": {"surface": vmtk_surface_payload(vmtk_model, center)}},
        "metrics": {
            "cta": {**cta_manifest},
            "vmtk": {"status": vmtk_manifest["status"], "keptVoxels": vmtk_manifest["mask"]["kept_voxels"], "surfacePoints": vmtk_manifest["surface"]["render_points"], "centerlinePoints": vmtk_manifest["centerlines"].get("point_count", 0)},
        },
    }
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(html_payload(payload), encoding="utf-8")
    print(json.dumps({"output": str(output), "ctaPoints": len(cta_surface["points"])//3, "vmtkPoints": len(payload["candidates"]["vmtk"]["surface"]["points"])//3}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
