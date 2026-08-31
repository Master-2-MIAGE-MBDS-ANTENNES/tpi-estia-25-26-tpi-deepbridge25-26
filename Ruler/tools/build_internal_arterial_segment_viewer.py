"""Build a focused HTML viewer from Slicer-exported lumen VTP surfaces."""

import argparse
import json
import shutil
from pathlib import Path

import vtk


LUMEN_COLOR = "#f3a6c8"

SEGMENTS = (
    ("candidate_aorta.vtp", "aorta / aortic arch"),
    ("candidate_brachiocephalic_trunk.vtp", "brachiocephalic trunk"),
    ("candidate_common_carotid_artery_left.vtp", "image left CCA"),
    ("candidate_internal_carotid_artery_left.vtp", "image left ICA"),
    ("candidate_common_carotid_artery_right.vtp", "image right CCA(RCA candidate review)"),
    ("candidate_internal_carotid_artery_right.vtp", "image right ICA"),
)


def read_surface(path: Path):
    reader = vtk.vtkXMLPolyDataReader()
    reader.SetFileName(str(path))
    reader.Update()
    poly = vtk.vtkPolyData()
    poly.DeepCopy(reader.GetOutput())
    if poly.GetNumberOfPoints() == 0:
        raise RuntimeError(f"Empty VTP surface: {path}")
    return poly


