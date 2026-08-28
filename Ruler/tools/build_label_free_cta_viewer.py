"""Build a standalone viewer for the label-free Slicer CTA surface."""

import argparse
import json
import shutil
from pathlib import Path

import vtk


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--surface", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    reader = vtk.vtkXMLPolyDataReader()
    reader.SetFileName(str(args.surface))
    reader.Update()
    poly = reader.GetOutput()
    if poly.GetNumberOfPoints() == 0:
        raise RuntimeError("Empty Slicer label-free surface")
    # Keep the source VTP lossless; only the browser payload is decimated for
    # interactive viewing so the HTML remains usable.
    decimator = vtk.vtkQuadricDecimation()
    decimator.SetInputData(poly)
    # The source surface remains lossless; this browser copy keeps roughly
    # 5% of the triangles to avoid a long parse and GPU upload on open.
    decimator.SetTargetReduction(0.95)
    decimator.Update()
    poly = decimator.GetOutput()
    points = []
    raw_points = [poly.GetPoint(i) for i in range(poly.GetNumberOfPoints())]
    center = tuple(sum(point[i] for point in raw_points) / len(raw_points) for i in range(3))
    for point in raw_points:
        points.extend(round(point[i] - center[i], 2) for i in range(3))
    triangles = []
    cells = poly.GetPolys()
    cells.InitTraversal()
    ids = vtk.vtkIdList()
    while cells.GetNextCell(ids):
        for index in range(1, ids.GetNumberOfIds() - 1):
            triangles.extend((ids.GetId(0), ids.GetId(index), ids.GetId(index + 1)))
    data = json.dumps({"center": center, "points": points, "triangles": triangles}, ensure_ascii=False, separators=(",", ":"))
    html = f'''<!doctype html>
<html lang="zh-CN"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>native CTA nonelabellumencandidate  /  0350623919</title>
<style>html,body{{margin:0;height:100%;background:#07131d;color:#e9f2f7;font-family:Segoe UI,Microsoft YaHei,sans-serif}}.app{{display:grid;grid-template-columns:320px 1fr;height:100%}}aside{{padding:24px;background:#0c202c;border-right:1px solid #244452}}h1{{font-size:20px;margin:0 0 8px}}p{{color:#a8bec5;font-size:13px;line-height:1.7}}.badge{{display:inline-block;padding:4px 7px;border:1px solid #4f9ab0;border-radius:6px;color:#b9efff;font-size:12px}}main{{position:relative;overflow:hidden}}#scene{{width:100%;height:100%}}.status{{position:absolute;left:20px;top:18px;padding:10px 12px;background:#0d222dce;border:1px solid #2a5260;border-radius:8px;font-size:13px;color:#cde7ef}}</style>
</head><body><div class="app"><aside><h1>native CTA nonelabellumencandidate</h1><p>case 0350623919  /  onlynative CTA reviewgenerated</p><p><span class="badge">TotalSegmentator review</span></p><p>CurrentShowisnative CTA review HU 150–650 reviewsurface,reviewpassedCandidate review.review CCA,ICA or ECA identity,labelmodel.</p><p>reviewvalidation“islabel”.review CCA/ICA/ECA,review itemsnonelabelsurfacemanualorreviewreview.</p></aside><main><div id="scene"></div><div id="status" class="status">Loadingnative CTA nonelabelsurface...</div></main></div>
<script src="three.min.js"></script><script src="TrackballControls.js"></script><script>
const DATA={data};const root=document.getElementById('scene');const status=document.getElementById('status');const scene=new THREE.Scene();scene.background=new THREE.Color(0x07131d);const camera=new THREE.PerspectiveCamera(42,1,0.1,10000);const renderer=new THREE.WebGLRenderer({{antialias:true}});renderer.setPixelRatio(Math.min(devicePixelRatio,2));root.appendChild(renderer.domElement);const controls=new THREE.TrackballControls(camera,renderer.domElement);controls.rotateSpeed=2;controls.zoomSpeed=1.2;scene.add(new THREE.AmbientLight(0xa9d7e4,1.6));const light=new THREE.DirectionalLight(0xffffff,2.3);light.position.set(140,-90,260);scene.add(light);const geometry=new THREE.BufferGeometry();geometry.setAttribute('position',new THREE.Float32BufferAttribute(DATA.points,3));geometry.setIndex(DATA.triangles);geometry.computeVertexNormals();const mesh=new THREE.Mesh(geometry,new THREE.MeshStandardMaterial({{color:0x596168,roughness:.3,metalness:.03,transparent:true,opacity:.9,side:THREE.DoubleSide}}));scene.add(mesh);const box=new THREE.Box3().setFromObject(mesh);const size=box.getSize(new THREE.Vector3()).length();const center=box.getCenter(new THREE.Vector3());mesh.position.sub(center);camera.near=size/1000;camera.far=size*10;camera.position.set(0,-size*.55,size*.85);controls.target.set(0,0,0);controls.update();function resize(){{const w=root.clientWidth,h=root.clientHeight;renderer.setSize(w,h);camera.aspect=w/h;camera.updateProjectionMatrix();}}window.addEventListener('resize',resize);resize();status.textContent='native CTA nonelabelsurfaceLoaded  /  review  /  review';function animate(){{requestAnimationFrame(animate);controls.update();renderer.render(scene,camera);}}animate();
</script></body></html>'''
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(html, encoding="utf-8")
    asset_root = args.output.parent.parent.parent / "05_review"
    for asset in ("three.min.js", "TrackballControls.js"):
        source = asset_root / asset
        if source.exists():
            shutil.copy2(source, args.output.parent / asset)
    print(json.dumps({"output": str(args.output), "points": poly.GetNumberOfPoints()}, ensure_ascii=False))


if __name__ == "__main__":
    main()
