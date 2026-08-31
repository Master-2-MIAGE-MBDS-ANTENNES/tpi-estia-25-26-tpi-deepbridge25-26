"""Build a self-contained, non-diagnostic CCA/ICA identity review page."""

from __future__ import annotations

import argparse
import json
import re
from html import escape
from pathlib import Path
from typing import Any

VERSION = "cca_ica_identity_review_page_v1"
_DELIVERY_CJK_RE = re.compile(r"[\u3400-\u4dbf\u4e00-\u9fff\uf900-\ufaff]+")
_DELIVERY_TRANSLATIONS = {
    "CCA / ICA Side-by-Side Manual review": "CCA / ICA Side-by-Side Manual review",
    "source-bound MPR review package": "source-bound MPR review package",
    "review boundary": "review boundary",
    "This page records manual image review only. It does not confirm CCA, ICA, or ECA and does not produce a formal stenosis percentage. All conclusions must use the original CTA views.": "This page records manual image review only. It does not confirm CCA, ICA, or ECA and does not produce a formal stenosis percentage. All conclusions must use the original CTA views.",
    "Side-specific decision criteria": "Side-specific decision criteria",
    "Confirm that CCA can be traced continuously from the candidate lower anchor to the correct upstream vessel.": "Confirm that CCA can be traced continuously from the candidate lower anchor to the correct upstream vessel.",
    "Confirm true continuity between the CCA endpoint and ICA origin within the original lumen, and locate the bifurcation.": "Confirm true continuity between the CCA endpoint and ICA origin within the original lumen, and locate the bifurcation.",
    "Confirm cranial continuity of ICA across adjacent slices and exclude veins, bone-adjacent high-density structures, and repair patches.": "Confirm cranial continuity of ICA across adjacent slices and exclude veins, bone-adjacent high-density structures, and repair patches.",
    "Confirm that the lumen boundary, minimum-diameter point, and normal reference segment belong to the same confirmed vessel.": "Confirm that the lumen boundary, minimum-diameter point, and normal reference segment belong to the same confirmed vessel.",
    "View the full validation protocol": "View the full validation protocol",
    "View the automatic validation matrix": "View the automatic validation matrix",
    "reviewer ID": "reviewer ID",
    "Enter name or expert ID": "Enter name or expert ID",
    "review time": "review time",
    "review status": "review status",
    "Incomplete": "Incomplete",
    "Confirmed by reviewer": "Confirmed by reviewer",
    "Rejected by reviewer": "Rejected by reviewer",
    "incomplete": "Incomplete",
    "Export manual review JSON": "Export manual review JSON",
    "Import manual review JSON": "Import manual review JSON",
    "Confirm the target is a carotid structure": "Confirm the target is a carotid structure",
    "Confirm the CCA / ICA correspondence": "Confirm the CCA / ICA correspondence",
    "Confirm the lumen boundary and measurement points": "Confirm the lumen boundary and measurement points",
    "Confirm the normal reference segment": "Confirm the normal reference segment",
    "The exported JSON still requires project-validator verification. If either side is failed or unable to determine, formal identity and formal stenosis percentage must remain blocked.": "The exported JSON still requires project-validator verification. If either side is failed or unable to determine, formal identity and formal stenosis percentage must remain blocked.",
    "image left": "Image left",
    "image right": "Image right",
    "Identity is not confirmed by default": "Identity is not confirmed by default",
    "Candidate lower anchor": "Candidate lower anchor",
    "Candidate bifurcation position": "Candidate bifurcation position",
    "Upstream coverage": "Upstream coverage",
    "Candidate track": "Candidate track",
    "Manual name": "Manual name",
    "Enter candidate track ID or not confirmed": "Enter candidate track ID or not confirmed",
    "Record image evidence, anomalies, or the reason for being unable to determine": "Record image evidence, anomalies, or the reason for being unable to determine",
    "Completed; project-validator review is still required": "Completed; project-validator review is still required",
    "Incomplete or insufficient evidence": "Incomplete or insufficient evidence",
    "The file is not manual_anatomy_review_v1": "The file is not manual_anatomy_review_v1",
    "Case ID mismatch": "Case ID mismatch",
    "Unable to import manual review JSON": "Unable to import manual review JSON",
    "Unable to read the manual review JSON file": "Unable to read the manual review JSON file",
    "CCA upstream continuity": "CCA upstream continuity",
    "CCA-to-ICA bifurcation": "CCA-to-ICA bifurcation",
    "ICA cranial continuity": "ICA cranial continuity",
    "Lumen boundary and measurement site": "Lumen boundary and measurement site",
    "review asset integrity: SHA-256 recorded": "review asset integrity: SHA-256 recorded",
    "review asset integrity: no image hash manifest found": "review asset integrity: no image hash manifest found",
    ":": ":",
    ",": ",",
    ".": ".",
    "(": "(",
    ")": ")",
    ",": ",",
    "->": "->",
}