def payload(poly, center):
    points = []
    for i in range(poly.GetNumberOfPoints()):
        x, y, z = poly.GetPoint(i)
        points.extend([round(x - center[0], 3), round(y - center[1], 3), round(z - center[2], 3)])
    triangles = []
    cells = poly.GetPolys()
    cells.InitTraversal()
    ids = vtk.vtkIdList()
    while cells.GetNextCell(ids):
        if ids.GetNumberOfIds() < 3:
            continue
        for j in range(1, ids.GetNumberOfIds() - 1):
            triangles.extend([ids.GetId(0), ids.GetId(j), ids.GetId(j + 1)])
    return {"points": points, "triangles": triangles}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--surface-dir", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    models = []
    all_points = []
    for filename, label in SEGMENTS:
        poly = read_surface(args.surface_dir / filename)
        for i in range(poly.GetNumberOfPoints()):
            all_points.append(poly.GetPoint(i))
        models.append({"filename": filename, "label": label, "color": LUMEN_COLOR, "poly": poly})
    center = tuple(sum(p[i] for p in all_points) / len(all_points) for i in range(3))
    model_payload = [{"label": m["label"], "color": m["color"], "geometry": payload(m["poly"], center)} for m in models]
    data = json.dumps({"center": center, "models": model_payload}, ensure_ascii=False, separators=(",", ":"))
    html = f'''<!doctype html>
<html lang="zh-CN"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>continuousreview  /  0350623919</title>
<style>html,body{{margin:0;height:100%;background:#07131d;color:#e9f2f7;font-family:Segoe UI,Microsoft YaHei,sans-serif}}.app{{display:grid;grid-template-columns:300px 1fr;height:100%}}aside{{padding:24px;background:#0c202c;border-right:1px solid #244452}}h1{{font-size:21px;margin:0 0 6px}}p{{color:#9cb5bf;font-size:13px;line-height:1.6}}.card{{padding:12px;margin:18px 0;background:#102b38;border:1px solid #285364;border-radius:10px}}label{{display:block;margin:12px 0;font-size:14px}}input{{accent-color:#62d7ff;margin-right:8px}}main{{position:relative;overflow:hidden}}#scene{{width:100%;height:100%}}.status{{position:absolute;left:20px;top:18px;padding:10px 12px;background:#0d222dce;border:1px solid #2a5260;border-radius:8px;font-size:13px;color:#cde7ef}}.note{{font-size:12px;color:#8fa8b2}}</style>
</head><body><div class="app"><aside><h1>continuousreview</h1><p>case 0350623919  /  Slicer lumensurface</p><div class="card"><strong>Showreview</strong><label><input type="checkbox" data-index="0" checked>aorta / aortic arch</label><label><input type="checkbox" data-index="1" checked>brachiocephalic trunk</label><label><input type="checkbox" data-index="2" checked>image left CCA</label><label><input type="checkbox" data-index="3" checked>image left ICA</label><label><input type="checkbox" data-index="4" checked>image right CCA(RCA candidate review)</label><label><input type="checkbox" data-index="5" checked>image right ICA</label></div><p class="note">reviewShowaorta/aortic arch -> brachiocephalic trunk -> CCA -> ICA reviewcasereviewlumencandidate review,hassurfacereview.</p><p class="note">ECA current reviewhasreviewcase CTA validationreviewlumensurface,orreviewmodel.</p><p class="note">review Slicer Exportreview segmentation surface,not HTML review.</p></aside><main><div id="scene"></div><div class="status" id="status">Loading review...</div></main></div>
<script src="three.min.js"></script><script src="TrackballControls.js"></script><script>
const DATA={data};const root=document.getElementById('scene');const status=document.getElementById('status');
const scene=new THREE.Scene();scene.background=new THREE.Color(0x07131d);const camera=new THREE.PerspectiveCamera(42,1,0.1,10000);camera.position.set(0,-180,240);
const renderer=new THREE.WebGLRenderer({{antialias:true}});renderer.setPixelRatio(Math.min(devicePixelRatio,2));root.appendChild(renderer.domElement);const controls=new THREE.TrackballControls(camera,renderer.domElement);controls.rotateSpeed=2.0;controls.zoomSpeed=1.2;
scene.add(new THREE.AmbientLight(0x9cc8d8,1.5));const key=new THREE.DirectionalLight(0xffffff,2.2);key.position.set(120,-80,260);scene.add(key);const group=new THREE.Group();scene.add(group);
const objects=[];DATA.models.forEach((model,index)=>{{const g=model.geometry;const geo=new THREE.BufferGeometry();geo.setAttribute('position',new THREE.Float32BufferAttribute(g.points,3));geo.setIndex(g.triangles);geo.computeVertexNormals();const mat=new THREE.MeshStandardMaterial({{color:model.color,roughness:.34,metalness:.05,transparent:true,opacity:.92,side:THREE.DoubleSide}});const mesh=new THREE.Mesh(geo,mat);mesh.userData.index=index;group.add(mesh);objects.push(mesh);}});
const box=new THREE.Box3().setFromObject(group);const size=box.getSize(new THREE.Vector3()).length();const center=box.getCenter(new THREE.Vector3());group.position.sub(center);camera.near=size/1000;camera.far=size*10;camera.position.set(0,-size*.55,size*.85);controls.target.set(0,0,0);controls.update();
function resize(){{const w=root.clientWidth,h=root.clientHeight;renderer.setSize(w,h);camera.aspect=w/h;camera.updateProjectionMatrix();}}window.addEventListener('resize',resize);resize();document.querySelectorAll('input[data-index]').forEach(input=>input.addEventListener('change',e=>{{objects[Number(e.target.dataset.index)].visible=e.target.checked;}}));status.textContent='reviewLoaded  /  6  itemscontinuousreview  /  ECA review';function animate(){{requestAnimationFrame(animate);controls.update();renderer.render(scene,camera);}}animate();
</script></body></html>'''
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(html, encoding="utf-8")
    asset_root = args.output.parent.parent / "05_review"
    for asset in ("three.min.js", "TrackballControls.js"):
        source = asset_root / asset
        if source.exists():
            shutil.copy2(source, args.output.parent / asset)
    print(json.dumps({"output": str(args.output), "segments": [m[1] for m in SEGMENTS], "eca": "not_available"}, ensure_ascii=False))


if __name__ == "__main__":
    main()