def _translate_delivery_text(value: str) -> str:
    translated = value
    for source, target in sorted(_DELIVERY_TRANSLATIONS.items(), key=lambda item: len(item[0]), reverse=True):
        translated = translated.replace(source, target)
    return _DELIVERY_CJK_RE.sub("review note", translated)


def _read_json(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def _load_payload(result_dir: Path) -> dict[str, Any]:
    review_dir = result_dir / "05_review"
    result = _read_json(result_dir / "result.json")
    manifest = _read_json(review_dir / "cca_ica_mpr_review_v1" / "review_manifest.json")
    template = _read_json(review_dir / "manual_anatomy_review.template.json")
    nodes = {
        str(node.get("side")): node
        for node in manifest.get("nodes", [])
        if isinstance(node, dict) and node.get("side") in {"left", "right"}
    }
    if set(nodes) != {"left", "right"}:
        raise ValueError("MPR manifest must contain left and right nodes")
    return {
        "version": VERSION,
        "case_id": str(result.get("source", {}).get("case_id") or result_dir.name),
        "manifest": {
            "status": manifest.get("status"),
            "nodes": manifest.get("nodes", []),
            "source_grid": manifest.get("source_grid", {}),
            "asset_integrity": manifest.get("asset_integrity", {}),
        },
        "template": template,
        "track_options": {
            side: {
                "CCA": node.get("origin", {}).get("candidate_track", "PENDING_MANUAL_REVIEW"),
                "ICA": node.get("bifurcation", {}).get("child_track", "PENDING_MANUAL_REVIEW"),
            }
            for side, node in nodes.items()
        },
    }


def _render(payload: dict[str, Any]) -> str:
    encoded = json.dumps(payload, ensure_ascii=False, separators=(",", ":"))
    case_id = escape(str(payload["case_id"]))
    return """<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>CCA / ICA Side-by-Side Manual review</title>
<style>
:root { color-scheme: light; --ink:#10252d; --muted:#55717a; --line:#c9d9dd; --warn:#9c5d19; --bg:#f4f8f9; }
* { box-sizing:border-box; }
body { margin:0; color:var(--ink); background:var(--bg); font:14px/1.5 Arial,"Noto Sans",sans-serif; }
main { max-width:1380px; margin:0 auto; padding:22px; }
h1 { margin:0 0 5px; font-size:24px; } h2 { margin:0; font-size:17px; }
.sub,.meta { color:var(--muted); } .notice { margin:14px 0; padding:11px 13px; border-left:4px solid var(--warn); background:#fff8ee; }
.toolbar { display:flex; flex-wrap:wrap; gap:10px; align-items:end; padding:12px; background:#fff; border:1px solid var(--line); }
.toolbar .reviewer { flex:1; min-width:250px; } .field { display:grid; gap:4px; } label { color:var(--muted); font-size:12px; }
input[type=text],select,textarea { width:100%; border:1px solid var(--line); background:#fff; padding:7px; font:inherit; }
textarea { min-height:58px; resize:vertical; } button { padding:8px 13px; border:1px solid #8eb5bb; background:#e9f6f7; cursor:pointer; font:inherit; }
.state { color:var(--warn); font-weight:700; padding-bottom:8px; }
.gates { display:grid; grid-template-columns:repeat(4,minmax(180px,1fr)); gap:8px; margin:13px 0; }
.gate { display:flex; gap:7px; align-items:flex-start; padding:9px; background:#fff; border:1px solid var(--line); }
.gate input { margin-top:4px; accent-color:#087f8c; }
.sides { display:grid; grid-template-columns:repeat(2,minmax(0,1fr)); gap:17px; }
.side { background:#fff; border:1px solid var(--line); padding:13px; min-width:0; }
.side-head { display:flex; justify-content:space-between; margin-bottom:9px; }
.images { display:grid; grid-template-columns:repeat(3,minmax(0,1fr)); gap:6px; }
figure { margin:0; min-width:0; } figure img { display:block; width:100%; border:1px solid var(--line); background:#0a141c; } figcaption { color:var(--muted); font-size:11px; padding-top:3px; }
.fields { display:grid; gap:8px; margin-top:11px; } .row { display:grid; grid-template-columns:repeat(2,minmax(0,1fr)); gap:7px; }
.checklist { display:grid; gap:5px; } .check { display:grid; grid-template-columns:1fr 110px; gap:7px; align-items:center; }
.footer { margin-top:15px; padding:11px; color:var(--muted); background:#fff; border:1px solid var(--line); }
.file-label { display:inline-flex; align-items:center; gap:7px; padding:8px 13px; border:1px solid #8eb5bb; background:#fff; color:var(--ink); cursor:pointer; font-size:14px; }
.file-label input { width:1px; height:1px; opacity:0; position:absolute; }
.review-rules { margin:13px 0; padding:11px 14px; background:#fff; border:1px solid var(--line); }
.review-rules ol { margin:7px 0 7px 20px; padding:0; }
.review-rules li { margin:3px 0; }
.review-rules a { color:#087f8c; margin-right:14px; }
@media (max-width:900px) { .sides,.gates { grid-template-columns:1fr; } .images { grid-template-columns:1fr; } .row { grid-template-columns:1fr; } }
</style>
</head>
<body>
<main>
<h1>CCA / ICA Side-by-Side Manual review</h1>
<div class="sub">case __CASE_ID__  /  source-bound MPR review package</div>
<div class="notice"><strong>review boundary:</strong>This page records manual image review only. It does not confirm CCA, ICA, or ECA and does not produce a formal stenosis percentage. All conclusions must use the original CTA views.</div>
<div id="integrity" class="meta"></div>
<section class="review-rules">
  <strong>Side-specific decision criteria</strong>
  <ol>
    <li>Confirm that CCA can be traced continuously from the candidate lower anchor to the correct upstream vessel.</li>
    <li>Confirm true continuity between the CCA endpoint and ICA origin within the original lumen, and locate the bifurcation.</li>
    <li>Confirm cranial continuity of ICA across adjacent slices and exclude veins, bone-adjacent high-density structures, and repair patches.</li>
    <li>Confirm that the lumen boundary, minimum-diameter point, and normal reference segment belong to the same confirmed vessel.</li>
  </ol>
  <a href="../cca_ica_identity_validation_protocol_v1.md">View the full validation protocol</a>
  <a href="../cca_ica_review_matrix_v1.json">View the automatic validation matrix</a>
</section>
<section class="toolbar">
  <div class="field reviewer"><label for="reviewer">reviewer ID</label><input id="reviewer" type="text" placeholder="Enter name or expert ID"></div>
  <div class="field"><label for="reviewed-at">review time</label><input id="reviewed-at" type="datetime-local"></div>
  <div class="field"><label for="review-status">review status</label><select id="review-status"><option value="INCOMPLETE">Incomplete</option><option value="CONFIRMED">Confirmed by reviewer</option><option value="REJECTED">Rejected by reviewer</option></select></div>
  <span id="state" class="state">incomplete</span><button id="export">Export manual review JSON</button><label class="file-label">Import manual review JSON<input id="import" type="file" accept=".json,application/json"></label>
</section>
<section class="gates">
  <label class="gate"><input type="checkbox" data-gate="confirmed_carotid_anatomy"><span>Confirm the target is a carotid structure</span></label>
  <label class="gate"><input type="checkbox" data-gate="confirmed_cca_ica_labels"><span>Confirm the CCA / ICA correspondence</span></label>
  <label class="gate"><input type="checkbox" data-gate="validated_lumen_boundary"><span>Confirm the lumen boundary and measurement points</span></label>
  <label class="gate"><input type="checkbox" data-gate="validated_normal_reference_segment"><span>Confirm the normal reference segment</span></label>
</section>
<div id="sides" class="sides"></div>
<div class="footer">The exported JSON still requires project-validator verification. If either side is failed or unable to determine, formal identity and formal stenosis percentage must remain blocked.</div>
</main>
<script>
const PACKET = __PAYLOAD__;
const REQUIRED = ["cca_upstream_origin","cca_ica_bifurcation","ica_cranial_continuity","lumen_boundary"];
const SIDE_NAMES = {left:"image left",right:"image right"};
const REVIEW_LABELS = {cca_upstream_origin:"CCA upstream continuity",cca_ica_bifurcation:"CCA-to-ICA bifurcation",ica_cranial_continuity:"ICA cranial continuity",lumen_boundary:"Lumen boundary and measurement site"};
const template = JSON.parse(JSON.stringify(PACKET.template));
const integrityFiles = PACKET.manifest?.asset_integrity?.files || {};
document.getElementById("integrity").textContent = Object.keys(integrityFiles).length
  ? "review asset integrity: SHA-256 recorded " + Object.keys(integrityFiles).length + "  itemsimage files"
  : "review asset integrity: no image hash manifest found";
function make(tag, attrs, text) {
  const node = document.createElement(tag);
  Object.entries(attrs || {}).forEach(([key,value]) => node.setAttribute(key,value));
  if (text !== undefined) node.textContent = text;
  return node;
}
function options(values, selected) {
  const node = make("select");
  values.forEach(value => { const item = make("option",{value:value},value); item.selected = value === selected; node.appendChild(item); });
  return node;
}
function renderSide(side) {
  const node = PACKET.manifest.nodes.find(item => item.side === side);
  const card = make("section",{class:"side"});
  const head = make("div",{class:"side-head"});
  head.appendChild(make("h2",{},SIDE_NAMES[side]+" CCA / ICA candidate"));
  head.appendChild(make("span",{class:"meta"},"Identity is not confirmed by default"));
  card.appendChild(head);
  const images = make("div",{class:"images"});
  [["origin","Candidate lower anchor"],["bifurcation","Candidate bifurcation position"],["upstream_coverage","Upstream coverage"]].forEach(([key,label]) => {
    const figure = make("figure");
    figure.appendChild(make("img",{src:node.images[key],alt:SIDE_NAMES[side]+" "+label}));
    figure.appendChild(make("figcaption",{},label));
    images.appendChild(figure);
  });
  card.appendChild(images);
  const fields = make("div",{class:"fields"});
  const tracks = make("div",{class:"row"});
  ["CCA","ICA"].forEach(vessel => {
    const field = make("div",{class:"field"});
    field.appendChild(make("label",{},vessel+" Candidate track"));
    const value = PACKET.track_options[side][vessel] || "PENDING_MANUAL_REVIEW";
    const select = options([value,"PENDING_MANUAL_REVIEW"],value);
    select.dataset.track = vessel;
    field.appendChild(select); tracks.appendChild(field);
  });
  fields.appendChild(tracks);
  const labels = make("div",{class:"row"});
  ["CCA","ICA","ECA"].forEach(vessel => {
    const field = make("div",{class:"field"});
    field.appendChild(make("label",{},vessel+" Manual name"));
    const input = make("input",{type:"text",placeholder:"Enter candidate track ID or not confirmed"});
    input.dataset.label = vessel;
    field.appendChild(input); labels.appendChild(field);
  });
  fields.appendChild(labels);
  const checklist = make("div",{class:"checklist"});
  REQUIRED.forEach(key => {
    const row = make("div",{class:"check"});
    row.appendChild(make("span",{},REVIEW_LABELS[key]));
    const select = options(["UNABLE","PASS","FAIL"],"UNABLE");
    select.dataset.review = key; row.appendChild(select); checklist.appendChild(row);
  });
  fields.appendChild(checklist);
  const notes = make("textarea",{placeholder:"Record image evidence, anomalies, or the reason for being unable to determine"});
  notes.dataset.notes = "true"; fields.appendChild(notes);
  card.appendChild(fields); return card;
}
["left","right"].forEach(side => document.getElementById("sides").appendChild(renderSide(side)));
function sideCard(side) {
  return Array.from(document.querySelectorAll(".side")).find(card => card.querySelector("h2").textContent.indexOf(SIDE_NAMES[side]) === 0);
}
function collectReview() {
  const review = JSON.parse(JSON.stringify(template));
  review.reviewer_ref = document.getElementById("reviewer").value.trim() || "PENDING_MANUAL_REVIEW";
  review.reviewed_at = document.getElementById("reviewed-at").value.trim() || "PENDING_MANUAL_REVIEW";
  review.review_status = document.getElementById("review-status").value;
  document.querySelectorAll("[data-gate]").forEach(input => review[input.dataset.gate] = input.checked);
  ["left","right"].forEach(side => {
    const card = sideCard(side);
    const sideKey = side === "left" ? "image_left" : "image_right";
    const labels = {}; card.querySelectorAll("[data-label]").forEach(input => labels[input.dataset.label] = input.value.trim() || "PENDING_MANUAL_REVIEW");
    const tracks = {}; card.querySelectorAll("[data-track]").forEach(select => tracks[select.dataset.track] = select.value);
    const details = {}; card.querySelectorAll("[data-review]").forEach(select => details[select.dataset.review] = select.value);
    details.notes = card.querySelector("[data-notes]").value;
    review.anatomy_labels[sideKey] = labels; review.selected_tracks[sideKey] = tracks; review.review_details[sideKey] = details;
  });
  return review;
}
function updateState() {
  const review = collectReview();
  const complete = review.review_status === "CONFIRMED" && review.reviewer_ref !== "PENDING_MANUAL_REVIEW" && review.reviewed_at !== "PENDING_MANUAL_REVIEW" &&
    ["confirmed_carotid_anatomy","confirmed_cca_ica_labels","validated_lumen_boundary","validated_normal_reference_segment"].every(key => review[key] === true) &&
    ["image_left","image_right"].every(side => REQUIRED.every(key => review.review_details[side][key] === "PASS"));
  document.getElementById("state").textContent = complete ? "Completed; project-validator review is still required" : "Incomplete or insufficient evidence";
}
function setSelectValue(select, value) {
  if (!value) return;
  if (!Array.from(select.options).some(option => option.value === value)) {
    select.appendChild(make("option",{value:value},value));
  }
  select.value = value;
}
function applyreview(review) {
  if (!review || review.version !== "manual_anatomy_review_v1") throw new Error("The file is not manual_anatomy_review_v1");
  if (review.case_id !== PACKET.case_id) throw new Error("Case ID mismatch:" + review.case_id);
  document.getElementById("reviewer").value = review.reviewer_ref || "";
  document.getElementById("reviewed-at").value = review.reviewed_at && review.reviewed_at !== "PENDING_MANUAL_REVIEW" ? review.reviewed_at : "";
  document.getElementById("review-status").value = review.review_status || "INCOMPLETE";
  document.querySelectorAll("[data-gate]").forEach(input => { input.checked = review[input.dataset.gate] === true; });
  ["left","right"].forEach(side => {
    const card = sideCard(side);
    const sideKey = side === "left" ? "image_left" : "image_right";
    const labels = review.anatomy_labels?.[sideKey] || {};
    const tracks = review.selected_tracks?.[sideKey] || {};
    const details = review.review_details?.[sideKey] || {};
    card.querySelectorAll("[data-label]").forEach(input => { input.value = labels[input.dataset.label] || ""; });
    card.querySelectorAll("[data-track]").forEach(select => setSelectValue(select, tracks[select.dataset.track] || "PENDING_MANUAL_REVIEW"));
    card.querySelectorAll("[data-review]").forEach(select => { select.value = details[select.dataset.review] || "UNABLE"; });
    card.querySelector("[data-notes]").value = details.notes || "";
  });
  updateState();
}
document.querySelectorAll("input,select,textarea").forEach(input => input.addEventListener("input",updateState));
document.querySelectorAll("select").forEach(input => input.addEventListener("change",updateState));
document.getElementById("export").addEventListener("click",() => {
  const blob = new Blob([JSON.stringify(collectReview(),null,2)],{type:"application/json"});
  const url = URL.createObjectURL(blob); const link = make("a",{href:url,download:PACKET.case_id+"_manual_anatomy_review.json"});
  link.click(); URL.revokeObjectURL(url);
});
document.getElementById("import").addEventListener("change", event => {
  const file = event.target.files?.[0];
  if (!file) return;
  const reader = new FileReader();
  reader.onload = () => {
    try { applyreview(JSON.parse(String(reader.result))); }
    catch (error) { window.alert("Unable to import manual review JSON:" + error.message); }
    event.target.value = "";
  };
  reader.onerror = () => { window.alert("Unable to read the manual review JSON file"); event.target.value = ""; };
  reader.readAsText(file, "utf-8");
});
updateState();
</script>
</body>
</html>""".replace("__CASE_ID__", case_id).replace("__PAYLOAD__", encoded)


def build(result_dir: Path, output_file: Path | None = None) -> Path:
    result_dir = result_dir.resolve()
    output_file = (output_file or result_dir / "05_review" / "cca_ica_mpr_review_v1" / "identity_review.html").resolve()
    output_file.parent.mkdir(parents=True, exist_ok=True)
    output_file.write_text(_translate_delivery_text(_render(_load_payload(result_dir))), encoding="utf-8")
    return output_file


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--result-dir", type=Path, required=True)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    print(build(args.result_dir, args.output))


if __name__ == "__main__":
    main()
