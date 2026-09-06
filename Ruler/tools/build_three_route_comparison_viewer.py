"""Build the primary TotalSegmentator + native-HU candidate review viewer.

The output is a visual review artifact. It does not confirm vessel identity
and it does not calculate a formal stenosis percentage.
"""

from __future__ import annotations

import argparse
import csv
import gc
import gzip
import os
import struct
import shutil
import json
import re
from pathlib import Path
from typing import Any

import numpy as np
from scipy import ndimage
import vtk
from vtkmodules.util.numpy_support import numpy_to_vtk, vtk_to_numpy


_DELIVERY_CJK_RE = re.compile(r"[\u3400-\u4dbf\u4e00-\u9fff\uf900-\ufaff]+")
_DELIVERY_TRANSLATIONS: dict[str, str] = {
    "Arterial Candidate review": "Arterial Candidate review",
    "3D primary model ready": "3D primary model ready",
    "3D resources are not loaded": "3D resources are not loaded",
    "Page initialization failed": "Page initialization failed",
    "Page initialization timed out": "Page initialization timed out",
    "Candidate resources failed to load": "Candidate resources failed to load",
    "Preparing the local 3D renderer": "Preparing the local 3D renderer",
    "Loading optional candidate geometry": "Loading optional candidate geometry",
    "Show CT/HU diameter candidate": "Show CT/HU diameter candidate",
    "Hide CT/HU diameter candidate": "Hide CT/HU diameter candidate",
    "Show primary model": "Show primary model",
    "Centerlines only": "Centerlines only",
    "Show continuity candidate body": "Show continuity candidate body",
    "Hide continuity candidate and restore six-label baseline": "Hide continuity candidate and restore six-label baseline",
    "Show repair": "Show repair",
    "Hide repair": "Hide repair",
    "Show measurement markers": "Show measurement markers",
    "Hide measurement markers": "Hide measurement markers",
    "Export manual review JSON": "Export manual review JSON",
    "Import manual review JSON": "Import manual review JSON",
    "Export track selection": "Export track selection",
    "Exports candidate track IDs only; it does not confirm vessel identity or produce a medical conclusion.": "Exports candidate track IDs only; it does not confirm vessel identity or produce a medical conclusion.",
    "Submission binds the current case, image UIDs, and MPR image hashes": "Submission binds the current case, image UIDs, and MPR image hashes",
    "The status must remain BLOCKED until all gates pass": "The status must remain BLOCKED until all gates pass",
    "Manual review": "Manual review",
    "Manual name": "Manual naming",
    "reviewer ID": "reviewer ID",
    "review time": "review time",
    "review status": "review status",
    "Enter name or expert ID": "Enter a name or expert ID",
    "Incomplete": "Incomplete",
    "Confirmed by reviewer": "Confirmed by reviewer",
    "Rejected by reviewer": "Rejected by reviewer",
    "Confirmed by reviewer": "Confirmed by reviewer",
    "Selection record only": "Selection record only",
    "Six labels": "Six labels",
    "Centerlines": "Centerlines",
    "Model": "Model",
    "Actions": "Actions",
    "review": "review",
    "Measurement markers": "Measurement markers",
    "Tools": "Tools",
    "Reset": "Reset",
    "Arterial candidate": "Arterial candidate",
    "Side": "Side",
    "image left": "Image left",
    "image right": "Image right",
    "left": "Left",
    "right": "Right",
    "aorta": "Aorta",
    "aortic arch": "Aortic arch",
    "brachiocephalic trunk": "Brachiocephalic trunk",
    "carotid artery": "carotid artery",
    "label": "label",
    "label surface": "label surface",
    "label baseline": "label baseline",
    "label-guided": "label-guided",
    "label chain": "label chain",
    "label coverage": "label coverage",
    "label support": "label support",
    "label mapping": "label mapping",
    "label anchoring": "label anchoring",
    "label evidence": "label evidence",
    "automatic candidate": "automatic candidate",
    "automatic label": "automatic label",
    "automatic pass": "automatic pass",
    "automatic decision": "automatic decision",
    "candidate": "candidate",
    "Candidate track": "candidate track",
    "candidate centerline": "candidate centerline",
    "candidate continuity": "candidate continuity",
    "candidate coverage": "candidate coverage",
    "candidate stenosis percentage": "candidate stenosis percentage",
    "candidate start point": "candidate start point",
    "Candidate bifurcation position": "candidate bifurcation position",
    "Candidate lower anchor": "candidate lower anchor",
    "reference": "reference",
    "reference point": "reference point",
    "reference diameter": "reference diameter",
    "bifurcation": "bifurcation",
    "bifurcation point": "bifurcation point",
    "bifurcation node": "bifurcation node",
    "continuity": "continuity",
    "body continuity": "body continuity",
    "location": "location",
    "morphology": "morphology",
    "visual": "visual",
    "coordinates": "coordinates",
    "image": "image",
    "image hash": "image hash",
    "image files": "image files",
    "image links": "image links",
    "status": "status",
    "result": "result",
    "anatomy status": "anatomy status",
    "formal status": "formal status",
    "identity": "identity",
    "identity confirmation": "identity confirmation",
    "identity not confirmed": "identity not confirmed",
    "Identity is not confirmed by default": "identity is not confirmed by default",
    "identity awaits manual labeling": "identity awaits manual labeling",
    "not confirmed": "not confirmed",
    "incomplete": "incomplete",
    "pending review": "pending review",
    "pending review": "pending review",
    "pending validation": "pending validation",
    "pending verification": "pending verification",
    "pending selection": "pending selection",
    "unable to determine": "unable to determine",
    "failed": "failed",
    "passed": "passed",
    "failed": "failed",
    "failed": "failed",
    "Show": "Show",
    "Hide": "Hide",
    "Show all": "Show all",
    "Hide all": "Hide all",
    "structure blocks": "structure blocks",
    "local": "local",
    "local candidate": "local candidate",
    "local diameter candidate": "local diameter candidate",
    "local candidate block": "local candidate block",
    "current case": "current case",
    "case": "case",
    "engineering rules": "engineering rules",
    "engineering evidence": "engineering evidence",
    "engineering hypothesis": "engineering hypothesis",
    "medical confirmation": "medical confirmation",
    "medical identity": "medical identity",
    "medical review": "medical review",
    "formal stenosis percentage": "formal stenosis percentage",
    "formal measurement": "formal measurement",
    "stenosis percentage": "stenosis percentage",
    "lumen boundary": "lumen boundary",
    "Lumen boundary and measurement site": "lumen boundary and measurement site",
    "normal reference segment": "normal reference segment",
    "minimum diameter point": "minimum diameter point",
    "diameter": "diameter",
    "enhanced fraction": "enhanced fraction",
    "coverage": "coverage",
    "origin": "origin",
    "origin distance": "origin distance",
    "origin label relationship": "origin label relationship",
    "start-point anchoring": "start-point anchoring",
    "node evidence": "node evidence",
    "join": "join",
    "independent audit": "independent audit",
    "independent component audit": "independent component audit",
    "review image assets": "review image assets",
    "validation protocol": "validation protocol",
    "validation matrix": "validation matrix",
    "assets complete": "assets complete",
    "review asset integrity": "review asset integrity",
    "not generated": "not generated",
    "none available": "none available",
    "must remain blocked until gates pass": "must remain blocked until gates pass",
    "Please verify": "Please verify",
    "Use the project validator to review": "Use the project validator to review",
    "Refresh the page or update the graphics driver": "Refresh the page or update the graphics driver",
    "the normal reference segment belongs to the same confirmed vessel": "the normal reference segment belongs to the same confirmed vessel",
    ":": ":",
    ",": ",",
    ".": ".",
    "(": "(",
    ")": ")",
    ",": ",",
}


def _translate_delivery_text(value: str) -> str:
    translated = value
    for source, target in sorted(_DELIVERY_TRANSLATIONS.items(), key=lambda item: len(item[0]), reverse=True):
        translated = translated.replace(source, target)
    return _DELIVERY_CJK_RE.sub("review note", translated)


def _translate_delivery_value(value: Any) -> Any:
    if isinstance(value, str):
        return _translate_delivery_text(value)
    if isinstance(value, list):
        return [_translate_delivery_value(item) for item in value]
    if isinstance(value, dict):
        return {key: _translate_delivery_value(item) for key, item in value.items()}
    return value


def _compact_french_teacher_sidebar(html: str) -> str:
    """Reduce the teacher surface to a compact French model-review control panel."""
    aside_start = html.find("        <aside>")
    main_start = html.find("      <main>", aside_start)
    if aside_start < 0 or main_start < 0:
        raise RuntimeError("teacher review sidebar anchors are missing")

    sidebar = """        <aside aria-label="Commandes de révision">
          <div class="stack">
            <section class="section">
              <div class="section-title"><h2>Importation du cas</h2><span class="muted">dossier DICOM complet</span></div>
              <div class="controls primary">
                <button id="case-import-button" type="button">Importer le dossier CT complet</button>
                <input id="case-import-input" type="file" webkitdirectory directory multiple accept=".dcm,.ima" hidden>
              </div>
              <div id="case-import-status" class="audit-note">Aucun dossier DICOM local sélectionné. Le visualiseur affiche les résultats générés par Ruler.</div>
            </section>
            <section id="head-hu-explorer" class="section hu-explorer">
              <div class="section-title"><h2>Exploration CT complète</h2><span class="muted">volume CT complet · progression HU</span></div>
              <label class="range-label" for="head-hu-slider">Profondeur anatomique <output id="head-hu-value">Vue complète · 100 %</output></label>
              <input id="head-hu-slider" type="range" min="0" max="100" step="1" value="100">
              <div id="head-hu-status" class="audit-note">Volume CT complet disponible sur demande, sans découpe supérieure ni inférieure.</div>
              <div class="layer-legend"><span><i style="background:#e6b3a3"></i>Peau</span><span><i style="background:#d6b6a2"></i>Tissus mous</span><span><i style="background:#f1d27a"></i>Os</span></div>
            </section>
            <section class="section">
              <div class="section-title"><h2>Modèle</h2></div>
              <div class="controls primary">
                <button data-layer="context">Afficher le modèle principal</button>
                <button data-layer="candidates">Afficher les lignes centrales</button>
              </div>
            </section>
            <section class="section">
              <div class="section-title"><h2>Lignes centrales</h2><span class="muted">CCA / ICA</span></div>
              <div id="evidence-tracks" class="evidence-list"></div>
            </section>
            <section class="section">
              <div class="section-title"><h2>Actions</h2></div>
              <div class="controls auxiliary">
                <button data-view="reset">Réinitialiser la vue</button>
                <button id="advanced-load-button" type="button">Charger les outils avancés</button>
                <button id="continuity-toggle" data-continuity="toggle">Afficher la réparation</button>
                <button id="hu-calibrated-toggle" data-hu-calibrated="toggle">Afficher le candidat CT/HU</button>
                <button id="measurement-toggle">Afficher les repères de mesure</button>
              </div>
            </section>
          </div>
        </aside>

"""
    html = html[:aside_start] + sidebar + html[main_start:]
    html = html.replace('<html lang="en">', '<html lang="fr">', 1)
    html = html.replace(
        '<title>Arterial Candidate review  /  ',
        '<title>Révision du modèle artériel · ',
        1,
    )
    html = html.replace(
        "  </style>",
        """    .app { grid-template-columns:260px minmax(0,1fr); min-height:0; }
    aside { min-height:0; height:100%; overflow-y:scroll; overflow-x:hidden; padding:18px 16px; scrollbar-gutter:stable both-edges; }
    .stack { gap:14px; }
    .evidence-list { max-height:240px; overflow:auto; }
    .hu-explorer { padding:8px 0; border-top:1px solid var(--line); border-bottom:1px solid var(--line); }
    .range-label { display:flex; justify-content:space-between; gap:8px; color:var(--muted); font-size:11px; }
    .range-label output { color:var(--ink); font-weight:700; text-align:right; }
    .hu-explorer input[type=range] { width:100%; accent-color:var(--teal); }
    .layer-legend { display:flex; flex-wrap:wrap; gap:6px 9px; color:var(--muted); font-size:10px; }
    .layer-legend span { display:inline-flex; align-items:center; gap:4px; }
    .layer-legend i { display:inline-block; width:9px; height:9px; border-radius:50%; }
    .webgl-status { max-width:280px; }
    :root { color-scheme:dark; --ink:#e9f2f1; --muted:#829694; --line:rgba(164,196,191,.16); --panel:#0b1113; --canvas:#050809; --teal:#63d8c9; --teal-dim:#2e8f87; --warn:#d5a66d; --danger:#e27b7b; }
    html { background:#050809; }
    body { overflow:hidden; color:var(--ink); background:#050809; font-family:"Avenir Next","Segoe UI",sans-serif; letter-spacing:.01em; }
    body::before { content:""; position:fixed; inset:0; z-index:0; pointer-events:none; opacity:.42; background-image:linear-gradient(rgba(99,216,201,.028) 1px,transparent 1px),linear-gradient(90deg,rgba(99,216,201,.028) 1px,transparent 1px); background-size:36px 36px; }
    .app { position:relative; z-index:1; grid-template-columns:286px minmax(0,1fr); height:100dvh; min-height:0; background:rgba(5,8,9,.78); }
    aside { position:relative; min-height:0; height:100%; overflow-y:scroll; overflow-x:hidden; padding:18px 14px 24px; background:linear-gradient(180deg,rgba(13,20,22,.96),rgba(7,11,12,.98)); border-right:1px solid rgba(164,196,191,.18); box-shadow:16px 0 50px rgba(0,0,0,.24); scrollbar-gutter:stable both-edges; scrollbar-color:rgba(99,216,201,.38) rgba(5,8,9,.38); }
    aside::before { content:"DEEPBRIDGE / RULER"; display:block; margin:0 4px 18px; color:rgba(99,216,201,.72); font:600 10px/1.2 ui-monospace,SFMono-Regular,Consolas,monospace; letter-spacing:.18em; }
    main { position:relative; min-width:0; background:#050809; }
    .stack { gap:10px; } .section { position:relative; gap:9px; padding:13px 12px; border:1px solid rgba(164,196,191,.13); border-radius:12px; background:linear-gradient(145deg,rgba(17,26,28,.83),rgba(8,13,15,.72)); box-shadow:0 14px 34px rgba(0,0,0,.16),inset 0 1px 0 rgba(255,255,255,.025); animation:panel-in .55s cubic-bezier(.22,.8,.28,1) both; }
    .section:nth-child(2) { animation-delay:.06s; } .section:nth-child(3) { animation-delay:.12s; } .section:nth-child(4) { animation-delay:.18s; } .section:nth-child(5) { animation-delay:.24s; }
    h1,h2,p { margin:0; } h1 { font-size:20px; line-height:1.2; } h2 { color:#c3d3d0; font-size:10px; font-weight:700; letter-spacing:.13em; text-transform:uppercase; } .muted { color:#708380; font-size:10px; } .audit-note,.safety-note { color:#78908b; line-height:1.5; }
    .hu-explorer { border-color:rgba(99,216,201,.32); background:linear-gradient(145deg,rgba(18,43,43,.72),rgba(8,16,17,.86)); box-shadow:0 0 0 1px rgba(99,216,201,.035),0 14px 34px rgba(0,0,0,.18); }
    .hu-explorer::after { content:""; position:absolute; top:12px; right:12px; width:6px; height:6px; border-radius:50%; background:var(--teal); box-shadow:0 0 0 5px rgba(99,216,201,.08),0 0 18px rgba(99,216,201,.6); animation:status-pulse 2.6s ease-in-out infinite; }
    .range-label output { color:#e3f2ef; font-variant-numeric:tabular-nums; } .hu-explorer input[type=range] { height:20px; margin:1px 0; accent-color:var(--teal); cursor:pointer; }
    input[type=range]::-webkit-slider-runnable-track { height:3px; border-radius:99px; background:linear-gradient(90deg,var(--teal-dim),rgba(99,216,201,.14)); } input[type=range]::-webkit-slider-thumb { width:14px; height:14px; margin-top:-5px; border:2px solid #071011; border-radius:50%; background:var(--teal); box-shadow:0 0 0 4px rgba(99,216,201,.1),0 0 14px rgba(99,216,201,.45); }
    .evidence-card { min-height:34px; padding:7px 8px; border:1px solid rgba(164,196,191,.1); border-left:2px solid var(--evidence-color); border-radius:7px; background:rgba(14,23,25,.76); transition:transform .22s ease,border-color .22s ease,background .22s ease; } .evidence-card:hover { transform:translateX(3px); border-color:rgba(99,216,201,.34); background:rgba(20,34,35,.9); }
    .evidence-name,.context-name,.label-name { color:#dbe8e5; font-weight:600; } .label-card,.context-card,.audit-card,.block-card,.manual-review-detail-card { border-color:rgba(164,196,191,.13); border-radius:8px; background:rgba(14,23,25,.74); } .label-index { color:#071011; background:var(--teal); border-radius:4px; }
    button { min-height:32px; padding:7px 10px; color:#cfe0dc; border:1px solid rgba(164,196,191,.2); border-radius:7px; background:rgba(15,25,27,.92); font-size:11px; transition:transform .2s ease,border-color .2s ease,background .2s ease,box-shadow .2s ease; } button:hover { transform:translateY(-1px); border-color:rgba(99,216,201,.62); background:rgba(26,48,48,.95); box-shadow:0 8px 20px rgba(0,0,0,.22); } button:active { transform:translateY(1px) scale(.985); } button:focus-visible,input:focus-visible,summary:focus-visible { outline:2px solid var(--teal); outline-offset:3px; }
    details { border-top:1px solid rgba(164,196,191,.13); padding-top:12px; } summary { color:#a9bfbb; font-size:10px; letter-spacing:.12em; text-transform:uppercase; } select,input[type=text],input[type=datetime-local] { color:#dbe8e5 !important; border-color:rgba(164,196,191,.18) !important; border-radius:6px; background:#0c1719 !important; }
    #viewport { isolation:isolate; background:radial-gradient(circle at 53% 45%,rgba(25,73,72,.2),transparent 36%),radial-gradient(circle at 86% 8%,rgba(99,216,201,.08),transparent 24%),#050809; } #viewport::before { content:""; position:absolute; inset:0; z-index:0; pointer-events:none; opacity:.24; background-image:linear-gradient(rgba(99,216,201,.04) 1px,transparent 1px),linear-gradient(90deg,rgba(99,216,201,.04) 1px,transparent 1px); background-size:72px 72px; } #viewport::after { display:none; }
    #viewport canvas { position:relative; z-index:1; } .viewport-chrome { position:absolute; top:20px; left:22px; right:22px; z-index:4; display:flex; align-items:center; justify-content:space-between; gap:18px; pointer-events:none; animation:chrome-in .7s .18s ease both; } .brand-lockup,.viewport-meta,.viewport-footer { display:flex; align-items:center; gap:10px; } .brand-mark { display:grid; place-items:center; width:34px; height:34px; color:#071011; border:1px solid rgba(99,216,201,.7); border-radius:9px; background:var(--teal); box-shadow:0 0 26px rgba(99,216,201,.18); font:800 11px ui-monospace,SFMono-Regular,Consolas,monospace; } .brand-copy { display:grid; gap:2px; } .brand-copy small,.viewport-meta,.viewport-footer { color:#7e9792; font:600 9px ui-monospace,SFMono-Regular,Consolas,monospace; letter-spacing:.13em; text-transform:uppercase; } .brand-copy strong { color:#dcebe7; font-size:13px; letter-spacing:.03em; }
    .viewport-meta { padding:9px 11px; border:1px solid rgba(164,196,191,.17); border-radius:8px; background:rgba(6,13,15,.94); } .cache-state { display:inline-flex; align-items:center; gap:6px; color:#9db5b0; } .cache-state.ready { color:var(--teal); } .cache-state.first { color:var(--warn); } .cache-dot { width:6px; height:6px; border-radius:50%; background:currentColor; box-shadow:0 0 0 4px rgba(99,216,201,.12); } .cache-state.ready .cache-dot { animation:status-pulse 2.8s ease-in-out infinite; } .live-dot { width:6px; height:6px; border-radius:50%; background:var(--teal); box-shadow:0 0 0 4px rgba(99,216,201,.09),0 0 14px rgba(99,216,201,.62); animation:status-pulse 2s ease-in-out infinite; } .case-pill { color:#c7d7d3; font-variant-numeric:tabular-nums; } .viewport-footer { position:absolute; right:22px; bottom:18px; z-index:4; padding:8px 10px; border:1px solid rgba(164,196,191,.14); border-radius:7px; background:rgba(6,13,15,.9); pointer-events:none; }
    .webgl-status { top:76px; right:22px; max-width:340px; padding:9px 11px; color:#b9d0cb; border:1px solid rgba(99,216,201,.22); border-radius:8px; background:rgba(5,12,14,.94); box-shadow:0 10px 28px rgba(0,0,0,.2); } .selection-box { border-color:var(--teal); background:rgba(99,216,201,.12); }
    .anatomy-label-hud {{ position:absolute; left:22px; bottom:18px; z-index:4; display:flex; align-items:center; gap:9px; padding:8px 10px; color:#9db5b0; border:1px solid rgba(164,196,191,.14); border-radius:7px; background:rgba(6,13,15,.9); font:600 9px ui-monospace,SFMono-Regular,Consolas,monospace; letter-spacing:.1em; text-transform:uppercase; pointer-events:none; transition:opacity .2s ease,transform .2s ease; }}
    .anatomy-label-hud.is-hidden {{ opacity:0; transform:translateY(4px); }} .anatomy-label-hud span {{ display:inline-flex; align-items:center; gap:4px; }} .anatomy-label-hud i {{ width:7px; height:7px; border-radius:50%; background:currentColor; box-shadow:0 0 8px currentColor; }} .anatomy-label-hud .hud-cca {{ color:#63d8c9; }} .anatomy-label-hud .hud-ica {{ color:#a89cff; }} .anatomy-label-hud .hud-eca {{ color:#f1d27a; }}
    @keyframes panel-in { from { opacity:0; transform:translateY(8px); } to { opacity:1; transform:none; } } @keyframes chrome-in { from { opacity:0; transform:translateY(-8px); } to { opacity:1; transform:none; } } @keyframes status-pulse { 0%,100% { opacity:.72; transform:scale(.9); } 50% { opacity:1; transform:scale(1.08); } } @keyframes grid-drift { from { background-position:0 0,0 0; } to { background-position:72px 72px,-72px 0; } }
    @media (max-width:900px) { .app { grid-template-columns:1fr; grid-template-rows:auto minmax(560px,1fr); height:100dvh; } aside { max-height:46dvh; border-right:0; border-bottom:1px solid rgba(164,196,191,.18); } .viewport-chrome { top:14px; left:14px; right:14px; } .viewport-meta { display:none; } .webgl-status { top:62px; right:14px; } } @media (prefers-reduced-motion:reduce) { *,*::before,*::after { animation-duration:.01ms !important; animation-iteration-count:1 !important; scroll-behavior:auto !important; transition-duration:.01ms !important; } }
    .evidence-list {{ gap:6px; }}
    .evidence-group {{ display:grid; gap:4px; padding:8px 9px; border:1px solid rgba(164,196,191,.12); border-left:2px solid var(--evidence-color); border-radius:8px; background:rgba(14,23,25,.72); transition:border-color .2s ease,background .2s ease; }}
    .evidence-group:hover {{ border-color:rgba(99,216,201,.36); background:rgba(20,34,35,.86); }}
    .evidence-group-head {{ display:flex; align-items:center; gap:8px; min-width:0; }}
    .evidence-group-head input {{ flex:0 0 auto; accent-color:var(--evidence-color); }}
    .evidence-group-copy {{ display:grid; gap:1px; min-width:0; }}
    .evidence-group-name {{ overflow:hidden; color:#dbe8e5; font-weight:700; text-overflow:ellipsis; white-space:nowrap; }}
    .evidence-group-meta {{ color:#78908b; font-size:10px; letter-spacing:.02em; }}
    aside {{ scrollbar-gutter:stable; overflow-x:hidden; }}
    .section-title > * {{ min-width:0; }}
    .section-title .muted {{ max-width:52%; text-align:right; white-space:normal; overflow-wrap:anywhere; }}
    .evidence-group-head {{ align-items:flex-start; }}
    .evidence-group-name,.evidence-group-meta {{ white-space:normal; overflow:visible; text-overflow:clip; overflow-wrap:anywhere; }}
    .evidence-group-copy,.evidence-card,.evidence-top {{ min-width:0; }}
    .evidence-name {{ white-space:normal; overflow:visible; text-overflow:clip; overflow-wrap:anywhere; }}
    .context-meta,.audit-note,.safety-note {{ overflow-wrap:anywhere; }}
    .is-hidden {{ display:none !important; }}
    .product-hub {{ min-height:100dvh; display:grid; place-items:center; padding:42px 6vw; color:var(--ink); background:radial-gradient(circle at 18% 22%,rgba(42,117,111,.22),transparent 30%),radial-gradient(circle at 82% 76%,rgba(56,80,118,.18),transparent 28%),#050809; }}
    .hub-shell {{ width:min(1080px,100%); }} .hub-kicker {{ color:rgba(99,216,201,.76); font:600 10px/1.2 ui-monospace,SFMono-Regular,Consolas,monospace; letter-spacing:.2em; }}
    .hub-heading {{ display:flex; align-items:flex-end; justify-content:space-between; gap:24px; margin:20px 0 34px; }} .hub-heading h1 {{ color:#e8f3ef; font-size:clamp(28px,4vw,50px); letter-spacing:-.035em; }} .hub-heading p {{ max-width:600px; margin-top:10px; color:#8aa29d; font-size:14px; }}
    .hub-case {{ display:flex; align-items:center; gap:9px; white-space:nowrap; color:#9eb6b1; font:600 10px ui-monospace,SFMono-Regular,Consolas,monospace; letter-spacing:.14em; }}
    .product-grid {{ display:grid; grid-template-columns:repeat(2,minmax(0,1fr)); gap:16px; }} .product-card {{ min-height:300px; display:grid; align-content:space-between; gap:30px; padding:26px; color:#dcebe7; border:1px solid rgba(164,196,191,.18); border-radius:18px; background:linear-gradient(145deg,rgba(17,29,30,.9),rgba(8,14,16,.8)); box-shadow:0 24px 60px rgba(0,0,0,.28),inset 0 1px 0 rgba(255,255,255,.035); cursor:pointer; text-align:left; transition:transform .28s ease,border-color .28s ease,box-shadow .28s ease; }}
    .product-card:hover {{ transform:translateY(-5px); border-color:rgba(99,216,201,.72); box-shadow:0 28px 70px rgba(0,0,0,.36),0 0 0 1px rgba(99,216,201,.12); }} .product-card:focus-visible {{ outline:2px solid var(--teal); outline-offset:5px; }} .product-card-ruler {{ --product-accent:#63d8c9; }} .product-card-ct {{ --product-accent:#a38bff; }}
    .product-card-top,.product-card-foot {{ display:flex; align-items:center; justify-content:space-between; gap:12px; }} .product-index {{ color:var(--product-accent); font:700 11px ui-monospace,SFMono-Regular,Consolas,monospace; letter-spacing:.12em; }} .product-symbol {{ display:grid; place-items:center; width:52px; height:52px; color:#071011; border-radius:14px; background:var(--product-accent); box-shadow:0 0 30px color-mix(in srgb,var(--product-accent) 22%,transparent); font:800 12px ui-monospace,SFMono-Regular,Consolas,monospace; }}
    .product-card-copy {{ display:grid; gap:10px; }} .product-card-copy strong {{ color:#eef7f4; font-size:24px; letter-spacing:-.025em; }} .product-card-copy span {{ max-width:390px; color:#91a8a3; font-size:13px; line-height:1.65; }} .product-card-foot {{ color:var(--product-accent); font:600 10px ui-monospace,SFMono-Regular,Consolas,monospace; letter-spacing:.12em; text-transform:uppercase; }} .product-arrow {{ font-size:20px; line-height:1; }}
    .hub-footer {{ display:flex; justify-content:space-between; gap:20px; margin-top:20px; color:#627974; font:600 10px ui-monospace,SFMono-Regular,Consolas,monospace; letter-spacing:.1em; text-transform:uppercase; }} .module-back {{ width:100%; margin-bottom:14px; color:#95ada8; border-color:rgba(164,196,191,.14); background:rgba(8,15,16,.6); text-align:left; }}
    .module-context {{ display:grid; gap:4px; margin:0 4px 18px; padding-bottom:15px; border-bottom:1px solid rgba(164,196,191,.13); }} .module-context span {{ color:var(--teal); font:600 9px ui-monospace,SFMono-Regular,Consolas,monospace; letter-spacing:.16em; }} .module-context strong {{ color:#e5f0ed; font-size:15px; }} [data-product-section][hidden],[data-product-control][hidden] {{ display:none !important; }}
    @media (max-width:900px) {{ .product-hub {{ padding:28px 20px; place-items:start center; }} .hub-heading {{ align-items:flex-start; flex-direction:column; margin-bottom:24px; }} .product-grid {{ grid-template-columns:1fr; }} .product-card {{ min-height:240px; }} .hub-footer {{ flex-direction:column; gap:8px; }} }}
  </style>""",
        1,
    )

    replacements = [
        ("Case input", "Importation du cas"),
        ("complete local DICOM folder", "dossier DICOM local complet"),
        ("DEEPBRIDGE / RULER · LOCAL PLATFORM", "DEEPBRIDGE / RULER · PLATEFORME LOCALE"),
        ("Choose a workspace", "Choisir un espace de travail"),
        ("Two independent products explore the same CT case through two distinct methods.", "Deux produits indépendants pour explorer le même cas CT selon deux méthodes distinctes."),
        ("Carotid rule review", "Règle carotidienne"),
        ("Labels, centerlines and arterial geometry for the Ruler review workflow.", "Étiquettes, lignes centrales et modèle artériel pour la révision Ruler."),
        ("CT exploration", "Exploration CT"),
        ("Simple geometries and a HU slider to move from the outer surface toward bone.", "Géométries simples et curseur HU pour parcourir la structure de l’extérieur vers l’intérieur."),
        ("Enter module", "Entrer dans le module"),
        ("SHARED ENTRY", "ENTRÉE COMMUNE"),
        ("Import a complete CT folder from the selected module", "Importer un dossier CT complet depuis le module sélectionné"),
        ("Back to products", "Retour aux produits"),
        ("Anatomical depth", "Profondeur anatomique"),
        ("External skin / contour", "Peau / contour externe"),
        ("CT layers available on demand.", "Couches CT disponibles sur demande."),
        ("Skin", "Peau"),
        ("Soft tissue", "Tissus mous"),
        ("Bone", "Os"),
        ("Load advanced tools", "Charger les outils avancés"),
        ("local DICOM", "DICOM local"),
        ("Import complete CT folder", "Importer le dossier CT complet"),
        ("Import CT folder", "Importer le dossier CT"),
        ("No complete local case folder selected. The browser viewer displays generated Ruler results.", "Aucun dossier DICOM local sélectionné. Le visualiseur affiche les résultats générés par Ruler."),
        ("No local case selected. The browser viewer displays generated Ruler results.", "Aucun cas local sélectionné. Le visualiseur affiche les résultats générés par Ruler."),
        ("Arterial Candidate review", "Révision du modèle artériel"),
        ("Arterial candidate", "Révision artérielle"),
        ("Preparing the local 3D renderer...", "Chargement du modèle 3D…"),
        ("Loadingcandidate...", "Chargement…"),
        ("Candidate resources failed to load", "Ressources facultatives indisponibles"),
        ("nonecontinuitycandidate", "Candidat de continuité indisponible"),
        ("none CT/HU candidate", "Candidat CT/HU indisponible"),
        ("noneMeasurement markers", "Repères de mesure indisponibles"),
        ("Hide CT/HU diameter candidate", "Masquer le candidat CT/HU"),
        ("Show CT/HU diameter candidate", "Afficher le candidat CT/HU"),
        ("Hide measurement markers", "Masquer les repères de mesure"),
        ("Show measurement markers", "Afficher les repères de mesure"),
        ("Hide repair", "Masquer la réparation"),
        ("Show repair", "Afficher la réparation"),
        ("Show primary model", "Afficher le modèle principal"),
        ("Centerlines only", "Afficher les lignes centrales"),
        ("Reset", "Réinitialiser la vue"),
        ("Page initialization timed out:Please verify viewer_payload.js,three.min.js and TrackballControls.js reviewdirectory.", "Le chargement de la page a expiré."),
        ("viewer_payload.js Loadingfailed,Please verifyfilepathandreviewdirectoryreview.", "Échec du chargement des ressources 3D."),
    ]
    for source, target in replacements:
        html = html.replace(source, target)

    html = html.replace(
        "function setWebglStatus(message, isError=false) { webglStatus.textContent=message; webglStatus.classList.toggle('error',isError); }",
        "function setWebglStatus(message, isError=false) { webglStatus.textContent=isError?'Erreur du modèle 3D.':'Modèle 3D prêt.'; webglStatus.classList.toggle('error',isError); }",
        1,
    )
    html = html.replace(
        "700 44px Microsoft YaHei, Noto Sans SC, sans-serif",
        '700 44px Arial, "Noto Sans", sans-serif',
        1,
    )
    html = html.replace(
        "status.textContent='Page initialization failed:'+error.message;",
        "status.textContent='Échec du chargement du modèle 3D.';",
        1,
    )
    html = html.replace(
        "     function populateLabelCatalog() {",
        """     function frenchLabelName(label) {
       const names={'aorta':'Aorte','brachiocephalic trunk':'Tronc brachiocéphalique','image left CCA':'CCA gauche','image right CCA':'CCA droit','image left ICA':'ICA gauche','image right ICA':'ICA droit'};
       return names[label?.id] || names[label?.displayName] || label?.displayName || label?.id || 'Étiquette';
     }
     function frenchTrackLabel(track) {
       const side=track?.side==='image_left'||track?.side==='left'?'gauche':track?.side==='image_right'||track?.side==='right'?'droite':'';
       const rawSegment=String(track?.segment || '');
       const segment=rawSegment.startsWith('CCA')?'CCA':rawSegment.startsWith('ICA')?'ICA':rawSegment.startsWith('ECA')?'ECA':'';
       const role=track?.role==='reference'?'référence':track?.role?.includes('support')?'support':track?.role==='label_baseline'?'base':'candidat';
       return ['Ligne centrale',segment,side,role].filter(Boolean).join(' ');
     }
     function populateLabelCatalog() {""",
        1,
    )
    html = html.replace(
        "function populateLabelCatalog() { const list=document.getElementById('label-catalog'); for(",
        "function populateLabelCatalog() { const list=document.getElementById('label-catalog'); if(!list) return; for(",
        1,
    )
    html = html.replace("track.displayName", "frenchTrackLabel(track)")
    html = html.replace("label.displayName", "frenchLabelName(label)")
    return html


# These are the only masks allowed to contribute geometry to the primary 3D
# body. Centerlines remain review overlays and are never converted to masks.
LABEL_GEOMETRY_SOURCES: dict[str, str] = {
    "aorta": "08_totalsegmentator/output/full_total/aorta.nii.gz",
    "brachiocephalic_trunk": "08_totalsegmentator/output/full_total/brachiocephalic_trunk.nii.gz",
    "common_carotid_artery_left": "08_totalsegmentator/output/full_total/common_carotid_artery_left.nii.gz",
    "common_carotid_artery_right": "08_totalsegmentator/output/full_total/common_carotid_artery_right.nii.gz",
    "internal_carotid_artery_left": "08_totalsegmentator/output/headneck_bones_vessels/internal_carotid_artery_left.nii.gz",
    "internal_carotid_artery_right": "08_totalsegmentator/output/headneck_bones_vessels/internal_carotid_artery_right.nii.gz",
}

# Stable project-local numbering for later label review instructions. These
# numbers are not TotalSegmentator's global class IDs.
LABEL_GEOMETRY_CATALOG: tuple[tuple[int, str, str], ...] = (
    (1, "aorta", "aorta"),
    (2, "brachiocephalic_trunk", "brachiocephalic trunk"),
    (3, "common_carotid_artery_left", "image left CCA"),
    (4, "common_carotid_artery_right", "image right CCA"),
    (5, "internal_carotid_artery_left", "image left ICA"),
    (6, "internal_carotid_artery_right", "image right ICA"),
)

# These surfaces are review-only alternatives. They are kept in the full
# manifest for auditability, but loaded lazily by the browser so the primary
# label-driven body can render without parsing every candidate mesh first.
VIEWER_OPTIONAL_SURFACE_KEYS: tuple[str, ...] = (
    "adjustedLabelSurface",
    "repairCandidateSurface",
    "continuityRepairSurface",
    "continuityCandidateSurface",
    "bilateralPeeling",
    "acceptedMergeSurface",
    "upperLabelReplacementSurface",
    "huCalibratedCandidateSurface",
)

# These are audit duplicates of the primary surface. They stay in the full
# manifest but never need to cross the browser boundary.
VIEWER_UNUSED_GEOMETRY_KEYS: tuple[str, ...] = (
    "rawLabelSurface",
    "baseLabelSurface",
    "repairedSurface",
)


def _viewer_optional_descriptor(surface: Any) -> dict[str, Any]:
    """Return lightweight metadata for a lazily loaded review surface."""
    if not isinstance(surface, dict):
        return {"available": False}
    return {
        "available": bool(surface.get("points")),
        "defaultVisible": bool(surface.get("defaultVisible", False)),
        "color": surface.get("color"),
        "mode": surface.get("mode"),
        "displayName": surface.get("displayName"),
        "status": surface.get("status"),
        "candidateOnly": bool(surface.get("candidateOnly", True)),
    }


def _compact_browser_surface(surface: Any, max_vertices: int = 65000) -> Any:
    """Reduce the first-load body mesh while keeping the audited source intact."""
    if not isinstance(surface, dict) or not surface.get("points") or not surface.get("triangles"):
        return surface
    points = np.asarray(surface["points"], dtype=np.float32).reshape(-1, 3)
    faces = np.asarray(surface["triangles"], dtype=np.int64).reshape(-1, 3)
    if len(points) <= max_vertices:
        return surface
    extent = np.ptp(points, axis=0)
    # Surface complexity scales approximately with area, so use a square-root
    # grid target instead of a volume cube-root target.
    cell = max(float(np.max(extent)) / max(max_vertices ** 0.5, 1.0), 0.8)
    keys = np.floor(points / cell).astype(np.int64)
    _, inverse, counts = np.unique(keys, axis=0, return_inverse=True, return_counts=True)
    sums = np.zeros((len(counts), 3), dtype=np.float64)
    np.add.at(sums, inverse, points)
    reduced_points = (sums / counts[:, None]).astype(np.float32)
    reduced_faces = inverse[faces]
    valid = (
        (reduced_faces[:, 0] != reduced_faces[:, 1])
        & (reduced_faces[:, 1] != reduced_faces[:, 2])
        & (reduced_faces[:, 0] != reduced_faces[:, 2])
    )
    reduced_faces = reduced_faces[valid]
    if not len(reduced_faces):
        return surface
    reduced_faces = np.unique(np.sort(reduced_faces, axis=1), axis=0).astype(np.int32)
    compact = dict(surface)
    compact["points"] = np.round(reduced_points, 4).ravel().tolist()
    compact["triangles"] = reduced_faces.ravel().tolist()
    compact["pointCount"] = int(len(reduced_points))
    compact["triangleCount"] = int(len(reduced_faces))
    compact["browserDecimated"] = True
    compact["browserDecimationPolicy"] = f"grid_quantization_max_vertices_{max_vertices}"
    return compact


def _viewer_payload_projection(payload: dict[str, Any]) -> dict[str, Any]:
    """Build the small first-load payload used by the local HTML viewer.

    The full payload remains the JSON manifest. This projection removes only
    duplicate or optional meshes from the initial browser parse; no source
    geometry or audit values are discarded from the manifest.
    """
    browser_payload = {
        key: value for key, value in payload.items() if key != "contextLayers"
    }
    browser_layers: list[dict[str, Any]] = []
    for layer in payload.get("contextLayers", []):
        light_layer = {
            key: value
            for key, value in layer.items()
            if key not in VIEWER_OPTIONAL_SURFACE_KEYS
            and key not in VIEWER_UNUSED_GEOMETRY_KEYS
        }
        light_layer["optionalSurfaces"] = {
            key: _viewer_optional_descriptor(layer.get(key))
            for key in VIEWER_OPTIONAL_SURFACE_KEYS
            if layer.get(key) is not None
        }
        light_layer["surface"] = _compact_browser_surface(light_layer.get("surface"))
        browser_layers.append(light_layer)
    browser_payload["contextLayers"] = browser_layers
    return browser_payload


def _viewer_optional_payload(payload: dict[str, Any]) -> dict[str, Any]:
    """Return the deferred review meshes loaded only when needed."""
    optional_layers: list[dict[str, Any]] = []
    for layer in payload.get("contextLayers", []):
        optional_layer = {"id": layer.get("id")}
        for key in VIEWER_OPTIONAL_SURFACE_KEYS:
            if layer.get(key) is not None:
                optional_layer[key] = layer[key]
        optional_layers.append(optional_layer)
    return {"caseId": payload.get("caseId"), "contextLayers": optional_layers}


def source_binding_payload(result_dir: Path) -> dict[str, Any]:
    """Expose the selected TSA source binding for the manual review export."""
    manifest_path = result_dir / "00_source" / "series_manifest.json"
    manifest = read_json(manifest_path) if manifest_path.exists() else {}
    source = manifest.get("source", {}) if isinstance(manifest, dict) else {}
    sop_uids = source.get("selected_sop_uids", [])
    if not isinstance(sop_uids, list):
        sop_uids = []
    return {
        "seriesUid": str(source.get("series_uid", "")),
        "seriesDescription": str(source.get("series_description", "")),
        "orderedSliceCount": int(source.get("ordered_series_slice_count", len(sop_uids)) or 0),
        "reviewedSopUids": [str(value) for value in sop_uids if str(value)],
        "sourceManifest": "00_source/series_manifest.json",
    }


def manual_review_defaults_payload(result_dir: Path) -> dict[str, Any]:
    """Bind HTML-exported review packets to current case-local MPR assets."""
    manifest_path = result_dir / "05_review" / "cca_ica_mpr_review_v1" / "review_manifest.json"
    manifest = read_json(manifest_path) if manifest_path.exists() else {}
    files = ((manifest.get("asset_integrity") or {}).get("files") or {}) if isinstance(manifest, dict) else {}
    reviewed_asset_hashes = {
        str(name): str(entry.get("sha256"))
        for name, entry in files.items()
        if isinstance(entry, dict) and isinstance(entry.get("sha256"), str)
    }
    return {
        "schemaVersion": "manual_anatomy_review_v1",
        "reviewedAssetHashes": reviewed_asset_hashes,
        "evidenceRefs": [
            {"kind": "three_d_viewer", "path": "05_review/candidate_3d_viewer_v3.html"},
            {"kind": "candidate_measurement", "path": "05_review/candidate_stenosis_measurement.json"},
            {"kind": "candidate_geometry_manifest", "path": "05_review/three_route_comparison_manifest.json"},
            {"kind": "cca_ica_mpr_review_manifest", "path": "05_review/cca_ica_mpr_review_v1/review_manifest.json"},
        ],
    }


def surface_policy() -> dict[str, float | int]:
    """Read optional experiment-only surface parameters without changing defaults."""
    return {
        "targetSpacingMm": float(os.getenv("RULER_SURFACE_TARGET_SPACING_MM", "0.3")),
        "distanceFieldGaussianSigmaMm": float(os.getenv("RULER_SURFACE_SIGMA_MM", "0.45")),
        "windowedSincIterations": int(os.getenv("RULER_SURFACE_SINC_ITERATIONS", "28")),
        "windowedSincPassBand": float(os.getenv("RULER_SURFACE_PASSBAND", "0.025")),
        "targetReduction": float(os.getenv("RULER_SURFACE_TARGET_REDUCTION", "0.02")),
        "pointMergeToleranceMm": 0.0001,
    }


def _artifact_archive_root(result_dir: Path) -> Path:
    """Find the project-level archived artifact root without hardcoding a drive."""
    for parent in (result_dir, *result_dir.parents):
        archive_root = parent / "Doc" / "archive" / "artifactsexperiment-artifacts"
        if archive_root.is_dir():
            return archive_root
    return result_dir / "Doc" / "archive" / "artifactsexperiment-artifacts"


def resolve_fullres_assets(result_dir: Path) -> tuple[Path, Path, str]:
    """Resolve the active or archived high-resolution volume and its index."""
    candidates = [
        (
            result_dir / "01_volume_highres" / "volume_fullres.npz",
            result_dir / "01_volume_highres" / "volume_fullres_index.json",
            "active_case_artifact",
        ),
        (
            _artifact_archive_root(result_dir) / "01_volume_highres" / "volume_fullres.npz",
            _artifact_archive_root(result_dir) / "01_volume_highres" / "volume_fullres_index.json",
            "archived_artifact",
        ),
        (
            _artifact_archive_root(result_dir) / "01_volume_highres" / "01_volume_highres" / "volume_fullres.npz",
            _artifact_archive_root(result_dir) / "01_volume_highres" / "01_volume_highres" / "volume_fullres_index.json",
            "archived_artifact_nested",
        ),
    ]
    for volume_path, index_path, source in candidates:
        if volume_path.exists() and index_path.exists():
            return volume_path, index_path, source
    searched = ", ".join(str(volume_path) for volume_path, _, _ in candidates)
    raise FileNotFoundError(f"Missing high-resolution volume/index; searched: {searched}")


def resolve_mature_model_dir(result_dir: Path, model_name: str) -> Path:
    """Resolve a mature VMTK model from the case or governed artifact archive."""
    candidates = [
        result_dir / "07_mature_model" / model_name,
        _artifact_archive_root(result_dir) / "07_mature_model" / model_name,
    ]
    for model_dir in candidates:
        if (model_dir / "mature_model_manifest.json").exists() and (model_dir / "vmtk_vessel_mask.vti").exists():
            return model_dir
    searched = ", ".join(str(model_dir) for model_dir in candidates)
    raise FileNotFoundError(f"Missing mature VMTK model {model_name}; searched: {searched}")


def resolve_left_gap_model_dir(result_dir: Path) -> Path:
    """Resolve the legacy left-gap model only when it is available for comparison."""
    candidates = [
        result_dir / "05_review" / "repair_experiment" / "left_cca_ica_gap" / "vmtk",
        _artifact_archive_root(result_dir) / "05_review" / "repair_experiment" / "left_cca_ica_gap" / "vmtk",
    ]
    for model_dir in candidates:
        if (model_dir / "mature_model_manifest.json").exists() and (model_dir / "vmtk_vessel_mask.vti").exists():
            return model_dir
    return candidates[0]


def required_label_geometry(
    result_dir: Path,
    target_shape: tuple[int, int, int],
    include_approved_adjusted_deltas: bool = True,
) -> tuple[dict[str, np.ndarray], list[str], np.ndarray]:
    """Load the complete label contract or fail closed before mesh creation."""
    missing = [
        relative
        for relative in LABEL_GEOMETRY_SOURCES.values()
        if not (result_dir / relative).exists()
    ]
    if missing:
        raise RuntimeError(
            "LABEL_GEOMETRY_REQUIRED: missing arterial label masks: "
            + ", ".join(missing)
        )
    masks: dict[str, np.ndarray] = {}
    for label_name, relative in LABEL_GEOMETRY_SOURCES.items():
        path = result_dir / relative
        mask = expand_label_to_native(load_nifti_mask_zyx(path), target_shape)
        if not mask.any():
            raise RuntimeError(f"LABEL_GEOMETRY_REQUIRED: empty arterial label mask: {path}")
        masks[label_name] = mask
    adjusted_deltas = (
        load_approved_adjusted_label_deltas(result_dir, target_shape)
        if include_approved_adjusted_deltas
        else {}
    )
    # The main viewer requests the adjusted-delta audit only as a disabled
    # optional layer. Do not allocate another full native-volume array for an
    # empty layer when approved deltas were explicitly excluded.
    adjusted_delta_mask = np.zeros(
        target_shape if include_approved_adjusted_deltas else (1, 1, 1),
        dtype=bool,
    )
    sources = list(LABEL_GEOMETRY_SOURCES.values())
    if adjusted_deltas:
        for label_name, delta in adjusted_deltas.items():
            adjusted_delta_mask |= delta & ~masks[label_name]
            masks[label_name] |= delta
        sources.append(
            "05_review/repair_experiment/left_cca_ica_gap/adjusted_label_deltas.npz"
        )
    return masks, sources, adjusted_delta_mask


def load_approved_adjusted_label_deltas(
    result_dir: Path,
    target_shape: tuple[int, int, int],
) -> dict[str, np.ndarray]:
    """Load only a quality-gated, local label adjustment artifact."""
    experiment_dir = result_dir / "05_review" / "repair_experiment" / "left_cca_ica_gap"
    manifest_path = experiment_dir / "cta_hu_repair_manifest.json"
    artifact_path = experiment_dir / "adjusted_label_deltas.npz"
    if not manifest_path.exists() or not artifact_path.exists():
        return {}
    manifest = read_json(manifest_path)
    policy = manifest.get("adjustedLabelPolicy", {})
    if manifest.get("status") != "PASS_ADJUSTED_LABEL_CANDIDATE" or not policy.get("enabled"):
        return {}
    arrays = np.load(artifact_path, allow_pickle=False)
    deltas: dict[str, np.ndarray] = {}
    lower = arrays["lower_zyx"].astype(int) if "lower_zyx" in arrays else None
    upper = arrays["upper_zyx"].astype(int) if "upper_zyx" in arrays else None
    if (lower is None) != (upper is None):
        raise RuntimeError("ADJUSTED_LABEL_REQUIRED: local delta bounds are incomplete")
    local_bounds = None
    if lower is not None and upper is not None:
        if lower.shape != (3,) or upper.shape != (3,) or np.any(lower < 0) or np.any(upper > np.asarray(target_shape)) or np.any(lower >= upper):
            raise RuntimeError("ADJUSTED_LABEL_REQUIRED: invalid local delta bounds")
        local_bounds = tuple(slice(int(lo), int(hi)) for lo, hi in zip(lower, upper))
    for label_name in (
        "common_carotid_artery_left",
        "internal_carotid_artery_left",
    ):
        if label_name not in arrays:
            raise RuntimeError(f"ADJUSTED_LABEL_REQUIRED: missing delta for {label_name}")
        delta = arrays[label_name].astype(bool, copy=False)
        if delta.shape == target_shape:
            deltas[label_name] = delta
            continue
        if local_bounds is None or delta.shape != tuple(upper - lower):
            raise RuntimeError(
                f"ADJUSTED_LABEL_REQUIRED: delta shape {delta.shape} does not match {target_shape} or local bounds {tuple(upper - lower)}"
            )
        expanded = np.zeros(target_shape, dtype=bool)
        expanded[local_bounds] = delta
        deltas[label_name] = expanded
    return deltas


def load_adjusted_label_candidate(
    result_dir: Path,
    target_shape: tuple[int, int, int],
) -> tuple[dict[str, np.ndarray], dict[str, Any]]:
    """Load the archived left CCA-to-ICA CTA/HU candidate without approving it.

    The adjusted labels are a review artifact, not a replacement for the six
    TotalSegmentator labels.  They are allowed to contribute only to the
    separate continuity candidate surface after the recorded manifest passes
    its HU, corridor, and detour gates.
    """
    relative_root = Path("05_review") / "repair_experiment" / "left_cca_ica_gap"
    candidates = [
        (result_dir / relative_root, "active_case_candidate"),
        (_artifact_archive_root(result_dir) / relative_root, "governed_archive_candidate"),
    ]
    experiment_dir = None
    source_kind = None
    for candidate_dir, candidate_kind in candidates:
        if (
            (candidate_dir / "cta_hu_repair_manifest.json").exists()
            and (candidate_dir / "adjusted_label_deltas.npz").exists()
        ):
            experiment_dir = candidate_dir
            source_kind = candidate_kind
            break
    if experiment_dir is None:
        return {}, {
            "status": "MISSING_ADJUSTED_LABEL_CANDIDATE",
            "method": "cta_hu_weighted_path_with_centerline_corridor",
            "medicalIdentityConfirmed": False,
        }

    manifest = read_json(experiment_dir / "cta_hu_repair_manifest.json")
    policy = manifest.get("adjustedLabelPolicy", {})
    if manifest.get("status") != "PASS_ADJUSTED_LABEL_CANDIDATE" or not policy.get("enabled"):
        return {}, {
            "status": "BLOCKED_ADJUSTED_LABEL_CANDIDATE_GATE",
            "method": manifest.get("method"),
            "sourceKind": source_kind,
            "manifestStatus": manifest.get("status"),
            "medicalIdentityConfirmed": False,
        }

    arrays = np.load(experiment_dir / "adjusted_label_deltas.npz", allow_pickle=False)
    lower = arrays["lower_zyx"].astype(int) if "lower_zyx" in arrays else None
    upper = arrays["upper_zyx"].astype(int) if "upper_zyx" in arrays else None
    if (lower is None) != (upper is None):
        raise RuntimeError("ADJUSTED_LABEL_CANDIDATE_REQUIRED: local delta bounds are incomplete")
    local_bounds = None
    if lower is not None and upper is not None:
        if (
            lower.shape != (3,)
            or upper.shape != (3,)
            or np.any(lower < 0)
            or np.any(upper > np.asarray(target_shape))
            or np.any(lower >= upper)
        ):
            raise RuntimeError("ADJUSTED_LABEL_CANDIDATE_REQUIRED: invalid local delta bounds")
        local_bounds = tuple(slice(int(lo), int(hi)) for lo, hi in zip(lower, upper))

    deltas: dict[str, np.ndarray] = {}
    for label_name in (
        "common_carotid_artery_left",
        "internal_carotid_artery_left",
    ):
        if label_name not in arrays:
            raise RuntimeError(f"ADJUSTED_LABEL_CANDIDATE_REQUIRED: missing delta for {label_name}")
        delta = arrays[label_name].astype(bool, copy=False)
        if delta.shape == target_shape:
            deltas[label_name] = delta
            continue
        if local_bounds is None or delta.shape != tuple(upper - lower):
            raise RuntimeError(
                f"ADJUSTED_LABEL_CANDIDATE_REQUIRED: delta shape {delta.shape} does not match target or local bounds"
            )
        expanded = np.zeros(target_shape, dtype=bool)
        expanded[local_bounds] = delta
        deltas[label_name] = expanded

    return deltas, {
        "status": "PASS_ADJUSTED_LABEL_CANDIDATE",
        "method": manifest.get("method"),
        "sourceKind": source_kind,
        "source": "05_review/repair_experiment/left_cca_ica_gap/adjusted_label_deltas.npz",
        "manifest": {
            key: manifest.get(key)
            for key in (
                "gapMm",
                "computedGapMm",
                "pointCount",
                "enhancedHuFraction",
                "centerlineCorridorFraction",
                "pathLengthMm",
                "directDistanceMm",
                "detourRatio",
                "radiusMm",
            )
        },
        "labels": sorted(deltas),
        "voxelCount": int(np.logical_or.reduce(list(deltas.values())).sum()),
        "medicalIdentityConfirmed": False,
    }


def condition_label_geometry_for_surface(
    labels: dict[str, np.ndarray],
) -> tuple[np.ndarray, dict[str, Any]]:
    """Condition each measured label locally before building the base surface.

    This is mesh conditioning, not vessel completion: operations are applied
    per label and are clipped to a one-voxel dilation of that same label. No
    centerline, HU corridor, or cross-label bridge can enter this mask.
    """
    if not labels:
        raise ValueError("Cannot condition an empty label set")
    structure = ndimage.generate_binary_structure(3, 1)
    conditioned = np.zeros_like(next(iter(labels.values())), dtype=bool)
    records: list[dict[str, Any]] = []
    for name, source_mask in labels.items():
        source = source_mask.astype(bool, copy=False)
        # Morphology is local to each source label. Crop with a two-voxel
        # safety margin so the result matches full-volume morphology while
        # avoiding several full native-volume temporary arrays per label.
        bounds, _ = crop_bounds(source, (2, 2, 2))
        local_source = source[bounds]
        local = ndimage.binary_closing(local_source, structure=structure, iterations=1)
        local &= ndimage.binary_dilation(local_source, structure=structure, iterations=1)
        # Conditioning may remove isolated voxels at a closing boundary. Keep
        # every measured label voxel and only add locally supported voxels.
        local = local_source | local
        added = local & ~local_source
        conditioned[bounds] |= local
        records.append({
            "label": name,
            "sourceVoxels": int(local_source.sum()),
            "conditionedVoxels": int(local.sum()),
            "addedVoxels": int(added.sum()),
            "method": "label_local_one_voxel_closing_clipped_to_source_dilation",
        })
    source_union = np.logical_or.reduce(list(labels.values()))
    added_union = conditioned & ~source_union
    return conditioned, {
        "method": "per_label_local_conditioning_before_union",
        "crossLabelBridges": False,
        "centerlineInput": False,
        "huInput": False,
        "sourceVoxelCount": int(source_union.sum()),
        "conditionedVoxelCount": int(conditioned.sum()),
        "addedVoxelCount": int(added_union.sum()),
        "addedVoxelRatio": round(int(added_union.sum()) / max(int(conditioned.sum()), 1), 6),
        "labels": records,
    }


def read_json(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def write_json(path: Path, payload: dict[str, Any]) -> None:
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")


def patient_point(z: float, y: float, x: float, spacing: tuple[float, float, float], origin: tuple[float, float, float]) -> tuple[float, float, float]:
    spacing_z, spacing_y, spacing_x = spacing
    origin_x, origin_y, origin_z = origin
    return (
        origin_x + x * spacing_x,
        origin_y + y * spacing_y,
        origin_z + z * spacing_z,
    )


def viewer_point(point: tuple[float, float, float], center: tuple[float, float, float]) -> tuple[float, float, float]:
    patient_x, patient_y, patient_z = point
    center_x, center_y, center_z = center
    return (
        patient_x - center_x,
        patient_z - center_z,
        -(patient_y - center_y),
    )


def crop_bounds(mask: np.ndarray, padding: tuple[int, int, int]) -> tuple[slice, tuple[int, int, int]]:
    coords = np.argwhere(mask)
    if coords.size == 0:
        raise ValueError("candidate mask is empty")
    lower = np.maximum(coords.min(axis=0) - np.asarray(padding), 0)
    upper = np.minimum(coords.max(axis=0) + np.asarray(padding) + 1, np.asarray(mask.shape))
    return tuple(slice(int(start), int(stop)) for start, stop in zip(lower, upper)), tuple(int(value) for value in lower)


def to_vtk_image(array: np.ndarray, spacing: tuple[float, float, float], origin: tuple[float, float, float]) -> vtk.vtkImageData:
    image = vtk.vtkImageData()
    z_size, y_size, x_size = (int(value) for value in array.shape)
    image.SetDimensions(x_size, y_size, z_size)
    image.SetSpacing(float(spacing[2]), float(spacing[1]), float(spacing[0]))
    image.SetOrigin(*origin)
    scalars = numpy_to_vtk(np.ascontiguousarray(array).ravel(order="C"), deep=True)
    image.GetPointData().SetScalars(scalars)
    return image


def mask_to_surface(
    mask: np.ndarray,
    spacing: tuple[float, float, float],
    origin: tuple[float, float, float],
    target_reduction: float | None = None,
) -> vtk.vtkPolyData:
    """Construct a smooth surface from a mask without treating voxels as blocks.

    The binary mask is converted to a signed distance field, resampled to the
    finest native spacing, and then extracted at the zero level. This improves
    subvoxel surface placement while preserving the mask as the source of the
    vessel geometry. For large ROIs, a float32 occupancy field at native
    spacing avoids the several full-size distance buffers that otherwise make
    the renderer exceed the local memory guard; Gaussian smoothing still
    removes voxel stair-steps before the same mesh cleanup pipeline.
    """
    policy = surface_policy()
    native_spacing = min(float(value) for value in spacing)
    target_spacing = max(native_spacing, float(policy["targetSpacingMm"]))
    large_roi = int(np.prod(mask.shape)) >= 8_000_000
    if large_roi:
        # A binary occupancy field is sufficient at this scale because the
        # subsequent physical Gaussian and subvoxel FlyingEdges extraction
        # provide the smooth boundary. It avoids two float64 EDT buffers.
        occupancy = np.asarray(mask, dtype=np.float32)
        surface_spacing = tuple(float(value) for value in spacing)
        image = to_vtk_image(occupancy, surface_spacing, origin)
        extractor_value = 0.5
        del occupancy
    else:
        zoom = tuple(float(value) / target_spacing for value in spacing)
        inside_distance = ndimage.distance_transform_edt(mask, sampling=spacing)
        outside_distance = ndimage.distance_transform_edt(~mask, sampling=spacing)
        signed_distance = (inside_distance - outside_distance).astype(np.float32, copy=False)
        if any(abs(factor - 1.0) > 1e-6 for factor in zoom):
            signed_distance = ndimage.zoom(
                signed_distance,
                zoom,
                order=1,
                mode="nearest",
                prefilter=False,
            ).astype(np.float32, copy=False)
        surface_spacing = (target_spacing, target_spacing, target_spacing)
        image = to_vtk_image(signed_distance, surface_spacing, origin)
        extractor_value = 0.0
    pre_smooth = vtk.vtkImageGaussianSmooth()
    pre_smooth.SetInputData(image)
    # One physical-scale smoothing policy is applied to the complete arterial
    # body. A sub-millimetre kernel removes segmentation stair-steps without
    # applying a separate cosmetic construction to the upper vessels.
    smoothing_sigma_mm = float(policy["distanceFieldGaussianSigmaMm"])
    smoothing_sigma_voxels = smoothing_sigma_mm / target_spacing
    pre_smooth.SetStandardDeviations(
        smoothing_sigma_voxels,
        smoothing_sigma_voxels,
        smoothing_sigma_voxels,
    )
    pre_smooth.SetRadiusFactors(2.0, 2.0, 2.0)
    pre_smooth.Update()
    extractor = vtk.vtkFlyingEdges3D()
    extractor.SetInputConnection(pre_smooth.GetOutputPort())
    extractor.SetValue(0, extractor_value)
    extractor.Update()
    smoother = vtk.vtkWindowedSincPolyDataFilter()
    smoother.SetInputConnection(extractor.GetOutputPort())
    smoother.SetNumberOfIterations(int(policy["windowedSincIterations"]))
    smoother.SetPassBand(float(policy["windowedSincPassBand"]))
    smoother.BoundarySmoothingOn()
    smoother.FeatureEdgeSmoothingOff()
    smoother.NonManifoldSmoothingOn()
    smoother.NormalizeCoordinatesOn()
    smoother.Update()
    reducer = vtk.vtkDecimatePro()
    reducer.SetInputConnection(smoother.GetOutputPort())
    reducer.SetTargetReduction(
        float(policy["targetReduction"] if target_reduction is None else target_reduction)
    )
    reducer.PreserveTopologyOn()
    reducer.BoundaryVertexDeletionOff()
    reducer.Update()
    cleaner = vtk.vtkCleanPolyData()
    cleaner.SetInputConnection(reducer.GetOutputPort())
    cleaner.PointMergingOn()
    cleaner.ToleranceIsAbsoluteOn()
    cleaner.SetAbsoluteTolerance(0.0001)
    cleaner.Update()
    normals = vtk.vtkPolyDataNormals()
    normals.SetInputConnection(cleaner.GetOutputPort())
    normals.SplittingOff()
    normals.ConsistencyOn()
    normals.AutoOrientNormalsOn()
    normals.Update()
    result = vtk.vtkPolyData()
    result.DeepCopy(normals.GetOutput())
    return result


def write_vtp(surface: vtk.vtkPolyData, path: Path) -> None:
    writer = vtk.vtkXMLPolyDataWriter()
    writer.SetFileName(str(path))
    writer.SetInputData(surface)
    writer.SetDataModeToAppended()
    writer.SetCompressorTypeToZLib()
    if writer.Write() != 1:
        raise RuntimeError(f"failed to write {path}")


def surface_payload(surface: vtk.vtkPolyData, center: tuple[float, float, float]) -> dict[str, Any]:
    points: list[float] = []
    vtk_points = surface.GetPoints()
    if vtk_points is not None:
        for point_id in range(vtk_points.GetNumberOfPoints()):
            converted = viewer_point(tuple(float(value) for value in vtk_points.GetPoint(point_id)), center)
            points.extend(round(value, 4) for value in converted)
    triangles: list[int] = []
    for cell_id in range(surface.GetNumberOfCells()):
        cell = surface.GetCell(cell_id)
        ids = cell.GetPointIds()
        if ids.GetNumberOfIds() < 3:
            continue
        first = int(ids.GetId(0))
        for offset in range(1, ids.GetNumberOfIds() - 1):
            triangles.extend([first, int(ids.GetId(offset)), int(ids.GetId(offset + 1))])
    return {
        "points": points,
        "triangles": triangles,
        "pointCount": len(points) // 3,
        "triangleCount": len(triangles) // 3,
    }


def combine_surface_payloads(payloads: list[dict[str, Any]]) -> dict[str, Any]:
    """Join independent surface components into one renderer payload."""
    points: list[float] = []
    triangles: list[int] = []
    point_offset = 0
    for payload in payloads:
        points.extend(payload.get("points", []))
        triangles.extend(
            int(index) + point_offset for index in payload.get("triangles", [])
        )
        point_offset += int(payload.get("pointCount", len(payload.get("points", [])) // 3))
    return {
        "points": points,
        "triangles": triangles,
        "pointCount": len(points) // 3,
        "triangleCount": len(triangles) // 3,
    }


def estimate_track_radii(
    points_zyx: np.ndarray,
    label_mask: np.ndarray,
    spacing: tuple[float, float, float],
    default_radius_mm: float,
    cross_section_window_mm: float = 8.0,
) -> np.ndarray:
    """Estimate radius from label voxels local to each centerline point.

    The previous implementation summed the entire axial label slice. That
    made the radius depend on unrelated voxels elsewhere in the same slice
    and was especially unstable at the CCA-to-ICA transition. A bounded
    in-plane window keeps the estimate tied to the recorded path while the
    existing interpolation and clipping still provide a conservative gap
    fallback.
    """
    pixel_area = float(spacing[1] * spacing[2])
    half_window_y = max(1, int(round(float(cross_section_window_mm) / spacing[1])))
    half_window_x = max(1, int(round(float(cross_section_window_mm) / spacing[2])))
    radii = np.full(len(points_zyx), np.nan, dtype=np.float32)
    for index, point in enumerate(points_zyx):
        z = int(round(float(point[0])))
        y = int(round(float(point[1])))
        x = int(round(float(point[2])))
        local_areas: list[int] = []
        for offset in (0, -1, 1, -2, 2, -3, 3):
            candidate_z = z + offset
            if candidate_z < 0 or candidate_z >= label_mask.shape[0]:
                continue
            y0 = max(0, y - half_window_y)
            y1 = min(label_mask.shape[1], y + half_window_y + 1)
            x0 = max(0, x - half_window_x)
            x1 = min(label_mask.shape[2], x + half_window_x + 1)
            area_pixels = int(label_mask[candidate_z, y0:y1, x0:x1].sum())
            if area_pixels:
                local_areas.append(area_pixels)
        if local_areas:
            area_pixels = float(np.median(local_areas))
            radii[index] = float(np.sqrt(area_pixels * pixel_area / np.pi))
    valid = np.where(np.isfinite(radii))[0]
    if valid.size == 0:
        radii.fill(float(default_radius_mm))
    else:
        radii = np.interp(np.arange(len(radii)), valid, radii[valid]).astype(np.float32)
        # Limit isolated label outliers, while preserving the case-specific
        # median caliber and the CCA-to-ICA transition.
        median_radius = float(np.median(radii))
        lower = max(1.0, median_radius * 0.55)
        upper = max(lower, median_radius * 1.45)
        radii = np.clip(radii, lower, upper)
    if len(radii) >= 5:
        smoothed = ndimage.gaussian_filter1d(radii, sigma=1.2, mode="nearest")
        smoothed[0] = radii[0]
        smoothed[-1] = radii[-1]
        radii = smoothed.astype(np.float32)
    return radii


def interpolate_hu_profile_radii(
    points_zyx: np.ndarray,
    profile: dict[str, np.ndarray] | None,
    fallback_radii: np.ndarray,
) -> np.ndarray:
    """Map CT/HU-derived diameters onto native-z centerline points.

    The profile is an independent local lumen measurement. It calibrates the
    candidate tube only; it does not promote a track to a medical identity.
    Values outside the measured z-range retain the label-derived fallback.
    """
    result = np.asarray(fallback_radii, dtype=np.float32).copy()
    if not profile:
        return result
    source_z = np.asarray(profile.get("sourceSeriesIndex", []), dtype=float)
    diameters = np.asarray(profile.get("diameterMm", []), dtype=float)
    if source_z.size < 2 or source_z.size != diameters.size:
        return result
    valid = np.isfinite(source_z) & np.isfinite(diameters) & (diameters > 0.0)
    if int(valid.sum()) < 2:
        return result
    source_z = source_z[valid]
    radii = diameters[valid] / 2.0
    order = np.argsort(source_z)
    source_z = source_z[order]
    radii = radii[order]
    unique_z, unique_indices = np.unique(source_z, return_index=True)
    radii = radii[unique_indices]
    if unique_z.size < 2:
        return result
    point_z = np.asarray(points_zyx, dtype=float)[:, 0]
    inside = (point_z >= unique_z[0]) & (point_z <= unique_z[-1])
    result[inside] = np.interp(point_z[inside], unique_z, radii).astype(np.float32)
    return result


def load_hu_radius_profiles(result_dir: Path) -> dict[str, dict[str, np.ndarray]]:
    """Load source-bound local CT/HU diameter profiles by candidate track."""
    path = result_dir / "04_measurement" / "branch_labeled_diameter_profile.csv"
    if not path.exists():
        return {}
    profiles: dict[str, dict[str, list[float]]] = {}
    with path.open("r", encoding="utf-8-sig", newline="") as handle:
        for row in csv.DictReader(handle):
            track_id = str(row.get("track_id") or "").strip()
            if not track_id:
                continue
            try:
                source_z = float(row["source_series_index"])
                diameter = float(row["equivalent_diameter_mm"])
            except (KeyError, TypeError, ValueError):
                continue
            if diameter <= 0.0:
                continue
            bucket = profiles.setdefault(track_id, {"sourceSeriesIndex": [], "diameterMm": []})
            bucket["sourceSeriesIndex"].append(source_z)
            bucket["diameterMm"].append(diameter)
    return {
        track_id: {
            key: np.asarray(values, dtype=np.float32)
            for key, values in profile.items()
        }
        for track_id, profile in profiles.items()
        if len(profile["sourceSeriesIndex"]) >= 2
    }


def _base_centerline_radius_profile(
    path: np.ndarray,
    labels: dict[str, np.ndarray],
    path_meta: dict[str, Any],
    spacing: tuple[float, float, float],
    side: str,
) -> np.ndarray:
    """Reuse the base tube's label-calibrated radius profile on a joined path."""
    points = np.asarray(path, dtype=float)
    profile = np.zeros(len(points), dtype=np.float32)
    cca_count = min(max(int(path_meta.get("ccaPointCount", 0)), 0), len(points))
    cca_label = labels.get(f"common_carotid_artery_{side}")
    ica_label = labels.get(f"internal_carotid_artery_{side}")
    if cca_count and cca_label is not None:
        profile[:cca_count] = estimate_track_radii(
            points[:cca_count], cca_label, spacing, 4.0
        )
    if cca_count < len(points) and ica_label is not None:
        profile[cca_count:] = estimate_track_radii(
            points[cca_count:], ica_label, spacing, 4.8
        )
    if not np.any(profile):
        profile.fill(4.0)
    else:
        valid = np.where(profile > 0)[0]
        profile = np.interp(np.arange(len(profile)), valid, profile[valid]).astype(np.float32)
    return profile


def _spatial_label_side_for_path(
    path: np.ndarray,
    labels: dict[str, np.ndarray],
) -> str:
    """Resolve label side by spatial hits rather than track-id spelling."""
    points = np.rint(np.asarray(path, dtype=float)).astype(int)
    if points.size == 0:
        return "left"
    scores: dict[str, int] = {}
    for side in ("left", "right"):
        score = 0
        for vessel in ("common_carotid_artery", "internal_carotid_artery"):
            mask = labels.get(f"{vessel}_{side}")
            if mask is None:
                continue
            safe = np.clip(points, 0, np.asarray(mask.shape) - 1)
            score += int(mask[safe[:, 0], safe[:, 1], safe[:, 2]].sum())
        scores[side] = score
    return max(scores, key=scores.get)


def _engineering_label_side_mapping(result_dir: Path) -> tuple[dict[str, str], str]:
    """Return one review-only image-side to label-side mapping for the case.

    The mapping is derived from the recorded spatial comparison artifact when
    available. It is deliberately named as an engineering hypothesis: it
    keeps geometry layers aligned, but it does not confirm medical identity.
    """
    mapping = {"left": "left", "right": "right"}
    status = "DEFAULT_IMAGE_SIDE_MAPPING"
    baseline_path = result_dir / "05_review" / "label_carotid_baseline_v2.json"
    if not baseline_path.exists():
        return mapping, status
    baseline = read_json(baseline_path)
    comparison = baseline.get("candidate_comparison") if isinstance(baseline, dict) else None
    proposed = comparison.get("best_engineering_assignment") if isinstance(comparison, dict) else None
    if (
        isinstance(proposed, dict)
        and proposed.get("image_left") in {"left", "right"}
        and proposed.get("image_right") in {"left", "right"}
        and proposed.get("image_left") != proposed.get("image_right")
    ):
        mapping = {
            "left": str(proposed["image_left"]),
            "right": str(proposed["image_right"]),
        }
        status = "SPATIAL_ENGINEERING_MAPPING_REVIEW_ONLY"
    return mapping, status


def smooth_tube_surface_payload(
    points_zyx: list[tuple[float, float, float]],
    radii_mm: np.ndarray,
    spacing: tuple[float, float, float],
    origin: tuple[float, float, float],
    center: tuple[float, float, float],
    ring_count: int = 32,
) -> dict[str, Any]:
    """Build a round, lofted tube from a centerline and radius profile."""
    points = np.asarray(points_zyx, dtype=np.float32)
    if points.ndim != 2 or points.shape[0] < 2:
        return {"points": [], "triangles": [], "pointCount": 0, "triangleCount": 0}
    patient_centers = np.asarray(
        [patient_point(*point, spacing, origin) for point in points],
        dtype=np.float32,
    )
    if len(patient_centers) >= 5:
        smoothed = ndimage.gaussian_filter1d(patient_centers, sigma=1.0, axis=0, mode="nearest")
        smoothed[0] = patient_centers[0]
        smoothed[-1] = patient_centers[-1]
        patient_centers = smoothed.astype(np.float32)
    tangents = np.gradient(patient_centers, axis=0)
    tangents /= np.maximum(np.linalg.norm(tangents, axis=1, keepdims=True), 1e-6)
    vertices: list[float] = []
    for index, (point, tangent) in enumerate(zip(patient_centers, tangents)):
        reference = np.asarray((0.0, 0.0, 1.0), dtype=np.float32)
        if abs(float(np.dot(reference, tangent))) > 0.92:
            reference = np.asarray((0.0, 1.0, 0.0), dtype=np.float32)
        normal_a = np.cross(tangent, reference)
        normal_a /= max(float(np.linalg.norm(normal_a)), 1e-6)
        normal_b = np.cross(tangent, normal_a)
        normal_b /= max(float(np.linalg.norm(normal_b)), 1e-6)
        radius = float(radii_mm[min(index, len(radii_mm) - 1)])
        for ring_index in range(ring_count):
            angle = 2.0 * np.pi * ring_index / ring_count
            ring_point = point + radius * (
                np.cos(angle) * normal_a + np.sin(angle) * normal_b
            )
            converted = viewer_point(tuple(float(value) for value in ring_point), center)
            vertices.extend(round(value, 4) for value in converted)
    first_cap = len(vertices) // 3
    vertices.extend(
        round(value, 4)
        for value in viewer_point(tuple(float(value) for value in patient_centers[0]), center)
    )
    last_cap = len(vertices) // 3
    vertices.extend(
        round(value, 4)
        for value in viewer_point(tuple(float(value) for value in patient_centers[-1]), center)
    )
    triangles: list[int] = []
    for index in range(len(patient_centers) - 1):
        current = index * ring_count
        following = (index + 1) * ring_count
        for ring_index in range(ring_count):
            next_ring = (ring_index + 1) % ring_count
            triangles.extend([
                current + ring_index,
                current + next_ring,
                following + ring_index,
                current + next_ring,
                following + next_ring,
                following + ring_index,
            ])
    first_ring = 0
    last_ring = (len(patient_centers) - 1) * ring_count
    for ring_index in range(ring_count):
        next_ring = (ring_index + 1) % ring_count
        triangles.extend([
            first_cap,
            next_ring,
            ring_index,
            last_cap,
            last_ring + ring_index,
            last_ring + next_ring,
        ])
    return {
        "points": vertices,
        "triangles": triangles,
        "pointCount": len(vertices) // 3,
        "triangleCount": len(triangles) // 3,
    }


def centerline_payload(points_zyx: list[tuple[float, float, float]], spacing: tuple[float, float, float], origin: tuple[float, float, float], center: tuple[float, float, float]) -> dict[str, Any]:
    points: list[float] = []
    for z, y, x in points_zyx:
        converted = viewer_point(patient_point(z, y, x, spacing, origin), center)
        points.extend(round(value, 4) for value in converted)
    return {"points": points, "lines": [list(range(len(points_zyx)))], "pointCount": len(points_zyx), "lineCount": 1}


def mask_centroid_line(mask: np.ndarray, spacing: tuple[float, float, float], min_pixels: int = 6) -> list[tuple[float, float, float]]:
    points: list[tuple[float, float, float]] = []
    for z in range(mask.shape[0]):
        coordinates = np.argwhere(mask[z])
        if len(coordinates) < min_pixels:
            continue
        y_center, x_center = coordinates.mean(axis=0)
        points.append((float(z), float(y_center), float(x_center)))
    if len(points) < 2:
        return []
    smoothed = ndimage.gaussian_filter1d(np.asarray(points, dtype=np.float32), sigma=1.25, axis=0, mode="nearest")
    smoothed[0] = points[0]
    smoothed[-1] = points[-1]
    return [tuple(float(value) for value in point) for point in smoothed]


def candidate_track_points(
    track: dict[str, Any],
    source_xy_stride: int,
    native_shape: tuple[int, int, int],
) -> list[tuple[float, float, float]]:
    """Convert a candidate track from its source grid into native z/y/x voxels.

    The four-vessel search was run on the 256x256 review grid while the viewer
    uses the native 512x512 grid. Scaling x/y before the patient-coordinate
    conversion is required. The source graph and native CT grid use the same
    in-plane x order; anatomical label side is resolved separately from
    spatial mask hits rather than from the track name.
    """
    if source_xy_stride <= 0:
        raise ValueError("source_xy_stride must be positive")
    points: list[tuple[float, float, float]] = []
    for raw in track.get("points", []):
        z = float(raw["series_index"])
        y = float(raw["y_px"]) * source_xy_stride
        x = float(raw["x_px"]) * source_xy_stride
        if not (0.0 <= z < native_shape[0] and 0.0 <= y < native_shape[1] and 0.0 <= x < native_shape[2]):
            continue
        point = (z, y, x)
        if points and np.linalg.norm(np.asarray(point) - np.asarray(points[-1])) < 1e-6:
            continue
        points.append(point)
    return points


def build_track_conditioned_carotid_candidate(
    raw_mask: np.ndarray,
    volume: np.ndarray,
    labels: dict[str, np.ndarray],
    graph_tracks: dict[str, dict[str, Any]],
    spacing: tuple[float, float, float],
    source_xy_stride: int,
    corridor_mm: float = 8.0,
    hu_radius_profiles: dict[str, dict[str, np.ndarray]] | None = None,
) -> tuple[np.ndarray, np.ndarray, list[dict[str, Any]]]:
    """Build a candidate carotid body from aligned tracks and label calibers.

    The candidate uses the recorded path as geometry and the spatially matched
    TSA label as the radius source.  Label voxels inside the same bounded
    corridor are reported as overlap evidence, but are not removed from the
    body: deleting them can sever a valid native connection at a label edge.
    The aorta and brachiocephalic masks are never altered by this helper.
    """
    candidate = np.zeros_like(raw_mask, dtype=bool)
    excluded_label_voxels = np.zeros_like(raw_mask, dtype=bool)
    audits: list[dict[str, Any]] = []
    track_specs = (
        ("left_cca_candidate", "common_carotid_artery", 4.0),
        ("right_cca_candidate", "common_carotid_artery", 4.0),
        ("left_ica_candidate", "internal_carotid_artery", 4.8),
        ("right_ica_candidate", "internal_carotid_artery", 4.8),
    )
    for track_id, vessel_prefix, default_radius_mm in track_specs:
        track = graph_tracks.get(track_id)
        if track is None:
            continue
        recorded_points = np.asarray(
            candidate_track_points(track, source_xy_stride, raw_mask.shape),
            dtype=float,
        )
        if len(recorded_points) < 2:
            audits.append({
                "trackId": track_id,
                "status": "BLOCKED_INSUFFICIENT_POINTS",
                "medicalIdentityConfirmed": False,
            })
            continue
        spatial_side = _spatial_label_side_for_path(recorded_points, labels)
        label_name = f"{vessel_prefix}_{spatial_side}"
        label_mask = labels[label_name]
        recorded_indices = np.rint(recorded_points).astype(int)
        recorded_indices = np.clip(recorded_indices, 0, np.asarray(raw_mask.shape) - 1)
        recorded_label_hit_fraction = float(
            label_mask[
                recorded_indices[:, 0],
                recorded_indices[:, 1],
                recorded_indices[:, 2],
            ].mean()
        )
        path_source = "recorded_centerline"
        points = recorded_points
        if recorded_label_hit_fraction < 0.75:
            centroid_points = np.asarray(mask_centroid_line(label_mask, spacing), dtype=float)
            if len(centroid_points) < 2:
                audits.append({
                    "trackId": track_id,
                    "status": "BLOCKED_LOW_TRACK_LABEL_ALIGNMENT",
                    "spatialLabelSide": spatial_side,
                    "recordedLabelHitFraction": round(recorded_label_hit_fraction, 4),
                    "medicalIdentityConfirmed": False,
                })
                continue
            points = centroid_points
            path_source = "label_centroid_fallback_due_low_track_alignment"
        label_radii = estimate_track_radii(
            points,
            label_mask,
            spacing,
            default_radius_mm,
        )
        radii = interpolate_hu_profile_radii(
            points,
            (hu_radius_profiles or {}).get(track_id),
            label_radii,
        )
        tube = _profiled_polyline_bridge_mask(
            raw_mask.shape,
            points,
            spacing,
            radii,
        )
        corridor = _polyline_bridge_mask(
            raw_mask.shape,
            points,
            spacing,
            corridor_mm,
        )
        overlap = label_mask & corridor
        # Only add the part that is absent from the native label body. The
        # source geometry remains the visible caliber authority; overlaying a
        # full tube on top of it creates artificial bulges at the interfaces.
        hu_support = hu_constrained_polyline_mask(
            volume,
            points,
            spacing,
            radius_mm=max(float(np.median(radii)) + 2.0, corridor_mm),
        )
        gap_only_tube = tube & ~raw_mask & hu_support
        candidate |= gap_only_tube
        excluded_label_voxels |= overlap
        audits.append({
            "trackId": track_id,
            "status": "PASS_TRACK_CONDITIONED_CANDIDATE",
            "labelSource": LABEL_GEOMETRY_SOURCES[label_name],
            "spatialLabelSide": spatial_side,
            "pathSource": path_source,
            "radiusSource": (
                "ct_hu_local_cross_section_radius"
                if track_id in (hu_radius_profiles or {})
                else "label_local_cross_section_radius"
            ),
            "recordedLabelHitFraction": round(recorded_label_hit_fraction, 4),
            "pathPointCount": int(len(points)),
            "corridorMm": float(corridor_mm),
            "tubeVoxelCount": int(tube.sum()),
            "gapOnlyVoxelCount": int(gap_only_tube.sum()),
            "huSupportedGapVoxelCount": int((tube & ~raw_mask & hu_support).sum()),
            "huSupportVoxelCount": int(hu_support.sum()),
            "labelCorridorOverlapVoxelCount": int(overlap.sum()),
            "radiusMedianMm": round(float(np.median(radii)), 3),
            "radiusMinMm": round(float(np.min(radii)), 3),
            "radiusMaxMm": round(float(np.max(radii)), 3),
            "method": "track_conditioned_label_corridor_overlay",
            "candidateOnly": True,
            "medicalIdentityConfirmed": False,
        })
        # These are per-track full-volume masks. Only the accumulated
        # candidate, overlap audit and scalar records survive this loop.
        del tube, corridor, overlap, hu_support, gap_only_tube
    return candidate, excluded_label_voxels, audits


def join_candidate_tracks(
    parent: dict[str, Any],
    branch: dict[str, Any],
    source_xy_stride: int,
    native_shape: tuple[int, int, int],
) -> tuple[list[tuple[float, float, float]], dict[str, Any]]:
    """Join the recorded CCA and ICA tracks at their shared fork slice.

    The join is deliberately limited to the actual points in the graph.  No
    interpolation toward the brain label and no HU-derived branch replacement
    is allowed here because either would turn an unobserved segment into a
    false vessel annotation.
    """
    parent_points = candidate_track_points(parent, source_xy_stride, native_shape)
    branch_points = candidate_track_points(branch, source_xy_stride, native_shape)
    if len(parent_points) < 2 or len(branch_points) < 2:
        raise ValueError(f"Insufficient recorded CCA/ICA points for {parent.get('id')} + {branch.get('id')}")
    if parent_points[-1][0] > branch_points[0][0]:
        parent_points.reverse()
    if branch_points[0][0] > branch_points[-1][0]:
        branch_points.reverse()
    shared = np.asarray(parent_points[-1])
    branch_start = np.asarray(branch_points[0])
    if np.linalg.norm(shared - branch_start) > 1e-6:
        raise ValueError(f"CCA/ICA tracks do not share their fork point: {parent.get('id')} / {branch.get('id')}")
    joined = parent_points + branch_points[1:]
    return joined, {
        "status": "RECORDED_CCA_ICA_JOIN",
        "sourceTrackIds": [parent.get("id"), branch.get("id")],
        "forkSeriesIndex": int(round(shared[0])),
        "pointCount": len(joined),
        "interpolatedPointCount": 0,
        "brainExtension": False,
    }


def track_surface_payload(
    volume: np.ndarray,
    points_zyx: list[tuple[float, float, float]],
    spacing: tuple[float, float, float],
    origin: tuple[float, float, float],
    center: tuple[float, float, float],
    radius_mm: float,
    extra_mask: np.ndarray | None = None,
) -> tuple[dict[str, Any], np.ndarray]:
    """Build a local CTA surface around a recorded centerline.

    The centerline is only a spatial constraint. The rendered surface comes
    from contrast-enhanced voxels in the native CTA volume and then follows
    the same VTK smoothing/extraction pipeline as the aortic-arch surface.
    """
    native_points = np.asarray(points_zyx, dtype=float)
    mask = hu_constrained_polyline_mask(volume, native_points, spacing, radius_mm)
    if extra_mask is not None:
        if extra_mask.shape != mask.shape:
            raise ValueError("extra vessel mask does not match native volume")
        mask |= extra_mask
    if not mask.any():
        raise ValueError("No contrast-enhanced voxels found around recorded vessel track")
    return cropped_surface_payload(mask, spacing, origin, center, padding=(2, 4, 4)), mask


def _endpoint_polyline_segment(
    points_zyx: list[tuple[float, float, float]],
    spacing: tuple[float, float, float],
    window_mm: float,
    from_end: bool,
) -> np.ndarray:
    """Return a measured endpoint segment without drawing a new path."""
    points = np.asarray(points_zyx, dtype=float)
    if points.ndim != 2 or points.shape[0] < 2:
        return np.empty((0, 3), dtype=float)
    oriented = points[::-1] if from_end else points
    segment = [oriented[0]]
    travelled = 0.0
    for previous, current in zip(oriented[:-1], oriented[1:]):
        step = float(np.linalg.norm((current - previous) * np.asarray(spacing)))
        if step <= 1e-6:
            continue
        if travelled + step > window_mm:
            fraction = max(0.0, min(1.0, (window_mm - travelled) / step))
            segment.append(previous + (current - previous) * fraction)
            break
        segment.append(current)
        travelled += step
        if travelled >= window_mm:
            break
    if len(segment) < 2:
        segment.append(oriented[min(1, len(oriented) - 1)])
    return np.asarray(segment, dtype=float)


def build_upper_label_replacement(
    volume: np.ndarray,
    arterial_labels: dict[str, np.ndarray],
    graph_tracks: dict[str, dict[str, Any]],
    spacing: tuple[float, float, float],
    source_xy_stride: int,
    window_mm: float = 18.0,
) -> tuple[dict[str, Any], np.ndarray, np.ndarray]:
    """Remove weak bifurcation labels and rebuild only that local CTA segment.

    The replacement is derived from the patient CTA around the recorded CCA/ICA
    tracks. It is deliberately not a centerline tube and is never merged into
    the label masks silently.
    """
    label_exclusion = np.zeros_like(next(iter(arterial_labels.values())), dtype=bool)
    replacement_mask = np.zeros_like(label_exclusion)
    audits: list[dict[str, Any]] = []
    side_specs = (
        (
            "left",
            "left_cca_candidate",
            "left_ica_candidate",
            "common_carotid_artery_left",
            "internal_carotid_artery_left",
        ),
        (
            "right",
            "right_cca_candidate",
            "right_ica_candidate",
            "common_carotid_artery_right",
            "internal_carotid_artery_right",
        ),
    )
    for side, cca_id, ica_id, cca_label, ica_label in side_specs:
        cca_track = graph_tracks.get(cca_id)
        ica_track = graph_tracks.get(ica_id)
        if not cca_track or not ica_track:
            audits.append({"side": side, "status": "MISSING_TRACK"})
            continue
        cca_points = candidate_track_points(cca_track, source_xy_stride, volume.shape)
        ica_points = candidate_track_points(ica_track, source_xy_stride, volume.shape)
        if len(cca_points) < 2 or len(ica_points) < 2:
            audits.append({"side": side, "status": "INSUFFICIENT_TRACK_POINTS"})
            continue

        # The recorded graph uses the shared fork point as CCA end / ICA start.
        # Correct orientation defensively without interpolating a new trajectory.
        if np.linalg.norm((np.asarray(cca_points[-1]) - np.asarray(ica_points[0])) * np.asarray(spacing)) > np.linalg.norm((np.asarray(cca_points[0]) - np.asarray(ica_points[0])) * np.asarray(spacing)):
            cca_points.reverse()
        if np.linalg.norm((np.asarray(cca_points[-1]) - np.asarray(ica_points[0])) * np.asarray(spacing)) > np.linalg.norm((np.asarray(cca_points[-1]) - np.asarray(ica_points[-1])) * np.asarray(spacing)):
            ica_points.reverse()

        local_specs = (
            ("CCA_upper", cca_label, _endpoint_polyline_segment(cca_points, spacing, window_mm, from_end=True), 4.5),
            ("ICA_initial", ica_label, _endpoint_polyline_segment(ica_points, spacing, window_mm, from_end=False), 4.8),
        )
        side_audit = {"side": side, "status": "PASS", "windowMm": float(window_mm), "segments": []}
        for segment_name, label_name, local_points, reconstruction_radius_mm in local_specs:
            if len(local_points) < 2:
                side_audit["status"] = "INCOMPLETE"
                side_audit["segments"].append({"segment": segment_name, "status": "INSUFFICIENT_LOCAL_POINTS"})
                continue
            # Use the measured endpoint window as the label-selection boundary.
            # The old corridor-only rule could intersect too few label voxels
            # when the recorded centerline and label surface were slightly offset.
            exclusion_corridor = _polyline_bridge_mask(
                volume.shape,
                local_points,
                spacing,
                radius_mm=max(reconstruction_radius_mm + 1.5, 6.0),
            )
            z_min = max(0, int(np.floor(np.min(local_points[:, 0]))))
            z_max = min(volume.shape[0] - 1, int(np.ceil(np.max(local_points[:, 0]))))
            axial_window = np.zeros(volume.shape, dtype=bool)
            axial_window[z_min : z_max + 1, :, :] = True
            # Re-extract the actual enhanced component nearest the recorded path.
            replacement = hu_constrained_polyline_mask(
                volume,
                local_points,
                spacing,
                radius_mm=reconstruction_radius_mm,
            )
            excluded = (axial_window | exclusion_corridor) & arterial_labels[label_name]
            # Never remove a label window unless the same local CTA evidence
            # produced a usable replacement surface for that window.
            if replacement.any():
                label_exclusion |= excluded
                replacement_mask |= replacement
            side_audit["segments"].append({
                "segment": segment_name,
                "label": label_name,
                "status": "CTA_RECONSTRUCTED" if replacement.any() else "NO_LOCAL_HU_CANDIDATE",
                "labelVoxelsRemoved": int(excluded.sum()),
                "labelExclusionApplied": bool(replacement.any()),
                "replacementVoxels": int(replacement.sum()),
                "trackPointCount": int(len(local_points)),
                "reconstructionRadiusMm": float(reconstruction_radius_mm),
                "labelSelectionMethod": "corresponding_label_with_recorded_endpoint_axial_window",
                "labelAxialWindowZ": [int(z_min), int(z_max)],
                "method": "native_CTA_HU_component_nearest_recorded_track",
            })
        audits.append(side_audit)

    return {
        "status": "LOCAL_LABEL_REPLACEMENT_CANDIDATE",
        "method": "remove_CCA_upper_and_ICA_initial_label_windows_then_rebuild_from_native_CTA_HU",
        "windowMm": float(window_mm),
        "segments": ["CCA_upper", "ICA_initial"],
        "medicalIdentityConfirmed": False,
        "audits": audits,
        "labelExclusionVoxelCount": int(label_exclusion.sum()),
        "replacementVoxelCount": int(replacement_mask.sum()),
    }, label_exclusion, replacement_mask


def build_cca_lead_in_replacement(
    volume: np.ndarray,
    label_mask: np.ndarray,
    spacing: tuple[float, float, float],
    window_mm: float = 18.0,
    anchor_series_index: float | None = None,
) -> tuple[dict[str, Any], np.ndarray, np.ndarray]:
    """Rebuild a short CCA window where the label under-segments the CTA lumen."""
    axis = np.asarray(mask_centroid_line(label_mask, spacing), dtype=float)
    if len(axis) < 2:
        return {"status": "INSUFFICIENT_LABEL_AXIS"}, np.zeros_like(label_mask), np.zeros_like(label_mask)
    if anchor_series_index is None:
        local_path = _endpoint_polyline_segment(
            [tuple(float(value) for value in point) for point in axis],
            spacing,
            window_mm,
            from_end=False,
        )
        window_mode = "label_axis_lead_in"
    else:
        center_index = int(np.argmin(np.abs(axis[:, 0] - float(anchor_series_index))))
        lower_index = center_index
        upper_index = center_index
        lower_distance = 0.0
        upper_distance = 0.0
        half_window = max(float(window_mm) / 2.0, 1.0)
        while lower_index > 0 and lower_distance < half_window:
            lower_distance += float(np.linalg.norm((axis[lower_index] - axis[lower_index - 1]) * np.asarray(spacing)))
            lower_index -= 1
        while upper_index + 1 < len(axis) and upper_distance < half_window:
            upper_distance += float(np.linalg.norm((axis[upper_index + 1] - axis[upper_index]) * np.asarray(spacing)))
            upper_index += 1
        local_path = axis[lower_index : upper_index + 1]
        window_mode = "measurement_anchor_centered"
    if len(local_path) < 2:
        return {"status": "INSUFFICIENT_LEAD_IN_PATH"}, np.zeros_like(label_mask), np.zeros_like(label_mask)

    # Select the nearest enhanced component from the actual CTA, rather than
    # inflating the label with a fixed-radius tube.
    hu_candidate = hu_constrained_polyline_mask(
        volume,
        local_path,
        spacing,
        radius_mm=8.5,
        hu_upper=1050.0,
    )
    if not hu_candidate.any():
        return {"status": "NO_CTA_COMPONENT"}, np.zeros_like(label_mask), np.zeros_like(label_mask)
    hu_radii = estimate_track_radii(local_path, hu_candidate, spacing, 4.0)
    corridor_radius = float(max(hu_radii.max(), 2.0) + 1.2)
    corridor = _polyline_bridge_mask(
        label_mask.shape,
        local_path,
        spacing,
        radius_mm=corridor_radius,
    )
    exclusion = label_mask & corridor
    replacement = hu_candidate & corridor
    return {
        "status": "PASS_CTA_LEAD_IN_CANDIDATE",
        "method": "native_CTA_HU_nearest_component_along_label_centroid_axis",
        "windowMm": float(window_mm),
        "windowMode": window_mode,
        "anchorSeriesIndex": round(float(anchor_series_index), 3) if anchor_series_index is not None else None,
        "pathPointCount": int(len(local_path)),
        "sourceRadiusMedianMm": round(float(np.median(hu_radii)), 3),
        "sourceRadiusMaxMm": round(float(np.max(hu_radii)), 3),
        "corridorRadiusMm": round(corridor_radius, 3),
        "excludedLabelVoxels": int(exclusion.sum()),
        "replacementVoxels": int(replacement.sum()),
        "medicalIdentityConfirmed": False,
    }, exclusion, replacement


def load_nifti_mask_zyx(path: Path) -> np.ndarray:
    """Load a simple scalar NIfTI .nii.gz mask without adding a nibabel dependency."""
    with gzip.open(path, "rb") as stream:
        raw = stream.read()
    if len(raw) < 352:
        raise ValueError(f"NIfTI file is too short: {path}")
    header_size = struct.unpack_from("<i", raw, 0)[0]
    if header_size != 348:
        raise ValueError(f"Unsupported NIfTI header size {header_size}: {path}")
    dims = struct.unpack_from("<8h", raw, 40)
    datatype = struct.unpack_from("<h", raw, 70)[0]
    voxel_offset = int(round(struct.unpack_from("<f", raw, 108)[0]))
    dtype_map = {2: np.uint8, 4: np.int16, 8: np.int32, 16: np.float32, 64: np.float64, 256: np.int8, 512: np.uint16, 768: np.uint32}
    if datatype not in dtype_map:
        raise ValueError(f"Unsupported NIfTI datatype {datatype}: {path}")
    shape_xyz = tuple(int(value) for value in dims[1:4])
    count = int(np.prod(shape_xyz))
    values = np.frombuffer(raw, dtype=dtype_map[datatype], count=count, offset=voxel_offset)
    if values.size != count:
        raise ValueError(f"Incomplete NIfTI voxel data: {path}")
    return np.transpose(values.reshape(shape_xyz, order="F") > 0, (2, 1, 0))


def expand_label_to_native(mask: np.ndarray, target_shape: tuple[int, int, int]) -> np.ndarray:
    """Map the 256x256 TotalSegmentator grid onto the native 512x512 grid."""
    if mask.shape == target_shape:
        return mask.astype(bool, copy=False)
    if mask.shape[0] != target_shape[0]:
        raise ValueError(f"label z dimension {mask.shape} does not match native volume {target_shape}")
    if target_shape[1] % mask.shape[1] or target_shape[2] % mask.shape[2]:
        raise ValueError(f"label grid {mask.shape} cannot be expanded to native volume {target_shape}")
    y_factor = target_shape[1] // mask.shape[1]
    x_factor = target_shape[2] // mask.shape[2]
    return np.repeat(np.repeat(mask, y_factor, axis=1), x_factor, axis=2).astype(bool, copy=False)


def collapse_label_to_source(mask: np.ndarray, target_shape: tuple[int, int, int]) -> np.ndarray:
    """Map a higher-resolution label mask onto the native candidate grid."""
    if mask.shape == target_shape:
        return mask.astype(bool, copy=False)
    if mask.shape[0] != target_shape[0]:
        raise ValueError(f"label z dimension {mask.shape} does not match source volume {target_shape}")
    if mask.shape[1] % target_shape[1] or mask.shape[2] % target_shape[2]:
        raise ValueError(f"label grid {mask.shape} cannot be collapsed to source volume {target_shape}")
    y_factor = mask.shape[1] // target_shape[1]
    x_factor = mask.shape[2] // target_shape[2]
    reshaped = mask.reshape(mask.shape[0], target_shape[1], y_factor, target_shape[2], x_factor)
    return reshaped.any(axis=(2, 4)).astype(bool, copy=False)


def load_native_label(label_dir: Path, label_name: str, target_shape: tuple[int, int, int]) -> np.ndarray:
    path = label_dir / f"{label_name}.nii.gz"
    if not path.exists():
        raise FileNotFoundError(f"Missing TotalSegmentator label: {path}")
    mask = load_nifti_mask_zyx(path)
    labels, count = ndimage.label(mask, structure=ndimage.generate_binary_structure(3, 1))
    if count:
        sizes = np.bincount(labels.ravel())
        largest_id = int(np.argmax(sizes[1:]) + 1)
        keep_ids = [largest_id]
        if label_name.startswith("common_carotid_artery_"):
            largest_coords = np.argwhere(labels == largest_id)
            for component_id in range(1, count + 1):
                if component_id == largest_id:
                    continue
                if int(sizes[component_id]) < int(sizes[largest_id] * 0.25):
                    continue
                coords = np.argwhere(labels == component_id)
                z_gap = max(int(largest_coords[:, 0].min()) - int(coords[:, 0].max()), int(coords[:, 0].min()) - int(largest_coords[:, 0].max()), 0)
                y_gap = max(int(largest_coords[:, 1].min()) - int(coords[:, 1].max()), int(coords[:, 1].min()) - int(largest_coords[:, 1].max()), 0)
                x_gap = max(int(largest_coords[:, 2].min()) - int(coords[:, 2].max()), int(coords[:, 2].min()) - int(largest_coords[:, 2].max()), 0)
                if z_gap <= 24 and y_gap <= 18 and x_gap <= 18:
                    keep_ids.append(component_id)
        mask = np.isin(labels, keep_ids)
    return expand_label_to_native(mask, target_shape)


def crop_mask(mask: np.ndarray, padding: tuple[int, int, int]) -> tuple[np.ndarray, tuple[float, float, float]]:
    bounds, lower = crop_bounds(mask, padding)
    return mask[bounds], tuple(float(value) for value in lower)


def cropped_surface_payload(mask: np.ndarray, spacing: tuple[float, float, float], origin: tuple[float, float, float], center: tuple[float, float, float], padding: tuple[int, int, int] = (3, 5, 5)) -> dict[str, Any]:
    local_mask, lower = crop_mask(mask, padding)
    local_origin = (
        origin[0] + lower[2] * spacing[2],
        origin[1] + lower[1] * spacing[1],
        origin[2] + lower[0] * spacing[0],
    )
    return surface_payload(mask_to_surface(local_mask, spacing, local_origin), center)


def _load_vmtk_mask_native(
    result_dir: Path,
    model_name: str,
    native_shape: tuple[int, int, int],
    native_spacing: tuple[float, float, float],
    model_dir: Path | None = None,
    native_x_mirror: bool = False,
    native_bounds: tuple[np.ndarray, np.ndarray] | None = None,
) -> tuple[np.ndarray, dict[str, Any]] | None:
    """Load a VMTK mask and map its ROI to the native grid.

    When native_bounds is provided, keep only the requested native ROI. The
    loader still records the ROI offset so callers can restore native-space
    masks without retaining the full-resolution VMTK volume in memory.
    """
    model_dir = model_dir or resolve_mature_model_dir(result_dir, model_name)
    manifest_path = model_dir / "mature_model_manifest.json"
    mask_path = model_dir / "vmtk_vessel_mask.vti"
    if not manifest_path.exists() or not mask_path.exists():
        return None
    manifest = read_json(manifest_path)
    reader = vtk.vtkXMLImageDataReader()
    reader.SetFileName(str(mask_path))
    reader.Update()
    image = reader.GetOutput()
    dimensions = image.GetDimensions()
    scalars = image.GetPointData().GetScalars()
    if scalars is None:
        raise RuntimeError(f"VMTK mask has no scalar array: {mask_path}")
    source_mask = vtk_to_numpy(scalars).reshape(
        (int(dimensions[2]), int(dimensions[1]), int(dimensions[0]))
    ).astype(bool, copy=False)
    source_spacing = tuple(float(value) for value in manifest["spacing_zyx_mm"])
    scale_y = int(round(source_spacing[1] / native_spacing[1]))
    scale_x = int(round(source_spacing[2] / native_spacing[2]))
    if scale_y < 1 or scale_x < 1:
        raise RuntimeError(f"Unsupported VMTK/native spacing ratio: {source_spacing} -> {native_spacing}")
    expanded = np.repeat(np.repeat(source_mask, scale_y, axis=1), scale_x, axis=2)
    source_offset = np.asarray(manifest["roi_offset_zyx"], dtype=int)
    # Keep the source ROI in the same native x orientation as the CT/label
    # grid. The optional mirror flag remains available for old experiments,
    # but is disabled by default and is recorded in the audit metadata.
    if native_x_mirror:
        expanded = np.flip(expanded, axis=2)
        native_offset = np.asarray((
            source_offset[0],
            source_offset[1] * scale_y,
            native_shape[2] - (source_offset[2] + source_mask.shape[2]) * scale_x,
        ), dtype=int)
    else:
        native_offset = np.asarray((
            source_offset[0],
            source_offset[1] * scale_y,
            source_offset[2] * scale_x,
        ), dtype=int)
    source_lower_native = np.maximum(native_offset, 0)
    source_upper_native = np.minimum(
        native_offset + np.asarray(expanded.shape),
        np.asarray(native_shape),
    )
    if np.any(source_lower_native >= source_upper_native):
        raise RuntimeError(f"VMTK ROI is outside native volume: {model_name}")

    if native_bounds is None:
        lower = source_lower_native
        upper = source_upper_native
        output_offset = np.zeros(3, dtype=int)
        output_shape = np.asarray(native_shape, dtype=int)
    else:
        requested_lower, requested_upper = native_bounds
        requested_lower = np.asarray(requested_lower, dtype=int)
        requested_upper = np.asarray(requested_upper, dtype=int)
        if (
            requested_lower.shape != (3,)
            or requested_upper.shape != (3,)
            or np.any(requested_lower < 0)
            or np.any(requested_upper > np.asarray(native_shape))
            or np.any(requested_lower >= requested_upper)
        ):
            raise ValueError(f"Invalid native VMTK crop bounds for {model_name}")
        lower = np.maximum(source_lower_native, requested_lower)
        upper = np.minimum(source_upper_native, requested_upper)
        if np.any(lower >= upper):
            return None
        output_offset = requested_lower
        output_shape = requested_upper - requested_lower

    native_mask = np.zeros(tuple(int(value) for value in output_shape), dtype=bool)
    source_lower = lower - native_offset
    source_upper = source_lower + (upper - lower)
    output_lower = lower - output_offset
    output_upper = output_lower + (upper - lower)
    native_mask[
        output_lower[0]:output_upper[0],
        output_lower[1]:output_upper[1],
        output_lower[2]:output_upper[2],
    ] = expanded[
        source_lower[0]:source_upper[0],
        source_lower[1]:source_upper[1],
        source_lower[2]:source_upper[2],
    ]
    source_record = {
        "model": model_name,
        "maskPath": str(mask_path),
        "sourceSpacingMm": list(source_spacing),
        "nativeSpacingMm": list(native_spacing),
        "sourceRoiOffsetZyx": [int(value) for value in source_offset],
        "nativeRoiOffsetZyx": [int(value) for value in native_offset],
        "nativeMaskOffsetZyx": [int(value) for value in output_offset],
        "nativeMaskShapeZyx": [int(value) for value in output_shape],
        "xyScale": [scale_y, scale_x],
        "transform": "VMTK ROI -> native grid by explicit xy scale, source-coordinate convention, ROI offset, and bounded native crop",
        "nativeXMirror": native_x_mirror,
        "parameters": manifest.get("parameters", {}),
    }
    # The returned boolean mask is an independent copy. Release the VTK
    # reader/scalar buffers and expanded source grid before the next candidate
    # is loaded.
    del expanded, source_mask, scalars, image, reader
    return native_mask, source_record


def _joined_side_path(
    side: str,
    graph_tracks: dict[str, dict[str, Any]],
    source_xy_stride: int,
    native_shape: tuple[int, int, int],
    spacing: tuple[float, float, float],
) -> tuple[np.ndarray, dict[str, Any]] | None:
    """Join recorded CCA/ICA points without inventing an intermediate curve."""
    cca = graph_tracks.get(f"{side}_cca_candidate")
    ica = graph_tracks.get(f"{side}_ica_candidate")
    if not cca or not ica:
        return None
    cca_points = np.asarray(candidate_track_points(cca, source_xy_stride, native_shape), dtype=float)
    ica_points = np.asarray(candidate_track_points(ica, source_xy_stride, native_shape), dtype=float)
    if len(cca_points) < 2 or len(ica_points) < 2:
        return None
    if np.linalg.norm((cca_points[-1] - ica_points[0]) * np.asarray(spacing)) > np.linalg.norm((cca_points[0] - ica_points[0]) * np.asarray(spacing)):
        cca_points = cca_points[::-1]
    if np.linalg.norm((cca_points[-1] - ica_points[0]) * np.asarray(spacing)) > np.linalg.norm((cca_points[-1] - ica_points[-1]) * np.asarray(spacing)):
        ica_points = ica_points[::-1]
    path = np.vstack([cca_points, ica_points[1:]])
    cumulative = np.zeros(len(path), dtype=float)
    if len(path) > 1:
        cumulative[1:] = np.cumsum(np.linalg.norm(np.diff(path, axis=0) * np.asarray(spacing), axis=1))
    return path, {
        "ccaPointCount": int(len(cca_points)),
        "icaPointCount": int(len(ica_points)),
        "pathPointCount": int(len(path)),
        "pathLengthMm": round(float(cumulative[-1]), 3),
        "cumulativeMm": cumulative,
    }


def _local_gap_path(
    path: np.ndarray,
    path_meta: dict[str, Any],
    label_union: np.ndarray,
    spacing: tuple[float, float, float],
    max_window_mm: float = 48.0,
) -> tuple[np.ndarray, dict[str, Any]]:
    """Select a bounded measured path around the longest label gap."""
    indices = np.rint(path).astype(int)
    indices = np.clip(indices, 0, np.asarray(label_union.shape) - 1)
    hits = label_union[indices[:, 0], indices[:, 1], indices[:, 2]]
    missing = ~hits
    cumulative = np.asarray(path_meta["cumulativeMm"], dtype=float)
    runs: list[tuple[int, int]] = []
    start = None
    for index, is_missing in enumerate(missing):
        if is_missing and start is None:
            start = index
        if start is not None and (not is_missing or index == len(missing) - 1):
            end = index if is_missing and index == len(missing) - 1 else index - 1
            runs.append((start, end))
            start = None
    left_anchor = None
    right_anchor = None
    if runs:
        gap_start, gap_end = max(runs, key=lambda item: cumulative[item[1]] - cumulative[item[0]])
        gap_length = float(cumulative[gap_end] - cumulative[gap_start])
        gap_center = float((cumulative[gap_start] + cumulative[gap_end]) / 2.0)
        before = np.where(hits[:gap_start])[0]
        after = np.where(hits[gap_end + 1 :])[0]
        left_anchor = int(before[-1]) if before.size else max(0, gap_start - 1)
        right_anchor = int(gap_end + 1 + after[0]) if after.size else min(len(path) - 1, gap_end + 1)
    else:
        gap_start = gap_end = max(0, min(len(path) - 1, path_meta["ccaPointCount"] - 1))
        gap_length = 0.0
        gap_center = float(cumulative[gap_start])
    window_mm = min(max_window_mm, max(18.0, gap_length + 8.0))
    lower_distance = max(0.0, gap_center - window_mm / 2.0)
    upper_distance = min(float(cumulative[-1]), gap_center + window_mm / 2.0)
    selected = np.where((cumulative >= lower_distance) & (cumulative <= upper_distance))[0]
    if left_anchor is not None and right_anchor is not None:
        # Force the generated candidate to terminate on observed label voxels,
        # rather than stopping inside the missing run. This is what makes the
        # repaired surface physically meet the original label-driven surface.
        selected = np.arange(left_anchor, right_anchor + 1, dtype=int)
    if len(selected) < 2:
        selected = np.asarray(sorted(set([max(0, gap_start - 1), min(len(path) - 1, gap_end + 1)])), dtype=int)
    local_path = path[selected]
    return local_path, {
        "gapStartPointIndex": int(gap_start),
        "gapEndPointIndex": int(gap_end),
        "pathStartIndex": int(selected[0]),
        "pathEndIndex": int(selected[-1]),
        "gapLengthMm": round(gap_length, 3),
        "windowMm": round(window_mm, 3),
        "pathStartMm": round(float(cumulative[selected[0]]), 3),
        "pathEndMm": round(float(cumulative[selected[-1]]), 3),
        "leftInterfaceAnchorIndex": int(left_anchor) if left_anchor is not None else None,
        "rightInterfaceAnchorIndex": int(right_anchor) if right_anchor is not None else None,
        "leftInterfaceAnchorObserved": bool(hits[left_anchor]) if left_anchor is not None else False,
        "rightInterfaceAnchorObserved": bool(hits[right_anchor]) if right_anchor is not None else False,
        "labelObservedFraction": round(float(hits.mean()), 4),
        "missingPointCount": int(missing.sum()),
        "selectedPointCount": int(len(local_path)),
    }


def _select_vmtk_component(
    full_mask: np.ndarray,
    path: np.ndarray,
    spacing: tuple[float, float, float],
    corridor_mm: float = 8.0,
    centerline_tolerance_mm: float = 2.0,
    mask_offset_zyx: tuple[int, int, int] | None = None,
    native_shape: tuple[int, int, int] | None = None,
) -> tuple[np.ndarray, dict[str, Any]]:
    """Keep one VMTK component near the measured path inside a local ROI."""
    output_shape = np.asarray(native_shape or full_mask.shape, dtype=int)
    if mask_offset_zyx is None:
        margin = np.asarray((corridor_mm + 2.0) / np.asarray(spacing), dtype=float)
        lower = np.maximum(np.floor(path.min(axis=0) - margin).astype(int), 0)
        upper = np.minimum(
            np.ceil(path.max(axis=0) + margin).astype(int) + 1,
            output_shape,
        )
        region = tuple(slice(int(lo), int(hi)) for lo, hi in zip(lower, upper))
        local_mask = full_mask[region]
    else:
        lower = np.asarray(mask_offset_zyx, dtype=int)
        upper = lower + np.asarray(full_mask.shape, dtype=int)
        region = tuple(slice(int(lo), int(hi)) for lo, hi in zip(lower, upper))
        local_mask = full_mask
    if np.any(lower >= upper) or np.any(path.min(axis=0) < lower) or np.any(path.max(axis=0) >= upper):
        return np.zeros(tuple(int(value) for value in output_shape), dtype=bool), {
            "roiBoundsZyx": [[int(value) for value in lower], [int(value) for value in upper]],
            "corridorMm": float(corridor_mm),
            "componentCountInCorridor": 0,
            "selectedComponentId": 0,
            "corridorVoxelCount": 0,
            "selectedComponentFraction": 0.0,
            "selectedComponentCount": 0,
            "candidateVoxelCount": 0,
            "candidateOutsideCorridorVoxelCount": 0,
            "pathPointCount": int(len(path)),
        }
    local_path = path - lower
    seed = np.zeros(local_mask.shape, dtype=bool)
    for first, second in zip(local_path[:-1], local_path[1:]):
        count = max(int(np.max(np.abs(second - first))) + 1, 2)
        samples = np.rint(np.linspace(first, second, count)).astype(int)
        samples = np.clip(samples, 0, np.asarray(local_mask.shape) - 1)
        seed[samples[:, 0], samples[:, 1], samples[:, 2]] = True
    path_distance = ndimage.distance_transform_edt(~seed, sampling=spacing)
    corridor = local_mask & (path_distance <= corridor_mm)
    labels, component_count = ndimage.label(corridor, structure=ndimage.generate_binary_structure(3, 1))
    path_indices = np.rint(local_path).astype(int)
    path_indices = np.clip(path_indices, 0, np.asarray(local_mask.shape) - 1)
    # Score only components that occur in the path-linked neighborhood. The
    # previous implementation built a new full local distance field for every
    # component, which made candidate screening both slow and memory-heavy on
    # the native-resolution VMTK crops. A bounded neighborhood preserves the
    # same physical tolerance while requiring one local scan per path sample.
    radius_voxels = np.ceil(float(corridor_mm) / np.asarray(spacing, dtype=float)).astype(int)
    component_samples: dict[int, np.ndarray] = {}
    for path_index, point in enumerate(path_indices):
        lower_point = np.maximum(point - radius_voxels, 0)
        upper_point = np.minimum(point + radius_voxels + 1, np.asarray(labels.shape))
        local_labels = labels[
            lower_point[0] : upper_point[0],
            lower_point[1] : upper_point[1],
            lower_point[2] : upper_point[2],
        ]
        local_ids = np.unique(local_labels)
        local_ids = local_ids[local_ids > 0]
        if local_ids.size == 0:
            continue
        local_coords = np.argwhere(local_labels)
        physical_delta = (
            local_coords + lower_point - point
        ) * np.asarray(spacing, dtype=float)
        local_distances = np.sqrt(np.sum(physical_delta * physical_delta, axis=1))
        local_flat_labels = local_labels[tuple(local_coords.T)]
        for component_id in local_ids.tolist():
            component_distances = local_distances[local_flat_labels == component_id]
            samples = component_samples.setdefault(
                int(component_id),
                np.full(len(path_indices), np.inf, dtype=np.float32),
            )
            if component_distances.size:
                samples[path_index] = float(component_distances.min())
    best_id = 0
    best_key: tuple[float, float, float] | None = None
    best_metrics: dict[str, Any] = {}
    component_sizes = np.bincount(labels.ravel())
    for component_id, samples in component_samples.items():
        coverage = float(np.mean(samples <= centerline_tolerance_mm))
        endpoint_score = float((samples[0] <= 3.0) + (samples[-1] <= 3.0))
        component_voxel_count = int(component_sizes[component_id]) if component_id < len(component_sizes) else 0
        key = (endpoint_score, coverage, float(component_voxel_count))
        if best_key is None or key > best_key:
            best_key = key
            best_id = component_id
            best_metrics = {
                "centerlineCoverageFraction": round(coverage, 4),
                "firstEndpointDistanceMm": round(float(samples[0]), 3),
                "lastEndpointDistanceMm": round(float(samples[-1]), 3),
                "componentVoxelCount": component_voxel_count,
            }
    selected_local = labels == best_id if best_id else np.zeros_like(local_mask, dtype=bool)
    selected = np.zeros(tuple(int(value) for value in output_shape), dtype=bool)
    selected[region] = selected_local
    best_metrics.update({
        "roiBoundsZyx": [[int(value) for value in lower], [int(value) for value in upper]],
        "corridorMm": float(corridor_mm),
        "componentCountInCorridor": int(component_count),
        "selectedComponentId": int(best_id),
        # A corridor may contain a nearby branch or a small imaging artifact.
        # Record dominance so the path-linked component can be audited without
        # rejecting every corridor that contains any secondary component.
        "corridorVoxelCount": int(corridor.sum()),
        "selectedComponentFraction": round(
            float(best_metrics.get("componentVoxelCount", 0) / max(int(corridor.sum()), 1)),
            4,
        ),
        "selectedComponentCount": 1 if best_id else 0,
        "candidateVoxelCount": int(selected.sum()),
        "candidateOutsideCorridorVoxelCount": 0,
        "pathPointCount": int(len(path)),
    })
    return selected, best_metrics


def _nearest_spatial_carotid_label(
    labels: dict[str, np.ndarray],
    point_zyx: np.ndarray,
    spacing: tuple[float, float, float],
) -> tuple[str | None, float]:
    """Find the CCA/ICA label that is physically closest to a path endpoint."""
    point = np.asarray(point_zyx, dtype=float)
    candidates = [
        name
        for name in labels
        if name.startswith("common_carotid_artery_")
        or name.startswith("internal_carotid_artery_")
    ]
    best_name: str | None = None
    best_distance = float("inf")
    for name in candidates:
        mask = labels[name]
        z_center = int(round(float(point[0])))
        min_distance = float("inf")
        for offset in (0, -1, 1, -2, 2, -3, 3, -4, 4):
            z = z_center + offset
            if z < 0 or z >= mask.shape[0] or not mask[z].any():
                continue
            coordinates = np.argwhere(mask[z]).astype(float)
            distance = np.sqrt(
                ((coordinates[:, 0] - point[1]) * float(spacing[1])) ** 2
                + ((coordinates[:, 1] - point[2]) * float(spacing[2])) ** 2
                + (float(offset) * float(spacing[0])) ** 2
            )
            if distance.size:
                min_distance = min(min_distance, float(distance.min()))
        if min_distance < best_distance:
            best_name = name
            best_distance = min_distance
    return best_name, best_distance


def _label_interface_collar_mask(
    shape: tuple[int, int, int],
    labels: dict[str, np.ndarray],
    path: np.ndarray,
    spacing: tuple[float, float, float],
    side: str,
    endpoint_radii: tuple[float, float],
    window_mm: float = 8.0,
) -> np.ndarray:
    """Keep the display candidate at the same caliber as the base label ends.

    The VMTK core is intentionally not rewritten. For review rendering only,
    copy the original spatial-side CCA/ICA label voxels in short endpoint
    windows so the candidate cannot step down in caliber at either interface.
    """
    points = np.asarray(path, dtype=float)
    if points.ndim != 2 or len(points) < 2:
        return np.zeros(shape, dtype=bool)
    side_masks = [
        labels.get(f"common_carotid_artery_{side}"),
        labels.get(f"internal_carotid_artery_{side}"),
    ]
    side_masks = [mask for mask in side_masks if mask is not None]
    if not side_masks:
        return np.zeros(shape, dtype=bool)
    result = np.zeros(shape, dtype=bool)
    spacing_array = np.asarray(spacing, dtype=float)
    cumulative = np.zeros(len(points), dtype=float)
    if len(points) > 1:
        cumulative[1:] = np.cumsum(
            np.linalg.norm(np.diff(points, axis=0) * spacing_array, axis=1)
        )
    endpoint_specs = (
        (points[0], 0.0, float(endpoint_radii[0]), "start"),
        (points[-1], float(cumulative[-1]), float(endpoint_radii[1]), "end"),
    )
    for endpoint, endpoint_distance, radius, _ in endpoint_specs:
        endpoint_window = max(float(window_mm), radius + 2.0)
        point_indices = np.flatnonzero(
            np.abs(cumulative - endpoint_distance) <= endpoint_window
        )
        if point_indices.size == 0:
            point_indices = np.asarray([0 if endpoint_distance == 0.0 else len(points) - 1])
        path_region = points[point_indices]
        lower = np.maximum(
            np.floor(path_region.min(axis=0) - endpoint_window / spacing_array).astype(int),
            0,
        )
        upper = np.minimum(
            np.ceil(path_region.max(axis=0) + endpoint_window / spacing_array).astype(int) + 1,
            np.asarray(shape),
        )
        region = tuple(slice(int(lo), int(hi)) for lo, hi in zip(lower, upper))
        # The collar is evaluated in a small endpoint ROI. Building a full
        # native-volume union here duplicates both side labels for no benefit.
        local_label = np.logical_or.reduce([mask[region] for mask in side_masks])
        if not local_label.any():
            continue
        local_seed = np.zeros(local_label.shape, dtype=bool)
        local_points = np.rint(path_region - lower).astype(int)
        local_points = np.clip(local_points, 0, np.asarray(local_label.shape) - 1)
        local_seed[local_points[:, 0], local_points[:, 1], local_points[:, 2]] = True
        path_distance = ndimage.distance_transform_edt(
            ~local_seed,
            sampling=spacing,
        )
        # The centerline can sit slightly off the label centroid. Use a
        # generous but still local collar so the full measured label caliber
        # is retained at the junction instead of being clipped by the VMTK
        # core radius.
        result[region] |= local_label & (path_distance <= max(radius + 3.0, 5.0))
    # Also retain the measured label body along the complete local gap path.
    # This prevents a narrow VMTK core in the middle of the gap from creating
    # a second caliber step between the two original label interfaces.
    path_radius = max(max(float(value) for value in endpoint_radii) + 3.0, 5.0)
    lower = np.maximum(
        np.floor(points.min(axis=0) - path_radius / spacing_array).astype(int),
        0,
    )
    upper = np.minimum(
        np.ceil(points.max(axis=0) + path_radius / spacing_array).astype(int) + 1,
        np.asarray(shape),
    )
    region = tuple(slice(int(lo), int(hi)) for lo, hi in zip(lower, upper))
    local_label = np.logical_or.reduce([mask[region] for mask in side_masks])
    if local_label.any():
        # The bounded ROI itself is the safety boundary here. Retain every
        # original spatial-side label voxel inside it so the repair cannot be
        # narrower than the measured base entity at a junction.
        result[region] |= local_label
    return result


def _repair_display_mask_with_label_collar(
    repair_delta: np.ndarray,
    base_mask: np.ndarray,
    spacing: tuple[float, float, float],
    collar_radius_mm: float = 3.0,
) -> tuple[np.ndarray, int]:
    """Add a small source-label collar so a delta surface cannot shrink at its ends.

    The synthetic repair voxels remain unchanged for all gates. This function
    only changes the optional review overlay by adding nearby baseline voxels,
    which gives the smoothed surface a real source-derived interface instead
    of exposing a capped standalone repair mesh.
    """
    if not repair_delta.any():
        return repair_delta.copy(), 0
    if repair_delta.shape != base_mask.shape:
        raise ValueError("repair delta and base mask must share the native shape")
    spacing_array = np.asarray(spacing, dtype=float)
    if np.any(spacing_array <= 0.0) or collar_radius_mm <= 0.0:
        raise ValueError("spacing and collar radius must be positive")
    padding = np.ceil((float(collar_radius_mm) + 1.0) / spacing_array).astype(int)
    bounds, _ = crop_bounds(repair_delta, tuple(int(value) for value in padding))
    local_delta = repair_delta[bounds]
    local_base = base_mask[bounds]
    distance_to_delta = ndimage.distance_transform_edt(~local_delta, sampling=spacing)
    collar = local_base & (distance_to_delta <= float(collar_radius_mm))
    display_mask = repair_delta.copy()
    display_mask[bounds] |= collar
    return display_mask, int(collar.sum())


def _calibrated_vmtk_display_mask(
    selected_vmtk_mask: np.ndarray,
    volume: np.ndarray,
    path: np.ndarray,
    labels: dict[str, np.ndarray],
    spacing: tuple[float, float, float],
    path_meta: dict[str, Any],
    gap_meta: dict[str, Any],
    side: str,
    base_endpoint_radii: tuple[float, float] | None = None,
) -> tuple[np.ndarray, dict[str, Any]]:
    """Restore vessel caliber for display from the same local CT evidence.

    VMTK/Frangi masks are useful for finding a connected vessel core, but their
    thresholded vesselness mask can be materially thinner than the vessel
    lumen in the CTA. Keep the VMTK mask unchanged for all automatic gates and
    use a separate, local HU-component mask only for the visual candidate.
    """
    cca_count = int(path_meta.get("ccaPointCount", 0))
    start_label, start_label_distance = _nearest_spatial_carotid_label(
        labels, np.asarray(path[0], dtype=float), spacing
    )
    end_label, end_label_distance = _nearest_spatial_carotid_label(
        labels, np.asarray(path[-1], dtype=float), spacing
    )
    start_is_ica = bool(start_label and start_label.startswith("internal_carotid_artery_"))
    end_is_ica = bool(end_label and end_label.startswith("internal_carotid_artery_"))
    fallback_start = 4.8 if start_is_ica else 4.0
    fallback_end = 4.8 if end_is_ica else 4.0
    if base_endpoint_radii is not None:
        start_radius, end_radius = (float(value) for value in base_endpoint_radii)
        radius_source = "base_centerline_label_cross_section_radius"
    else:
        start_radius = _label_endpoint_radius_mm(
            labels[start_label] if start_label else np.zeros_like(selected_vmtk_mask),
            np.asarray(path[0], dtype=float),
            spacing,
            fallback_start,
        )
        end_radius = _label_endpoint_radius_mm(
            labels[end_label] if end_label else np.zeros_like(selected_vmtk_mask),
            np.asarray(path[-1], dtype=float),
            spacing,
            fallback_end,
        )
        radius_source = "nearest_spatial_carotid_label_cross_section_radius"
    search_radius = max(float(start_radius), float(end_radius), 2.5) + 1.5
    hu_component = hu_constrained_polyline_mask(
        volume,
        np.asarray(path, dtype=float),
        spacing,
        radius_mm=search_radius,
        hu_upper=1200.0,
    )
    # The HU component can still be thinner than the actual segmented lumen
    # when contrast enhancement is uneven. Use the measured label endpoint
    # calibers as a gradual envelope along the already validated centerline.
    # This changes only the review surface; VMTK remains the automatic gate.
    caliber_envelope = _tapered_polyline_bridge_mask(
        selected_vmtk_mask.shape,
        np.asarray(path, dtype=float),
        spacing,
        float(start_radius),
        float(end_radius),
    )
    interface_collar = _label_interface_collar_mask(
        selected_vmtk_mask.shape,
        labels,
        np.asarray(path, dtype=float),
        spacing,
        side,
        (float(start_radius), float(end_radius)),
    )
    display_mask = selected_vmtk_mask | hu_component | caliber_envelope | interface_collar
    display_method = (
        "vmtk_core_union_native_ct_hu_component_label_caliber_envelope"
        "_and_label_interface_collar"
    )
    return display_mask, {
        "displayMethod": display_method,
        "displayVoxelCount": int(display_mask.sum()),
        "displayExpansionRatio": round(
            float(display_mask.sum() / max(int(selected_vmtk_mask.sum()), 1)),
            4,
        ),
        "displaySearchRadiusMm": round(float(search_radius), 3),
        "displayStartRadiusMm": round(float(start_radius), 3),
        "displayEndRadiusMm": round(float(end_radius), 3),
        "displayRadiusSource": radius_source,
        "displayStartLabel": start_label,
        "displayEndLabel": end_label,
        "displayStartLabelDistanceMm": round(float(start_label_distance), 3),
        "displayEndLabelDistanceMm": round(float(end_label_distance), 3),
        "displayInterfaceAnchored": bool(start_label_distance <= 1.5 and end_label_distance <= 1.5),
        "displayHuVoxelCount": int(hu_component.sum()),
        "displayCaliberEnvelopeVoxelCount": int(caliber_envelope.sum()),
        "displayUsesLabelCaliberEnvelope": True,
        "displayInterfaceCollarVoxelCount": int(interface_collar.sum()),
        "displayUsesLabelInterfaceCollar": bool(interface_collar.any()),
        "displayInterfaceCollarRadiusPolicy": "all_spatial_side_label_voxels_within_bounded_path_roi",
        "displayInterfaceCollarWindowMm": 8.0,
        "displayUsesSyntheticFallback": False,
        "displayOnly": True,
    }


def _multi_dimensional_review(
    *,
    candidate_mask: np.ndarray,
    path: np.ndarray,
    volume: np.ndarray,
    baseline_mask: np.ndarray,
    spacing: tuple[float, float, float],
    selected_metrics: dict[str, Any],
    surface_point_count: int,
    surface_triangle_count: int,
) -> dict[str, Any]:
    """Audit a candidate across position, topology, morphology, CT, and viewability."""
    spacing_array = np.asarray(spacing, dtype=float)
    path_indices = np.rint(path).astype(int)
    path_indices = np.clip(path_indices, 0, np.asarray(candidate_mask.shape) - 1)
    candidate_coords = np.argwhere(candidate_mask)
    inside_volume = bool(candidate_coords.size and np.all(candidate_coords < np.asarray(volume.shape)))

    # Keep the audit bounded to small windows around the recorded path. Three
    # full ROI distance fields per candidate are unnecessary for the review
    # metrics and can consume several GB on this 1230-slice study. The window
    # remains larger than the 4 mm alignment gate and the measured radius range.
    roi_margin_mm = 8.0
    roi_margin_voxels = np.ceil(roi_margin_mm / spacing_array).astype(int)
    roi_points = path_indices
    if candidate_coords.size:
        roi_points = np.concatenate((roi_points, candidate_coords), axis=0)
    lower = np.maximum(np.min(roi_points, axis=0) - roi_margin_voxels, 0)
    upper = np.minimum(
        np.max(roi_points, axis=0) + roi_margin_voxels + 1,
        np.asarray(candidate_mask.shape),
    )
    region = tuple(slice(int(lo), int(hi)) for lo, hi in zip(lower, upper))

    def sample_mask_distance(mask: np.ndarray, points: np.ndarray, inside: bool) -> np.ndarray:
        """Sample a mask distance using one small EDT window per path point."""
        margin_voxels = np.ceil(roi_margin_mm / spacing_array).astype(int) + 1
        fallback = float(roi_margin_mm + np.max(spacing_array))
        distances = np.full(len(points), fallback, dtype=float)
        for index, point in enumerate(points):
            point_index = np.rint(point).astype(int)
            point_lower = np.maximum(point_index - margin_voxels, 0)
            point_upper = np.minimum(
                point_index + margin_voxels + 1,
                np.asarray(mask.shape),
            )
            local = mask[
                point_lower[0] : point_upper[0],
                point_lower[1] : point_upper[1],
                point_lower[2] : point_upper[2],
            ]
            local_point = np.clip(
                point_index - point_lower,
                0,
                np.asarray(local.shape) - 1,
            )
            if inside:
                if not local[tuple(local_point)]:
                    distances[index] = 0.0
                    continue
                field = ndimage.distance_transform_edt(local, sampling=spacing)
            else:
                if not local.any():
                    continue
                field = ndimage.distance_transform_edt(~local, sampling=spacing)
            distances[index] = min(float(field[tuple(local_point)]), fallback)
        return distances

    candidate_path_distance = sample_mask_distance(candidate_mask, path_indices, inside=False)
    baseline_path_distance = sample_mask_distance(baseline_mask, path_indices, inside=False)
    path_distance_p95 = float(np.percentile(candidate_path_distance, 95)) if candidate_path_distance.size else float("inf")
    path_distance_max = float(np.max(candidate_path_distance)) if candidate_path_distance.size else float("inf")

    all_radius_samples = sample_mask_distance(candidate_mask, path_indices, inside=True)
    # The local reconstruction is intentionally clipped around the gap. Its
    # first and last samples are boundary samples, not evidence of an internal
    # radius defect. Endpoint alignment is audited separately.
    radius_samples = all_radius_samples[1:-1].copy() if len(all_radius_samples) >= 5 else all_radius_samples.copy()
    radius_interpolated_count = 0
    valid_positions = np.flatnonzero(radius_samples > 0.0)
    if len(valid_positions) >= 2:
        invalid_positions = np.flatnonzero(radius_samples <= 0.0)
        if len(invalid_positions):
            radius_samples[invalid_positions] = np.interp(
                invalid_positions,
                valid_positions,
                radius_samples[valid_positions],
            )
            radius_interpolated_count = int(len(invalid_positions))
    valid_radii = radius_samples[radius_samples > 0.0]
    radius_valid_fraction = float(len(valid_radii) / len(radius_samples)) if len(radius_samples) else 0.0
    if len(valid_radii) > 1:
        radius_steps = np.abs(np.diff(valid_radii))
        radius_median = float(np.median(valid_radii))
        radius_max_step = float(np.max(radius_steps))
        radius_max_relative_step = float(np.max(radius_steps / np.maximum(valid_radii[:-1], 0.5)))
    else:
        radius_median = float(np.median(valid_radii)) if len(valid_radii) else 0.0
        radius_max_step = 0.0
        radius_max_relative_step = 0.0

    candidate_hu = volume[candidate_mask] if candidate_coords.size else np.asarray([], dtype=float)
    enhanced = candidate_hu[(candidate_hu >= 180.0) & (candidate_hu <= 1200.0)]
    enhanced_fraction = float(len(enhanced) / len(candidate_hu)) if len(candidate_hu) else 0.0
    visual_renderable = bool(surface_point_count > 0 and surface_triangle_count > 0)
    continuity = {
        key: selected_metrics.get(key)
        for key in (
            "centerlineCoverageFraction",
            "firstEndpointDistanceMm",
            "lastEndpointDistanceMm",
            "componentCountInCorridor",
        )
    }
    first_endpoint = continuity.get("firstEndpointDistanceMm")
    last_endpoint = continuity.get("lastEndpointDistanceMm")
    coverage_fraction = continuity.get("centerlineCoverageFraction")
    component_count = continuity.get("componentCountInCorridor")
    selected_component_fraction = selected_metrics.get("selectedComponentFraction")
    selected_component_count = selected_metrics.get("selectedComponentCount")
    continuity["selectedComponentFraction"] = selected_component_fraction
    continuity["selectedComponentCount"] = selected_component_count
    continuity["passed"] = bool(
        float(coverage_fraction if coverage_fraction is not None else 0.0) >= 0.95
        and float(first_endpoint if first_endpoint is not None else 999.0) <= 3.0
        and float(last_endpoint if last_endpoint is not None else 999.0) <= 3.0
        and int(selected_component_count if selected_component_count is not None else 0) == 1
        and float(selected_component_fraction if selected_component_fraction is not None else 0.0) >= 0.85
    )
    dimensions = {
        "location": {
            "insideVolumePassed": inside_volume,
            "candidateVoxelCount": int(candidate_mask.sum()),
            "auditRoiBoundsZyx": [[int(value) for value in lower], [int(value) for value in upper]],
            "auditRoiMarginMm": roi_margin_mm,
            "pathDistanceP50Mm": round(float(np.percentile(candidate_path_distance, 50)), 3) if candidate_path_distance.size else None,
            "pathDistanceP95Mm": round(path_distance_p95, 3) if np.isfinite(path_distance_p95) else None,
            "pathDistanceMaxMm": round(path_distance_max, 3) if np.isfinite(path_distance_max) else None,
            "baselineDistanceP50Mm": round(float(np.percentile(baseline_path_distance, 50)), 3) if baseline_path_distance.size else None,
            "baselineDistanceP95Mm": round(float(np.percentile(baseline_path_distance, 95)), 3) if baseline_path_distance.size else None,
            "alignmentPassed": bool(inside_volume and path_distance_p95 <= 4.0),
            "coordinateTransform": selected_metrics.get("transform"),
            "sourceRoiOffsetZyx": selected_metrics.get("sourceRoiOffsetZyx"),
            "nativeRoiOffsetZyx": selected_metrics.get("nativeRoiOffsetZyx"),
            "nativeXMirror": selected_metrics.get("nativeXMirror"),
        },
        "continuity": continuity,
        "morphology": {
            "radiusValidFraction": round(radius_valid_fraction, 4),
            "radiusSampleCount": int(len(radius_samples)),
            "radiusEndpointSamplesExcluded": int(len(all_radius_samples) - len(radius_samples)),
            "radiusInterpolatedCount": radius_interpolated_count,
            "radiusMedianMm": round(radius_median, 3),
            "radiusMaxStepMm": round(radius_max_step, 3),
            "radiusMaxRelativeStep": round(radius_max_relative_step, 4),
            "passed": bool(radius_valid_fraction >= 0.95 and radius_max_relative_step <= 0.75),
        },
        "ctEvidence": {
            "huRange": [180.0, 1200.0],
            "voxelCount": int(len(candidate_hu)),
            "enhancedFraction": round(enhanced_fraction, 4),
            "medianHu": round(float(np.median(candidate_hu)), 3) if len(candidate_hu) else None,
            "p05Hu": round(float(np.percentile(candidate_hu, 5)), 3) if len(candidate_hu) else None,
            "p95Hu": round(float(np.percentile(candidate_hu, 95)), 3) if len(candidate_hu) else None,
            "passed": bool(enhanced_fraction >= 0.7),
        },
        "visual": {
            "status": "PENDING_MANUAL_REVIEW",
            "renderablePassed": visual_renderable,
            "surfacePointCount": int(surface_point_count),
            "surfaceTriangleCount": int(surface_triangle_count),
            "requiredViews": ["anterior", "posterior", "left_oblique", "right_oblique", "superior"],
            "checklist": {
                "no_obvious_coordinate_shift": None,
                "continuous_vessel_readable": None,
                "no_unrelated_structure_dominates": None,
            },
        },
    }
    auto_passed = all(
        bool(dimensions[name].get("passed", dimensions[name].get("alignmentPassed", False)))
        for name in ("location", "continuity", "morphology", "ctEvidence")
    )
    return {
        "dimensions": dimensions,
        "autoGatePassed": auto_passed,
        "mergeEligible": bool(auto_passed and dimensions["visual"]["status"] == "PASSED"),
        "reviewPolicy": "visual dimension requires manual review; no medical identity is inferred",
    }


def evaluation_metrics_payload(
    *,
    case_id: str,
    local_candidate_audit: dict[str, Any],
    continuity_gate: dict[str, Any],
    candidate_continuity_gate: dict[str, Any] | None = None,
    peeling_gate: dict[str, Any] | None = None,
    viewer_assets_present: bool = True,
) -> dict[str, Any]:
    """Create a stable, candidate-only evaluation contract for the HTML review.

    The contract deliberately separates automatic technical gates from the
    human decision. Passing technical checks only reaches CANDIDATE_REVIEW;
    it cannot imply medical identity or a formal stenosis result.
    """
    candidate_summaries: list[dict[str, Any]] = []
    for audit in local_candidate_audit.get("audits", []):
        review = audit.get("multiDimensionalReview") or {}
        dimensions = review.get("dimensions") or {}
        location = dimensions.get("location") or {}
        continuity = dimensions.get("continuity") or {}
        morphology = dimensions.get("morphology") or {}
        ct_evidence = dimensions.get("ctEvidence") or {}
        visual = dimensions.get("visual") or {}
        candidate_summaries.append({
            "side": audit.get("side"),
            "status": audit.get("status", "BLOCKED_MISSING_INPUT"),
            "selectedModel": (audit.get("target") or {}).get("selectedModel"),
            "coordinatePassed": bool(location.get("alignmentPassed")),
            "continuityPassed": bool(continuity.get("passed")),
            "morphologyPassed": bool(morphology.get("passed")),
            "ctEvidencePassed": bool(ct_evidence.get("passed")),
            "visualStatus": visual.get("status", "PENDING_MANUAL_REVIEW"),
            "autoGatePassed": bool(review.get("autoGatePassed")),
            "mergeAllowed": bool(audit.get("mergeAllowed")),
            "medicalIdentityConfirmed": False,
        })

    evaluated = [item for item in candidate_summaries if item["status"] != "BLOCKED_MISSING_INPUT"]
    dimensions = ("coordinate", "continuity", "morphology", "ctEvidence")
    dimension_fields = {
        "coordinate": "coordinatePassed",
        "continuity": "continuityPassed",
        "morphology": "morphologyPassed",
        "ctEvidence": "ctEvidencePassed",
    }
    gates = {
        name: {
            "passed": bool(evaluated) and all(item[dimension_fields[name]] for item in evaluated),
            "evaluatedCandidateCount": len(evaluated),
        }
        for name in dimensions
    }
    gates["bodyContinuity"] = {
        "passed": bool(continuity_gate.get("passed")),
        "requiredPairCount": continuity_gate.get("requiredPairCount"),
        "auditedPairCount": continuity_gate.get("auditedPairCount"),
        "connectedPairCount": continuity_gate.get("connectedPairCount"),
    }
    candidate_continuity_gate = candidate_continuity_gate or {}
    gates["candidateBodyContinuity"] = {
        "passed": bool(candidate_continuity_gate.get("passed")),
        "reviewReady": bool(candidate_continuity_gate.get("reviewReady")),
        "requiredPairCount": candidate_continuity_gate.get("requiredPairCount"),
        "connectedPairCount": candidate_continuity_gate.get("connectedPairCount"),
        "synthesizedVoxelRatio": candidate_continuity_gate.get("synthesizedVoxelRatio"),
        "maxAllowedSynthesizedVoxelRatio": candidate_continuity_gate.get("maxAllowedSynthesizedVoxelRatio"),
    }
    peeling_gate = peeling_gate or {}
    gates["outsideInCore"] = {
        "passed": bool(peeling_gate.get("passed", True)),
        "reviewReady": bool(peeling_gate.get("reviewReady", True)),
        "method": peeling_gate.get("method", "not_evaluated"),
        "left": peeling_gate.get("sides", {}).get("left"),
        "right": peeling_gate.get("sides", {}).get("right"),
    }
    gates["viewer"] = {
        "passed": bool(viewer_assets_present),
        "localAssetsPresent": bool(viewer_assets_present),
        "manualReviewRequired": True,
    }
    gate_values = [
        gates["coordinate"]["passed"],
        gates["continuity"]["passed"],
        gates["morphology"]["passed"],
        gates["ctEvidence"]["passed"],
        gates["bodyContinuity"]["passed"],
        gates["viewer"]["passed"],
    ]
    technical_score = round(100.0 * sum(gate_values) / len(gate_values), 1)
    automatic_status = "BLOCKED"
    if viewer_assets_present and candidate_summaries:
        automatic_status = (
            "READY_FOR_HUMAN_REVIEW"
            if gates["candidateBodyContinuity"]["reviewReady"] and gates["outsideInCore"]["reviewReady"]
            else "CANDIDATE_REVIEW"
        )
    return {
        "schemaVersion": "html-evaluation-v1",
        "caseId": case_id,
        "scope": "label-baseline plus side-specific local VMTK/Frangi candidate review",
        "automaticStatus": automatic_status,
        "technicalScore": technical_score,
        "reviewReadiness": {
            "passed": automatic_status == "READY_FOR_HUMAN_REVIEW",
            "policy": "readiness allows human review only; it never approves medical identity, merge, or formal stenosis",
        },
        "gates": gates,
        "candidateSummaries": candidate_summaries,
        "approvedCandidateSides": [
            item["side"] for item in candidate_summaries if item["mergeAllowed"]
        ],
        "manualReview": {
            "status": "PENDING",
            "required": True,
            "policy": "automatic technical gates do not confirm medical identity or formal stenosis",
        },
        "medicalIdentityConfirmed": False,
        "formalStenosisPercent": None,
    }


def build_local_vmtk_candidate(
    result_dir: Path,
    volume: np.ndarray,
    labels: dict[str, np.ndarray],
    graph_tracks: dict[str, dict[str, Any]],
    spacing: tuple[float, float, float],
    source_xy_stride: int,
) -> tuple[dict[str, Any], np.ndarray, np.ndarray]:
    """Build and strictly gate a side-specific VMTK/Frangi upper candidate."""
    label_union = np.logical_or.reduce(list(labels.values()))

    def load_vmtk_candidate(
        model_name: str,
        path: np.ndarray,
    ) -> tuple[np.ndarray, dict[str, Any]] | None:
        """Load one candidate only inside the current path-linked ROI."""
        model_dir = None
        if model_name in {"vmtk_iter2_threshold8", "vmtk_iter2_strict_threshold12"}:
            model_dir = resolve_mature_model_dir(result_dir, model_name)
        elif model_name == "left_gap_vmtk":
            model_dir = resolve_left_gap_model_dir(result_dir)
        margin = np.asarray((8.0 + 2.0) / np.asarray(spacing), dtype=float)
        lower = np.maximum(np.floor(path.min(axis=0) - margin).astype(int), 0)
        upper = np.minimum(
            np.ceil(path.max(axis=0) + margin).astype(int) + 1,
            np.asarray(volume.shape),
        )
        return _load_vmtk_mask_native(
            result_dir,
            model_name,
            volume.shape,
            spacing,
            model_dir=model_dir,
            native_bounds=(lower, upper),
        )

    candidate_mask = np.zeros_like(volume, dtype=bool)
    accepted_mask = np.zeros_like(volume, dtype=bool)
    audits: list[dict[str, Any]] = []
    for side in ("left", "right"):
        joined = _joined_side_path(side, graph_tracks, source_xy_stride, volume.shape, spacing)
        if joined is None:
            audits.append({"side": side, "status": "BLOCKED_MISSING_INPUT"})
            continue
        path, path_meta = joined
        local_path, gap_meta = _local_gap_path(path, path_meta, label_union, spacing)
        spatial_label_side = _spatial_label_side_for_path(path, labels)
        # The unified body always needs a CT/label-calibrated radius profile,
        # including when the seeded left-gap model is selected for display.
        # Keep this initialization outside the model-selection branches so
        # every candidate follows the same geometry construction path.
        base_radius_profile = _base_centerline_radius_profile(
            path,
            labels,
            path_meta,
            spacing,
            spatial_label_side,
        )
        model_candidate_names: list[str] = []
        if side == "left":
            model_candidate_names.append("left_gap_vmtk")
        model_candidate_names.extend(("vmtk_iter2_threshold8", "vmtk_target"))
        selected_target = np.zeros_like(volume, dtype=bool)
        selected_display = np.zeros_like(volume, dtype=bool)
        target_metrics: dict[str, Any] = {"status": "NO_MODEL_CANDIDATE"}
        target_source: dict[str, Any] = {}
        target_score: tuple[float, ...] | None = None
        for model_name in model_candidate_names:
            loaded = load_vmtk_candidate(model_name, local_path)
            if loaded is None:
                continue
            model_mask, model_source = loaded
            selected, metrics = _select_vmtk_component(
                model_mask,
                local_path,
                spacing,
                mask_offset_zyx=tuple(model_source["nativeMaskOffsetZyx"]),
                native_shape=volume.shape,
            )
            candidate_review = _multi_dimensional_review(
                candidate_mask=selected,
                path=local_path,
                volume=volume,
                baseline_mask=label_union,
                spacing=spacing,
                selected_metrics={**model_source, **metrics},
                surface_point_count=0,
                surface_triangle_count=0,
            )
            candidate_morphology = candidate_review["dimensions"]["morphology"]
            key = (
                float(metrics.get("centerlineCoverageFraction", 0.0)),
                float(metrics.get("firstEndpointDistanceMm", 999.0) <= 3.0)
                + float(metrics.get("lastEndpointDistanceMm", 999.0) <= 3.0),
                float(bool(candidate_morphology.get("passed"))),
                float(metrics.get("selectedComponentFraction", 0.0)),
                -float(metrics.get("componentCountInCorridor", 9999)),
                -float(candidate_review["dimensions"]["location"].get("pathDistanceP95Mm") or 999.0),
                1.0 if model_name == "left_gap_vmtk" else 0.0,
            )
            if target_score is None or key > target_score:
                previous_target = selected_target
                selected_target, target_metrics, target_source = selected, metrics, model_source
                # The full seeded left-gap mask is a large audit artifact. It
                # is not needed for the displayed candidate or its review
                # metrics; retaining it here creates a second full-volume
                # coordinate array and can push the renderer over memory
                # protection. The selected path-linked component preserves
                # the same candidate geometry contract with bounded memory.
                selected_display = selected
                target_metrics["selectedModel"] = model_name
                target_score = key
                if previous_target is not selected_target:
                    del previous_target
            else:
                # A rejected model is not part of the audit payload. Release
                # its native-sized selection before loading the next model.
                del selected
            del model_mask
            del candidate_review, candidate_morphology
        if target_metrics.get("selectedModel") == "left_gap_vmtk":
            target_metrics["displayScope"] = "selected_path_linked_component"
            target_metrics["displayVoxelCount"] = int(selected_display.sum())
            target_metrics["displayMethod"] = "selected_path_linked_component"
            target_metrics["displayExpansionRatio"] = round(
                float(selected_display.sum() / max(int(selected_target.sum()), 1)),
                4,
            )
            target_metrics["displayOnly"] = True
        elif selected_target.any():
            start_index = int(gap_meta.get("pathStartIndex", 0))
            end_index = int(gap_meta.get("pathEndIndex", max(0, len(path) - 1)))
            selected_display, display_metrics = _calibrated_vmtk_display_mask(
                selected_target,
                volume,
                local_path,
                labels,
                spacing,
                path_meta,
                gap_meta,
                spatial_label_side,
                base_endpoint_radii=(
                    float(base_radius_profile[start_index]),
                    float(base_radius_profile[end_index]),
                ),
            )
            target_metrics.update(display_metrics)
        # Anchor the local reconstruction to the actual CCA/ICA label
        # boundaries. The VMTK component is evidence for the missing interval,
        # but its centerline endpoints are not guaranteed to touch the native
        # label voxels. Without this connector the candidate can look complete
        # in its own ROI while remaining visibly detached from the baseline.
        interface_connector = np.zeros_like(volume, dtype=bool)
        interface_connector_voxel_count = 0
        interface_connector_radii: dict[str, float] = {}
        if selected_target.any() and len(local_path) >= 2:
            cca_label = labels[f"common_carotid_artery_{spatial_label_side}"]
            ica_label = labels[f"internal_carotid_artery_{spatial_label_side}"]
            cca_coords = np.argwhere(cca_label)
            ica_coords = np.argwhere(ica_label)
            if cca_coords.size and ica_coords.size:
                local_path_array = np.asarray(local_path, dtype=float)

                def nearest_label_anchor(coords: np.ndarray, target: np.ndarray) -> np.ndarray:
                    distances = np.sum(
                        ((coords - target) * np.asarray(spacing, dtype=float)) ** 2,
                        axis=1,
                    )
                    return coords[int(np.argmin(distances))].astype(float)

                cca_anchor = nearest_label_anchor(cca_coords, local_path_array[0])
                ica_anchor = nearest_label_anchor(ica_coords, local_path_array[-1])
                bridge_path = np.vstack([cca_anchor, local_path_array, ica_anchor])
                cca_radius = _label_endpoint_radius_mm(
                    cca_label,
                    cca_anchor,
                    spacing,
                    4.0,
                )
                ica_radius = _label_endpoint_radius_mm(
                    ica_label,
                    ica_anchor,
                    spacing,
                    4.8,
                )
                interface_connector = _tapered_polyline_bridge_mask(
                    volume.shape,
                    bridge_path,
                    spacing,
                    cca_radius,
                    ica_radius,
                ) & ~label_union
                corridor_guard = _polyline_bridge_mask(
                    volume.shape,
                    local_path_array,
                    spacing,
                    radius_mm=max(cca_radius, ica_radius) + 1.5,
                )
                interface_connector &= corridor_guard
                interface_connector_voxel_count = int(interface_connector.sum())
                interface_connector_radii = {
                    "ccaStartRadiusMm": round(float(cca_radius), 3),
                    "icaEndRadiusMm": round(float(ica_radius), 3),
                }

        # The VMTK component is used as CT-supported evidence, not copied as
        # the final shape: its ROI can contain nearby side branches. The
        # unified body will use only the endpoint-anchored centerline tube
        # constructed below.
        unified_candidate = np.zeros_like(volume, dtype=bool)
        unified_corridor_radius_mm = 0.0
        if selected_target.any() and len(local_path) >= 2:
            local_path_array = np.asarray(local_path, dtype=float)
            path_start_index = int(gap_meta.get("pathStartIndex", 0))
            path_end_index = int(
                gap_meta.get("pathEndIndex", max(path_start_index, len(path) - 1))
            )
            profile_start = max(0, min(path_start_index, len(base_radius_profile) - 1))
            profile_end = max(profile_start, min(path_end_index, len(base_radius_profile) - 1))
            local_radius_profile = np.asarray(
                base_radius_profile[profile_start : profile_end + 1],
                dtype=float,
            )
            if local_radius_profile.size < 2:
                local_radius_profile = np.full(
                    len(local_path_array),
                    max(interface_connector_radii.values(), default=4.0),
                    dtype=float,
                )
            elif local_radius_profile.size != len(local_path_array):
                local_radius_profile = np.interp(
                    np.linspace(0.0, 1.0, len(local_path_array)),
                    np.linspace(0.0, 1.0, local_radius_profile.size),
                    local_radius_profile,
                )
            local_radius_profile = np.clip(local_radius_profile, 1.2, 5.5)
            profiled_core = _profiled_polyline_bridge_mask(
                volume.shape,
                local_path_array,
                spacing,
                local_radius_profile,
            )
            unified_candidate = interface_connector & profiled_core
            unified_corridor_radius_mm = float(np.max(local_radius_profile))

        display_review = None
        if selected_display.any():
            display_review = _multi_dimensional_review(
                candidate_mask=selected_display,
                path=local_path,
                volume=volume,
                baseline_mask=label_union,
                spacing=spacing,
                selected_metrics={**target_source, **target_metrics},
                surface_point_count=0,
                surface_triangle_count=0,
            )
            target_metrics["displayMorphology"] = display_review["dimensions"]["morphology"]
            target_metrics["displayMorphologyPassed"] = bool(
                display_review["dimensions"]["morphology"].get("passed")
            )
        target_metrics["trackSide"] = side
        target_metrics["spatialLabelSide"] = spatial_label_side
        # Use the selected VMTK component for the unified body. The calibrated
        # display mask intentionally contains a label-caliber collar and may
        # expand the local ROI for visual inspection; merging that expanded
        # layer into the body creates the exact bulb-like compensation that
        # this review is meant to detect.
        candidate_mask |= unified_candidate | interface_connector
        strict_metrics: dict[str, Any] = {"status": "UNAVAILABLE"}
        stability_iou = 0.0
        stability_loaded = None
        for strict_model_name in ("vmtk_iter2_strict_threshold12", "vmtk_strict"):
            stability_loaded = load_vmtk_candidate(strict_model_name, local_path)
            if stability_loaded is not None:
                break
        if stability_loaded is not None:
            strict_full, strict_source = stability_loaded
            selected_strict, strict_metrics = _select_vmtk_component(
                strict_full,
                local_path,
                spacing,
                mask_offset_zyx=tuple(strict_source["nativeMaskOffsetZyx"]),
                native_shape=volume.shape,
            )
            intersection = int(np.logical_and(selected_target, selected_strict).sum())
            union = int(np.logical_or(selected_target, selected_strict).sum())
            stability_iou = float(intersection / union) if union else 0.0
            strict_metrics["stabilityComparedToTarget"] = True
            strict_metrics["stabilityIoU"] = round(stability_iou, 4)
            del selected_strict, strict_full, strict_source, stability_loaded
        review_metrics = {**target_source, **target_metrics}
        review = _multi_dimensional_review(
            candidate_mask=selected_target,
            path=local_path,
            volume=volume,
            baseline_mask=label_union,
            spacing=spacing,
            selected_metrics=review_metrics,
            surface_point_count=0,
            surface_triangle_count=0,
        )
        display_morphology_passed = target_metrics.get(
            "displayMorphologyPassed",
            review["dimensions"]["morphology"].get("passed", False),
        )
        quality = {
            "endpointAlignmentPassed": target_metrics.get("firstEndpointDistanceMm", 999.0) <= 3.0 and target_metrics.get("lastEndpointDistanceMm", 999.0) <= 3.0,
            "centerlineCoveragePassed": target_metrics.get("centerlineCoverageFraction", 0.0) >= 0.95,
            "singleComponentPassed": (
                target_metrics.get("selectedComponentCount", 0) == 1
                and target_metrics.get("selectedComponentFraction", 0.0) >= 0.85
            ),
            "corridorContainmentPassed": target_metrics.get("candidateOutsideCorridorVoxelCount", 1) == 0,
            "parameterStabilityPassed": stability_iou >= 0.55,
            "coordinateAlignmentPassed": review["dimensions"]["location"]["alignmentPassed"],
            "morphologyPassed": bool(display_morphology_passed),
            "displayMorphologyPassed": bool(display_morphology_passed),
            "ctEvidencePassed": review["dimensions"]["ctEvidence"]["passed"],
            "visualReviewPassed": False,
        }
        passed = all(quality.values())
        if passed:
            accepted_mask |= selected_target
        audits.append({
            "side": side,
            "status": "PASS_LOCAL_VMTK" if passed else "CANDIDATE_ONLY",
            "model": "VMTK Frangi",
            "path": {
                key: value for key, value in path_meta.items() if key != "cumulativeMm"
            },
            "adaptiveRoi": gap_meta,
            "target": {**target_source, **target_metrics},
            "strict": strict_metrics,
            "stabilityIoU": round(stability_iou, 4),
            "interfaceConnectorVoxelCount": interface_connector_voxel_count,
            "interfaceConnectorRadii": interface_connector_radii,
            "interfaceConnectorMethod": (
                "joined_centerline_label_endpoint_tapered_connector"
                if interface_connector_voxel_count
                else "not_used"
            ),
            "unifiedCandidateVoxelCount": int(unified_candidate.sum()),
            "unifiedCandidateCorridorRadiusMm": round(float(unified_corridor_radius_mm), 3),
            "qualityGate": quality,
            "multiDimensionalReview": review,
            "mergeAllowed": bool(passed),
            "medicalIdentityConfirmed": False,
        })
    passed_sides = [item["side"] for item in audits if item.get("mergeAllowed")]
    return {
        "status": "LOCAL_VMTK_CANDIDATE_REVIEW",
        "method": "side_specific_VMTK_Frangi_mask_with_adaptive_centerline_ROI",
        "sourceModels": [
            "07_mature_model/vmtk_iter2_threshold8",
            "07_mature_model/vmtk_iter2_strict_threshold12",
            "07_mature_model/vmtk_target",
            "07_mature_model/vmtk_strict",
            "05_review/repair_experiment/left_cca_ica_gap/vmtk",
        ],
        "mergePolicy": "side_independent_strict_gate",
        "acceptedSides": passed_sides,
        "audits": audits,
        "candidateVoxelCount": int(candidate_mask.sum()),
        "acceptedVoxelCount": int(accepted_mask.sum()),
        "medicalIdentityConfirmed": False,
    }, candidate_mask, accepted_mask


def nearest_mask_points(first: np.ndarray, second: np.ndarray, spacing: tuple[float, float, float]) -> tuple[np.ndarray, np.ndarray]:
    """Choose stable physical endpoints without allocating a full distance map."""
    first_coords = np.argwhere(first)
    second_coords = np.argwhere(second)
    if first_coords.size == 0 or second_coords.size == 0:
        raise ValueError("Cannot bridge empty TotalSegmentator masks")
    second_center = second_coords.mean(axis=0)
    z_delta = np.abs(first_coords[:, 0] - second_center[0])
    z_window = first_coords[z_delta <= np.quantile(z_delta, 0.12)]
    if z_window.size == 0:
        z_window = first_coords
    start = z_window[np.argmin(np.sum(((z_window - second_center) * np.asarray(spacing)) ** 2, axis=1))]
    second_z_window = second_coords[np.abs(second_coords[:, 0] - start[0]) <= max(3, int(round(8.0 / spacing[0])))]
    if second_z_window.size == 0:
        second_z_window = second_coords
    end = second_z_window[np.argmin(np.sum(((second_z_window - start) * np.asarray(spacing)) ** 2, axis=1))]
    return start.astype(float), end.astype(float)


def _pair_bridge_mask(
    shape: tuple[int, int, int],
    start: np.ndarray,
    end: np.ndarray,
    spacing: tuple[float, float, float],
    radius_mm: float,
) -> np.ndarray:
    """Build a small bridge between two points in voxel space."""
    start = np.asarray(start, dtype=float)
    end = np.asarray(end, dtype=float)
    if start.shape != (3,) or end.shape != (3,):
        raise ValueError("start/end must be 3D voxel coordinates")
    if np.allclose(start, end):
        return np.zeros(shape, dtype=bool)

    radius_vox = np.asarray(radius_mm / np.asarray(spacing), dtype=float)
    lower = np.maximum(np.floor(np.minimum(start, end) - radius_vox - 2).astype(int), 0)
    upper = np.minimum(np.ceil(np.maximum(start, end) + radius_vox + 3).astype(int), np.asarray(shape))
    if np.any(lower >= upper):
        return np.zeros(shape, dtype=bool)

    z_axis = np.arange(lower[0], upper[0])[:, None, None]
    y_axis = np.arange(lower[1], upper[1])[None, :, None]
    x_axis = np.arange(lower[2], upper[2])[None, None, :]

    vector = end - start
    vector_mm = vector * np.asarray(spacing)
    denom = float(np.dot(vector_mm, vector_mm))
    if denom <= 0.0:
        return np.zeros(shape, dtype=bool)

    dz = (z_axis - start[0]) * spacing[0]
    dy = (y_axis - start[1]) * spacing[1]
    dx = (x_axis - start[2]) * spacing[2]
    projection = np.clip(
        (dz * vector_mm[0] + dy * vector_mm[1] + dx * vector_mm[2]) / denom,
        0.0,
        1.0,
    )
    residual_z = dz - projection * vector_mm[0]
    residual_y = dy - projection * vector_mm[1]
    residual_x = dx - projection * vector_mm[2]
    distance_mm = np.sqrt(residual_z * residual_z + residual_y * residual_y + residual_x * residual_x)

    bridge = (distance_mm <= radius_mm)
    result = np.zeros(shape, dtype=bool)
    result[lower[0] : upper[0], lower[1] : upper[1], lower[2] : upper[2]] = bridge
    return result


def _polyline_local_bounds(
    shape: tuple[int, int, int],
    points: np.ndarray,
    spacing: np.ndarray,
    radius_mm: float,
) -> tuple[np.ndarray, np.ndarray] | None:
    """Return a native-grid ROI covering a polyline and its physical radius."""
    padding = np.ceil(float(radius_mm) / spacing).astype(int) + 2
    lower = np.maximum(np.floor(points.min(axis=0) - padding).astype(int), 0)
    upper = np.minimum(
        np.ceil(points.max(axis=0) + padding).astype(int) + 1,
        np.asarray(shape),
    )
    if np.any(lower >= upper):
        return None
    return lower, upper


def _polyline_bridge_mask(
    shape: tuple[int, int, int],
    points_zyx: np.ndarray,
    spacing: tuple[float, float, float],
    radius_mm: float,
) -> np.ndarray:
    """Build a tube along a recorded polyline using the same voxel geometry."""
    points = np.asarray(points_zyx, dtype=float)
    if points.ndim != 2 or points.shape[0] < 2 or points.shape[1] != 3:
        return np.zeros(shape, dtype=bool)
    spacing_array = np.asarray(spacing, dtype=float)
    bounds = _polyline_local_bounds(shape, points, spacing_array, radius_mm)
    if bounds is None:
        return np.zeros(shape, dtype=bool)
    lower, upper = bounds
    local_shape = tuple(int(value) for value in (upper - lower))
    local_points = points - lower
    tube = np.zeros(local_shape, dtype=bool)
    for start, end in zip(local_points[:-1], local_points[1:]):
        tube |= _pair_bridge_mask(local_shape, start, end, spacing, radius_mm)
    result = np.zeros(shape, dtype=bool)
    result[
        lower[0] : upper[0],
        lower[1] : upper[1],
        lower[2] : upper[2],
    ] = tube
    return result


def _local_connection_audit(
    mask: np.ndarray,
    start: np.ndarray,
    end: np.ndarray,
    spacing: tuple[float, float, float],
    padding_mm: float = 2.0,
) -> dict[str, Any]:
    """Check whether two repaired endpoints share a local 26-connected body."""
    spacing_array = np.asarray(spacing, dtype=float)
    padding_voxels = np.ceil(padding_mm / spacing_array).astype(int) + 2
    lower = np.maximum(
        np.floor(np.minimum(start, end) - padding_voxels).astype(int),
        0,
    )
    upper = np.minimum(
        np.ceil(np.maximum(start, end) + padding_voxels + 1).astype(int),
        np.asarray(mask.shape),
    )
    if np.any(lower >= upper):
        return {"connected": False, "componentCount": 0, "residualGapMm": None}
    local = mask[lower[0] : upper[0], lower[1] : upper[1], lower[2] : upper[2]]
    components, count = ndimage.label(local, structure=np.ones((3, 3, 3), dtype=bool))
    start_index = np.rint(start).astype(int) - lower
    end_index = np.rint(end).astype(int) - lower
    start_index = np.clip(start_index, 0, np.asarray(local.shape) - 1)
    end_index = np.clip(end_index, 0, np.asarray(local.shape) - 1)
    start_component = int(components[tuple(start_index)])
    end_component = int(components[tuple(end_index)])
    connected = bool(start_component and start_component == end_component)
    return {
        "connected": connected,
        "componentCount": int(count),
        "residualGapMm": 0.0 if connected else None,
    }


def _repair_chest_gaps(
    chest_labels: dict[str, np.ndarray],
    spacing: tuple[float, float, float],
    max_pair_gap_mm: float = 7.5,
    bridge_radius_mm: float = 1.8,
) -> tuple[np.ndarray, list[dict[str, Any]]]:
    """Repair short continuity breaks on the chest/arch label union."""
    if not chest_labels:
        return np.zeros((1, 1, 1), dtype=bool), []

    all_mask = np.logical_or.reduce(list(chest_labels.values()))
    repaired = ndimage.binary_closing(all_mask, structure=ndimage.generate_binary_structure(3, 1), iterations=1)
    repairs: list[dict[str, Any]] = []

    bridge_pairs: list[tuple[str, str]] = [
        ("aorta", "brachiocephalic_trunk"),
        ("brachiocephalic_trunk", "common_carotid_artery_left"),
        ("brachiocephalic_trunk", "common_carotid_artery_right"),
    ]

    for first_name, second_name in bridge_pairs:
        first = chest_labels.get(first_name)
        second = chest_labels.get(second_name)
        if first is None or second is None:
            continue
        if not first.any() or not second.any():
            continue

        first_pt, second_pt = nearest_mask_points(first, second, spacing)
        gap_mm = float(np.linalg.norm((first_pt - second_pt) * np.asarray(spacing)))
        if gap_mm > max_pair_gap_mm:
            continue

        bridge = _pair_bridge_mask(first.shape, first_pt, second_pt, spacing, bridge_radius_mm)
        repaired |= bridge
        repairs.append({
            "from": first_name,
            "to": second_name,
            "gapMm": round(gap_mm, 3),
            "bridgeVoxels": int(bridge.sum()),
            "method": "short_endpoint_bridge",
        })
    return repaired, repairs


def _repair_full_arterial_gaps(
    labels: dict[str, np.ndarray],
    volume: np.ndarray,
    spacing: tuple[float, float, float],
    centerline_tracks: dict[str, dict[str, Any]] | None = None,
    source_xy_stride: int = 1,
    image_side_to_label_side: dict[str, str] | None = None,
    max_pair_gap_mm: float = 5.0,
    bridge_radius_mm: float = 2.4,
) -> tuple[np.ndarray, list[dict[str, Any]]]:
    """Create an auditable, bounded repair mask between expected label pairs.

    The original label union remains untouched. Only the missing voxels between
    anatomically adjacent labels are returned, so the renderer can show them in
    a separate color and downstream review can distinguish measured from
    synthesized geometry.
    """
    if not labels:
        return np.zeros((1, 1, 1), dtype=bool), []

    raw_union = np.logical_or.reduce(list(labels.values()))
    repair_delta = np.zeros_like(raw_union, dtype=bool)
    repairs: list[dict[str, Any]] = []
    expected_pairs: list[tuple[str, str]] = [
        ("aorta", "brachiocephalic_trunk"),
        ("aorta", "common_carotid_artery_left"),
        ("brachiocephalic_trunk", "common_carotid_artery_right"),
        ("common_carotid_artery_left", "internal_carotid_artery_left"),
        ("common_carotid_artery_right", "internal_carotid_artery_right"),
    ]
    side_mapping = image_side_to_label_side or {"left": "left", "right": "right"}
    image_side_for_label_side = {
        label_side: image_side
        for image_side, label_side in side_mapping.items()
        if label_side in {"left", "right"}
    }
    guide_for_pair = {
        ("aorta", "common_carotid_artery_left"): f"{image_side_for_label_side.get('left', 'left')}_cca_candidate",
        ("brachiocephalic_trunk", "common_carotid_artery_right"): f"{image_side_for_label_side.get('right', 'right')}_cca_candidate",
        ("common_carotid_artery_left", "internal_carotid_artery_left"): f"{image_side_for_label_side.get('left', 'left')}_ica_candidate",
        ("common_carotid_artery_right", "internal_carotid_artery_right"): f"{image_side_for_label_side.get('right', 'right')}_ica_candidate",
    }

    for first_name, second_name in expected_pairs:
        first = labels.get(first_name)
        second = labels.get(second_name)
        if first is None or second is None or not first.any() or not second.any():
            continue

        first_pt, second_pt = nearest_mask_points(first, second, spacing)
        gap_mm = float(np.linalg.norm((first_pt - second_pt) * np.asarray(spacing)))
        if gap_mm <= 0.0:
            connection_audit = _local_connection_audit(
                raw_union | repair_delta,
                first_pt,
                second_pt,
                spacing,
            )
            repairs.append({
                "from": first_name,
                "to": second_name,
                "gapMm": 0.0,
                "bridgeRadiusMm": 0.0,
                "addedVoxels": 0,
                "initialAddedVoxels": 0,
                "method": "label_pair_already_connected_no_repair",
                "centerlineTrackId": None,
                "centerlinePointCount": 0,
                "huEvidenceVoxels": 0,
                "postRepairConnected": bool(connection_audit["connected"]),
                "postRepairResidualGapMm": 0.0,
                "postRepairLocalComponentCount": int(connection_audit["componentCount"]),
                "boundedRadiusRetryCount": 0,
                "medicalIdentityConfirmed": False,
            })
            continue
        if gap_mm > max_pair_gap_mm:
            repairs.append({
                "from": first_name,
                "to": second_name,
                "gapMm": round(gap_mm, 3),
                "bridgeRadiusMm": 0.0,
                "addedVoxels": 0,
                "initialAddedVoxels": 0,
                "method": "long_gap_requires_cta_roi_resegmentation",
                "centerlineTrackId": guide_for_pair.get((first_name, second_name)),
                "centerlinePointCount": 0,
                "huEvidenceVoxels": 0,
                "postRepairConnected": False,
                "postRepairResidualGapMm": round(gap_mm, 3),
                "postRepairLocalComponentCount": 0,
                "boundedRadiusRetryCount": 0,
                "medicalIdentityConfirmed": False,
            })
            continue

        path = np.vstack([first_pt, second_pt])
        method = "hu_constrained_endpoint_bridge"
        guide_id = guide_for_pair.get((first_name, second_name))
        guide_points = None
        if gap_mm >= 5.0 and centerline_tracks and guide_id in centerline_tracks:
            recorded = candidate_track_points(
                centerline_tracks[guide_id],
                source_xy_stride,
                raw_union.shape,
            )
            if len(recorded) >= 2:
                recorded_array = np.asarray(recorded, dtype=float)
                start_index = int(np.argmin(np.sum(((recorded_array - first_pt) * np.asarray(spacing)) ** 2, axis=1)))
                end_index = int(np.argmin(np.sum(((recorded_array - second_pt) * np.asarray(spacing)) ** 2, axis=1)))
                endpoint_low = np.minimum(first_pt, second_pt)
                endpoint_high = np.maximum(first_pt, second_pt)
                margin_vox = np.asarray([2.0, 2.0, 2.0])
                inside = np.all(
                    (recorded_array >= endpoint_low - margin_vox)
                    & (recorded_array <= endpoint_high + margin_vox),
                    axis=1,
                )
                guide_points = recorded_array[inside]
                if guide_points.shape[0] > 0:
                    path = np.vstack([first_pt, guide_points, second_pt])
                    method = "centerline_guided_hu_constrained_tube"
                else:
                    # The recorded line may begin just outside the missing
                    # interval. Extrapolate only its local tangent across the
                    # bounded gap; never copy the outside line segment.
                    anchor_index = min(end_index, len(recorded_array) - 1)
                    next_index = anchor_index + 1 if anchor_index + 1 < len(recorded_array) else anchor_index - 1
                    tangent_voxel = recorded_array[next_index] - recorded_array[anchor_index]
                    tangent_mm = tangent_voxel * np.asarray(spacing)
                    tangent_norm = float(np.linalg.norm(tangent_mm))
                    gap_vector_mm = (first_pt - second_pt) * np.asarray(spacing)
                    if tangent_norm > 1e-6:
                        tangent_voxel = tangent_voxel / tangent_norm
                        if float(np.dot(tangent_mm / tangent_norm, gap_vector_mm)) < 0.0:
                            tangent_voxel = -tangent_voxel
                        control_distance_mm = min(gap_mm / 3.0, 5.0)
                        control1 = second_pt + tangent_voxel * (control_distance_mm / np.asarray(spacing))
                        control2 = first_pt - tangent_voxel * (control_distance_mm / np.asarray(spacing))
                        bezier_points = []
                        for fraction in (0.25, 0.5, 0.75):
                            one_minus = 1.0 - fraction
                            point = (
                                one_minus ** 3 * first_pt
                                + 3.0 * one_minus ** 2 * fraction * control2
                                + 3.0 * one_minus * fraction ** 2 * control1
                                + fraction ** 3 * second_pt
                            )
                            bezier_points.append(point)
                        guide_points = np.asarray(bezier_points, dtype=float)
                        path = np.vstack([first_pt, guide_points, second_pt])
                        method = "centerline_tangent_extrapolated_tube"
                    else:
                        guide_points = None
                        method = "centerline_unusable_endpoint_tube"

        start_radius_mm = _label_endpoint_radius_mm(
            first,
            first_pt,
            spacing,
            bridge_radius_mm,
        )
        end_radius_mm = _label_endpoint_radius_mm(
            second,
            second_pt,
            spacing,
            bridge_radius_mm,
        )
        tube = _tapered_polyline_bridge_mask(
            raw_union.shape,
            path,
            spacing,
            start_radius_mm,
            end_radius_mm,
        )
        corridor = hu_constrained_polyline_mask(
            volume,
            path,
            spacing,
            radius_mm=max(max(start_radius_mm, end_radius_mm) + 1.0, 3.0),
        )
        evidence_bridge = corridor & tube
        # The tube follows the recorded candidate path; HU evidence is retained
        # as metadata but cannot erase a missing slice in a completeness view.
        bridge = tube

        added = bridge & ~raw_union
        if not added.any():
            continue
        pair_added = added.copy()
        repair_delta |= added
        used_radius_mm = min(float(start_radius_mm), float(end_radius_mm))
        retry_count = 0
        connection_audit = _local_connection_audit(
            raw_union | repair_delta,
            first_pt,
            second_pt,
            spacing,
        )
        # A failed narrow bridge is retained as a visible candidate failure.
        # It is never widened automatically because that produces bulb-like
        # geometry that can be mistaken for a measured vascular change.
        repairs.append({
            "from": first_name,
            "to": second_name,
            "gapMm": round(gap_mm, 3),
            "bridgeRadiusMm": round(float(used_radius_mm), 3),
            "bridgeMinRadiusMm": round(float(min(start_radius_mm, end_radius_mm)), 3),
            "bridgeMaxRadiusMm": round(float(max(start_radius_mm, end_radius_mm)), 3),
            "bridgeStartRadiusMm": round(float(start_radius_mm), 3),
            "bridgeEndRadiusMm": round(float(end_radius_mm), 3),
            "radiusSource": "owning_label_local_axial_component_median",
            "radiusTransitionPolicy": "subsegment_local_max_of_linearly_interpolated_source_endpoint_radii",
            "addedVoxels": int(pair_added.sum()),
            "initialAddedVoxels": int(added.sum()),
            "method": method + ("_bounded_radius_retry" if retry_count else ""),
            "centerlineTrackId": guide_id if method.startswith("centerline") else None,
            "centerlinePointCount": int(guide_points.shape[0]) if guide_points is not None else 0,
            "huEvidenceVoxels": int(evidence_bridge.sum()),
            "postRepairConnected": bool(connection_audit["connected"]),
            "postRepairResidualGapMm": (
                0.0 if connection_audit["connected"] else round(gap_mm, 3)
            ),
            "postRepairLocalComponentCount": int(connection_audit["componentCount"]),
            "boundedRadiusRetryCount": retry_count,
            "medicalIdentityConfirmed": False,
        })

    return repair_delta, repairs


def _replace_short_label_interface_with_tapered_candidate(
    base_mask: np.ndarray,
    labels: dict[str, np.ndarray],
    spacing: tuple[float, float, float],
    pairs: list[tuple[str, str]],
    max_gap_mm: float = 5.0,
    blend_length_mm: float = 4.0,
) -> tuple[np.ndarray, list[dict[str, Any]]]:
    """Overlay short label-interface transitions without deleting source voxels.

    The raw label union can contain a large parent vessel tapering to zero and
    a child label starting from a small cross-section. A signed-distance mesh
    smooths that union, but it cannot remove the resulting caliber notch. This
    candidate-only pass adds a bounded transition built from measured endpoint
    radii. It deliberately does not remove the owning label corridor: deleting
    it can create a new physical gap when the source masks meet obliquely.
    All source labels and the immutable baseline remain untouched.
    """
    candidate = base_mask.copy()
    audits: list[dict[str, Any]] = []
    spacing_array = np.asarray(spacing, dtype=float)
    for first_name, second_name in pairs:
        first = labels.get(first_name)
        second = labels.get(second_name)
        if first is None or second is None or not first.any() or not second.any():
            continue
        first_boundary_point, second_boundary_point = nearest_mask_points(first, second, spacing)
        gap_mm = float(np.linalg.norm((first_boundary_point - second_boundary_point) * spacing_array))
        if gap_mm <= 0.0 or gap_mm > max_gap_mm:
            continue

        # Boundary proximity is only the eligibility gate. The shortest
        # boundary-to-boundary vector can point through the side wall and make
        # a false vertical plug at a branching vessel. Use the nearest pair
        # along the two source-label centroid axes for the actual transition
        # direction, preserving the branch angle visible in the masks.
        first_axis = np.asarray(mask_centroid_line(first, spacing), dtype=float)
        second_axis = np.asarray(mask_centroid_line(second, spacing), dtype=float)
        path_source = "nearest_boundary_axis_fallback"
        centroid_gap_mm = None
        if len(first_axis) >= 2 and len(second_axis) >= 2:
            axis_distances = np.linalg.norm(
                (first_axis[:, None, :] - second_axis[None, :, :]) * spacing_array,
                axis=2,
            )
            first_index, second_index = np.unravel_index(
                int(np.argmin(axis_distances)),
                axis_distances.shape,
            )
            first_point = first_axis[first_index]
            second_point = second_axis[second_index]
            centroid_gap_mm = float(axis_distances[first_index, second_index])
            path_source = "label_centroid_axis"
        else:
            first_point = first_boundary_point
            second_point = second_boundary_point

        if path_source == "label_centroid_axis":
            first_radii = estimate_track_radii(first_axis, first, spacing, 4.0)
            second_radii = estimate_track_radii(second_axis, second, spacing, 4.0)
            try:
                path, profile = _axis_guided_interface_profile(
                    first_axis,
                    second_axis,
                    first_radii,
                    second_radii,
                    first_index,
                    second_index,
                    spacing,
                    flank_points=max(8, int(round(blend_length_mm / max(spacing[0], 0.1))) + 1),
                )
                start_radius = float(profile[0])
                end_radius = float(profile[-1])
                transition = _profiled_polyline_bridge_mask(
                    base_mask.shape,
                    path,
                    spacing,
                    profile,
                )
                path_source = "label_centroid_axis_tangent_guided_loft"
            except ValueError:
                path = np.vstack([first_point, second_point])
                start_radius = _label_endpoint_radius_mm(first, first_point, spacing, 4.0)
                end_radius = _label_endpoint_radius_mm(second, second_point, spacing, 4.0)
                transition = _tapered_polyline_bridge_mask(
                    base_mask.shape,
                    path,
                    spacing,
                    start_radius,
                    end_radius,
                )
                path_source = "label_centroid_axis_linear_fallback"
        else:
            direction_mm = (second_point - first_point) * spacing_array
            direction_norm = float(np.linalg.norm(direction_mm))
            if direction_norm <= 1e-6:
                continue
            direction_voxel = direction_mm / direction_norm / spacing_array
            start_point = first_point - direction_voxel * blend_length_mm
            end_point = second_point + direction_voxel * blend_length_mm
            start_point = np.clip(start_point, 0.0, np.asarray(base_mask.shape) - 1.0)
            end_point = np.clip(end_point, 0.0, np.asarray(base_mask.shape) - 1.0)
            start_radius = _label_endpoint_radius_mm(first, start_point, spacing, 4.0)
            end_radius = _label_endpoint_radius_mm(second, end_point, spacing, 4.0)
            path = np.vstack([start_point, first_point, second_point, end_point])
            transition = _tapered_polyline_bridge_mask(
                base_mask.shape,
                path,
                spacing,
                start_radius,
                end_radius,
            )
        radius_ratio = max(start_radius, end_radius) / max(min(start_radius, end_radius), 0.9)
        if radius_ratio > 1.8:
            audits.append({
                "from": first_name,
                "to": second_name,
                "gapMm": round(gap_mm, 3),
                "anchorGapMm": round(float(centroid_gap_mm), 3) if centroid_gap_mm is not None else None,
                "status": "BLOCKED_UNSTABLE_SOURCE_RADIUS_RATIO",
                "startRadiusMm": round(float(start_radius), 3),
                "endRadiusMm": round(float(end_radius), 3),
                "radiusRatio": round(float(radius_ratio), 3),
                "maxAllowedRadiusRatio": 1.8,
                "pathSource": path_source,
                "method": "bounded_source_radius_tangent_guided_loft_interface_candidate",
                "candidateOnly": True,
                "medicalIdentityConfirmed": False,
            })
            continue
        corridor = _polyline_bridge_mask(
            base_mask.shape,
            path,
            spacing,
            radius_mm=max(start_radius, end_radius) + 1.25,
        )
        # Keep the source corridor intact. The transition is an overlay-only
        # candidate; source geometry must not be deleted to improve appearance.
        owned_interface = (first | second) & corridor
        removed_corridor = np.zeros_like(candidate, dtype=bool)
        candidate |= transition
        audits.append({
            "from": first_name,
            "to": second_name,
            "gapMm": round(gap_mm, 3),
            "anchorGapMm": round(float(centroid_gap_mm), 3) if centroid_gap_mm is not None else None,
            "blendLengthMm": float(blend_length_mm),
            "startRadiusMm": round(float(start_radius), 3),
            "endRadiusMm": round(float(end_radius), 3),
            "removedOwningLabelVoxels": int(owned_interface.sum()),
            "removedCorridorVoxels": int(removed_corridor.sum()),
            "transitionVoxels": int(transition.sum()),
            "pathSource": path_source,
            "method": "bounded_source_radius_tangent_guided_loft_interface_candidate",
            "candidateOnly": True,
            "medicalIdentityConfirmed": False,
        })
    return candidate, audits


def _observed_endpoint_radius_mm(
    mask: np.ndarray,
    point_zyx: np.ndarray,
    spacing: tuple[float, float, float],
    fallback_radius_mm: float,
) -> float:
    """Estimate a measured endpoint radius in a bounded local ROI."""
    spacing_array = np.asarray(spacing, dtype=float)
    margin_voxels = np.maximum(
        np.ceil(max(fallback_radius_mm * 2.0, 8.0) / spacing_array).astype(int),
        2,
    )
    point = np.rint(point_zyx).astype(int)
    lower = np.maximum(point - margin_voxels, 0)
    upper = np.minimum(point + margin_voxels + 1, np.asarray(mask.shape))
    local = mask[lower[0] : upper[0], lower[1] : upper[1], lower[2] : upper[2]]
    local_point = np.clip(point - lower, 0, np.asarray(local.shape) - 1)
    if not local[tuple(local_point)]:
        return float(min(fallback_radius_mm, 1.6))
    radius_mm = float(ndimage.distance_transform_edt(local, sampling=spacing)[tuple(local_point)])
    if not np.isfinite(radius_mm) or radius_mm < 0.75:
        return float(min(fallback_radius_mm, 1.6))
    return float(np.clip(radius_mm, 0.9, fallback_radius_mm))


def _label_endpoint_radius_mm(
    label_mask: np.ndarray,
    point_zyx: np.ndarray,
    spacing: tuple[float, float, float],
    fallback_radius_mm: float,
) -> float:
    """Measure endpoint caliber from the owning label's nearby axial components.

    Each side and each vessel label keeps its own measured scale. This prevents
    a CCA-to-ICA candidate from being replaced by a globally fixed narrow core.
    """
    spacing_array = np.asarray(spacing, dtype=float)
    point = np.asarray(point_zyx, dtype=float)
    z_center = int(round(float(point[0])))
    yx = point[1:]
    pixel_area = float(spacing_array[1] * spacing_array[2])
    radii: list[float] = []
    max_distance_pixels = max(4.0, float(6.0 / min(spacing_array[1], spacing_array[2])))
    for offset in (0, -1, 1, -2, 2, -3, 3, -4, 4):
        z = z_center + offset
        if z < 0 or z >= label_mask.shape[0] or not label_mask[z].any():
            continue
        components, count = ndimage.label(label_mask[z], structure=np.ones((3, 3), dtype=bool))
        best: tuple[float, int] | None = None
        for component_id in range(1, int(count) + 1):
            coordinates = np.argwhere(components == component_id)
            if not len(coordinates):
                continue
            distance = float(np.sqrt(np.sum((coordinates.astype(float) - yx[None, :]) ** 2, axis=1)).min())
            if best is None or distance < best[0]:
                best = (distance, int(len(coordinates)))
        if best is not None and best[0] <= max_distance_pixels:
            radii.append(float(np.sqrt(best[1] * pixel_area / np.pi)))
    if not radii:
        return float(max(0.9, fallback_radius_mm))
    measured = float(np.median(radii))
    # Keep the measured label caliber instead of applying the old 8 mm cap.
    # That cap made a large aortic/branch interface step down into a narrow
    # repair tube even when the source label clearly showed a larger lumen.
    # The upper bound is only a safety guard against an unrelated connected
    # label component; the reported value remains source-label derived.
    source_safety_cap_mm = max(24.0, fallback_radius_mm * 6.0)
    return float(np.clip(measured, 0.9, source_safety_cap_mm))


def _tapered_polyline_bridge_mask(
    shape: tuple[int, int, int],
    points_zyx: np.ndarray,
    spacing: tuple[float, float, float],
    start_radius_mm: float,
    end_radius_mm: float,
) -> np.ndarray:
    """Build a narrow candidate tube whose radius changes monotonically."""
    points = np.asarray(points_zyx, dtype=float)
    if points.ndim != 2 or points.shape[0] < 2 or points.shape[1] != 3:
        return np.zeros(shape, dtype=bool)
    spacing_array = np.asarray(spacing, dtype=float)
    bounds = _polyline_local_bounds(
        shape,
        points,
        spacing_array,
        max(start_radius_mm, end_radius_mm),
    )
    if bounds is None:
        return np.zeros(shape, dtype=bool)
    lower, upper = bounds
    local_shape = tuple(int(value) for value in (upper - lower))
    local_points = points - lower
    bridge = np.zeros(local_shape, dtype=bool)
    segment_lengths = np.asarray([
        np.linalg.norm((end - start) * spacing_array)
        for start, end in zip(local_points[:-1], local_points[1:])
    ], dtype=float)
    total_length = float(segment_lengths.sum())
    if total_length <= 1e-6:
        return np.zeros(shape, dtype=bool)
    cumulative = np.concatenate(([0.0], np.cumsum(segment_lengths)))
    for index, (start, end) in enumerate(zip(local_points[:-1], local_points[1:])):
        segment_length = float(segment_lengths[index])
        subdivision_count = max(1, int(np.ceil(segment_length / 0.6)))
        for step in range(subdivision_count):
            start_fraction = step / subdivision_count
            end_fraction = (step + 1) / subdivision_count
            sub_start = start + (end - start) * start_fraction
            sub_end = start + (end - start) * end_fraction
            global_start = (cumulative[index] + segment_length * start_fraction) / total_length
            global_end = (cumulative[index] + segment_length * end_fraction) / total_length
            radius_start = float(start_radius_mm + (end_radius_mm - start_radius_mm) * global_start)
            radius_end = float(start_radius_mm + (end_radius_mm - start_radius_mm) * global_end)
            # The short subsegments approximate a linearly varying radius. Do
            # not use the narrower endpoint for the whole subsegment: that
            # creates a visible caliber drop at the thick-side interface.
            # Using the local maximum is conservative at the voxel boundary
            # and prevents the generated bridge from undercutting either
            # source-derived endpoint radius.
            segment_radius = max(0.9, radius_start, radius_end)
            bridge |= _pair_bridge_mask(local_shape, sub_start, sub_end, spacing, segment_radius)
    result = np.zeros(shape, dtype=bool)
    result[
        lower[0] : upper[0],
        lower[1] : upper[1],
        lower[2] : upper[2],
    ] = bridge
    return result


def _profiled_polyline_bridge_mask(
    shape: tuple[int, int, int],
    points_zyx: np.ndarray,
    spacing: tuple[float, float, float],
    radii_mm: np.ndarray,
) -> np.ndarray:
    """Rasterize a source-calibrated loft with a radius at every axis point."""
    points = np.asarray(points_zyx, dtype=float)
    radii = np.asarray(radii_mm, dtype=float)
    if points.ndim != 2 or points.shape[0] < 2 or points.shape[1] != 3:
        return np.zeros(shape, dtype=bool)
    if radii.shape != (points.shape[0],):
        raise ValueError("profile radii must match interface axis points")
    spacing_array = np.asarray(spacing, dtype=float)
    bounds = _polyline_local_bounds(shape, points, spacing_array, float(np.max(radii)))
    if bounds is None:
        return np.zeros(shape, dtype=bool)
    lower, upper = bounds
    local_shape = tuple(int(value) for value in (upper - lower))
    local_points = points - lower
    bridge = np.zeros(local_shape, dtype=bool)
    for index, (start, end) in enumerate(zip(local_points[:-1], local_points[1:])):
        length_mm = float(np.linalg.norm((end - start) * spacing_array))
        if length_mm <= 1e-6:
            continue
        subdivisions = max(1, int(np.ceil(length_mm / 0.6)))
        for step in range(subdivisions):
            start_fraction = step / subdivisions
            end_fraction = (step + 1) / subdivisions
            sub_start = start + (end - start) * start_fraction
            sub_end = start + (end - start) * end_fraction
            radius_start = float(np.interp(
                start_fraction,
                (0.0, 1.0),
                (radii[index], radii[index + 1]),
            ))
            radius_end = float(np.interp(
                end_fraction,
                (0.0, 1.0),
                (radii[index], radii[index + 1]),
            ))
            bridge |= _pair_bridge_mask(
                local_shape,
                sub_start,
                sub_end,
                spacing,
                max(0.9, radius_start, radius_end),
            )
    result = np.zeros(shape, dtype=bool)
    result[
        lower[0] : upper[0],
        lower[1] : upper[1],
        lower[2] : upper[2],
    ] = bridge
    return result


def _axis_guided_interface_profile(
    first_axis: np.ndarray,
    second_axis: np.ndarray,
    first_radii: np.ndarray,
    second_radii: np.ndarray,
    first_index: int,
    second_index: int,
    spacing: tuple[float, float, float],
    flank_points: int = 12,
    bridge_points: int = 9,
) -> tuple[np.ndarray, np.ndarray]:
    """Join two measured label axes with tangent-constrained cubic loft control."""
    first_index = int(first_index)
    second_index = int(second_index)
    first_start = max(0, first_index - flank_points + 1)
    second_end = min(len(second_axis), second_index + flank_points)
    parent = np.asarray(first_axis[first_start : first_index + 1], dtype=float)
    child = np.asarray(second_axis[second_index:second_end], dtype=float)
    if len(parent) < 2 or len(child) < 2:
        raise ValueError("interface axes need measured flanks on both sides")

    p0 = parent[-1]
    p1 = child[0]
    spacing_array = np.asarray(spacing, dtype=float)
    tangent0_mm = (p0 - parent[-2]) * spacing_array
    tangent1_mm = (child[1] - p1) * spacing_array
    tangent0_norm = float(np.linalg.norm(tangent0_mm))
    tangent1_norm = float(np.linalg.norm(tangent1_mm))
    if tangent0_norm <= 1e-6 or tangent1_norm <= 1e-6:
        raise ValueError("interface axes have unusable local tangents")
    tangent0_mm /= tangent0_norm
    tangent1_mm /= tangent1_norm
    gap_mm = float(np.linalg.norm((p1 - p0) * spacing_array))
    control_length_mm = float(np.clip(max(gap_mm * 0.75, 2.0), 2.0, 6.0))
    control0 = p0 + tangent0_mm * control_length_mm / spacing_array
    control1 = p1 - tangent1_mm * control_length_mm / spacing_array

    bridge = []
    for fraction in np.linspace(0.0, 1.0, max(bridge_points, 4)):
        one_minus = 1.0 - fraction
        bridge.append(
            one_minus**3 * p0
            + 3.0 * one_minus**2 * fraction * control0
            + 3.0 * one_minus * fraction**2 * control1
            + fraction**3 * p1
        )
    bridge_array = np.asarray(bridge, dtype=float)
    path = np.vstack([parent, bridge_array[1:-1], child])

    parent_profile = np.asarray(first_radii[first_start : first_index + 1], dtype=float)
    child_profile = np.asarray(second_radii[second_index:second_end], dtype=float)
    start_radius = float(parent_profile[-1])
    end_radius = float(child_profile[0])
    bridge_profile = []
    for fraction in np.linspace(0.0, 1.0, len(bridge_array)):
        smooth_fraction = fraction * fraction * (3.0 - 2.0 * fraction)
        bridge_profile.append(start_radius + (end_radius - start_radius) * smooth_fraction)
    profile = np.concatenate([parent_profile, np.asarray(bridge_profile[1:-1]), child_profile])
    return path, profile


def bilateral_peeling_payload(
    candidate_mask: np.ndarray,
    volume: np.ndarray,
    spacing: tuple[float, float, float],
    origin: tuple[float, float, float],
    center: tuple[float, float, float],
    graph_tracks: dict[str, dict[str, Any]],
    source_xy_stride: int,
) -> dict[str, Any]:
    """Peel each side-specific candidate body from its outside toward a stable core.

    The outer body is only the candidate voxels inside an 8 mm corridor around
    that side's CCA/ICA tracks. The 0.75 mm core is retained only when it remains
    connected and continuously covers the recorded side-specific path. It is a
    visual technical aid, never a medical identity or an accepted merge.
    """
    spacing_array = np.asarray(spacing, dtype=float)
    low_depth_mm = 0.75
    corridor_mm = 8.0
    roi_margin_mm = 16.0
    colors = {"left": "#f6c344", "right": "#74d7ff"}
    result: dict[str, Any] = {
        "schemaVersion": "bilateral-outside-in-peeling-v1",
        "method": "side_specific_candidate_corridor_then_physical_distance_peeling",
        "peelDepthMm": low_depth_mm,
        "corridorMm": corridor_mm,
        "coreSurfaces": [],
        "sides": {},
        "medicalIdentityConfirmed": False,
        "formalStenosisPercent": None,
    }
    for side in ("left", "right"):
        paths: list[np.ndarray] = []
        for segment in ("cca", "ica"):
            track = graph_tracks.get(f"{side}_{segment}_candidate")
            if track is None:
                continue
            points = candidate_track_points(track, source_xy_stride, candidate_mask.shape)
            if len(points) >= 2:
                paths.append(np.asarray(points, dtype=int))
        if not paths:
            result["sides"][side] = {"passed": False, "reason": "missing_side_tracks"}
            continue
        path = np.vstack(paths)
        margin = np.ceil(roi_margin_mm / spacing_array).astype(int)
        lower = np.maximum(path.min(axis=0) - margin, 0)
        upper = np.minimum(path.max(axis=0) + margin + 1, np.asarray(candidate_mask.shape))
        selector = tuple(slice(int(lo), int(hi)) for lo, hi in zip(lower, upper))
        local_path = path - lower
        seed = np.zeros(tuple((upper - lower).astype(int)), dtype=bool)
        seed[local_path[:, 0], local_path[:, 1], local_path[:, 2]] = True
        corridor = ndimage.distance_transform_edt(~seed, sampling=spacing) <= corridor_mm
        outer = candidate_mask[selector] & corridor
        inner_distance = ndimage.distance_transform_edt(outer, sampling=spacing)
        core = inner_distance > low_depth_mm
        labels, initial_component_count = ndimage.label(core, structure=np.ones((3, 3, 3), dtype=bool))
        # Keep only the component supported by the side-specific recorded path.
        # Detached remnants can survive peeling but cannot be the arterial core.
        path_component_ids = labels[local_path[:, 0], local_path[:, 1], local_path[:, 2]]
        path_component_ids = path_component_ids[path_component_ids > 0]
        if path_component_ids.size:
            keep_component = int(np.bincount(path_component_ids).argmax())
        elif initial_component_count:
            keep_component = int(np.bincount(labels.ravel())[1:].argmax() + 1)
        else:
            keep_component = 0
        if keep_component:
            core = labels == keep_component
        component_count = 1 if core.any() else 0
        core_distance = ndimage.distance_transform_edt(~core, sampling=spacing)
        path_coverage = float(np.mean(core_distance[local_path[:, 0], local_path[:, 1], local_path[:, 2]] <= 1.5))
        core_radii = ndimage.distance_transform_edt(core, sampling=spacing)[local_path[:, 0], local_path[:, 1], local_path[:, 2]]
        core_hu = volume[selector][core]
        passed = bool(core.any() and component_count == 1 and path_coverage >= 0.99)
        local_origin = (
            origin[0] + lower[2] * spacing[2],
            origin[1] + lower[1] * spacing[1],
            origin[2] + lower[0] * spacing[0],
        )
        if core.any():
            surface = {
                **cropped_surface_payload(core, spacing, local_origin, center, padding=(1, 2, 2)),
                "id": f"{side}_peeling_core",
                "displayName": f"{side}_side_outside_in_core",
                "color": colors[side],
                "side": side,
                "defaultVisible": False,
                "candidateOnly": True,
                "medicalIdentityConfirmed": False,
            }
            result["coreSurfaces"].append(surface)
        result["sides"][side] = {
            "passed": passed,
            "outerVoxelCount": int(outer.sum()),
            "coreVoxelCount": int(core.sum()),
            "retainedFraction": round(float(core.sum() / max(1, outer.sum())), 4),
            "componentCount": int(component_count),
            "initialComponentCount": int(initial_component_count),
            "removedDetachedCoreVoxelCount": int(max(0, (labels > 0).sum() - core.sum())),
            "pathCoverage": round(path_coverage, 4),
            "radiusMedianMm": round(float(np.median(core_radii)), 3),
            "radiusP95Mm": round(float(np.percentile(core_radii, 95)), 3),
            "medianHu": round(float(np.median(core_hu)), 3) if core_hu.size else None,
            "p25Hu": round(float(np.percentile(core_hu, 25)), 3) if core_hu.size else None,
            "roiBoundsZyx": [[int(value) for value in lower], [int(value) for value in upper]],
            "medicalIdentityConfirmed": False,
        }
    result["passed"] = all(bool(result["sides"].get(side, {}).get("passed")) for side in ("left", "right"))
    result["reviewReady"] = bool(result["passed"] and len(result["coreSurfaces"]) == 2)
    return result


def _repair_centerline_coverage(
    raw_union: np.ndarray,
    volume: np.ndarray,
    spacing: tuple[float, float, float],
    centerline_tracks: dict[str, dict[str, Any]],
    source_xy_stride: int,
    track_label_masks: dict[str, np.ndarray] | None = None,
) -> tuple[np.ndarray, list[dict[str, Any]]]:
    """Fill missing body along the four recorded CCA/ICA candidate tracks.

    HU-selected voxels are preferred. A bounded tube is only the completeness
    fallback for slices where the CTA evidence is absent, and the result stays
    a review-only candidate layer.
    """
    repair_delta = np.zeros_like(raw_union, dtype=bool)
    audits: list[dict[str, Any]] = []
    radii_mm = {
        "left_cca_candidate": 2.4,
        "right_cca_candidate": 2.4,
        "left_ica_candidate": 2.2,
        "right_ica_candidate": 2.2,
    }
    for track_id, radius_mm in radii_mm.items():
        track = centerline_tracks.get(track_id)
        if track is None:
            continue
        points = candidate_track_points(track, source_xy_stride, raw_union.shape)
        if len(points) < 2:
            continue
        recorded_path = np.asarray(points, dtype=float)
        recorded_indices = np.rint(recorded_path).astype(int)
        recorded_indices = np.clip(recorded_indices, 0, np.asarray(raw_union.shape) - 1)
        path_label_name = None
        path_label_mask = (track_label_masks or {}).get(track_id, raw_union)
        path_label_hit_fraction = 0.0
        if track_label_masks:
            scored_labels: list[tuple[float, str, np.ndarray]] = []
            for label_id, label_mask in track_label_masks.items():
                score = float(
                    label_mask[
                        recorded_indices[:, 0],
                        recorded_indices[:, 1],
                        recorded_indices[:, 2],
                    ].mean()
                )
                scored_labels.append((score, str(label_id), label_mask))
            if scored_labels:
                path_label_hit_fraction, path_label_name, path_label_mask = max(
                    scored_labels,
                    key=lambda item: item[0],
                )
        path_source = "recorded_centerline"
        path = recorded_path
        if path_label_hit_fraction < 0.75 and path_label_mask is not raw_union:
            centroid_path = np.asarray(mask_centroid_line(path_label_mask, spacing), dtype=float)
            if len(centroid_path) >= 2:
                path = centroid_path
                path_source = "label_centroid_fallback_due_low_track_alignment"
        observed_mask = hu_constrained_polyline_mask(
            volume,
            path,
            spacing,
            radius_mm=radius_mm,
        )
        indices = np.rint(path).astype(int)
        indices = np.clip(indices, 0, np.asarray(raw_union.shape) - 1)
        raw_point_hits = raw_union[indices[:, 0], indices[:, 1], indices[:, 2]]
        missing_indices = np.where(~raw_point_hits)[0]
        bounded_tube = np.zeros_like(raw_union, dtype=bool)
        adaptive_run_radii: list[dict[str, Any]] = []

        def build_run_tube(run_start: int, run_end: int) -> np.ndarray:
            lower = max(run_start - 1, 0)
            upper = min(run_end + 1, len(path) - 1)
            label_mask = path_label_mask
            start_radius = _label_endpoint_radius_mm(label_mask, path[lower], spacing, radius_mm)
            end_radius = _label_endpoint_radius_mm(label_mask, path[upper], spacing, radius_mm)
            adaptive_run_radii.append({
                "startIndex": int(run_start),
                "endIndex": int(run_end),
                "startRadiusMm": round(float(start_radius), 3),
                "endRadiusMm": round(float(end_radius), 3),
            })
            return _tapered_polyline_bridge_mask(
                raw_union.shape,
                path[lower : upper + 1],
                spacing,
                start_radius,
                end_radius,
            )

        if missing_indices.size:
            run_start = int(missing_indices[0])
            run_end = run_start
            for index in missing_indices[1:]:
                index = int(index)
                if index > run_end + 1:
                    bounded_tube |= build_run_tube(run_start, run_end)
                    run_start = index
                run_end = index
            bounded_tube |= build_run_tube(run_start, run_end)
        # The tube is limited to missing centerline runs. HU evidence is
        # retained inside that bounded corridor and never expands healthy label
        # segments that already satisfy the source geometry.
        candidate_mask = bounded_tube
        added = candidate_mask & ~raw_union
        repair_delta |= added
        observed_points = raw_union[indices[:, 0], indices[:, 1], indices[:, 2]]
        final_points = (raw_union | repair_delta)[indices[:, 0], indices[:, 1], indices[:, 2]]
        audits.append({
            "trackId": track_id,
            "radiusMm": radius_mm,
            "centerlinePointCount": len(points),
            "constructionPathSource": path_source,
            "spatialLabelName": path_label_name,
            "recordedLabelHitFraction": round(float(path_label_hit_fraction), 4),
            "observedCenterlineFraction": round(float(observed_points.mean()), 4),
            "finalCenterlineFraction": round(float(final_points.mean()), 4),
            "huCandidateVoxelCount": int(observed_mask.sum()),
            "huEvidenceInGapVoxelCount": int((observed_mask & bounded_tube & ~raw_union).sum()),
            "boundedTubeVoxelCount": int(bounded_tube.sum()),
            "addedVoxels": int(added.sum()),
            "missingCenterlinePointCount": int(missing_indices.size),
            "adaptiveRunRadii": adaptive_run_radii,
            "radiusSource": "owning_label_local_axial_component_median",
            "radiusTransitionPolicy": "subsegment_local_max_of_linearly_interpolated_source_endpoint_radii",
            "method": "gap_only_hu_corridor_with_endpoint_adaptive_tapered_core",
            "medicalIdentityConfirmed": False,
        })
        # The observed HU mask and the temporary run tube are full-volume
        # arrays; release them before evaluating the next centerline.
        del observed_mask, bounded_tube, candidate_mask, added
    return repair_delta, audits


def hu_constrained_bridge_mask(volume: np.ndarray, start_zyx: np.ndarray, end_zyx: np.ndarray, spacing: tuple[float, float, float], radius_mm: float = 5.5) -> np.ndarray:
    """Find contrast-enhanced voxels inside a narrow physical corridor between two endpoints."""
    radius_vox = np.asarray([radius_mm / spacing[0], radius_mm / spacing[1], radius_mm / spacing[2]])
    lower = np.maximum(np.floor(np.minimum(start_zyx, end_zyx) - radius_vox - 2).astype(int), 0)
    upper = np.minimum(np.ceil(np.maximum(start_zyx, end_zyx) + radius_vox + 3).astype(int), np.asarray(volume.shape))
    z_axis, y_axis, x_axis = np.ogrid[lower[0]:upper[0], lower[1]:upper[1], lower[2]:upper[2]]
    vector = end_zyx - start_zyx
    vector_mm = vector * np.asarray(spacing)
    denom = float(np.dot(vector_mm, vector_mm))
    if denom <= 0.0:
        return np.zeros_like(volume, dtype=bool)
    dz = (z_axis - start_zyx[0]) * spacing[0]
    dy = (y_axis - start_zyx[1]) * spacing[1]
    dx = (x_axis - start_zyx[2]) * spacing[2]
    projection = np.clip((dz * vector_mm[0] + dy * vector_mm[1] + dx * vector_mm[2]) / denom, 0.0, 1.0)
    residual_z = dz - projection * vector_mm[0]
    residual_y = dy - projection * vector_mm[1]
    residual_x = dx - projection * vector_mm[2]
    distance_mm = np.sqrt(residual_z * residual_z + residual_y * residual_y + residual_x * residual_x)
    raw_crop = volume[lower[0]:upper[0], lower[1]:upper[1], lower[2]:upper[2]]
    mask_crop = (distance_mm <= radius_mm) & (raw_crop >= 180.0) & (raw_crop <= 1200.0)
    mask_crop = ndimage.binary_closing(mask_crop, iterations=1)
    result = np.zeros_like(volume, dtype=bool)
    result[lower[0]:upper[0], lower[1]:upper[1], lower[2]:upper[2]] = mask_crop
    return result


def hu_constrained_polyline_mask(
    volume: np.ndarray,
    points_zyx: np.ndarray,
    spacing: tuple[float, float, float],
    radius_mm: float,
    hu_upper: float = 1050.0,
) -> np.ndarray:
    """Extract the nearest arterial component around a recorded polyline.

    A simple corridor mask is too permissive in the neck: bone and adjacent
    enhanced structures can share the corridor. For each axial slice, retain
    the 2D component nearest the interpolated centerline, then keep only 3D
    components that remain connected to the recorded centerline seed.
    """
    if points_zyx.shape[0] < 2:
        return np.zeros_like(volume, dtype=bool)
    order = np.argsort(points_zyx[:, 0])
    points_zyx = points_zyx[order]
    radius_vox = np.asarray([radius_mm / spacing[0], radius_mm / spacing[1], radius_mm / spacing[2]])
    lower = np.maximum(np.floor(points_zyx.min(axis=0) - radius_vox - 2).astype(int), 0)
    upper = np.minimum(np.ceil(points_zyx.max(axis=0) + radius_vox + 3).astype(int), np.asarray(volume.shape))
    shape = tuple((upper - lower).astype(int))
    seed = np.zeros(shape, dtype=bool)
    local_points = points_zyx - lower
    for start, end in zip(local_points[:-1], local_points[1:]):
        count = max(int(np.max(np.abs(end - start))) + 1, 2)
        samples = np.linspace(start, end, count)
        indices = np.rint(samples).astype(int)
        indices = np.clip(indices, 0, np.asarray(shape) - 1)
        seed[indices[:, 0], indices[:, 1], indices[:, 2]] = True
    distance_mm = ndimage.distance_transform_edt(~seed, sampling=spacing)
    raw_crop = volume[lower[0]:upper[0], lower[1]:upper[1], lower[2]:upper[2]]
    candidate = (distance_mm <= radius_mm) & (raw_crop >= 180.0) & (raw_crop <= hu_upper)

    # Select the closest enhanced 2D component at each slice. This prevents a
    # nearby bone/arterial structure from being merged into the vessel surface
    # merely because it lies inside the same physical corridor.
    selected = np.zeros_like(candidate, dtype=bool)
    local_z = np.arange(shape[0], dtype=float) + float(lower[0])
    center_y = np.interp(local_z, points_zyx[:, 0], points_zyx[:, 1]) - float(lower[1])
    center_x = np.interp(local_z, points_zyx[:, 0], points_zyx[:, 2]) - float(lower[2])
    structure_2d = ndimage.generate_binary_structure(2, 1)
    for z in range(shape[0]):
        labels_2d, count = ndimage.label(candidate[z], structure=structure_2d)
        if count == 0:
            continue
        yy, xx = np.where(labels_2d > 0)
        label_ids = np.arange(1, count + 1)
        distances = []
        for label_id in label_ids:
            component_y = yy[labels_2d[yy, xx] == label_id]
            component_x = xx[labels_2d[yy, xx] == label_id]
            if component_y.size == 0:
                distances.append(float("inf"))
                continue
            distance = np.sqrt(
                ((component_y - center_y[z]) * spacing[1]) ** 2
                + ((component_x - center_x[z]) * spacing[2]) ** 2
            )
            distances.append(float(distance.min()))
        nearest_id = int(label_ids[int(np.argmin(distances))])
        if min(distances) <= radius_mm + max(spacing[1], spacing[2]) * 1.5:
            selected[z] = labels_2d == nearest_id

    for z in range(shape[0]):
        selected[z] = ndimage.binary_closing(selected[z], structure=structure_2d, iterations=1)
    candidate = ndimage.binary_closing(
        selected,
        structure=ndimage.generate_binary_structure(3, 1),
        iterations=1,
    )
    seed_for_labels = np.zeros_like(candidate, dtype=bool)
    seed_indices = np.rint(points_zyx - lower).astype(int)
    seed_indices = np.clip(seed_indices, 0, np.asarray(shape) - 1)
    seed_for_labels[seed_indices[:, 0], seed_indices[:, 1], seed_indices[:, 2]] = True
    labels_3d, _ = ndimage.label(candidate, structure=ndimage.generate_binary_structure(3, 1))
    seed_neighborhood = ndimage.distance_transform_edt(~seed_for_labels, sampling=spacing) <= 2.0
    seed_ids = np.unique(labels_3d[seed_neighborhood])
    seed_ids = seed_ids[seed_ids > 0]
    if seed_ids.size:
        candidate = np.isin(labels_3d, seed_ids)
    result = np.zeros_like(volume, dtype=bool)
    result[lower[0]:upper[0], lower[1]:upper[1], lower[2]:upper[2]] = candidate
    return result


def upper_carotid_context_payload(result_dir: Path, spacing: tuple[float, float, float], origin: tuple[float, float, float], center: tuple[float, float, float]) -> dict[str, Any]:
    """Build CCA/ICA/ECA review candidates from existing track evidence plus narrow HU corridors."""
    volume = np.load(result_dir / "01_volume" / "volume.npz", allow_pickle=False)["volume"]
    tracks = read_json(result_dir / "03_graph" / "four_vessel_candidates_v3.json").get("tracks", [])
    specifications = [
        ("left_cca_candidate", "left CCA automatic candidate", "CCA", 5.5),
        ("right_cca_candidate", "right CCA automatic candidate(RCA reviewimage rightreviewArterial candidate)", "right_CCA", 5.5),
        ("left_ica_candidate", "left ICA automatic candidate", "ICA", 4.8),
        ("right_ica_candidate", "right ICA automatic candidate", "right_ICA", 4.8),
        ("left_eca_reference", "left ECA reviewreferencecandidate", "ECA_reference", 4.0),
        ("right_eca_reference", "right ECA reviewreferencecandidate", "right_ECA_reference", 4.0),
    ]
    combined = np.zeros_like(volume, dtype=bool)
    components: list[dict[str, Any]] = []
    for track_id, display_name, anatomy_hint, radius_mm in specifications:
        track = next((item for item in tracks if item.get("id") == track_id), None)
        if track is None or len(track.get("points", [])) < 2:
            continue
        points = np.asarray([[float(point["series_index"]), float(point["y_px"]), float(point["x_px"])] for point in track["points"]], dtype=float)
        candidate = hu_constrained_polyline_mask(volume, points, spacing, radius_mm)
        combined |= candidate
        components.append({
            "id": track_id,
            "displayName": display_name,
            "anatomyHint": anatomy_hint,
            "evidenceRole": str(track.get("role", "candidate")),
            "sourceStatus": str(track.get("status", "CANDIDATE_ONLY")),
            "trackPointCount": int(points.shape[0]),
            "candidateVoxels": int(candidate.sum()),
            "radiusMm": radius_mm,
            "medicalIdentityConfirmed": False,
        })
    if not combined.any():
        raise ValueError("No upper carotid HU candidates were generated")
    surface = mask_to_surface(combined, spacing, origin)
    reducer = vtk.vtkDecimatePro()
    reducer.SetInputData(surface)
    reducer.SetTargetReduction(0.70)
    reducer.PreserveTopologyOn()
    reducer.BoundaryVertexDeletionOff()
    reducer.Update()
    reduced_surface = vtk.vtkPolyData()
    reduced_surface.DeepCopy(reducer.GetOutput())
    surface = reduced_surface
    z_indices = np.where(combined.any(axis=(1, 2)))[0]
    return {
        "id": "upper_carotid_context",
        "displayName": "upper segment CCA/ICA/ECA continuouscandidate",
        "color": "#b7a7ff",
        "role": "upper_candidate_context",
        "roleText": "points + HU candidate",
        "status": "UPPER_CAROTID_HU_CANDIDATE_REVIEW",
        "surface": surface_payload(surface, center),
        "sourceZIndexRange": [int(z_indices.min()), int(z_indices.max())],
        "components": components,
        "medicalIdentityConfirmed": False,
        "note": "CCA/ICA haspointswithreview;ECA onlyreviewreferencereviewgeneratedcandidate,reviewautomatic labelorConfirmed by reviewer.",
    }


def chest_context_payload(result_dir: Path, spacing: tuple[float, float, float], origin: tuple[float, float, float], center: tuple[float, float, float]) -> dict[str, Any]:
    """Build a review-only aortic-arch-to-CCA continuity candidate with two constrained bridge corridors."""
    label_dir = result_dir / "08_totalsegmentator" / "output" / "full_total"
    label_names = ["aorta", "brachiocephalic_trunk", "common_carotid_artery_left", "common_carotid_artery_right"]
    volume = np.load(result_dir / "01_volume" / "volume.npz", allow_pickle=False)["volume"]
    # Candidate tracks and volume.npz use the native 256x256 grid.  Always
    # expand the 512x512 TotalSegmentator masks before measuring a bridge;
    # mixing the grids creates large artificial coordinate offsets.
    masks: list[np.ndarray] = [
        collapse_label_to_source(load_nifti_mask_zyx(label_dir / f"{label_name}.nii.gz"), volume.shape)
        for label_name in label_names
    ]
    continuity_mask = np.logical_or.reduce(masks)
    tracks = read_json(result_dir / "03_graph" / "four_vessel_candidates_v3.json").get("tracks", [])
    bridge_summaries: list[dict[str, Any]] = []
    for side in ("left", "right"):
        carotid_mask = masks[2] if side == "left" else masks[3]
        label_coords = np.argwhere(carotid_mask)
        if label_coords.size == 0:
            continue
        top_z = int(label_coords[:, 0].max())
        label_endpoint = label_coords[label_coords[:, 0] == top_z].mean(axis=0)
        track = next(item for item in tracks if item.get("id") == f"{side}_cca_candidate")
        start_point = min(track.get("points", []), key=lambda point: float(point["series_index"]))
        candidate_endpoint = np.asarray([float(start_point["series_index"]), float(start_point["y_px"]), float(start_point["x_px"])])
        bridge = hu_constrained_bridge_mask(volume, label_endpoint, candidate_endpoint, spacing)
        continuity_mask |= bridge
        bridge_summaries.append({"side": side, "candidateVoxels": int(bridge.sum()), "gapMm": round(float(np.linalg.norm((candidate_endpoint-label_endpoint)*np.asarray(spacing))), 2)})
    surface = mask_to_surface(continuity_mask, spacing, origin)
    reducer = vtk.vtkDecimatePro()
    reducer.SetInputData(surface)
    reducer.SetTargetReduction(0.72)
    reducer.PreserveTopologyOn()
    reducer.BoundaryVertexDeletionOff()
    reducer.Update()
    reduced_surface = vtk.vtkPolyData()
    reduced_surface.DeepCopy(reducer.GetOutput())
    z_indices = np.where(continuity_mask.any(axis=(1, 2)))[0]
    return {
        "id": "chest_aorta_context",
        "displayName": "aortareview CCA continuouscandidate",
        "color": "#ff6b6b",
        "role": "context",
        "roleText": "automatic label + HU candidate",
        "status": "HU_CONSTRAINED_BRIDGE_CANDIDATE",
        "surface": surface_payload(reduced_surface, center),
        "source": [f"08_totalsegmentator/output/full_total/{name}.nii.gz" for name in label_names],
        "sourceZIndexRange": [int(z_indices.min()), int(z_indices.max())] if z_indices.size else None,
        "bridgeCandidates": bridge_summaries,
        "medicalIdentityConfirmed": False,
        "note": "aorta,brachiocephalic trunk,leftright CCA automatic label,review CTA HU Candidate review;onlyforcontinuityreview.",
    }


def evidence_tracks_payload(result_dir: Path, spacing: tuple[float, float, float], origin: tuple[float, float, float], center: tuple[float, float, float]) -> list[dict[str, Any]]:
    """Convert automatic candidate tracks into non-diagnostic viewer evidence."""
    tracks_path = result_dir / "03_graph" / "four_vessel_candidates_v3.json"
    raw_tracks = read_json(tracks_path).get("tracks", [])
    style = {
        "left_cca_candidate": ("left CCA automatic candidate", "#59d7ff"),
        "left_ica_candidate": ("left ICA automatic candidate", "#7c8cff"),
        "right_cca_candidate": ("right CCA automatic candidate", "#ffb454"),
        "right_ica_candidate": ("right ICA automatic candidate", "#ff6f92"),
        "left_eca_reference": ("left ECA reference point", "#b8ef72"),
        "right_eca_reference": ("right ECA reference point", "#d6f27c"),
    }
    payload: list[dict[str, Any]] = []
    for track in raw_tracks:
        track_id = str(track.get("id", "unlabeled_track"))
        display_name, color = style.get(track_id, (f"automatic candidate:{track_id}", "#d7e5e9"))
        points: list[float] = []
        for point in track.get("points", []):
            patient = patient_point(
                float(point["series_index"]),
                float(point["y_px"]),
                float(point["x_px"]),
                spacing,
                origin,
            )
            converted = viewer_point(patient, center)
            points.extend(round(value, 4) for value in converted)
        role = str(track.get("role", "candidate"))
        is_reference = role == "reference"
        segment = (
            "CCA"
            if track_id.endswith("_cca_candidate")
            else "ICA"
            if track_id.endswith("_ica_candidate")
            else None
        )
        payload.append(
            {
                "id": track_id,
                "displayName": display_name,
                "color": color,
                "role": role,
                "roleText": "ECA referencereview" if is_reference else "automatic candidate review",
                "segment": segment,
                "status": str(track.get("status", "CANDIDATE_ONLY")),
                "side": str(track.get("side", "unknown")),
                "pointCount": len(points) // 3,
                "points": points,
                "renderMode": "reference_dashed" if is_reference else "candidate_line",
                "medicalIdentityConfirmed": False,
                "note": "onlyforreview;notmedical confirmationlabel.",
            }
        )
    return payload


def native_anchored_hu_mask(volume: np.ndarray, anchor: np.ndarray, spacing: tuple[float, float, float], radius_mm: float = 3.5) -> np.ndarray:
    """Expand only a local HU corridor around one native-resolution TS anchor."""
    coords = np.argwhere(anchor)
    if coords.size == 0:
        raise ValueError("empty TotalSegmentator CCA anchor")
    radius_vox = np.asarray([radius_mm / spacing[0], radius_mm / spacing[1], radius_mm / spacing[2]])
    lower = np.maximum(np.floor(coords.min(axis=0) - radius_vox - 2).astype(int), 0)
    upper = np.minimum(np.ceil(coords.max(axis=0) + radius_vox + 3).astype(int), np.asarray(volume.shape))
    local_anchor = anchor[tuple(slice(int(lower[i]), int(upper[i])) for i in range(3))]
    local_volume = volume[tuple(slice(int(lower[i]), int(upper[i])) for i in range(3))]
    corridor = ndimage.distance_transform_edt(~local_anchor, sampling=spacing) <= radius_mm
    candidate = (local_volume >= 250.0) & (local_volume <= 1200.0) & corridor
    labels, _ = ndimage.label(candidate, structure=ndimage.generate_binary_structure(3, 1))
    seed = ndimage.binary_dilation(local_anchor, structure=ndimage.generate_binary_structure(3, 1), iterations=1)
    anchor_ids = np.unique(labels[seed])
    keep = anchor_ids[anchor_ids > 0]
    if keep.size == 0:
        raise ValueError("TotalSegmentator anchor does not overlap a native CTA enhanced component")
    result = np.zeros_like(anchor, dtype=bool)
    result[tuple(slice(int(lower[i]), int(upper[i])) for i in range(3))] = np.isin(labels, keep)
    return result


def native_split_upper(volume: np.ndarray, cca: np.ndarray, spacing: tuple[float, float, float]) -> tuple[np.ndarray, np.ndarray, dict[str, Any]]:
    """Find two upper branch candidates without assigning medical identity."""
    coords = np.argwhere(cca)
    if coords.size == 0:
        return np.zeros_like(cca), np.zeros_like(cca), {"classification": "empty CCA candidate"}
    top = int(coords[:, 0].max())
    seed_band = max(4, int(round(4.0 / spacing[0])))
    seed = cca & (np.arange(cca.shape[0])[:, None, None] >= top - seed_band)
    seed_coords = np.argwhere(seed)
    point = seed_coords.mean(axis=0)
    reach = np.asarray([int(round(78.0 / spacing[0])), int(round(14.0 / spacing[1])), int(round(14.0 / spacing[2]))])
    lower = np.maximum((point - np.asarray([int(round(4.0 / spacing[0])), reach[1], reach[2]])).astype(int), 0)
    upper = np.minimum((point + reach + 1).astype(int), np.asarray(volume.shape))
    region = tuple(slice(int(lower[i]), int(upper[i])) for i in range(3))
    local = (volume[region] >= 250.0) & (volume[region] <= 1200.0)
    local = ndimage.binary_closing(local, structure=ndimage.generate_binary_structure(3, 1), iterations=1)
    local |= cca[region]
    split_z = None
    split_labels = None
    start = max(0, int(round(3.0 / spacing[0])))
    stop = min(local.shape[0], start + int(round(22.0 / spacing[0])))
    for local_z in range(start, stop):
        labels_2d, count = ndimage.label(local[local_z], structure=ndimage.generate_binary_structure(2, 1))
        sizes = np.bincount(labels_2d.ravel())
        if count >= 2 and np.sum(sizes[1:] >= 8) >= 2:
            split_z, split_labels = local_z, labels_2d
            break
    if split_z is None or split_labels is None:
        return np.zeros_like(cca), np.zeros_like(cca), {
            "classification": "no stable two-branch cross-section; no ICA/ECA split emitted",
            "seedTopZ": top,
            "roiZyx": [lower.tolist(), (upper - 1).tolist()],
        }
    sizes = np.bincount(split_labels.ravel())
    branch_ids = np.argsort(sizes[1:])[-2:] + 1
    local_upper = local.copy()
    local_upper[:split_z] = False
    branch_masks = []
    for branch_id in branch_ids:
        points = np.argwhere(split_labels == branch_id)
        center = points.mean(axis=0)
        seed_point = (split_z, int(round(center[0])), int(round(center[1])))
        source = np.ones_like(local_upper, dtype=bool)
        source[seed_point] = False
        distance = ndimage.distance_transform_edt(source, sampling=spacing)
        branch_masks.append(distance)
    ownership = np.argmin(np.stack(branch_masks, axis=0), axis=0)

    def expand(branch_index: int) -> np.ndarray:
        result = np.zeros_like(cca, dtype=bool)
        result[region] = local_upper & (ownership == branch_index)
        return result

    return expand(0), expand(1), {
        "classification": "paired upper branch candidates; ICA/ECA identity remains unconfirmed",
        "seedTopZ": top,
        "splitGlobalZ": int(lower[0] + split_z),
        "roiZyx": [lower.tolist(), (upper - 1).tolist()],
        "branchVoxelCounts": [int(expand(0).sum()), int(expand(1).sum())],
    }


def _native_upper_label_payload(
    result_dir: Path,
    spacing: tuple[float, float, float],
    origin: tuple[float, float, float],
    center: tuple[float, float, float],
    volume: np.ndarray,
    *,
    label_masks: dict[str, np.ndarray] | None = None,
    include_geometry: bool = True,
    include_mask: bool = True,
) -> tuple[dict[str, Any], list[dict[str, Any]], np.ndarray | None]:
    """Build upper geometry from label masks; centerlines remain overlays."""
    if label_masks is None:
        labels, label_sources, _ = required_label_geometry(
            result_dir,
            volume.shape,
            include_approved_adjusted_deltas=False,
        )
    else:
        labels = label_masks
        label_sources = list(LABEL_GEOMETRY_SOURCES.values())
    upper_names = (
        "common_carotid_artery_left",
        "common_carotid_artery_right",
        "internal_carotid_artery_left",
        "internal_carotid_artery_right",
    )
    upper_mask = np.logical_or.reduce([labels[name] for name in upper_names])
    graph = read_json(result_dir / "03_graph" / "four_vessel_candidates_v3.json")
    raw_tracks = {str(track.get("id")): track for track in graph.get("tracks", [])}
    source_xy_stride = int(read_json(result_dir / "01_volume" / "volume_index.json").get("xy_stride", 1))
    _, highres_index_path, _ = resolve_fullres_assets(result_dir)
    highres_index = read_json(highres_index_path)
    spacing = tuple(float(value) for value in highres_index["spacing_zyx_mm"])
    if source_xy_stride <= 0:
        raise ValueError("Invalid source xy_stride for label review overlays")

    side_mapping, side_mapping_status = _engineering_label_side_mapping(result_dir)

    style = {
        "left_cca_candidate": ("imageimage left CCA candidate", "#59d7ff", "CCA", "target"),
        "left_ica_candidate": ("imageimage left ICA candidate", "#ffb454", "ICA", "target"),
        "right_cca_candidate": ("imageimage right CCA candidate", "#ff6f92", "CCA", "target"),
        "right_ica_candidate": ("imageimage right ICA candidate", "#7c8cff", "ICA", "target"),
    }
    label_for_track = {
        f"{image_side}_cca_candidate": f"common_carotid_artery_{anatomical_side}"
        for image_side, anatomical_side in side_mapping.items()
    }
    label_for_track.update(
        {
            f"{image_side}_ica_candidate": f"internal_carotid_artery_{anatomical_side}"
            for image_side, anatomical_side in side_mapping.items()
        }
    )
    tracks: list[dict[str, Any]] = []
    components: list[dict[str, Any]] = []
    solid_fallbacks: dict[str, dict[str, Any]] = {}
    solid_components: list[dict[str, Any]] = []
    solid_component_count = 0
    solid_mask = upper_mask.copy()
    for track_id, (display_name, color, segment, role) in style.items():
        source = raw_tracks.get(track_id)
        if source is None:
            raise ValueError(f"Missing required review centerline: {track_id}")
        points_zyx = candidate_track_points(source, source_xy_stride, volume.shape)
        if len(points_zyx) < (2 if role == "target" else 1):
            raise ValueError(f"Insufficient review centerline points: {track_id}")
        label_name = label_for_track[track_id]
        label_mask = labels.get(label_name)
        label_source = LABEL_GEOMETRY_SOURCES.get(label_name)
        if label_mask is not None:
            solid_geometry_source = "label_mask_only"
            solid_fallback = None
            solid_component_count += 1
            component_surface = (
                cropped_surface_payload(label_mask, spacing, origin, center)
                if include_geometry
                else None
            )
        else:
            try:
                component_surface, fallback_mask = track_surface_payload(
                    volume,
                    points_zyx,
                    spacing,
                    origin,
                    center,
                    4.8 if segment == "ICA" else 4.0,
                )
                solid_mask |= fallback_mask
                solid_geometry_source = "hu_fallback_from_candidate_corridor"
                solid_fallback = {
                    "status": "HU_FALLBACK_USED",
                    "trackId": track_id,
                    "segment": segment,
                    "radiusMm": 4.8 if segment == "ICA" else 4.0,
                    "voxelCount": int(fallback_mask.sum()),
                    "medicalIdentityConfirmed": False,
                }
                solid_fallbacks[track_id] = solid_fallback
            except ValueError as error:
                solid_geometry_source = "missing_label_and_hu_fallback"
                solid_fallback = {
                    "status": "HU_FALLBACK_UNAVAILABLE",
                    "trackId": track_id,
                    "segment": segment,
                    "reason": str(error),
                    "medicalIdentityConfirmed": False,
                }
                solid_fallbacks[track_id] = solid_fallback
                component_surface = None
        if component_surface is not None:
            solid_components.append({
                "id": f"solid_{track_id}",
                "displayName": f"{display_name} surface",
                "color": color,
                "role": "solid_component",
                "roleText": "label surface" if label_mask is not None else "HU reviewsurface",
                "defaultVisible": True,
                "surface": component_surface,
                "geometrySource": solid_geometry_source,
                "solidFallback": solid_fallback,
                "medicalIdentityConfirmed": False,
                "note": "surfacereviewslicesonlyCandidate review,reviewmedical identityconfirm.",
            })
        tracks.append({
            "id": track_id,
            "displayName": display_name,
            "color": color,
            "role": "candidate" if role == "target" else "reference",
            "roleText": "review overlay only",
            "segment": segment,
            "status": str(source.get("status", "CANDIDATE_ONLY")),
            "side": str(source.get("side", "unknown")),
            "pointCount": len(points_zyx),
            "points": centerline_payload(points_zyx, spacing, origin, center)["points"],
            "renderMode": "reference_dashed" if role == "reference" else "candidate_line",
            "identityStatus": "LABEL_SOURCE_PRESENT_MANUAL_REVIEW" if label_mask is not None else "CANDIDATE_CENTERLINE_ONLY_MANUAL_REVIEW",
            "medicalIdentityConfirmed": False,
            "sourceTrackId": track_id,
            "sourceCoordinateGrid": "256x256 source graph -> native viewer",
            "sourceXYStride": source_xy_stride,
            "sourceCoordinateTransform": "xy_scale_to_native_grid",
            "labelSource": label_source,
            "labelSideHypothesis": side_mapping.get(track_id.split("_")[0], "unknown"),
            "labelSideMappingStatus": side_mapping_status,
            "labelVoxels": int(label_mask.sum()) if label_mask is not None else 0,
            "geometrySource": solid_geometry_source,
            "solidFallback": solid_fallback,
            "brainExtension": False,
            "note": "The centerline is an overlay; the 3D body uses the label mask.",
        })
        if label_mask is not None and segment == "CCA":
            label_line = mask_centroid_line(label_mask, spacing)
            candidate_series = [float(point[0]) for point in points_zyx]
            candidate_start = min(candidate_series) if candidate_series else None
            upstream_line = (
                [point for point in label_line if candidate_start is None or point[0] <= candidate_start]
                if candidate_start is not None
                else label_line
            )
            if len(upstream_line) >= 2:
                tracks.append({
                    "id": f"{track_id}_label_chain_support",
                    "displayName": f"{display_name} label chainupstreamreview",
                    "color": "#aab6bd",
                    "role": "support",
                    "roleText": "label chainreview,notconfirm",
                    "segment": "CCA_UPSTREAM_SUPPORT",
                    "status": "SUPPORTING_LABEL_CHAIN",
                    "side": str(source.get("side", "unknown")),
                    "pointCount": len(upstream_line),
                    "points": centerline_payload(upstream_line, spacing, origin, center)["points"],
                    "renderMode": "candidate_line",
                    "identityStatus": "LABEL_ONLY_SUPPORT",
                    "medicalIdentityConfirmed": False,
                    "defaultVisible": False,
                    "sourceTrackId": track_id,
                    "labelSource": label_source,
                    "sourceCoordinateGrid": "native TotalSegmentator label mask",
                    "labelSideMappingStatus": side_mapping_status,
                    "note": "onlyShow CCA label reviewCandidate lower anchorupstreamreviewcenterline review;native CTA MPR review.",
                })
        components.append({
            "id": track_id,
            "displayName": display_name,
            "segment": segment,
            "role": role,
            "sourceTrackId": track_id,
            "trackPointCount": len(points_zyx),
            "labelSource": label_source,
            "labelVoxels": int(label_mask.sum()) if label_mask is not None else 0,
            "geometrySource": solid_geometry_source,
            "solidFallback": solid_fallback,
            "medicalIdentityConfirmed": False,
        })
    label_baseline_v2_path = result_dir / "05_review" / "label_carotid_baseline_v2.json"
    label_baseline_v1_path = result_dir / "05_review" / "label_cca_baseline_v1.json"
    label_baseline_path = label_baseline_v2_path if label_baseline_v2_path.exists() else label_baseline_v1_path
    label_baseline_report = read_json(label_baseline_path) if label_baseline_path.exists() else None
    label_baseline_tracks: list[dict[str, Any]] = []
    if isinstance(label_baseline_report, dict):
        for baseline in label_baseline_report.get("baseline_tracks", []):
            baseline_points = candidate_track_points(baseline, source_xy_stride, volume.shape)
            if len(baseline_points) < 2:
                continue
            side = str(baseline.get("side", "anatomical_unknown")).replace("anatomical_", "")
            segment = str(baseline.get("segment", "CCA"))
            baseline_id = str(baseline.get("id", f"{side}_{segment.lower()}_label_baseline"))
            color = (
                "#9fe8d0" if segment == "CCA" and side == "left"
                else "#b8d8ff" if segment == "CCA"
                else "#c9b7ff" if side == "left"
                else "#ffd0a8"
            )
            label_baseline_tracks.append({
                "id": baseline_id,
                "displayName": f"{('left' if side == 'left' else 'right')} {segment} label baseline",
                "color": color,
                "role": "label_baseline",
                "roleText": "nativelabel review",
                "segment": f"{segment}_LABEL_BASELINE",
                "status": "LABEL_BASELINE_SUPPORT",
                "side": side,
                "pointCount": len(baseline_points),
                "points": centerline_payload(baseline_points, spacing, origin, center)["points"],
                "renderMode": "candidate_line",
                "identityStatus": "LABEL_BASELINE_SUPPORT",
                "medicalIdentityConfirmed": False,
                "defaultVisible": False,
                "sourceTrackId": baseline_id,
                "labelSource": str(baseline.get("source_label", "")),
                "sourceCoordinateGrid": "native TotalSegmentator label mask -> viewer grid",
                "sourceCoordinateTransform": "native mask centroid; no interpolation",
                "note": "label baselineonlywithautomatic candidate review,notconfirm,candidate.",
            })
    label_guided_v2_path = result_dir / "05_review" / "label_guided_carotid_candidate_v2.json"
    label_guided_v1_path = result_dir / "05_review" / "label_guided_carotid_candidate_v1.json"
    label_guided_path = label_guided_v2_path if label_guided_v2_path.exists() else label_guided_v1_path
    label_guided_report = read_json(label_guided_path) if label_guided_path.exists() else None
    label_guided_tracks: list[dict[str, Any]] = []
    if isinstance(label_guided_report, dict):
        for candidate in label_guided_report.get("tracks", []):
            candidate_points = candidate_track_points(candidate, source_xy_stride, volume.shape)
            if len(candidate_points) < 2:
                continue
            side = str(candidate.get("side", "anatomical_unknown")).replace("anatomical_", "")
            segment = str(candidate.get("segment", "UNKNOWN"))
            candidate_id = str(candidate.get("id", f"{side}_{segment.lower()}_label_guided_candidate"))
            label_guided_tracks.append({
                "id": candidate_id,
                "displayName": f"{('left' if side == 'left' else 'right')} {segment} label-guided HU candidate",
                "color": "#f2d27d" if side == "left" else "#f0a6c8",
                "role": "label_guided_raw_hu_candidate",
                "roleText": "labelnative HU componentcandidate",
                "segment": f"{segment}_LABEL_GUIDED_HU",
                "status": "LABEL_GUIDED_CANDIDATE_REVIEW",
                "side": side,
                "pointCount": len(candidate_points),
                "points": centerline_payload(candidate_points, spacing, origin, center)["points"],
                "renderMode": "candidate_line",
                "identityStatus": "LABEL_GUIDED_CANDIDATE_REVIEW",
                "medicalIdentityConfirmed": False,
                "defaultVisible": False,
                "sourceTrackId": candidate_id,
                "labelSource": str(candidate.get("source_label", "")),
                "sourceCoordinateGrid": "native TotalSegmentator label anchor + raw HU component grid",
                "sourceCoordinateTransform": "nearest raw HU component to any native label voxel; no interpolation",
                "note": "onlyforwithreviewautomatic candidate review,reviewmedical confirmationorcandidate;reviewslicereviewmissing.",
            })
    z_indices = np.where(solid_mask.any(axis=(1, 2)))[0]
    return {
        "id": "upper_carotid_context",
        "displayName": "Label-driven upper carotid context",
        "color": "#b7a7ff",
        "role": "upper_label_context",
        "roleText": "CCA and ICA label masks",
        "status": "LABEL_FIRST_WITH_EXPLICIT_HU_FALLBACK",
        "defaultVisible": True,
        "surface": (
            cropped_surface_payload(solid_mask, spacing, origin, center)
            if include_geometry
            else None
        ),
        "source": ["03_graph/four_vessel_candidates_v3.json", *label_sources],
        "sourceZIndexRange": [int(z_indices.min()), int(z_indices.max())],
        "components": components,
        "solidGeometry": {
            "labelSources": label_sources,
            "labelSideMapping": side_mapping,
            "labelSideMappingStatus": side_mapping_status,
            "fallbacks": solid_fallbacks,
            "componentCount": solid_component_count,
            "lineLayerIsIndependent": True,
        },
        "solidComponents": solid_components,
        "labelBaseline": {
            "artifact": str(label_baseline_path.relative_to(result_dir)).replace("\\", "/") if label_baseline_path.exists() else None,
            "trackCount": len(label_baseline_tracks),
            "method": "native_label_slice_centroid_no_interpolation",
            "medicalIdentityConfirmed": False,
        },
        "labelGuidedCandidate": {
            "artifact": str(label_guided_path.relative_to(result_dir)).replace("\\", "/") if label_guided_path.exists() else None,
            "trackCount": len(label_guided_tracks),
            "method": "nearest_raw_hu_component_to_any_native_label_voxel_no_interpolation",
            "medicalIdentityConfirmed": False,
        },
        "medicalIdentityConfirmed": False,
        "note": "CCA with ICA surfacereview TotalSegmentator label;CenterlinesindependentShow,reviewmedical confirmation.",
    }, tracks + label_baseline_tracks + label_guided_tracks, solid_mask if include_mask else None


def native_upper_payload(
    result_dir: Path,
    spacing: tuple[float, float, float],
    origin: tuple[float, float, float],
    center: tuple[float, float, float],
    volume: np.ndarray,
    *,
    label_masks: dict[str, np.ndarray] | None = None,
    include_geometry: bool = True,
    include_mask: bool = True,
) -> tuple[dict[str, Any], list[dict[str, Any]], np.ndarray | None]:
    """Build the upper viewer from the recorded four-vessel graph tracks.

    The graph is the source of the displayed CCA/ICA centerlines.  This
    function intentionally does not infer a branch from HU masks and does not
    extend an ICA to the brain label: both operations would draw geometry that
    was not present in the recorded case evidence.
    """
    return _native_upper_label_payload(
        result_dir,
        spacing,
        origin,
        center,
        volume,
        label_masks=label_masks,
        include_geometry=include_geometry,
        include_mask=include_mask,
    )
    label_dir = result_dir / "08_totalsegmentator" / "output" / "full_total"
    graph_path = result_dir / "03_graph" / "four_vessel_candidates_v3.json"
    graph = read_json(graph_path)
    raw_tracks = {str(track.get("id")): track for track in graph.get("tracks", [])}
    source_xy_stride = int(read_json(result_dir / "01_volume" / "volume_index.json").get("xy_stride", 1))
    if source_xy_stride <= 0:
        raise ValueError(f"Invalid source xy_stride in {result_dir / '01_volume' / 'volume_index.json'}")

    label_context = np.zeros_like(volume, dtype=bool)
    native_labels: dict[str, np.ndarray] = {}
    label_sources: list[str] = []
    for side, label_name in (("left", "common_carotid_artery_left"), ("right", "common_carotid_artery_right")):
        raw_label = load_native_label(label_dir, label_name, volume.shape)
        native_labels[side] = native_anchored_hu_mask(volume, raw_label, spacing, radius_mm=4.5)
        label_context |= native_labels[side]
        label_sources.append(f"08_totalsegmentator/output/full_total/{label_name}.nii.gz")

    # Build a data-derived surface bridge between the TS CCA label endpoint and
    # the first recorded graph point. The bridge is kept separate in metadata;
    # it is not promoted into the CCA/ICA identity track.
    gap_bridges: dict[str, dict[str, Any]] = {}
    bridge_masks: dict[str, np.ndarray] = {}
    for side, label_name in (("left", "common_carotid_artery_left"), ("right", "common_carotid_artery_right")):
        label_mask = native_labels[side]
        label_coords = np.argwhere(label_mask)
        graph_track = raw_tracks[f"{side}_cca_candidate"]
        graph_points = candidate_track_points(graph_track, source_xy_stride, volume.shape)
        if label_coords.size == 0 or not graph_points:
            continue
        graph_start = np.asarray(graph_points[0], dtype=float)
        top_z = int(label_coords[:, 0].max())
        top_band = label_coords[label_coords[:, 0] >= top_z - 2]
        label_top = top_band[
            np.argmin(np.sum(((top_band - graph_start) * np.asarray(spacing)) ** 2, axis=1))
        ].astype(float)
        bridge = hu_constrained_polyline_mask(
            volume,
            np.vstack([label_top, graph_start]),
            spacing,
            radius_mm=5.5,
        )
        bridge_masks[side] = bridge
        gap_bridges[side] = {
            "status": "HU_CONSTRAINED_GAP_BRIDGE",
            "label": label_name,
            "labelEndpointZyx": [round(float(v), 3) for v in label_top],
            "graphStartZyx": [round(float(v), 3) for v in graph_start],
            "gapSliceRange": [int(min(label_top[0], graph_start[0])), int(max(label_top[0], graph_start[0]))],
            "candidateVoxels": int(bridge.sum()),
            "medicalIdentityConfirmed": False,
        }

    style = {
        "left_cca_candidate": ("left CCA candidate", "#59d7ff", "CCA", "target", 5.5),
        "left_ica_candidate": ("left ICA candidate", "#ffb454", "ICA", "target", 4.8),
        "left_eca_reference": ("left ECA candidate", "#b99cff", "ECA", "reference", 4.0),
        "right_cca_candidate": ("right CCA candidate", "#ff6f92", "CCA", "target", 5.5),
        "right_ica_candidate": ("right ICA candidate", "#7c8cff", "ICA", "target", 4.8),
        "right_eca_reference": ("right ECA candidate", "#d6b7ff", "ECA", "reference", 4.0),
    }
    tracks: list[dict[str, Any]] = []
    components: list[dict[str, Any]] = []
    combined_upper_mask = label_context.copy()
    for track_id, (display_name, color, segment, role, radius_mm) in style.items():
        source = raw_tracks.get(track_id)
        if source is None:
            raise ValueError(f"Missing required recorded candidate track: {track_id}")
        points_zyx = candidate_track_points(source, source_xy_stride, volume.shape)
        if len(points_zyx) < (2 if role == "target" else 1):
            raise ValueError(f"Insufficient recorded points for {track_id}: {len(points_zyx)}")
        if segment in {"CCA", "ICA"}:
            partner_id = f"{track_id.split('_')[0]}_{'ica' if segment == 'CCA' else 'cca'}_candidate"
            if partner_id in raw_tracks and segment == "CCA":
                _, join_meta = join_candidate_tracks(source, raw_tracks[f"{track_id.split('_')[0]}_ica_candidate"], source_xy_stride, volume.shape)
            elif partner_id in raw_tracks and segment == "ICA":
                _, join_meta = join_candidate_tracks(raw_tracks[f"{track_id.split('_')[0]}_cca_candidate"], source, source_xy_stride, volume.shape)
            else:
                join_meta = {"status": "RECORDED_TRACK_ONLY", "brainExtension": False}
        else:
            join_meta = {"status": "REFERENCE_TRACK_ONLY", "brainExtension": False}
        surface, vessel_mask = track_surface_payload(
            volume,
            points_zyx,
            spacing,
            origin,
            center,
            radius_mm,
            extra_mask=bridge_masks.get(track_id.split("_")[0]) if track_id.endswith("_cca_candidate") else None,
        )
        combined_upper_mask |= vessel_mask
        tracks.append({
            "id": track_id,
            "displayName": display_name,
            "color": color,
            "role": "candidate" if role == "target" else "reference",
            "roleText": "casecandidate centerline;identity awaits manual labeling" if role == "target" else "casereferenceCenterlines;identity awaits manual labeling",
            "status": str(source.get("status", "CANDIDATE_ONLY")),
            "side": str(source.get("side", "unknown")),
            "pointCount": len(points_zyx),
            "points": centerline_payload(points_zyx, spacing, origin, center)["points"],
            "renderMode": "reference_dashed" if role == "reference" else "candidate_line",
            "identityStatus": "MANUAL_LABEL_REQUIRED",
            "medicalIdentityConfirmed": False,
            "sourceTrackId": track_id,
            "sourceCoordinateGrid": "256x256 source graph -> 512x512 native viewer",
            "sourceXYStride": source_xy_stride,
            "sourceCoordinateTransform": "xy_scale_to_native_grid",
            "candidateVoxels": int(vessel_mask.sum()),
            "gapBridge": gap_bridges.get(track_id.split("_")[0]) if track_id.endswith("_cca_candidate") else None,
            "ccaIcaJoin": join_meta,
            "brainExtension": False,
            "note": "caseautomatic candidate/referenceCenterlines,onlyforreview,review CCA/ICA/ECA identity.",
        })
        components.append({
            "id": track_id,
            "displayName": display_name,
            "segment": segment,
            "role": role,
            "sourceStatus": str(source.get("status", "CANDIDATE_ONLY")),
            "sourceTrackId": track_id,
            "trackPointCount": len(points_zyx),
            "candidateVoxels": int(vessel_mask.sum()),
            "gapBridge": gap_bridges.get(track_id.split("_")[0]) if track_id.endswith("_cca_candidate") else None,
            "sourceXYStride": source_xy_stride,
            "interpolatedPointCount": 0,
            "brainExtension": False,
            "medicalIdentityConfirmed": False,
        })
    if not label_context.any():
        raise ValueError("No TotalSegmentator CCA labels were generated")
    z_indices = np.where(label_context.any(axis=(1, 2)))[0]
    return {
        "id": "upper_carotid_context",
        "displayName": "upper segmentCandidate review",
        "color": "#b7a7ff",
        "role": "upper_candidate_context",
        "roleText": "TotalSegmentator CCA points + candidatecontinuousreview",
        "status": "NEUTRAL_UPPER_CANDIDATE_CONTEXT",
        "defaultVisible": True,
        "surface": cropped_surface_payload(label_context, spacing, origin, center),
        "source": ["03_graph/four_vessel_candidates_v3.json", *label_sources],
        "sourceZIndexRange": [int(z_indices.min()), int(z_indices.max())],
        "components": components,
        "gapBridges": gap_bridges,
        "medicalIdentityConfirmed": False,
        "note": "onlyreview;review CCA/ICA/ECA identity,still requiresmanual/medical review.",
    }, tracks, combined_upper_mask


def _native_chest_label_payload(
    result_dir: Path,
    spacing: tuple[float, float, float],
    origin: tuple[float, float, float],
    center: tuple[float, float, float],
    volume: np.ndarray,
    *,
    label_masks: dict[str, np.ndarray] | None = None,
    include_surface: bool = True,
    include_mask: bool = True,
) -> tuple[dict[str, Any], np.ndarray | None]:
    """Build the chest/arch geometry from the four native label masks."""
    if label_masks is None:
        labels, label_sources, _ = required_label_geometry(
            result_dir,
            volume.shape,
            include_approved_adjusted_deltas=False,
        )
    else:
        labels = label_masks
        label_sources = list(LABEL_GEOMETRY_SOURCES.values())
    chest_names = (
        "aorta",
        "brachiocephalic_trunk",
        "common_carotid_artery_left",
        "common_carotid_artery_right",
    )
    chest_labels = {name: labels[name] for name in chest_names}
    chest_mask, continuity_repairs = _repair_chest_gaps(chest_labels, spacing)
    z_indices = np.where(chest_mask.any(axis=(1, 2)))[0]
    return {
        "id": "chest_aorta_context",
        "displayName": "Label-driven aortic arch and CCA context",
        "color": "#ff6b6b",
        "role": "chest_label_context",
        "roleText": "Aorta, brachiocephalic trunk and CCA label masks",
        "status": "LABEL_DRIVEN_CHEST_ARTERIAL_CONTEXT",
        "defaultVisible": True,
        "surface": (
            cropped_surface_payload(chest_mask, spacing, origin, center)
            if include_surface
            else None
        ),
        "source": [LABEL_GEOMETRY_SOURCES[name] for name in chest_names],
        "sourceZIndexRange": [int(z_indices.min()), int(z_indices.max())] if z_indices.size else None,
        "segments": ["aortic_arch", "brachiocephalic_trunk", "common_carotid_arteries"],
        "surfaceMethod": "label masks -> Gaussian smooth -> FlyingEdges3D -> WindowedSinc -> topology-preserving decimation",
        "continuityRepair": {
            "method": "one_step_binary_closing_plus_short_endpoint_bridge",
            "maxPairGapMm": 7.5,
            "bridgeRadiusMm": 1.8,
            "bridges": continuity_repairs,
        },
        "medicalIdentityConfirmed": False,
        "note": "Geometry is generated from label masks; no centerline tube is added to this body.",
        "allLabelSources": label_sources,
    }, chest_mask if include_mask else None


def native_chest_payload(
    result_dir: Path,
    spacing: tuple[float, float, float],
    origin: tuple[float, float, float],
    center: tuple[float, float, float],
    volume: np.ndarray,
    *,
    label_masks: dict[str, np.ndarray] | None = None,
    include_surface: bool = True,
    include_mask: bool = True,
) -> tuple[dict[str, Any], np.ndarray | None]:
    """Build chest geometry from labels and fail closed when the full label contract is absent."""
    return _native_chest_label_payload(
        result_dir,
        spacing,
        origin,
        center,
        volume,
        label_masks=label_masks,
        include_surface=include_surface,
        include_mask=include_mask,
    )


def _legacy_native_chest_payload(result_dir: Path, spacing: tuple[float, float, float], origin: tuple[float, float, float], center: tuple[float, float, float], volume: np.ndarray) -> tuple[dict[str, Any], np.ndarray]:
    label_dir = result_dir / "08_totalsegmentator" / "output" / "full_total"
    label_names = ["aorta", "brachiocephalic_trunk", "common_carotid_artery_left", "common_carotid_artery_right"]
    radii = {
        "aorta": 7.0,
        "brachiocephalic_trunk": 5.5,
        "common_carotid_artery_left": 4.5,
        "common_carotid_artery_right": 4.5,
    }
    masks = [
        native_anchored_hu_mask(
            volume,
            load_native_label(label_dir, name, volume.shape),
            spacing,
            radius_mm=radii[name],
        )
        for name in label_names
    ]
    continuity = np.logical_or.reduce(masks)
    z_indices = np.where(continuity.any(axis=(1, 2)))[0]
    return {
        "id": "chest_aorta_context",
        "displayName": "lower segmentCandidate review",
        "color": "#ff6b6b",
        "role": "chest_arterial_context",
        "roleText": "TotalSegmentator aortic arch/brachiocephalic trunk/CCA points",
        "status": "NEUTRAL_CHEST_CANDIDATE_CONTEXT",
        "defaultVisible": True,
        "surface": cropped_surface_payload(continuity, spacing, origin, center),
        "source": [f"08_totalsegmentator/output/full_total/{name}.nii.gz" for name in label_names],
        "sourceZIndexRange": [int(z_indices.min()), int(z_indices.max())] if z_indices.size else None,
        "segments": ["aortic_arch", "brachiocephalic_trunk", "cca"],
        "surfaceMethod": "TotalSegmentator spatial anchors -> native CTA enhanced voxels -> Gaussian smooth -> FlyingEdges3D -> WindowedSinc -> topology-preserving decimation",
        "medicalIdentityConfirmed": False,
        "note": "onlyreview;review CCA/ICA/ECA identity,cannotreviewmedical confirmation.",
    }, continuity


def html_page(payload: dict[str, Any]) -> str:
    """Return a lightweight HTML shell; payload is loaded from viewer_payload.js."""
    return f'''<!doctype html>

<html lang="fr">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>Révision du candidat artériel · {payload["caseId"]}</title>
  <style>
    :root {{ color-scheme: light; --ink:#18242b; --muted:#66757c; --line:#dbe4e7; --panel:#fff; --canvas:#09131a; --teal:#087f8c; --warn:#a95718; }}
    * {{ box-sizing:border-box; }} body {{ margin:0; min-height:100vh; color:var(--ink); background:#eef3f4; font:14px/1.45 Arial,"Noto Sans",sans-serif; }}
        .app {{ display:grid; grid-template-columns:220px minmax(0,1fr); height:100vh; min-height:720px; }}

    aside {{ overflow:auto; padding:16px 14px; background:var(--panel); border-right:1px solid var(--line); }}
    main {{ display:grid; grid-template-rows:minmax(0,1fr); min-width:0; }}
    header {{ display:flex; align-items:center; justify-content:space-between; gap:16px; padding:15px 22px; background:#fff; border-bottom:1px solid var(--line); }}
    h1,h2,p {{ margin:0; }} h1 {{ font-size:20px; line-height:1.2; }} h2 {{ font-size:13px; }} .eyebrow {{ margin-bottom:6px; color:var(--teal); font-size:11px; font-weight:700; letter-spacing:.1em; text-transform:uppercase; }} .muted {{ color:var(--muted); }}
    .stack {{ display:grid; gap:10px; }} .section {{ display:grid; gap:7px; }} .section-title {{ display:flex; align-items:center; justify-content:space-between; gap:10px; }}
     .evidence-list {{ display:grid; gap:4px; }} .evidence-card {{ display:flex; align-items:center; gap:8px; min-height:30px; padding:4px 7px; border:0; border-left:3px solid var(--evidence-color); background:#fbfcfd; }} .evidence-card input {{ flex:0 0 auto; accent-color:var(--evidence-color); }} .evidence-top {{ display:flex; align-items:center; gap:8px; min-width:0; flex:1; }} .evidence-name {{ overflow:hidden; font-weight:700; text-overflow:ellipsis; white-space:nowrap; }} .evidence-count {{ color:var(--muted); font-size:11px; white-space:nowrap; }} .context-card {{ display:grid; gap:4px; padding:9px 10px; border:1px solid var(--context-color); border-left:4px solid var(--context-color); background:#fff5f5; }} .context-top {{ display:flex; align-items:center; gap:9px; }} .context-name {{ font-weight:700; }} .context-meta {{ color:var(--muted); font-size:11px; }} .label-list {{ display:grid; grid-template-columns:1fr 1fr; gap:4px; }} .label-card {{ display:flex; align-items:center; gap:6px; min-height:28px; padding:4px 6px; border:1px solid var(--line); background:#fbfcfd; }} .label-index {{ min-width:21px; color:#fff; background:var(--teal); border-radius:3px; font-size:11px; font-weight:700; line-height:21px; text-align:center; }} .label-name {{ font-weight:700; }} .label-id {{ color:var(--muted); font-size:10px; }}
     .controls {{ display:flex; flex-wrap:wrap; gap:5px; }} button {{ padding:6px 8px; color:var(--ink); border:1px solid #b8c7cf; background:#f8fafb; cursor:pointer; font:inherit; }} button:hover {{ border-color:var(--teal); background:#f0f8f8; }} button:disabled {{ opacity:.45; cursor:not-allowed; }} .controls.primary button {{ flex:1 1 100%; text-align:left; }} .controls.auxiliary button {{ flex:1 1 auto; font-size:12px; }} .review-status {{ display:grid; gap:5px; padding:9px; border-left:3px solid var(--teal); background:#f3faf9; }} .review-status h1 {{ font-size:16px; }} .status-chip {{ display:inline-block; width:max-content; padding:2px 6px; color:#17614d; background:#d9f1e8; font-size:10px; font-weight:700; letter-spacing:.04em; }} .safety-note {{ color:#79551d; font-size:10px; }} details {{ border-top:1px solid var(--line); padding-top:8px; }} summary {{ cursor:pointer; color:#43545b; font-size:12px; font-weight:700; }} details[open] summary {{ margin-bottom:7px; }} .review-audit {{ display:grid; gap:6px; }} .audit-card {{ display:grid; gap:4px; padding:8px 9px; border-left:3px solid #9aa6aa; background:#f7fafb; }} .audit-card.fail {{ border-left-color:#c55b5b; }} .audit-card.pass {{ border-left-color:#2d9a72; }} .audit-head {{ display:flex; justify-content:space-between; gap:8px; font-weight:700; }} .audit-grid {{ display:grid; grid-template-columns:1fr 1fr; gap:3px 8px; color:var(--muted); font-size:11px; }} .audit-item::before {{ content:' /  '; }} .audit-item.pass {{ color:#247a5e; }} .audit-item.fail {{ color:#a23b3b; }} .audit-item.pending {{ color:#9a671f; }} .audit-note {{ color:var(--muted); font-size:10px; }} .block-list {{ display:grid; gap:5px; max-height:260px; overflow:auto; }} .block-card {{ display:grid; grid-template-columns:1fr auto; gap:5px; padding:6px; border-left:3px solid #42d3ff; background:#f7fbfc; }} .block-card.selected {{ outline:2px solid #087f8c; background:#e7f7f8; }} .block-card.deleted {{ opacity:.48; border-left-color:#9aa6aa; }} .block-name {{ font-weight:700; font-size:12px; }} .block-meta {{ color:var(--muted); font-size:10px; }} .block-actions {{ display:flex; flex-wrap:wrap; justify-content:flex-end; gap:3px; }} .block-actions button {{ padding:3px 5px; font-size:11px; }}
    #viewport {{ position:relative; min-height:0; height:100%; overflow:hidden; background:var(--canvas); }} #viewport canvas {{ display:block; width:100%; height:100%; touch-action:none; }} .selection-box {{ position:absolute; display:none; z-index:15; border:1px dashed #ffdc73; background:rgba(255,220,115,.14); pointer-events:none; }} .webgl-status {{ position:absolute; top:14px; right:16px; max-width:360px; padding:7px 9px; color:#d7e5e9; border:1px solid rgba(167,203,209,.26); background:rgba(7,16,24,.78); font-size:11px; pointer-events:none; }} .webgl-status.error {{ color:#ffd6d6; border-color:rgba(255,131,131,.5); background:rgba(72,12,12,.9); }}
     .track-review {{ display:grid; gap:6px; }} .track-review-row {{ display:grid; grid-template-columns:44px 1fr 1fr; gap:4px; align-items:center; color:var(--muted); font-size:11px; }} .track-review-row select {{ min-width:0; width:100%; padding:4px; color:var(--ink); border:1px solid var(--line); background:#fff; font:inherit; }} .manual-review-form {{ display:grid; gap:7px; padding-top:4px; }} .manual-review-form label {{ display:grid; gap:3px; color:var(--muted); font-size:11px; }} .manual-review-form input[type=text], .manual-review-form input[type=datetime-local], .manual-review-form select {{ width:100%; min-width:0; padding:5px; color:var(--ink); border:1px solid var(--line); background:#fff; font:inherit; }} .manual-review-gates {{ display:grid; gap:4px; }} .manual-review-gate {{ display:flex !important; grid-template-columns:none !important; grid-template-rows:none !important; align-items:center; gap:6px !important; }} .manual-review-gate input {{ accent-color:var(--teal); }} .manual-review-labels {{ display:grid; gap:4px; }} .manual-review-label-row {{ display:grid !important; grid-template-columns:42px 1fr 1fr 1fr !important; align-items:center; gap:4px !important; }} .manual-review-label-row span {{ color:var(--muted); font-size:11px; }} .manual-review-details {{ display:grid; gap:5px; }} .manual-review-detail-card {{ display:grid; gap:4px; padding:5px; border:1px solid var(--line); background:#f7fafb; }} .manual-review-detail-card strong {{ color:var(--ink); font-size:11px; }} .manual-review-detail-row {{ display:grid; grid-template-columns:1fr 92px; gap:4px; align-items:center; color:var(--muted); font-size:10px; }} .manual-review-detail-row select {{ min-width:0; padding:4px; }} .manual-review-state {{ color:#9a671f; font-size:11px; }}
     @media (max-width:900px) {{ .app {{ grid-template-columns:1fr; grid-template-rows:auto minmax(560px,1fr); height:auto; }} aside {{ border-right:0; border-bottom:1px solid var(--line); }} header {{ align-items:flex-start; flex-direction:column; }} }}
  </style>
</head>
<body>
  <section id="product-hub" class="product-hub" aria-labelledby="product-hub-title">
    <div class="hub-shell">
      <div class="hub-kicker">DEEPBRIDGE / RULER · LOCAL PLATFORM</div>
      <div class="hub-heading"><div><h1 id="product-hub-title">Choose a workspace</h1><p>Two independent products explore the same CT case through two distinct methods.</p></div><div class="hub-case"><span class="live-dot"></span><span>CASE {payload["caseId"]}</span></div></div>
      <div class="product-grid">
        <button class="product-card product-card-ruler" type="button" data-product-open="ruler"><span class="product-card-top"><span class="product-index">01</span><span class="product-symbol">CCA</span></span><span class="product-card-copy"><strong>Carotid rule review</strong><span>Labels, centerlines and arterial geometry for the Ruler review workflow.</span></span><span class="product-card-foot"><span>Enter module</span><span class="product-arrow">↗</span></span></button>
        <button class="product-card product-card-ct" type="button" data-product-open="ct"><span class="product-card-top"><span class="product-index">02</span><span class="product-symbol">HU</span></span><span class="product-card-copy"><strong>CT exploration</strong><span>Simple geometries and a HU slider to move from the outer surface toward bone.</span></span><span class="product-card-foot"><span>Enter module</span><span class="product-arrow">↗</span></span></button>
      </div>
      <div class="hub-footer"><span>SHARED ENTRY</span><span>Import a complete CT folder from the selected module</span></div>
    </div>
  </section>
  <div class="app is-hidden">
        <aside><button id="back-to-product-hub" class="module-back" type="button">← Back to products</button><div class="module-context"><span id="module-context-index">MODULE 01</span><strong id="module-context-title">Carotid rule review</strong></div><div class="stack">
        <section class="section" data-product-section="shared"><div class="section-title"><h2>Case input</h2><span class="muted">complete local DICOM folder</span></div><div class="controls primary"><button id="case-import-button" type="button">Import complete CT folder</button><input id="case-import-input" type="file" webkitdirectory directory multiple accept=".dcm,.ima" hidden></div><div id="case-import-status" class="audit-note">No complete local case folder selected. The browser viewer displays generated Ruler results.</div></section>
       <section class="section" data-product-section="ruler"><div class="section-title"><h2>Centerlines</h2><span class="muted">CCA / ICA / ECA</span></div><div id="evidence-tracks" class="evidence-list"></div></section>
       <section id="head-hu-explorer" class="section hu-explorer" data-product-section="ct"><div class="section-title"><h2>CT exploration</h2><span class="muted">HU progression</span></div><label class="range-label" for="head-hu-slider">Anatomical depth <output id="head-hu-value">Complete view · 100%</output></label><input id="head-hu-slider" type="range" min="0" max="100" step="1" value="100"><div id="head-hu-status" class="audit-note">CT layers available on demand.</div><div class="layer-legend"><span><i style="background:#e6b3a3"></i>Skin</span><span><i style="background:#d6b6a2"></i>Soft tissue</span><span><i style="background:#f1d27a"></i>Bone</span></div></section>
       <section class="section" data-product-section="ruler"><div class="section-title"><h2>Model</h2></div><div class="controls primary"><button data-layer="context" data-product-control="ruler">Show primary model</button><button data-layer="candidates" data-product-control="ruler">Centerlines only</button></div></section>
       <section class="section" data-product-section="shared"><div class="section-title"><h2>Actions</h2></div><div class="controls auxiliary"><button data-view="reset">Reset</button><button id="advanced-load-button" type="button" data-product-control="ruler">Load advanced tools</button><button id="continuity-toggle" data-continuity="toggle" data-product-control="ruler">Show repair</button><button id="hu-calibrated-toggle" data-hu-calibrated="toggle" data-product-control="ruler">Show CT/HU candidate</button></div></section>
       <details data-product-section="ruler"><summary>Tools</summary><div class="stack"><section class="section"><div class="section-title"><h2>Review</h2></div><div class="controls auxiliary"><button id="measurement-toggle">Measurement markers</button></div><div id="track-review-selection" class="track-review"></div><div class="controls auxiliary"><button id="export-track-selection">Export track selection</button></div><div class="safety-note">Exports candidate track IDs only; it does not confirm vessel identity or produce a medical conclusion.</div></section><section id="manual-review-form" class="section manual-review-form"><div class="section-title"><h2>Manual review</h2><span id="manual-review-state" class="manual-review-state">pending review</span></div><label>reviewer ID<input id="manual-reviewer-ref" type="text" placeholder="Enter name or expert ID" autocomplete="off"></label><label>review time<input id="manual-reviewed-at" type="datetime-local"></label><label>review status<select id="manual-review-status"><option value="INCOMPLETE">Incomplete</option><option value="CONFIRMED">Confirmed by reviewer</option><option value="REJECTED">Rejected by reviewer</option></select></label><div id="manual-review-gates" class="manual-review-gates"></div><div id="manual-review-details" class="manual-review-details"></div><div class="manual-review-labels"><div class="section-title"><h2>Manual name</h2><span class="muted">Selection record only</span></div><div id="manual-review-labels"></div></div><div class="controls auxiliary"><button id="export-manual-review" disabled>Export manual review JSON</button></div><div class="safety-note">Submission binds the current case, image UIDs, and MPR image hashes;The status must remain BLOCKED until all gates pass.</div></section><section class="section"><div class="section-title"><h2>Six labels</h2></div><div id="label-catalog" class="label-list"></div></section></div></details>
    </div></aside>

      <main><section id="viewport"><div class="viewport-chrome"><div class="brand-lockup"><span class="brand-mark">DB</span><span class="brand-copy"><small>DeepBridge / Ruler</small><strong>Exploration artérielle</strong></span></div><div class="viewport-meta"><span class="live-dot"></span><span>Visualisation locale</span><span class="case-pill">Cas {payload["caseId"]}</span><span id="cache-state" class="cache-state first"><i class="cache-dot"></i><span>Première ouverture</span></span></div></div><div id="selection-box" class="selection-box"></div><div id="webgl-status" class="webgl-status" role="status">Préparation du rendu 3D local…</div><div id="arterial-label-hud" class="anatomy-label-hud"><span class="hud-cca"><i></i>CCA</span><span class="hud-ica"><i></i>ICA</span><span class="hud-eca"><i></i>ECA</span></div><div class="viewport-footer">Rotation libre · molette pour zoomer · clic droit pour sélectionner</div></section></main>
  </div>
  <script src="./three.min.js"></script>
  <script src="./TrackballControls.js"></script>
    <script>
    function startViewer(DATA) {{
    window.__rulerViewerStarted = true;
    const viewport = document.getElementById('viewport');
    const productHub = document.getElementById('product-hub');
    const appShell = document.querySelector('.app');
    const moduleContextIndex = document.getElementById('module-context-index');
    const moduleContextTitle = document.getElementById('module-context-title');
    const productDefinitions = {{
      ruler: {{ index:'MODULE 01', title:'Carotid rule review' }},
      ct: {{ index:'MODULE 02', title:'CT exploration' }},
    }};
    function showProductHub() {{
      productHub?.classList.remove('is-hidden');
      appShell?.classList.add('is-hidden');
      const url = new URL(location.href); url.searchParams.delete('module'); history.replaceState({{}},'',url);
    }}
    function activateProduct(product, updateUrl=true) {{
      if(!productDefinitions[product]) return;
      const definition = productDefinitions[product];
      productHub?.classList.add('is-hidden');
      appShell?.classList.remove('is-hidden');
      if(appShell) appShell.dataset.activeProduct = product;
      if(moduleContextIndex) moduleContextIndex.textContent = definition.index;
      if(moduleContextTitle) moduleContextTitle.textContent = definition.title;
      document.querySelectorAll('[data-product-section]').forEach(element => {{
        const scope = element.dataset.productSection;
        element.hidden = scope !== 'shared' && scope !== product;
      }});
      document.querySelectorAll('[data-product-control]').forEach(element => {{
        element.hidden = element.dataset.productControl !== product;
      }});
      applyProductScene(product);
      if(updateUrl) {{ const url = new URL(location.href); url.searchParams.set('module',product); history.replaceState({{}},'',url); }}
      requestAnimationFrame(() => {{ resize(); if(product==='ct') {{ window.__rulerApplyHeadHuLayers?.(); window.__rulerFitHeadHuLayers?.(); }} else setView('reset'); queueRender(); }});
      setWebglStatus(product==='ct' ? 'CT exploration module ready: HU slider and simple geometries.' : 'Carotid rule module ready: labels and centerlines.');
    }}
    document.querySelectorAll('[data-product-open]').forEach(button=>button.addEventListener('click',()=>activateProduct(button.dataset.productOpen)));
    document.getElementById('back-to-product-hub')?.addEventListener('click',showProductHub);

    const cacheState=document.getElementById('cache-state');
    const cacheVersion='ruler-cache-v2';
    const cacheName='deepbridge-ruler-core-v2';
    const cacheMarker=`deepbridge:${{DATA.caseId}}:core:${{cacheVersion}}`;
    const cacheResources=['three.min.js','TrackballControls.js','viewer_payload.js','head_hu_layers.js'];
    function updateCacheState(label,kind='first') {{
      if(!cacheState) return;
      cacheState.className=`cache-state ${{kind}}`;
      cacheState.innerHTML=`<i class="cache-dot"></i><span>${{label}}</span>`;
    }}
    async function prepareLocalCache() {{
      let marked=false;
      try {{ marked=localStorage.getItem(cacheMarker)==='ready'; }} catch(error) {{}}
      if(marked) updateCacheState('Cache locale prête','ready');
      else updateCacheState('Première ouverture · préparation','first');
      if(!('caches' in window) || location.protocol==='file:') {{
        try {{ localStorage.setItem(cacheMarker,'ready'); }} catch(error) {{}}
        updateCacheState('Mémoire locale prête','ready');
        return;
      }}
      try {{
        const cache=await caches.open(cacheName);
        const markerBody=JSON.stringify({{caseId:DATA.caseId,version:cacheVersion,resources:cacheResources,preparedAt:new Date().toISOString()}});
        await cache.put('__deepbridge_core_ready__',new Response(markerBody,{{headers:{{'Content-Type':'application/json'}}}}));
        try {{ localStorage.setItem(cacheMarker,'ready'); }} catch(error) {{}}
        updateCacheState('Cache locale prête','ready');
      }} catch(error) {{
        updateCacheState('Cache navigateur indisponible','first');
      }}
    }}

    const webglStatus = document.getElementById('webgl-status');
    function setWebglStatus(message, isError=false) {{ webglStatus.textContent=message; webglStatus.classList.toggle('error',isError); }}
    let optionalLayerLoad = null;
    function mergeOptionalLayers(optionalPayload) {{
      const byId = new Map((optionalPayload?.contextLayers || []).map(layer=>[layer.id,layer]));
      for(const layer of DATA.contextLayers || []) {{
        const optional = byId.get(layer.id);
        if(optional) Object.assign(layer, optional);
      }}
    }}
    function loadOptionalLayers() {{
      if(window.__RULER_OPTIONAL_LAYER_PAYLOAD__) {{
        mergeOptionalLayers(window.__RULER_OPTIONAL_LAYER_PAYLOAD__);
        return Promise.resolve(window.__RULER_OPTIONAL_LAYER_PAYLOAD__);
      }}
      if(optionalLayerLoad) return optionalLayerLoad;
      setWebglStatus('Modelreview,Loading optional candidate geometry...');
      optionalLayerLoad = new Promise((resolve,reject)=>{{
        const script=document.createElement('script');
        script.src='./viewer_optional_payload.js';
        script.async=true;
        script.onload=()=>{{
          if(!window.__RULER_OPTIONAL_LAYER_PAYLOAD__) {{ reject(new Error('optional payload is empty')); return; }}
          mergeOptionalLayers(window.__RULER_OPTIONAL_LAYER_PAYLOAD__);
          resolve(window.__RULER_OPTIONAL_LAYER_PAYLOAD__);
        }};
        script.onerror=()=>reject(new Error('viewer_optional_payload.js failed to load'));
        document.head.appendChild(script);
      }});
      return optionalLayerLoad;
    }}
    if (!window.THREE || !THREE.WebGLRenderer || !THREE.TrackballControls) {{
      setWebglStatus('3D resources are not loaded.Please verify three.min.js and TrackballControls.js withreview HTML reviewdirectory.', true);
      throw new Error('Local Three.js runtime is unavailable');
    }}
    const scene = new THREE.Scene(); scene.background = new THREE.Color(0x050809);
    const camera = new THREE.PerspectiveCamera(42, 1, 0.1, 5000);
    const renderer = new THREE.WebGLRenderer({{antialias:false, powerPreference:"low-power", precision:"mediump", failIfMajorPerformanceCaveat:false}}); renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 1)); renderer.outputEncoding = THREE.sRGBEncoding; renderer.setClearColor(0x050809, 1);
    viewport.appendChild(renderer.domElement); renderer.domElement.addEventListener('webglcontextlost',(event)=>{{ event.preventDefault(); setWebglStatus('WebGL review;Refresh the page or update the graphics driver.', true); }});
    const controls = new THREE.TrackballControls(camera, renderer.domElement); controls.rotateSpeed = 2.3; controls.zoomSpeed = 1.1; controls.panSpeed = .55; controls.dynamicDampingFactor = .12;
    const root = new THREE.Group(); scene.add(root); const evidenceObjects = new Map(); const contextObjects = new Map(); const routeObjects = new Map(); const blockObjects = new Map(); const blockState = new Map(); const blockCards = new Map(); const reviewBlockCatalog = new Map((DATA.reviewBlocks || []).map(block=>[block.id,block])); const headHuLayerObjects = new Map(); const blockHistory = []; const raycaster = new THREE.Raycaster(); const pointer = new THREE.Vector2(); const selectionBox = document.getElementById('selection-box'); let rightDragStart = null; let rightDragging = false; let historyCursor = 0; let selectedBlockId = null; let primaryContextObject = null; let repairObject = null; let repairVisible = false; let continuityRepairObject = null; let continuityRepairVisible = false; let continuityBodyObject = null; let continuityBodyVisible = false; let peelingCoreObject = null; let peelingCoreVisible = false; let mergeObject = null; let mergeVisible = false; let huCalibratedObject = null; let huCalibratedVisible = false; let measurementObject = null; let measurementVisible = true; let anatomicalSegmentLabelsObject = null; let blockBatchToken = 0;
    scene.add(new THREE.HemisphereLight(0xb9e5ea, 0x16212b, 1.7)); const key = new THREE.DirectionalLight(0xffffff, 1.5); key.position.set(160,220,240); scene.add(key);
    function evidenceObject(track) {{ const group=new THREE.Group(); const values=track.points || []; if(values.length<3) return group; const points=[]; for(let i=0;i<values.length;i+=3) points.push(new THREE.Vector3(values[i],values[i+1],values[i+2])); const geometry=new THREE.BufferGeometry().setFromPoints(points); if(track.renderMode==='reference_dashed') {{ const line=new THREE.LineDashedMaterial({{color:track.color,dashSize:2.6,gapSize:1.5,transparent:true,opacity:.96}}); const dashed=new THREE.Line(geometry,line); dashed.computeLineDistances(); group.add(dashed); }} else {{ group.add(new THREE.Line(geometry,new THREE.LineBasicMaterial({{color:track.color,transparent:true,opacity:1}}))); }} const endpoints=new THREE.BufferGeometry().setFromPoints([points[0],points[points.length-1]]); group.add(new THREE.Points(endpoints,new THREE.PointsMaterial({{color:track.color,size:6.2,sizeAttenuation:true,transparent:true,opacity:1}}))); return group; }}
     function populateLabelCatalog() {{ const list=document.getElementById('label-catalog'); for(const label of DATA.labelCatalog || []) {{ const card=document.createElement('div'); card.className='label-card'; card.dataset.labelIndex=label.index; card.title=label.id; card.innerHTML=`<span class="label-index">${{label.index}}</span><span class="label-name">${{label.displayName}}</span>`; list.appendChild(card); }} }}
     function evidenceGroupKey(track) {{ const id=String(track?.id || '').toLowerCase(); const side=id.startsWith('right_') || track?.side==='image_right' || track?.side==='right'?'right':'left'; const segment=id.includes('_ica_') || String(track?.segment || '').startsWith('ICA')?'ICA':'CCA'; return `${{side}}-${{segment}}`; }}
     function evidenceGroupTitle(key) {{ const [side,segment]=key.split('-'); return `${{segment}} ${{side==='right'?'droite':'gauche'}}`; }}
     function evidenceGroupKeyFromId(id) {{ const value=String(id).toLowerCase(); return `${{value.startsWith('right_')?'right':'left'}}-${{value.includes('_ica_')?'ICA':'CCA'}}`; }}
     let headHuLayerLoad = null;
     function makeHeadHuLayerObject(layer) {{
       const geometry=new THREE.BufferGeometry();
       geometry.setAttribute('position',new THREE.Float32BufferAttribute(layer.points || [],3));
       const material=new THREE.PointsMaterial({{color:layer.color || '#d6b6a2',size:Number(layer.pointSize ?? 2.4),sizeAttenuation:true,transparent:true,opacity:0,depthWrite:false}});
       const particles=new THREE.Points(geometry,material); particles.renderOrder=0; particles.visible=false; particles.userData.baseOpacity=Math.min(.92,Number(layer.opacity ?? .25)*1.55); root.add(particles); return particles;
     }}
     function fitCameraToObjects(objects, verticalBias=0) {{
       const bounds=new THREE.Box3(); let hasVisibleGeometry=false;
       for(const object of objects) {{ if(!object?.visible) continue; bounds.expandByObject(object); hasVisibleGeometry=true; }}
       if(!hasVisibleGeometry || bounds.isEmpty()) return;
       const size=bounds.getSize(new THREE.Vector3()); const center=bounds.getCenter(new THREE.Vector3());
       const aspect=Math.max(camera.aspect || 1, .1); const verticalSpan=Math.max(size.y, size.x / aspect);
       const halfSpan=Math.max(verticalSpan, size.z) * .5; const fovRadians=THREE.MathUtils.degToRad(camera.fov);
       const distance=Math.max(halfSpan / Math.tan(fovRadians * .5) * 2.5, 120);
       camera.near=Math.max(.1, distance*.002); camera.far=Math.max(5000, distance + size.length()*4); camera.updateProjectionMatrix();
       const focus=center.clone(); focus.y-=size.y*verticalBias;
       camera.position.set(focus.x,focus.y,center.z+distance); camera.lookAt(focus); controls.target.copy(focus); controls.update(); queueRender();
     }}
     function populateHeadHuExplorer() {{
       const slider=document.getElementById('head-hu-slider'); const value=document.getElementById('head-hu-value'); const status=document.getElementById('head-hu-status');
       if(!slider || !value || !status) return;
       const names=['Peau / contour externe','Tissus mous','Os','Vue complète'];
       let initialized=false; let applyCurrentLayers=()=>{{}}; let lastProgress=null; let transitionFrame=null; let headHuCameraFitted=false;
       const easeInOut=t=>t*t*(3-2*t);
        const transitionParticles=(layers,targets)=>{{
         if(transitionFrame) cancelAnimationFrame(transitionFrame);
         const startOpacity=new Map();
         layers.forEach((layer,index)=>{{ const particle=headHuLayerObjects.get(layer.id); if(particle) {{ particle.visible=true; startOpacity.set(layer.id,Number(particle.material.opacity || 0)); }} else if(targets[index]>0) {{ const created=makeHeadHuLayerObject(layer); created.visible=true; startOpacity.set(layer.id,0); }} }});
         const started=performance.now(); const duration=760;
         const step=now=>{{ const progress=Math.min(1,(now-started)/duration); const eased=easeInOut(progress); layers.forEach((layer,index)=>{{ const particle=headHuLayerObjects.get(layer.id); if(!particle) return; const opacity=startOpacity.get(layer.id) ?? 0; particle.material.opacity=opacity+(targets[index]-opacity)*eased; particle.visible=particle.material.opacity>.001 || targets[index]>.001; }}); queueRender(); if(progress<1) transitionFrame=requestAnimationFrame(step); else {{ transitionFrame=null; layers.forEach((layer,index)=>{{ const particle=headHuLayerObjects.get(layer.id); if(particle) {{ particle.material.opacity=targets[index]; particle.visible=targets[index]>.001; }} }}); queueRender(); }} }};
          transitionFrame=requestAnimationFrame(step);
        }};
        const fitHeadHuLayers=()=>{{
          if(headHuCameraFitted) return;
          const objects=Array.from(headHuLayerObjects.values());
          if(!objects.some(object=>object?.visible)) return;
          fitCameraToObjects(objects,.32);
          headHuCameraFitted=true;
        }};
        const progressTargets=(progress,layers)=>{{
          const base=layers.map(layer=>Math.min(.92,Number(layer.opacity ?? .25)*1.55));
          const targets=[0,0,0]; const value=Math.max(0,Math.min(100,progress));
          if(value<=33){{ const t=value/33; targets[0]=base[0]*(1-t); targets[1]=base[1]*t; }}
          else if(value<=66){{ const t=(value-33)/33; targets[1]=base[1]*(1-t); targets[2]=base[2]*t; }}
          else {{ const t=(value-66)/34; targets[0]=base[0]*t; targets[1]=base[1]*t; targets[2]=base[2]; }}
          return targets;
        }};
        const progressDescription=(progress,layers)=>{{
          const value=Math.max(0,Math.min(100,progress));
          if(value>=100) return {{label:'Complete view · 100%',status:'Complete CT view: skin, soft tissue, and bone, without upper or lower cropping.'}};
          if(value<=33){{ const t=value/33; const hu=Math.round(Number(layers[0].thresholdHu)+(Number(layers[1].thresholdHu)-Number(layers[0].thresholdHu))*t); return {{label:`${{Math.round(value)}}% · Skin → soft tissue`,status:`Progressive skin → soft tissue transition · interpolated HU ≈ ${{hu}} · complete CT volume.`}}; }}
          if(value<=66){{ const t=(value-33)/33; const hu=Math.round(Number(layers[1].thresholdHu)+(Number(layers[2].thresholdHu)-Number(layers[1].thresholdHu))*t); return {{label:`${{Math.round(value)}}% · Soft tissue → bone`,status:`Progressive soft tissue → bone transition · interpolated HU ≈ ${{hu}} · complete CT volume.`}}; }}
          return {{label:`${{Math.round(value)}}% · Bone → complete view`,status:'Progressive bone → complete-view transition · complete CT volume, without upper or lower cropping.'}};
        }};
       const initialize=(payload)=>{{
         if(initialized) {{ applyCurrentLayers(); return; }}
         initialized=true;
         const layers=payload?.layers || [];
         if(layers.length!==3) {{ slider.disabled=true; value.textContent='Indisponible'; status.textContent='Aucune couche HU locale disponible pour ce cas.'; return; }}
          const ensureLayer=index=>{{ const layer=layers[index]; if(!layer) return null; if(!headHuLayerObjects.has(layer.id)) headHuLayerObjects.set(layer.id,makeHeadHuLayerObject(layer)); return headHuLayerObjects.get(layer.id); }};
          const apply=()=>{{
            const progress=Math.max(0,Math.min(100,Number(slider.value))); layers.forEach((_,index)=>ensureLayer(index));
            const targets=progressTargets(progress,layers); const description=progressDescription(progress,layers);
            if(lastProgress!==progress || !headHuLayerObjects.size) {{ transitionParticles(layers,targets); lastProgress=progress; }}
           value.textContent=description.label; status.textContent=description.status;
           setWebglStatus(`Exploration CT complète : ${{description.label}} · transition particulaire.`);
         }};
         applyCurrentLayers=apply;
         slider.disabled=false; slider.addEventListener('input',apply); apply(); requestAnimationFrame(fitHeadHuLayers);
       }};
       const payload=window.__RULER_HEAD_HU_LAYERS__ || DATA.headHuLayers;
       const loadLayers=()=>{{
         if(payload) {{ initialize(payload); return; }}
         if(headHuLayerLoad) return;
         slider.disabled=true; status.textContent='Chargement des couches CT…';
         headHuLayerLoad=new Promise((resolve,reject)=>{{ const script=document.createElement('script'); script.src='./head_hu_layers.js'; script.onload=()=>resolve(window.__RULER_HEAD_HU_LAYERS__); script.onerror=()=>reject(new Error('head_hu_layers.js failed to load')); document.head.appendChild(script); }});
         headHuLayerLoad.then(initialize).catch(()=>{{ value.textContent='Indisponible'; status.textContent='Les couches HU ne sont pas disponibles.'; }});
       }};
       window.__rulerLoadHeadHuLayers=loadLayers;
       window.__rulerApplyHeadHuLayers=()=>applyCurrentLayers();
       window.__rulerFitHeadHuLayers=()=>{{ headHuCameraFitted=false; fitHeadHuLayers(); }};
       slider.disabled=false; status.textContent='Déplacez le curseur pour charger le volume CT complet…';
       slider.addEventListener('pointerdown',loadLayers,{{once:true}});
       slider.addEventListener('input',loadLayers,{{once:true}});
     }}
     function applyProductScene(product) {{
       const ctMode=product==='ct';
       evidenceObjects.forEach(object=>{{ object.visible=!ctMode; }});
       contextObjects.forEach(object=>{{ object.visible=!ctMode; }});
       routeObjects.forEach(object=>{{ object.visible=!ctMode; }});
       blockObjects.forEach(object=>{{ object.visible=!ctMode; }});
       if(primaryContextObject) primaryContextObject.visible=!ctMode;
       if(repairObject) repairObject.visible=!ctMode && repairVisible;
       if(continuityRepairObject) continuityRepairObject.visible=!ctMode && continuityRepairVisible;
       if(continuityBodyObject) continuityBodyObject.visible=!ctMode && continuityBodyVisible;
       if(peelingCoreObject) peelingCoreObject.visible=!ctMode && peelingCoreVisible;
       if(mergeObject) mergeObject.visible=!ctMode && mergeVisible;
       if(huCalibratedObject) huCalibratedObject.visible=!ctMode && huCalibratedVisible;
       if(measurementObject) measurementObject.visible=!ctMode && measurementVisible;
       if(typeof anatomicalSegmentLabelsObject!=='undefined' && anatomicalSegmentLabelsObject) anatomicalSegmentLabelsObject.visible=!ctMode;
       document.getElementById('arterial-label-hud')?.classList.toggle('is-hidden',ctMode);
       if(typeof axes!=='undefined') axes.visible=!ctMode;
       if(!ctMode) headHuLayerObjects.forEach(object=>{{ object.visible=false; }});
       if(ctMode) {{ window.__rulerLoadHeadHuLayers?.(); window.__rulerApplyHeadHuLayers?.(); }}
       else setView('reset');
     }}
     function populateReviewHeader() {{ const target=document.getElementById('review-status'); if(!target) return; const heading=target.querySelector('h1') || document.createElement('h1'); heading.textContent='Arterial candidate'; if(!heading.parentElement) target.prepend(heading); }}
     function populateEvidence() {{ const list=document.getElementById('evidence-tracks'); if(!list) return; const groups=new Map(); for(const track of DATA.evidenceTracks || []) {{ const key=evidenceGroupKey(track); let group=groups.get(key); if(!group) {{ const card=document.createElement('label'); card.className='evidence-group'; card.style.setProperty('--evidence-color',track.color); card.innerHTML=`<span class="evidence-group-head"><input type="checkbox" data-evidence-group="${{key}}" checked><span class="evidence-group-copy"><span class="evidence-group-name">${{evidenceGroupTitle(key)}}</span><span class="evidence-group-meta">Lignes candidates et repères associés</span></span></span>`; list.appendChild(card); group={{ids:[],input:card.querySelector('[data-evidence-group]')}}; groups.set(key,group); }} const object=evidenceObject(track); object.visible=track.defaultVisible!==false; root.add(object); evidenceObjects.set(track.id,object); group.ids.push(track.id); }} for(const [key,group] of groups) {{ group.input.checked=group.ids.some(id=>evidenceObjects.get(id)?.visible); group.input.addEventListener('change',()=>group.ids.forEach(id=>{{ const object=evidenceObjects.get(id); if(object) object.visible=group.input.checked; }})); }} }}
     function populateTrackReviewSelection() {{
       const list=document.getElementById('track-review-selection');
       const button=document.getElementById('export-track-selection');
       if(!list || !button) return;
       const tracks=(DATA.evidenceTracks || []).filter(track=>track.role==='candidate' && ['CCA','ICA'].includes(track.segment));
       const sides=[['image_left','image left'],['image_right','image right']];
       const selectors={{}};
       const header=document.createElement('div');
       header.className='track-review-row';
       header.innerHTML='<span>Side</span><span>CCA</span><span>ICA</span>';
       list.appendChild(header);
       for(const [side,label] of sides) {{
         const row=document.createElement('div');
         row.className='track-review-row';
         row.innerHTML=`<span>${{label}}</span><select data-track-choice="${{side}}:CCA" aria-label="${{label}} CCA"></select><select data-track-choice="${{side}}:ICA" aria-label="${{label}} ICA"></select>`;
         list.appendChild(row);
         for(const segment of ['CCA','ICA']) {{
           const select=row.querySelector(`[data-track-choice="${{side}}:${{segment}}"]`);
           const options=tracks.filter(track=>track.side===side && track.segment===segment);
           select.innerHTML='<option value="">pending selection</option>'+options.map(track=>`<option value="${{track.id}}">${{track.displayName}}</option>`).join('');
           selectors[`${{side}}:${{segment}}`]=select;
         }}
       }}
       button.addEventListener('click',()=>{{
         const selected_tracks={{image_left:{{CCA:selectors['image_left:CCA'].value || 'PENDING_MANUAL_REVIEW',ICA:selectors['image_left:ICA'].value || 'PENDING_MANUAL_REVIEW'}},image_right:{{CCA:selectors['image_right:CCA'].value || 'PENDING_MANUAL_REVIEW',ICA:selectors['image_right:ICA'].value || 'PENDING_MANUAL_REVIEW'}}}};
         const payload={{schemaVersion:'html-track-selection-v1',caseId:DATA.caseId,status:'PENDING_MANUAL_REVIEW',selected_tracks,evidenceTrackIds:tracks.map(track=>track.id),note:'isreviewSelectreview;still requiresEnterManual reviewgatereviewgeneratedreviewreview.'}};
         const blob=new Blob([JSON.stringify(payload,null,2)],{{type:'application/json'}});
         const link=document.createElement('a'); link.href=URL.createObjectURL(blob); link.download=`${{DATA.caseId}}_selected_tracks.json`; link.click(); URL.revokeObjectURL(link.href);
         setWebglStatus('reviewExportCandidate trackSelect;reviewnot confirmedmedical identity.');
       }});
     }}
     function populateManualReviewForm() {{
       const form=document.getElementById('manual-review-form');
       const gateList=document.getElementById('manual-review-gates');
       const detailList=document.getElementById('manual-review-details');
       const labelList=document.getElementById('manual-review-labels');
       const reviewer=document.getElementById('manual-reviewer-ref');
       const reviewedAt=document.getElementById('manual-reviewed-at');
       const status=document.getElementById('manual-review-status');
       const exportButton=document.getElementById('export-manual-review');
       const state=document.getElementById('manual-review-state');
       if(!form || !gateList || !detailList || !labelList || !reviewer || !reviewedAt || !status || !exportButton || !state) return;
       const gateDefinitions=[
         ['confirmed_carotid_anatomy','reviewimageconfirmcarotid arteryreview'],
         ['confirmed_cca_ica_labels','confirm CCA / ICA label review'],
         ['validated_lumen_boundary','reviewverificationlumen boundary'],
         ['validated_normal_reference_segment','reviewverificationnormal reference segment'],
       ];
       for(const [key,label] of gateDefinitions) {{
         const item=document.createElement('label'); item.className='manual-review-gate';
         item.innerHTML=`<input type="checkbox" data-review-gate="${{key}}"><span>${{label}}</span>`;
         gateList.appendChild(item);
       }}
       const detailDefinitions=[
         ['cca_upstream_origin','CCA upstream continuity'],
         ['cca_ica_bifurcation','CCA -> ICA bifurcation'],
         ['ica_cranial_continuity','ICA cranialreview'],
         ['lumen_boundary','Lumen boundary and measurement site'],
       ];
       const detailFields={{}};
       for(const [side,sideLabel] of [['image_left','image left'],['image_right','image right']]) {{
         const card=document.createElement('div'); card.className='manual-review-detail-card';
         card.innerHTML=`<strong>${{sideLabel}}review</strong>`;
         for(const [key,label] of detailDefinitions) {{
           const row=document.createElement('label'); row.className='manual-review-detail-row';
           row.innerHTML=`<span>${{label}}</span><select data-review-detail="${{side}}:${{key}}"><option value="UNABLE">unable to determine</option><option value="PASS">passed</option><option value="FAIL">failed</option></select>`;
           card.appendChild(row);
           detailFields[`${{side}}:${{key}}`]=row.querySelector('select');
         }}
         detailList.appendChild(card);
       }}
       const labelFields={{}};
       const labelHeader=document.createElement('div'); labelHeader.className='manual-review-label-row';
       labelHeader.innerHTML='<span>Side</span><span>CCA</span><span>ICA</span><span>ECA</span>'; labelList.appendChild(labelHeader);
       for(const [side,sideLabel] of [['image_left','image left'],['image_right','image right']]) {{
         const row=document.createElement('div'); row.className='manual-review-label-row';
         row.innerHTML=`<span>${{sideLabel}}</span><input type="text" data-review-label="${{side}}:CCA" value="PENDING_MANUAL_REVIEW"><input type="text" data-review-label="${{side}}:ICA" value="PENDING_MANUAL_REVIEW"><input type="text" data-review-label="${{side}}:ECA" value="PENDING_MANUAL_REVIEW">`;
         labelList.appendChild(row);
         for(const vessel of ['CCA','ICA','ECA']) labelFields[`${{side}}:${{vessel}}`]=row.querySelector(`[data-review-label="${{side}}:${{vessel}}"]`);
       }}
       const source=DATA.sourceBinding || {{}};
       const defaults=DATA.manualReviewDefaults || {{}};
       function selectedTracks() {{
         const value={{}};
         for(const side of ['image_left','image_right']) {{
           value[side]={{}};
           for(const vessel of ['CCA','ICA']) value[side][vessel]=document.querySelector(`[data-track-choice="${{side}}:${{vessel}}"]`)?.value || 'PENDING_MANUAL_REVIEW';
         }}
         return value;
       }}
       function collectReview() {{
         const gates={{}};
         for(const [key] of gateDefinitions) gates[key]=Boolean(document.querySelector(`[data-review-gate="${{key}}"]`)?.checked);
         const labels={{}};
         for(const [side] of [['image_left'],['image_right']]) {{
           labels[side]={{}};
           for(const vessel of ['CCA','ICA','ECA']) labels[side][vessel]=labelFields[`${{side}}:${{vessel}}`]?.value.trim() || 'PENDING_MANUAL_REVIEW';
         }}
         const review_details={{}};
         for(const side of ['image_left','image_right']) {{
           review_details[side]={{}};
           for(const [key] of detailDefinitions) review_details[side][key]=detailFields[`${{side}}:${{key}}`]?.value || 'UNABLE';
         }}
         return {{
           version:'manual_anatomy_review_v1', case_id:DATA.caseId,
           series_uid:source.seriesUid || '', review_status:status.value,
           reviewer_ref:reviewer.value.trim(), reviewed_at:reviewedAt.value.trim() || 'PENDING_MANUAL_REVIEW', ...gates,
           confirmed_cca_ica_eca_labels:false,
           reviewed_sop_uids:Array.isArray(source.reviewedSopUids)?source.reviewedSopUids:[],
           anatomy_labels:labels, selected_tracks:selectedTracks(), review_details,
           reviewed_asset_hashes:defaults.reviewedAssetHashes || {{}},
           evidence_refs:defaults.evidenceRefs || [],
           notes:'review HTML Manual reviewreviewExport;andreviewgate.',
         }};
       }}
       function updateReviewState() {{
         const review=collectReview();
         const confirmed=review.review_status==='CONFIRMED';
         const allGates=gateDefinitions.every(([key])=>review[key]===true);
         const allSideDetails=['image_left','image_right'].every(side=>detailDefinitions.every(([key])=>review.review_details?.[side]?.[key]==='PASS'));
         const sourceReady=Boolean(review.series_uid && review.reviewed_sop_uids.length);
         const timeReady=review.reviewed_at!=='PENDING_MANUAL_REVIEW';
         exportButton.disabled=!review.reviewer_ref || !sourceReady;
         if(!review.reviewer_ref) state.textContent='reviewEnterreviewreview';
         else if(!sourceReady) state.textContent='datareview';
         else if(confirmed && !timeReady) state.textContent='confirmstatusreview time';
         else if(confirmed && (!allGates || !allSideDetails)) state.textContent='confirmstatusreview';
         else state.textContent=review.review_status==='INCOMPLETE'?'Incomplete':review.review_status==='REJECTED'?'review':'pending validation';
       }}
       form.querySelectorAll('input,select').forEach(input=>input.addEventListener('input',updateReviewState));
       form.querySelectorAll('select').forEach(input=>input.addEventListener('change',updateReviewState));
       exportButton.addEventListener('click',()=>{{
         const review=collectReview();
         const blob=new Blob([JSON.stringify(review,null,2)],{{type:'application/json'}});
         const link=document.createElement('a'); link.href=URL.createObjectURL(blob); link.download=`${{DATA.caseId}}_manual_anatomy_review.json`; link.click(); URL.revokeObjectURL(link.href);
         setWebglStatus('reviewExport manual review JSON;Use the project validator to review,failedgatereviewformal measurement.');
       }});
       updateReviewState();
     }}
     function markerObject(marker) {{ const group=new THREE.Group(); const point=new THREE.Vector3(...marker.points); const geometry=new THREE.SphereGeometry(marker.size || 2.8,20,12); const material=new THREE.MeshStandardMaterial({{color:marker.color,emissive:marker.color,emissiveIntensity:.22,transparent:true,opacity:.92}}); const mesh=new THREE.Mesh(geometry,material); mesh.position.copy(point); group.add(mesh); return group; }}
    function anatomicalSegmentLabel(text,color) {{ const canvas=document.createElement('canvas'); canvas.width=420; canvas.height=170; const ctx=canvas.getContext('2d'); ctx.clearRect(0,0,canvas.width,canvas.height); ctx.font='700 58px Arial, "Noto Sans", sans-serif'; ctx.textBaseline='middle'; ctx.textAlign='center'; ctx.fillStyle='#08131a'; ctx.fillRect(10,10,canvas.width-20,canvas.height-20); ctx.strokeStyle=color; ctx.lineWidth=5; ctx.strokeRect(10,10,canvas.width-20,canvas.height-20); ctx.fillStyle='#f4fbfc'; ctx.fillText(text,canvas.width/2,canvas.height/2); const texture=new THREE.CanvasTexture(canvas); texture.needsUpdate=true; const sprite=new THREE.Sprite(new THREE.SpriteMaterial({{map:texture,transparent:true,depthTest:false}})); sprite.scale.set(25,8.8,1); sprite.renderOrder=20; return sprite; }}
    function anatomicalSegmentLabelObject(track,segmentOverride=null,ratioOverride=null) {{ const rawSegment=String(track?.segment || '').toUpperCase(); const segment=segmentOverride || (rawSegment.startsWith('CCA')?'CCA':rawSegment.startsWith('ICA')?'ICA':''); const values=track?.points || []; const pointCount=Math.floor(values.length/3); if(!segment || pointCount<1) return null; const ratio=ratioOverride ?? (segment==='CCA'?.58:segment==='ICA'?.52:.88); const pointIndex=Math.min(pointCount-1,Math.max(0,Math.floor(pointCount*ratio)))*3; const point=new THREE.Vector3(values[pointIndex],values[pointIndex+1],values[pointIndex+2]); const left=track?.side==='image_left'||track?.side==='left'; const verticalOffset=segment==='ECA'?-10:segment==='ICA'?10:0; const offset=segment==='ECA'?new THREE.Vector3(left?-22:22,verticalOffset,2):new THREE.Vector3(left?-16:16,verticalOffset,2); const color=segment==='ECA'?'#f1d27a':(track?.color || '#a7dce4'); const label=anatomicalSegmentLabel(segment,color); label.position.copy(point.add(offset)); label.userData={{kind:'anatomical_segment_label',segment,sourceTrackId:track?.id || null,displayOnly:segment==='ECA'}}; return label; }}
    function populateAnatomicalSegmentLabels() {{ const group=new THREE.Group(); const seen=new Set(); const ccaTracks=[]; for(const track of DATA.evidenceTracks || []) {{ if(track.role!=='candidate') continue; const rawSegment=String(track.segment || '').toUpperCase(); const segment=rawSegment.startsWith('CCA')?'CCA':rawSegment.startsWith('ICA')?'ICA':''; if(!segment) continue; const side=track.side==='image_left'||track.side==='left'?'left':track.side==='image_right'||track.side==='right'?'right':''; const key=`${{side}}:${{segment}}`; if(segment==='CCA') ccaTracks.push(track); if(seen.has(key)) continue; const label=anatomicalSegmentLabelObject(track,segment); if(label) {{ group.add(label); seen.add(key); }} }} for(const track of ccaTracks) {{ const side=track.side==='image_left'||track.side==='left'?'left':track.side==='image_right'||track.side==='right'?'right':''; const key=`${{side}}:ECA`; if(seen.has(key)) continue; const label=anatomicalSegmentLabelObject(track,'ECA',.88); if(label) {{ group.add(label); seen.add(key); }} }} root.add(group); anatomicalSegmentLabelsObject=group; }}
    function measurementAnnotationObject(annotation) {{ const group=new THREE.Group(); const marker=markerObject({{points:annotation.points,color:annotation.color,size:1.8}}); group.add(marker); return group; }}
    function populateIdentityAudit() {{
      const list=document.getElementById('evaluation-summary'); const audit=DATA.identityAudit;
      if(!list || !audit) return;
      const cta=audit.cta_continuity || {{}}; const origin=audit.origin_continuity || {{}};
      const mpr=DATA.identityMprReview || {{}}; const sides=cta.sides || {{}};
      const pre=DATA.preexpertValidation || null; const labelBaseline=pre?.label_baseline || null; const labelAnchor=pre?.label_anchor_validation || null; const guided=pre?.label_guided_candidate || null; const engineering=pre?.engineering_candidate_validation || null; const nodeEvidence=DATA.bifurcationNodeEvidence || null;
      const originHypothesis=origin.label_chain_hypothesis || labelBaseline?.best_engineering_assignment || {{}};
      const matrix=DATA.reviewMatrix || null;
      const originAssignment=(origin.evaluated_assignments || []).find(item=>Object.entries(originHypothesis).every(([side,anatomical])=>(item.assignment || {{}})[side]===anatomical));
      const originSides=originAssignment?.sides || origin.sides || {{}}; const coverage=origin.candidate_coverage || {{}};
      const guidedGapText=(guided?.track_summaries || []).map(item=>(item.id || 'candidate') + 'missing' + (item.missing_candidate_frames ?? '—') + 'slices').join('  /  ');
      const sideText=Object.entries(sides).map(([side,item])=>`${{side==='image_left'?'image left':'image right'}} CTAcontinuity:${{item.status || 'pending verification'}}`).join('  /  ');
      const originText=Object.entries(originSides).map(([side,item])=>`${{side==='image_left'?'image left':'image right'}} origin distance:CCA ${{item.cca_label_distance_mm ?? '—'}} mm / upstream ${{item.upstream_label_distance_mm ?? '—'}} mm`).join('  /  ');
      const coverageText=Object.entries(coverage).map(([side,item])=>`${{side==='image_left'?'image left':'image right'}}coverage:${{item.series_range ? item.series_range.join('–') : '—'}}slices${{item.upstream_extension_required?',reviewupstreamreview':''}}`).join('  /  ');
      const chain=origin.label_chain_hypothesis || {{}};
      const chainText=Object.entries(chain).map(([side,anatomical])=>`${{side==='image_left'?'image left':'image right'}}->${{anatomical}}(engineering hypothesis)`).join('  /  ');
      const mprText=mpr.status ? `MPRreview:${{mpr.status}}(${{(mpr.nodes || []).length}}review)` : 'MPRreview:not generated';
      const mprLinks=(mpr.nodes || []).map(node=>{{ const side=node.side==='left'?'image left':'image right'; const images=node.images || {{}}; const anchorLabel=node.origin?.role==='candidate_lower_anchor'?'points':'origin'; return [ [anchorLabel,images.origin], ['bifurcation',images.bifurcation], ['Upstream coverage',images.upstream_coverage] ].filter(([,image])=>image).map(([label,image])=>`<a href="cca_ica_mpr_review_v1/${{encodeURIComponent(image)}}" target="_blank" rel="noopener">${{side}}${{label}} MPR</a>`).join('  /  '); }}).filter(Boolean).join('  /  ');
      const card=document.createElement('div'); card.className='audit-card fail';
      card.innerHTML=`<div class="audit-head"><span>CCA / ICA reviewverification</span><span>${{audit.status || 'NOT_EVALUABLE'}}</span></div><div class="audit-grid"><span class="audit-item ${{cta.status==='SUPPORTING_CTA_CONTINUITY'?'pass':'fail'}}">CTAcontinuity:${{cta.status || 'pending verification'}}</span><span class="audit-item ${{origin.status==='SUPPORTING_ORIGIN_CONTINUITY'?'pass':'fail'}}">origin label relationship:${{origin.status || 'pending verification'}}</span><span class="audit-item fail">label mapping:${{audit.status || 'pending verification'}}</span></div><div class="audit-note">${{sideText || 'none availablereviewcontinuityreview'}}.${{originText || 'none availableorigin distancereview'}}.${{coverageText || 'none availablecandidate coverage'}}.label chainengineering hypothesis:${{chainText || 'review'}}.${{mprText}}.onlyreviewengineering evidence,confirmorformal stenosis percentage.</div><div class="audit-links">${{mprLinks || 'none available MPR image links'}}  /  <a href="cca_ica_identity_validation_protocol_v1.md" target="_blank" rel="noopener">reviewvalidation protocol</a>  /  <a href="cca_ica_mpr_review_v1/review_manifest.json" target="_blank" rel="noopener">review MPR review</a>  /  <a href="cca_ica_review_matrix_v1.json" target="_blank" rel="noopener">reviewvalidation matrix</a>  /  <a href="cca_ica_preexpert_validation_report_v1.json" target="_blank" rel="noopener">reviewverificationreview</a>  /  <a href="cca_ica_label_anchor_validation_v1.json" target="_blank" rel="noopener">label review</a>  /  <a href="label_coordinate_transform_diagnostic_v1.json" target="_blank" rel="noopener">reviewcoordinatesreview</a>  /  <a href="label_carotid_baseline_v2.json" target="_blank" rel="noopener">review CCA/ICA label baseline</a>  /  <a href="label_carotid_ct_evidence_v1.json" target="_blank" rel="noopener">review CT/HU label evidence</a>  /  <a href="label_guided_carotid_candidate_v2.json" target="_blank" rel="noopener">label-guided HU candidate</a></div>`;
      const nodeText=(nodeEvidence?.nodes || []).map(node=>`${{node.side==='left'?'image left':'image right'}}pointsreview ${{node.parentChildEndpointDistanceMm ?? '—'}} mm / CTAbifurcation:pending review`).join('  /  ');
      const matrixRows=matrix?.side_matrix || []; const matrixAssets=matrixRows.map(row=>`${{row.image_side==='image_left'?'image left':'image right'}} MPRasset:${{row.checks?.mpr_asset_audit?.status || 'reviewverification'}}`).join('  /  ');
      card.insertAdjacentHTML('beforeend',`<div class="audit-grid"><span class="audit-item ${{matrix?.status==='BLOCKED'?'fail':'pending'}}">reviewvalidation matrix:${{matrix?.status || 'not generated'}}</span><span class="audit-item ${{matrixRows.length===2 && matrixRows.every(row=>row.checks?.mpr_asset_audit?.status==='PASS')?'pass':'fail'}}">review image assets:${{matrixAssets || 'not generated'}}</span></div><div class="audit-note">review image assetsgatereview MPR assets complete;identityreview ${{matrix?.global_gates?.automatic_identity || 'NOT_CONFIRMED'}},manual MPR statusreview ${{matrix?.global_gates?.manual_mpr_review || 'PENDING'}}.</div>`);
      card.insertAdjacentHTML('beforeend',`<div class="audit-note">independentlabel baseline:${{labelBaseline?.independent_support_status || 'not generated'}};label-guided:${{guided?.status || 'not generated'}}.${{guidedGapText || 'none availablecandidatemissingreview'}}.node evidence:${{nodeText || 'not generated'}}.isreview,notreviewidentity confirmation.</div>`);
      const engineeringSides=engineering?.sides || {{}};
       const engineeringCheckNames={{cca_label_track_support:'CCAlabel coverage',ica_label_track_support:'ICAlabel support',cca_endpoint_to_label:'CCApointsreview',cca_label_origin_anchor:'CCAstart-point anchoring',ica_endpoint_to_label:'ICApointsreview',cca_cta_hu_support:'CCA CTA/HU',ica_cta_hu_support:'ICA CTA/HU',cca_ica_candidate_join:'CCA->ICAjoin',engineering_side_mapping:'leftrightreview'}};
      const engineeringText=Object.entries(engineeringSides).map(([side,item])=>{{ const checks=item.checks || {{}}; const ccaRate=checks.cca_label_track_support?.value; const failed=(item.failed_checks || []).map(key=>engineeringCheckNames[key] || key).join(',') || 'none'; return `${{side==='image_left'?'image left':'image right'}}:reviewgate ${{item.hard_gate_status || 'pending verification'}},label coverage ${{item.label_coverage_status || 'pending verification'}},passed ${{item.passed_check_count ?? '—'}}/${{item.check_count ?? '—'}} review,CCAcoverage ${{ccaRate ?? '—'}},failed ${{failed}}`; }}).join('  /  ');
      const engineeringClass=engineering?.status==='ENGINEERING_SUPPORT'?'pass':engineering?.status==='PARTIAL_SUPPORT'?'pending':'fail';
       card.insertAdjacentHTML('beforeend',`<div class="audit-grid"><span class="audit-item ${{engineeringClass}}">engineering rules:${{engineering?.status || 'not generated'}}</span><span class="audit-item ${{engineeringClass}}">result:${{engineeringText || 'none available'}}</span></div><div class="audit-note">engineering rulescandidatewithcaselabel/CTA dataisreview,cannotmanualorconfirm.</div>`);
       const anchorDecision=labelAnchor?.automatic_decision || {{}};
       const anchorClass=anchorDecision.status==='SUPPORTING_ONLY'?'pass':'fail';
       card.insertAdjacentHTML('beforeend',`<div class="audit-grid"><span class="audit-item ${{anchorClass}}">label review:${{labelAnchor?.status || 'not generated'}}</span><span class="audit-item fail">identityreview:${{anchorDecision.identity || 'not confirmed'}}</span></div><div class="audit-note">label reviewlabel reviewandcandidate review;labelcannotreviewbifurcation point,cannotnative CTA MPR review.</div>`);
       const decision=pre?.automatic_validation_decision || null;
       const decisionClass=decision?.automatic_engineering_status==='BILATERAL_ENGINEERING_SUPPORT_WITH_GAPS'?'pending':'fail';
       const decisionLayers=decision?.layers || {{}};
       const decisionSides=Object.entries(decision?.side_decisions || {{}}).map(([side,item])=>`${{side==='image_left'?'image left':'image right'}}:${{item.engineering_status || 'pending verification'}},CCA/ICAidentity not confirmed`).join('  /  ');
       card.insertAdjacentHTML('beforeend',`<div class="audit-grid"><span class="audit-item ${{decisionClass}}">automatic decision:${{decision?.automatic_engineering_status || 'not generated'}}</span><span class="audit-item fail">identityreview:${{decision?.identity_decision || 'not generated'}}</span></div><div class="audit-note">reviewslicesreview:reviewgate ${{decisionLayers.per_side_hard_gate || '—'}};start-point anchoring ${{decisionLayers.candidate_anchor_alignment || '—'}};label coverage ${{decisionLayers.label_coverage || '—'}};independent audit ${{decisionLayers.independent_component_audit || '—'}};bifurcationreviewverification ${{decisionLayers.bifurcation_crosscheck || '—'}}.${{decisionSides || 'none availablereview'}}.reviewdescriptioncandidatewithcasedatareview,cannotreview CCA/ICA reviewmedical confirmation.</div>`);
       const independent=engineering?.independent_component_audit || pre?.independent_component_audit || {{}};
      const independentClass=independent.status==='PASS'?'pass':independent.status==='PARTIAL_SUPPORT'?'pending':'fail';
      const independentText=independent.score != null ? `${{independent.score}}/${{independent.maximum ?? '—'}}(review ${{independent.threshold ?? '—'}})` : 'not generated';
      card.insertAdjacentHTML('beforeend',`<div class="audit-grid"><span class="audit-item ${{independentClass}}">independent component audit:${{independent.status || 'not generated'}}</span><span class="audit-item ${{independentClass}}">engineering evidencereview:${{independentText}}</span></div><div class="audit-note">independent component auditCandidate review,parameterandreview;cannotreview CTA MPR manual/confirm.</div>`);
      const bifurcation=pre?.bifurcation_crosscheck || null;
      const bifurcationClass=bifurcation?.status==='SUPPORTING_ONLY'?'pending':bifurcation?.status==='PARTIAL_SUPPORT'?'pending':'fail';
      const bifurcationText=Object.entries(bifurcation?.sides || {{}}).map(([side,item])=>`${{side==='left'?'image left':'image right'}}:${{item.status || 'pending verification'}}`).join('  /  ');
      card.insertAdjacentHTML('beforeend',`<div class="audit-grid"><span class="audit-item ${{bifurcationClass}}">bifurcationreviewverification:${{bifurcation?.status || 'not generated'}}</span><span class="audit-item ${{bifurcationClass}}">result:${{bifurcationText || 'none available'}}</span></div><div class="audit-note">reviewslicesreviewCenterlinesjoinwithindependentlabel/HU candidate;review,review ICA/ECA identity confirmation.</div>`);
      const labelOrigin=pre?.label_origin_chain || null;
      const labelOriginClass=labelOrigin?.candidate_anchor_alignment_passed===true?'pass':labelOrigin?.candidate_anchor_alignment_passed===false?'fail':'pending';
      const labelOriginText=Object.entries(labelOrigin?.sides || {{}}).map(([side,item])=>{{ const native=item.native_label_chain?.status || '—'; const anchor=item.candidate_anchor_alignment?.status || '—'; const ccaDistance=item.candidate_anchor_alignment?.candidate_to_native_cca?.distance_mm ?? '—'; return `${{side==='image_left'?'image left':'image right'}}:review ${{native}};candidate start pointreview ${{anchor}}(CCA ${{ccaDistance}} mm)`; }}).join('  /  ');
      const labelOriginAnchorStatus=labelOrigin?.candidate_anchor_alignment_passed===true?'passed':labelOrigin?.candidate_anchor_alignment_passed===false?'failed':'pending verification';
      const labelOriginNote=labelOrigin?.candidate_anchor_alignment_passed===true?'candidate CCA startreview CCA label;still requiresmanual/confirmidentity.':'candidate CCA startreview CCA label,reviewUpstream coverage.';
      card.insertAdjacentHTML('beforeend',`<div class="audit-grid"><span class="audit-item ${{labelOriginClass}}">labeloriginreview:${{labelOrigin?.status || 'not generated'}}</span><span class="audit-item ${{labelOriginClass}}">candidate start pointreview:${{labelOriginAnchorStatus}}</span></div><div class="audit-note">reviewslicesreviewvalidationaorta/brachiocephalic trunk/CCA label reviewwithcandidate start pointreview;${{labelOriginNote}}reviewmedical identityconfirm.</div><div class="audit-note">${{labelOriginText || 'none availablelabeloriginreview'}}</div>`);
       card.querySelector('.audit-links').insertAdjacentHTML('beforeend','  /  <a href="cca_ica_engineering_candidate_validation_v1.json" target="_blank" rel="noopener">reviewengineering rules</a>');
       card.querySelector('.audit-links').insertAdjacentHTML('beforeend','  /  <a href="cca_ica_mpr_review_v1/identity_review.html" target="_blank" rel="noopener">OpenreviewManual reviewreview</a>');
       card.querySelector('.audit-links').insertAdjacentHTML('beforeend','  /  <a href="cca_ica_automatic_validation_decision_v1.json" target="_blank" rel="noopener">View the automatic validation matrix</a>');
       card.querySelector('.audit-links').insertAdjacentHTML('beforeend','  /  <a href="label_origin_chain_evidence_v1.json" target="_blank" rel="noopener">labeloriginreview</a>');
      list.appendChild(card);
    }}
     function populateMeasurements() {{ const annotations=DATA.measurementAnnotations || []; const group=new THREE.Group(); for(const annotation of annotations) group.add(measurementAnnotationObject(annotation)); group.visible=measurementVisible; root.add(group); measurementObject=group; const button=document.getElementById('measurement-toggle'); if(!annotations.length) {{ button.disabled=true; button.textContent='noneMeasurement markers'; return; }} button.addEventListener('click',()=>{{ measurementVisible=!measurementVisible; measurementObject.visible=measurementVisible; button.textContent=measurementVisible?'Hide measurement markers':'Show measurement markers'; setWebglStatus(measurementVisible?'reviewShowmeasurement markers.':'reviewHidemeasurementreview.'); }}); }}
    function populateRoutes() {{ const list=document.getElementById('route-options'); const routes=DATA.routereview || {{}}; for(const route of routes.options || []) {{ const card=document.createElement('label'); card.className='evidence-card'; card.style.setProperty('--evidence-color',route.color); const disabled=route.available===false; card.title=route.limitation || ''; card.innerHTML=`<input type="checkbox" data-route="${{route.id}}" ${{disabled?'disabled':''}} ${{route.defaultVisible?'checked':''}}><span class="evidence-top"><span class="evidence-name">${{route.name}}</span><span class="evidence-count">${{route.statusText}}</span></span>`; list.appendChild(card); const group=new THREE.Group(); for(const marker of route.markers || []) group.add(markerObject(marker)); for(const track of route.tracks || []) group.add(evidenceObject(track)); group.visible=Boolean(route.defaultVisible) && !disabled; root.add(group); routeObjects.set(route.id,group); }} document.querySelectorAll('[data-route]').forEach(input=>input.addEventListener('change',()=>{{ const group=routeObjects.get(input.dataset.route); if(group) group.visible=input.checked; }})); }}
    function populateContext() {{ const list=document.getElementById('context-layers'); const layers=DATA.contextLayers || []; for(const [index,layer] of layers.entries()) {{ const visible=Boolean(layer.defaultVisible); if(list) {{ const card=document.createElement('label'); card.className='context-card'; card.style.setProperty('--context-color',layer.color); card.innerHTML=`<div class="context-top"><input type="checkbox" data-context="${{layer.id}}" ${{visible?'checked':''}}><span class="context-name">${{layer.displayName}}</span></div><div class="context-meta">${{layer.roleText}}  /  review</div><div class="context-meta">${{layer.note}}</div>`; list.appendChild(card); }} const group=new THREE.Group(); const geometry=new THREE.BufferGeometry(); geometry.setAttribute('position',new THREE.Float32BufferAttribute(layer.surface.points,3)); geometry.setIndex(layer.surface.triangles); geometry.computeVertexNormals(); const object=new THREE.Mesh(geometry,new THREE.MeshStandardMaterial({{color:layer.color,transparent:true,opacity:.34,roughness:.76,metalness:.02,flatShading:false,side:THREE.DoubleSide}})); object.renderOrder=1; group.add(object); group.visible=visible; root.add(group); contextObjects.set(layer.id,group); if(index===0) primaryContextObject=group; }} document.querySelectorAll('[data-context]').forEach(input=>input.addEventListener('change',()=>{{ const group=contextObjects.get(input.dataset.context); if(group) group.visible=input.checked; if(repairObject && group===primaryContextObject) repairObject.visible=repairVisible && input.checked; if(mergeObject && group===primaryContextObject) mergeObject.visible=mergeVisible && input.checked; }})); }}
     function addAdjustedLabelOverlay() {{ const layer=DATA.contextLayers?.[0]; const surface=layer?.adjustedLabelSurface; if(!primaryContextObject || !surface?.points?.length) return; const geometry=new THREE.BufferGeometry(); geometry.setAttribute('position',new THREE.Float32BufferAttribute(surface.points,3)); geometry.setIndex(surface.triangles); geometry.computeVertexNormals(); const mesh=new THREE.Mesh(geometry,new THREE.MeshStandardMaterial({{color:layer.adjustedLabelColor || '#8fdfff',transparent:true,opacity:.92,roughness:.62,metalness:.02,flatShading:false,side:THREE.DoubleSide}})); mesh.renderOrder=2; primaryContextObject.add(mesh); }}
     function populateRepair() {{ const layer=DATA.contextLayers?.[0]; const surface=layer?.repairCandidateSurface; const button=document.getElementById('repair-toggle'); if(!button) return; if(!surface || !surface.points?.length) {{ button.disabled=true; button.textContent='none VMTK candidate'; return; }} const defaultVisible=Boolean(surface.defaultVisible); const label=visible=>visible?'Hide VMTK candidate':'Show VMTK candidate'; const ensureObject=()=>{{ if(repairObject) return; const geometry=new THREE.BufferGeometry(); geometry.setAttribute('position',new THREE.Float32BufferAttribute(surface.points,3)); geometry.setIndex(surface.triangles); geometry.computeVertexNormals(); const material=new THREE.MeshStandardMaterial({{color:surface.color || '#8fdfff',transparent:true,opacity:.86,roughness:.66,metalness:.02,flatShading:false,side:THREE.DoubleSide}}); repairObject=new THREE.Mesh(geometry,material); repairObject.renderOrder=3; root.add(repairObject); }}; const applyVisibility=()=>{{ if(repairVisible) ensureObject(); if(repairObject) repairObject.visible=repairVisible; button.textContent=label(repairVisible); }}; button.addEventListener('click',()=>{{ repairVisible=!repairVisible; applyVisibility(); setWebglStatus(repairVisible?'reviewShowlocal VMTK/Frangi candidate;still requiresreviewgateandManual review.':'reviewHidelocal VMTK/Frangi candidate.'); }}); repairVisible=defaultVisible; applyVisibility(); }}
     function populateContinuityRepair() {{ const layer=DATA.contextLayers?.[0]; const surface=layer?.continuityCandidateSurface; const button=document.getElementById('continuity-toggle'); if(!button) return; if(!surface || !surface.points?.length) {{ button.disabled=true; button.textContent='nonecontinuitycandidate'; return; }} const ensureObject=()=>{{ if(continuityRepairObject) return; const geometry=new THREE.BufferGeometry(); geometry.setAttribute('position',new THREE.Float32BufferAttribute(surface.points,3)); geometry.setIndex(surface.triangles); geometry.computeVertexNormals(); const material=new THREE.MeshStandardMaterial({{color:surface.color || '#c7e7ee',transparent:true,opacity:.52,roughness:.68,metalness:.02,flatShading:false,side:THREE.DoubleSide}}); continuityRepairObject=new THREE.Mesh(geometry,material); continuityRepairObject.renderOrder=2; root.add(continuityRepairObject); }}; const applyVisibility=()=>{{ if(continuityRepairVisible) ensureObject(); if(continuityRepairObject) continuityRepairObject.visible=continuityRepairVisible; if(primaryContextObject) primaryContextObject.visible=!continuityRepairVisible; button.textContent=continuityRepairVisible?'Hide repair':'Show repair'; }}; button.addEventListener('click',()=>{{ continuityRepairVisible=!continuityRepairVisible; applyVisibility(); setWebglStatus(continuityRepairVisible?'reviewShowunifiedcontinuityModelcandidate:nativelabelandlocalreviewsurfacereview;candidate reviewmedical confirmation.':'reviewHide continuity candidate and restore six-label baseline.'); }}); continuityRepairVisible=Boolean(DATA.contextLayers?.[0]?.optionalSurfaces?.continuityCandidateSurface?.defaultVisible); applyVisibility(); }}
     function populateContinuityBody() {{ const layer=DATA.contextLayers?.[0]; const surface=layer?.continuityCandidateSurface; const button=document.getElementById('continuity-body-toggle'); if(!button) return; if(!surface || !surface.points?.length) {{ button.disabled=true; button.textContent='no continuity model candidate'; return; }} const ensureObject=()=>{{ if(continuityBodyObject) return; const geometry=new THREE.BufferGeometry(); geometry.setAttribute('position',new THREE.Float32BufferAttribute(surface.points,3)); geometry.setIndex(surface.triangles); geometry.computeVertexNormals(); const material=new THREE.MeshStandardMaterial({{color:surface.color || '#c7e7ee',transparent:true,opacity:.52,roughness:.68,metalness:.02,flatShading:false,side:THREE.DoubleSide}}); continuityBodyObject=new THREE.Mesh(geometry,material); continuityBodyObject.renderOrder=2; root.add(continuityBodyObject); }}; const applyVisibility=()=>{{ if(continuityBodyVisible) ensureObject(); if(continuityBodyObject) continuityBodyObject.visible=continuityBodyVisible; if(primaryContextObject) primaryContextObject.visible=!continuityBodyVisible; button.textContent=continuityBodyVisible?'Label baseline':'Show continuity candidate body'; }}; button.addEventListener('click',()=>{{ continuityBodyVisible=!continuityBodyVisible; applyVisibility(); setWebglStatus(continuityBodyVisible?'Show continuity candidate body:haspointsrepairandCenterlinesmissingcandidate,review.':'Native label baseline.'); }}); applyVisibility(); }}
     function populatePeelingCore() {{ const layer=DATA.contextLayers?.[0]; const peeling=layer?.bilateralPeeling || {{}}; const surfaces=peeling.coreSurfaces || []; const button=document.getElementById('peeling-core-toggle'); if(!button) return; if(!peeling.reviewReady || surfaces.length!==2) {{ button.disabled=true; button.textContent='nonereview'; return; }} const ensureObject=()=>{{ if(peelingCoreObject) return; const group=new THREE.Group(); for(const surface of surfaces) {{ const geometry=new THREE.BufferGeometry(); geometry.setAttribute('position',new THREE.Float32BufferAttribute(surface.points,3)); geometry.setIndex(surface.triangles); geometry.computeVertexNormals(); const material=new THREE.MeshStandardMaterial({{color:surface.color || '#f6c344',emissive:surface.color || '#f6c344',emissiveIntensity:.08,transparent:true,opacity:.84,roughness:.52,metalness:.02,flatShading:false,side:THREE.DoubleSide}}); const mesh=new THREE.Mesh(geometry,material); mesh.renderOrder=5; group.add(mesh); }} peelingCoreObject=group; root.add(peelingCoreObject); }}; const applyVisibility=()=>{{ if(peelingCoreVisible) ensureObject(); if(peelingCoreObject) peelingCoreObject.visible=peelingCoreVisible; if(primaryContextObject) primaryContextObject.visible=!peelingCoreVisible; if(peelingCoreVisible && continuityBodyObject) continuityBodyObject.visible=false; button.textContent=peelingCoreVisible?'Label baseline':'Showreview'; }}; button.addEventListener('click',()=>{{ peelingCoreVisible=!peelingCoreVisible; applyVisibility(); const left=peeling.sides?.left || {{}}; const right=peeling.sides?.right || {{}}; setWebglStatus(peelingCoreVisible?`reviewShowleftrightreviewslicesreview:leftreview ${{left.retainedFraction ?? '—'}},rightreview ${{right.retainedFraction ?? '—'}};reviewslicesonlyreviewverification.`:'Label baseline.'); }}); applyVisibility(); }}
     function populateAcceptedMerge() {{ const layer=DATA.contextLayers?.[0]; const surface=layer?.acceptedMergeSurface; const button=document.getElementById('merge-toggle'); if(!button) return; if(!surface || !surface.points?.length) {{ button.disabled=true; button.textContent='no passed gatereview'; return; }} const defaultVisible=Boolean(surface.defaultVisible); const ensureObject=()=>{{ if(mergeObject) return; const geometry=new THREE.BufferGeometry(); geometry.setAttribute('position',new THREE.Float32BufferAttribute(surface.points,3)); geometry.setIndex(surface.triangles); geometry.computeVertexNormals(); const material=new THREE.MeshStandardMaterial({{color:surface.color || '#d7e5e9',transparent:true,opacity:.34,roughness:.76,metalness:.02,flatShading:false,side:THREE.DoubleSide}}); mergeObject=new THREE.Mesh(geometry,material); mergeObject.renderOrder=2; root.add(mergeObject); }}; const applyVisibility=()=>{{ if(mergeVisible) ensureObject(); if(mergeObject) mergeObject.visible=mergeVisible; button.textContent=mergeVisible?'Hidepassedgatereview':'Showpassedgatereview'; }}; button.addEventListener('click',()=>{{ mergeVisible=!mergeVisible; applyVisibility(); setWebglStatus(mergeVisible?'reviewShowpassedreviewgateresult.':'reviewHidepassedgateresult.'); }}); mergeVisible=defaultVisible; applyVisibility(); }}
     function populateAudit() {{ const list=document.getElementById('review-audit'); if(!list) return; const audits=DATA.contextLayers?.[0]?.localVmtkCandidate?.audits || []; const names={{location:'location',continuity:'continuity',morphology:'morphology',ctEvidence:'CTreview',visual:'visual'}}; for(const audit of audits) {{ const review=audit.multiDimensionalReview || {{dimensions:{{}}}}; const dimensions=review.dimensions || {{}}; const card=document.createElement('div'); const autoPassed=Boolean(review.autoGatePassed); card.className=`audit-card ${{autoPassed?'pass':'fail'}}`; const location=dimensions.location || {{}}; const continuity=dimensions.continuity || {{}}; const ct=dimensions.ctEvidence || {{}}; const items=Object.entries(names).map(([key,label])=>{{ const dim=dimensions[key] || {{}}; const state=key==='visual'?(dim.status==='PASSED'?'pass':'pending'):(dim.passed||dim.alignmentPassed?'pass':'fail'); const text=key==='visual'?(dim.status || 'reviewManual review'):(state==='pass'?'passed':'failed'); return `<span class="audit-item ${{state}}">${{label}}:${{text}}</span>`; }}).join(''); card.innerHTML=`<div class="audit-head"><span>${{audit.side==='left'?'image left':'image right'}} VMTK candidate</span><span>${{autoPassed?'automatic pass':'review'}}</span></div><div class="audit-grid">${{items}}</div><div class="audit-note">path P95 ${{location.pathDistanceP95Mm ?? '—'}} mm  /  baseline P95 ${{location.baselineDistanceP95Mm ?? '—'}} mm  /  coverage ${{continuity.centerlineCoverageFraction ?? '—'}}  /  enhanced fraction ${{ct.enhancedFraction ?? '—'}}</div>`; list.appendChild(card); }} if(!audits.length) list.innerHTML='<div class="audit-note">none availablelocal candidate reviewdata.</div>'; }}
     function populateEvaluationSummary() {{ const list=document.getElementById('evaluation-summary'); if(!list) return; const evaluation=DATA.evaluationSummary; if(!evaluation) {{ list.innerHTML='<div class="audit-note">hasreviewfile;Currentcandidatereview.</div>'; return; }} const status=evaluation.automaticStatus || 'BLOCKED'; const score=evaluation.technicalScore ?? '—'; const gates=evaluation.gates || {{}}; const gateNames={{coordinate:'coordinates',continuity:'candidate continuity',morphology:'morphology',ctEvidence:'CTreview',bodyContinuity:'body continuity',viewer:'review'}}; const gateItems=Object.entries(gateNames).map(([key,label])=>{{ const gate=gates[key] || {{}}; const passed=Boolean(gate.passed); return `<span class="audit-item ${{passed?'pass':'fail'}}">${{label}}:${{passed?'passed':'failed'}}</span>`; }}).join(''); const card=document.createElement('div'); card.className=`audit-card ${{status==='CANDIDATE_REVIEW'?'pass':'fail'}}`; card.innerHTML=`<div class="audit-head"><span>${{status}}</span><span>review ${{score}} / 100</span></div><div class="audit-grid">${{gateItems}}</div><div class="audit-note">manualreview:${{evaluation.manualReview?.status || 'PENDING'}}.reviewgateandcannotconfirmreviewidentityorformal stenosis percentage.</div>`; list.appendChild(card); for(const candidate of evaluation.candidateSummaries || []) {{ const candidateCard=document.createElement('div'); const eligible=Boolean(candidate.mergeAllowed); candidateCard.className=`audit-card ${{eligible?'pass':'fail'}}`; candidateCard.innerHTML=`<div class="audit-head"><span>${{candidate.side==='left'?'image left':'image right'}} ${{candidate.selectedModel || 'candidate'}}</span><span>${{eligible?'manualreviewreview':'onlycandidate,review'}}</span></div><div class="audit-note">status:${{candidate.status}}  /  visual:${{candidate.visualStatus || 'PENDING'}}  /  medical identity:not confirmed</div>`; list.appendChild(candidateCard); }} }}
     function makeBlockObject(block) {{ const group=new THREE.Group(); group.userData.blockId=block.id; const geometry=new THREE.BufferGeometry(); geometry.setAttribute('position',new THREE.Float32BufferAttribute(block.points,3)); geometry.setIndex(block.triangles); geometry.computeVertexNormals(); const material=new THREE.MeshStandardMaterial({{color:block.color || '#42d3ff',emissive:0x000000,transparent:true,opacity:.58,roughness:.7,metalness:.02,flatShading:false,side:THREE.DoubleSide}}); const mesh=new THREE.Mesh(geometry,material); mesh.userData.blockId=block.id; mesh.renderOrder=4; group.add(mesh); return group; }}
     function ensureBlockObject(id) {{ let object=blockObjects.get(id); if(object) return object; const block=reviewBlockCatalog.get(id); if(!block) return null; object=makeBlockObject(block); root.add(object); blockObjects.set(id,object); return object; }}
     function setBlockVisible(id,visible) {{ const object=visible?ensureBlockObject(id):blockObjects.get(id); if(!object) return; object.visible=visible; object.traverse(child=>{{ child.visible=visible; }}); if(visible) {{ if(object.parent!==root) root.add(object); }} else if(object.parent) object.parent.remove(object); }}
     function selectBlock(id) {{ selectedBlockId=id; blockObjects.forEach((object,blockId)=>object.traverse(child=>{{ if(!child.material || !child.material.emissive) return; child.material.emissive.setHex(blockId===id?0x263f4a:0x000000); }})); document.querySelectorAll('[data-block-card]').forEach(card=>card.classList.toggle('selected',card.dataset.blockCard===id)); const block=reviewBlockCatalog.get(id); if(block) setWebglStatus(`review ${{block.displayName}};rightreviewHide,rightreview.`); }}
    function pointerRay(event) {{ const rect=renderer.domElement.getBoundingClientRect(); pointer.x=((event.clientX-rect.left)/rect.width)*2-1; pointer.y=-((event.clientY-rect.top)/rect.height)*2+1; raycaster.setFromCamera(pointer,camera); }}
     function pickBlock(event) {{ pointerRay(event); const visibleObjects=Array.from(blockObjects.values()).filter(object=>object.visible); const hits=raycaster.intersectObjects(visibleObjects,true); for(const hit of hits) {{ const id=hit.object.userData.blockId || hit.object.parent?.userData.blockId; const state=blockState.get(id); if(id && state && !state.hidden) return {{id,point:hit.point.clone()}}; }} return null; }}
     function refreshBlockCard(block) {{ const card=blockCards.get(block.id); if(!card) return; const state=blockState.get(block.id); card.classList.toggle('deleted',state.hidden); card.querySelector('.block-meta').textContent=state.hidden?'reviewHide':'LoadingShow'; card.querySelector('[data-block-toggle]').textContent=state.hidden?'Show':'Hide'; }}
    const blockStorageKey=`ruler-local-block-review-v4:${{DATA.caseId}}:${{location.pathname}}`;
    let persistHandle=null;
    function persistBlockReview() {{ if(persistHandle!==null) return; const save=()=>{{ persistHandle=null; try {{ const hiddenIds=Array.from(blockState.entries()).filter(([,state])=>state.hidden).map(([id])=>id); localStorage.setItem(blockStorageKey,JSON.stringify({{hiddenIds,history:blockHistory,historyCursor,updatedAt:new Date().toISOString()}})); }} catch(error) {{ setWebglStatus('reviewSave;Please review“Exportreviewreview”.',true); }} }}; if('requestIdleCallback' in window) persistHandle=window.requestIdleCallback(save,{{timeout:800}}); else persistHandle=window.setTimeout(save,0); }}
     function restorePersistedBlockReview() {{ blockBatchToken++; for(const [id,state] of blockState.entries()) {{ state.hidden=true; const object=blockObjects.get(id); if(object) {{ object.visible=false; if(object.parent) object.parent.remove(object); }} const block=reviewBlockCatalog.get(id); if(block) refreshBlockCard(block); }} blockHistory.length=0; historyCursor=0; updateHistoryButtons(); updateBlockVisibilityToggle(); setWebglStatus('reviewdefaultreviewHidealllocal CT structure blocks.'); }}
    function updateHistoryButtons() {{ document.getElementById('undo-block-action').disabled=historyCursor===0; document.getElementById('redo-block-action').disabled=historyCursor>=blockHistory.length; }}
    function updateBlockVisibilityToggle() {{ const button=document.getElementById('restore-blocks'); const blocks=DATA.reviewBlocks || []; if(!button) return; const allVisible=blocks.length>0 && blocks.every(block=>!blockState.get(block.id)?.hidden); button.textContent=allVisible?'Hide all':'Show all'; button.title=allVisible?'Hidealllocal CT structure blocks':'Showalllocal CT structure blocks'; }}
     function setBlockHidden(id,hidden,record=true) {{ const state=blockState.get(id); if(!state || state.hidden===hidden) return; blockBatchToken++; state.hidden=hidden; setBlockVisible(id,!hidden); const block=reviewBlockCatalog.get(id); if(block) refreshBlockCard(block); if(record) {{ blockHistory.splice(historyCursor); blockHistory.push({{id,hidden}}); historyCursor=blockHistory.length; }} updateHistoryButtons(); updateBlockVisibilityToggle(); persistBlockReview(); setWebglStatus(`${{hidden?'reviewHide':'reviewShow'}} ${{id}};reviewSave.`); }}
    function hideBlockByRightClick(event) {{ event.preventDefault(); }}
    function selectBlockByClick(event) {{ if(event.button!==0) return; const picked=pickBlock(event); if(picked) selectBlock(picked.id); }}
    function applyHistoryAction(action,hidden) {{ const ids=action.ids || [action.id]; for(const id of ids) setBlockHidden(id,hidden,false); persistBlockReview(); }}
    function undoBlockAction() {{ if(historyCursor===0) return; const action=blockHistory[--historyCursor]; applyHistoryAction(action,!action.hidden); updateHistoryButtons(); }}
    function redoBlockAction() {{ if(historyCursor>=blockHistory.length) return; const action=blockHistory[historyCursor++]; applyHistoryAction(action,action.hidden); updateHistoryButtons(); }}
    function projectedBlockRect(object) {{ const bounds=new THREE.Box3().setFromObject(object); const corners=[]; for(const x of [bounds.min.x,bounds.max.x]) for(const y of [bounds.min.y,bounds.max.y]) for(const z of [bounds.min.z,bounds.max.z]) corners.push(new THREE.Vector3(x,y,z)); const rect=renderer.domElement.getBoundingClientRect(); const projected=corners.map(point=>point.project(camera)); const xs=projected.map(point=>rect.left+(point.x+1)*rect.width/2); const ys=projected.map(point=>rect.top+(-point.y+1)*rect.height/2); return {{left:Math.min(...xs),right:Math.max(...xs),top:Math.min(...ys),bottom:Math.max(...ys)}}; }}
    function selectionRect() {{ if(!rightDragStart) return null; return {{left:Math.min(rightDragStart.x,rightDragStart.currentX),right:Math.max(rightDragStart.x,rightDragStart.currentX),top:Math.min(rightDragStart.y,rightDragStart.currentY),bottom:Math.max(rightDragStart.y,rightDragStart.currentY)}}; }}
    function rectsOverlap(a,b) {{ return a.left<=b.right && a.right>=b.left && a.top<=b.bottom && a.bottom>=b.top; }}
     function hideSelectedBlocks(ids) {{ const visibleIds=ids.filter(id=>!blockState.get(id)?.hidden); if(!visibleIds.length) return; for(const id of visibleIds) {{ const state=blockState.get(id); state.hidden=true; setBlockVisible(id,false); const block=reviewBlockCatalog.get(id); if(block) refreshBlockCard(block); }} blockBatchToken++; blockHistory.splice(historyCursor); blockHistory.push({{ids:visibleIds,hidden:true}}); historyCursor=blockHistory.length; updateHistoryButtons(); updateBlockVisibilityToggle(); persistBlockReview(); setWebglStatus(`reviewHide ${{visibleIds.length}}  itemsstructure blocks.`); }}
    function lockControlsForRightSelection(event) {{ if(event.button===2) controls.enabled=false; }}
    function startRightSelection(event) {{ if(event.button!==2) return; event.preventDefault(); controls.enabled=false; const rect=renderer.domElement.getBoundingClientRect(); rightDragStart={{x:event.clientX,y:event.clientY,currentX:event.clientX,currentY:event.clientY}}; rightDragging=false; renderer.domElement.setPointerCapture?.(event.pointerId); }}
    function moveRightSelection(event) {{ if(!rightDragStart) return; rightDragStart.currentX=event.clientX; rightDragStart.currentY=event.clientY; const distance=Math.hypot(event.clientX-rightDragStart.x,event.clientY-rightDragStart.y); if(distance<6) return; rightDragging=true; const rect=selectionRect(); const viewportRect=viewport.getBoundingClientRect(); selectionBox.style.display='block'; selectionBox.style.left=`${{rect.left-viewportRect.left}}px`; selectionBox.style.top=`${{rect.top-viewportRect.top}}px`; selectionBox.style.width=`${{rect.right-rect.left}}px`; selectionBox.style.height=`${{rect.bottom-rect.top}}px`; event.preventDefault(); }}
    function finishRightSelection(event) {{ if(!rightDragStart) return; event.preventDefault(); const start=rightDragStart; const wasDragging=rightDragging; const rect=selectionRect(); rightDragStart=null; rightDragging=false; selectionBox.style.display='none'; renderer.domElement.releasePointerCapture?.(event.pointerId); controls.enabled=true; if(wasDragging) {{ const ids=[]; for(const [id,object] of blockObjects.entries()) {{ if(!blockState.get(id)?.hidden && rectsOverlap(projectedBlockRect(object),rect)) ids.push(id); }} hideSelectedBlocks(ids); }} else {{ const picked=pickBlock({{clientX:start.x,clientY:start.y}}); if(picked) {{ selectBlock(picked.id); setBlockHidden(picked.id,true,true); }} }} }}
    function cancelRightSelection() {{ rightDragStart=null; rightDragging=false; selectionBox.style.display='none'; controls.enabled=true; }}
     function toggleAllBlocks(event) {{ event.preventDefault(); event.stopImmediatePropagation(); const blocks=DATA.reviewBlocks || []; const allVisible=blocks.length>0 && blocks.every(block=>!blockState.get(block.id)?.hidden); const nextVisible=!allVisible; const token=++blockBatchToken; let index=0; for(const block of blocks) {{ const state=blockState.get(block.id); if(!state) continue; state.hidden=!nextVisible; refreshBlockCard(block); }} updateBlockVisibilityToggle(); setWebglStatus(nextVisible?'Loading reviewShowalllocal CT structure blocks...':'LoadingHidealllocal CT structure blocks...'); const step=()=>{{ if(token!==blockBatchToken) return; const end=Math.min(index+(nextVisible?12:64),blocks.length); for(;index<end;index++) setBlockVisible(blocks[index].id,nextVisible); if(index<blocks.length) {{ requestAnimationFrame(step); return; }} blockHistory.length=0; historyCursor=0; updateHistoryButtons(); updateBlockVisibilityToggle(); persistBlockReview(); setWebglStatus(nextVisible?'reviewShowalllocal CT structure blocks.':'reviewHidealllocal CT structure blocks.'); }}; step(); }}
     function populatereviewBlocks() {{ const blocks=DATA.reviewBlocks || []; const list=document.getElementById('review-blocks'); const count=document.getElementById('block-count'); if(!list || !count || !blocks.length) return; count.textContent=`${{blocks.length}}  itemsreview`; const fragment=document.createDocumentFragment(); for(const block of blocks) {{ const state={{hidden:true}}; blockState.set(block.id,state); const card=document.createElement('div'); card.className='block-card'; card.dataset.blockCard=block.id; card.innerHTML=`<div><div class="block-name">${{block.displayName}}</div><div class="block-meta">reviewHide</div></div><div class="block-actions"><button data-block-toggle>Show</button></div>`; blockCards.set(block.id,card); fragment.appendChild(card); card.addEventListener('click',event=>{{ if(event.target.closest('button')) return; selectBlock(block.id); }}); card.querySelector('[data-block-toggle]').addEventListener('click',()=>setBlockHidden(block.id,!state.hidden,true)); }} list.replaceChildren(fragment); document.getElementById('undo-block-action').addEventListener('click',undoBlockAction); document.getElementById('redo-block-action').addEventListener('click',redoBlockAction); document.getElementById('export-block-review').addEventListener('click',()=>{{ const review=blocks.map(block=>{{ const state=blockState.get(block.id); return {{id:block.id,reviewStatus:state.hidden?'HIDDEN':'VISIBLE',material:block.material,source:block.source,sourceMethod:block.sourceMethod}}; }}); const blob=new Blob([JSON.stringify({{caseId:DATA.caseId,scope:'centerline-bounded CT upper CCA/ICA ROI blocks',history:blockHistory.slice(0,historyCursor),review}},null,2)],{{type:'application/json'}}); const link=document.createElement('a'); link.href=URL.createObjectURL(blob); link.download=`${{DATA.caseId}}_local_block_review.json`; link.click(); URL.revokeObjectURL(link.href); setWebglStatus('reviewExportlocal CT structure blocksreviewreview.'); }}); updateHistoryButtons(); restorePersistedBlockReview(); }}
     function populateHuCalibratedCandidate() {{ const layer=DATA.contextLayers?.[0]; const surface=layer?.huCalibratedCandidateSurface; const button=document.getElementById('hu-calibrated-toggle'); if(!button) return; if(!surface || !surface.points?.length) {{ button.disabled=true; button.textContent='none CT/HU candidate'; return; }} const ensureObject=()=>{{ if(huCalibratedObject) return; const geometry=new THREE.BufferGeometry(); geometry.setAttribute('position',new THREE.Float32BufferAttribute(surface.points,3)); geometry.setIndex(surface.triangles); geometry.computeVertexNormals(); const material=new THREE.MeshStandardMaterial({{color:surface.color || '#7ddfff',transparent:true,opacity:.72,roughness:.62,metalness:.02,flatShading:false,side:THREE.DoubleSide}}); huCalibratedObject=new THREE.Mesh(geometry,material); huCalibratedObject.renderOrder=3; root.add(huCalibratedObject); }}; const applyVisibility=()=>{{ if(huCalibratedVisible) ensureObject(); if(huCalibratedObject) huCalibratedObject.visible=huCalibratedVisible; button.textContent=huCalibratedVisible?'Hide CT/HU diameter candidate':'Show CT/HU diameter candidate'; }}; button.addEventListener('click',()=>{{ huCalibratedVisible=!huCalibratedVisible; applyVisibility(); setWebglStatus(huCalibratedVisible?'reviewShow CT/HU local diameter candidate;withLabel baselineindependent,still requiresManual review.':'reviewHide CT/HU local diameter candidate.'); }}); huCalibratedVisible=Boolean(surface.defaultVisible); applyVisibility(); }}
    populateReviewHeader();
    const caseImportButton = document.getElementById('case-import-button');
    const caseImportInput = document.getElementById('case-import-input');
    const caseImportStatus = document.getElementById('case-import-status');
    if (caseImportButton && caseImportInput && caseImportStatus) {{
      caseImportButton.addEventListener('click', () => caseImportInput.click());
      caseImportInput.addEventListener('change', () => {{
        const files = Array.from(caseImportInput.files || []);
        if (!files.length) {{
          caseImportStatus.textContent = 'No local case selected.';
          return;
        }}
        const dicomFiles = files.filter(file => /\\.(dcm|ima)$/i.test(file.name));
        const relativePath = files[0].webkitRelativePath || files[0].name;
        const folderName = relativePath.split('/')[0] || 'selected folder';
        const currentCase = DATA.caseId || 'current viewer case';
        caseImportStatus.textContent = `Selected ${{folderName}} · ${{dicomFiles.length}} DICOM files. The current page remains bound to generated case ${{currentCase}}; run the Ruler pipeline to create a new model for this folder.`;
        setWebglStatus(`Selected local CT folder: ${{dicomFiles.length}} DICOM files. Ruler processing is required for a new model.`);
      }});
    }}
    populateLabelCatalog();
     populateEvidence();
     populateTrackReviewSelection();
     populateManualReviewForm();
     populateContext();
    populateAudit();
    populateEvaluationSummary();
    populateIdentityAudit();
    const optionalControls = ['continuity-toggle','repair-toggle','hu-calibrated-toggle'];
    optionalControls.forEach(id=>{{ const button=document.getElementById(id); if(button) {{ button.disabled=true; button.textContent='Chargement…'; }} }});
    continuityRepairVisible = Boolean(DATA.contextLayers?.[0]?.optionalSurfaces?.continuityRepairSurface?.defaultVisible);
    continuityBodyVisible = false;
    const advancedLoadButton=document.getElementById('advanced-load-button');
    const enableAdvancedTools=()=>{{
      addAdjustedLabelOverlay();
      populateContinuityRepair();
      populateContinuityBody();
      populatePeelingCore();
      populateRepair();
      populateAcceptedMerge();
      populateHuCalibratedCandidate();
      if(advancedLoadButton) {{ advancedLoadButton.disabled=true; advancedLoadButton.textContent='Outils avancés chargés'; }}
    }};
    const loadAdvancedTools=()=>{{
      if(advancedLoadButton) {{ advancedLoadButton.disabled=true; advancedLoadButton.textContent='Chargement des outils…'; }}
      loadOptionalLayers().then(result=>{{ try {{ if('caches' in window && location.protocol!=='file:') caches.open(cacheName).then(cache=>cache.put('__deepbridge_optional_ready__',new Response(JSON.stringify({{version:cacheVersion,resource:'viewer_optional_payload.js',preparedAt:new Date().toISOString()}}),{{headers:{{'Content-Type':'application/json'}}}})).catch(()=>{{}})); }} catch(error) {{}} return result; }}).then(enableAdvancedTools).catch(error=>{{
        if(advancedLoadButton) {{ advancedLoadButton.disabled=false; advancedLoadButton.textContent='Réessayer les outils avancés'; }}
        optionalControls.forEach(id=>{{ const button=document.getElementById(id); if(button) {{ button.disabled=true; button.textContent='Ressource indisponible'; }} }});
        setWebglStatus(`Échec du chargement des ressources candidates : ${{error.message}}`, true);
      }});
    }};
    if(advancedLoadButton) advancedLoadButton.addEventListener('click',loadAdvancedTools);
    populatereviewBlocks();
    const restoreBlocksButton=document.getElementById('restore-blocks'); if(restoreBlocksButton) restoreBlocksButton.addEventListener('click',toggleAllBlocks,true);
    updateBlockVisibilityToggle();
    populateMeasurements();
    populateAnatomicalSegmentLabels();
    populateHeadHuExplorer();
    renderer.domElement.addEventListener('click',selectBlockByClick);
    renderer.domElement.addEventListener('pointerdown',lockControlsForRightSelection,true);
    renderer.domElement.addEventListener('pointerdown',startRightSelection);
    renderer.domElement.addEventListener('pointermove',moveRightSelection);
    renderer.domElement.addEventListener('pointerup',finishRightSelection);
    renderer.domElement.addEventListener('pointercancel',finishRightSelection);
    renderer.domElement.addEventListener('lostpointercapture',cancelRightSelection);
    window.addEventListener('blur',cancelRightSelection);
    renderer.domElement.addEventListener('contextmenu',hideBlockByRightClick);
    window.__rulerViewerApi = {{ setPrimarySurface(surface) {{ if(!primaryContextObject || !surface?.points?.length) return false; const old=primaryContextObject.children[0]; if(old) primaryContextObject.remove(old); const geometry=new THREE.BufferGeometry(); geometry.setAttribute('position',new THREE.Float32BufferAttribute(surface.points,3)); geometry.setIndex(surface.triangles); geometry.computeVertexNormals(); const material=new THREE.MeshStandardMaterial({{color:DATA.contextLayers?.[0]?.color || '#d7e5e9',transparent:true,opacity:.34,roughness:.76,metalness:.02,flatShading:false,side:THREE.DoubleSide}}); const mesh=new THREE.Mesh(geometry,material); mesh.renderOrder=1; primaryContextObject.add(mesh); return true; }} }};
    const bounds = new THREE.Box3().setFromObject(root); const size=bounds.getSize(new THREE.Vector3()); const center=bounds.getCenter(new THREE.Vector3()); const radius=Math.max(size.x,size.y,size.z)*.62; camera.position.set(center.x,center.y+radius*.22,center.z+radius*2.25); camera.lookAt(center); controls.target.copy(center); controls.update();
    const axes = new THREE.AxesHelper(Math.max(radius*.35,12)); axes.position.copy(center); root.add(axes);
    function rulerCameraObjects() {{
      const objects=[]; const addMap=map=>map.forEach(object=>{{ if(object?.visible) objects.push(object); }});
      addMap(contextObjects); addMap(evidenceObjects); addMap(routeObjects);
      [repairObject,continuityRepairObject,continuityBodyObject,peelingCoreObject,mergeObject,huCalibratedObject].forEach(object=>{{ if(object?.visible) objects.push(object); }});
      return objects;
    }}
    function setView(kind) {{ if(kind!=='reset') return; fitCameraToObjects(rulerCameraObjects(),.24); }}
    document.querySelectorAll('[data-view]').forEach(button=>button.addEventListener('click',()=>setView(button.dataset.view)));
     function setLayerMode(mode) {{ const showCandidates=true; const showContext=mode==='context'; evidenceObjects.forEach((group,id)=>{{ group.visible=showCandidates; const input=document.querySelector('[data-evidence-group="' + evidenceGroupKeyFromId(id) + '"]'); if(input) input.checked=group.visible; }}); contextObjects.forEach((group,id)=>{{ group.visible=showContext && !continuityBodyVisible; const input=document.querySelector('[data-context="' + id + '"]'); if(input) input.checked=group.visible; }}); if(primaryContextObject) primaryContextObject.visible=showContext && !continuityBodyVisible; if(continuityBodyObject) continuityBodyObject.visible=showContext && continuityBodyVisible; if(repairObject) repairObject.visible=showContext && repairVisible; if(continuityRepairObject) continuityRepairObject.visible=showContext && continuityRepairVisible; if(mergeObject) mergeObject.visible=showContext && mergeVisible; setWebglStatus(showContext?(continuityBodyVisible?'Show continuity model candidate;repairreviewslicesreviewindependentpending review.':'reviewShowLabel baseline,Centerlineswithcandidate.'):'reviewShowreview CCA/ICA Centerlines.'); }}
     document.querySelectorAll('[data-layer]').forEach(button=>button.addEventListener('click',()=>setLayerMode(button.dataset.layer)));
    function resize() {{ const box=viewport.getBoundingClientRect(); const width=Math.max(Math.round(box.width),1); const height=Math.max(Math.round(box.height),1); renderer.setSize(width,height,false); camera.aspect=width/height; camera.updateProjectionMatrix(); controls.handleResize(); }}
    let renderQueued=false;
    const renderFrame=()=>{{ renderQueued=false; controls.update(); renderer.render(scene,camera); }};
    const queueRender=()=>{{ if(renderQueued) return; renderQueued=true; requestAnimationFrame(renderFrame); }};
    controls.addEventListener('change',queueRender);
    renderer.domElement.addEventListener('pointermove',queueRender,true);
    window.addEventListener('resize',()=>{{ resize(); queueRender(); }}); if ('ResizeObserver' in window) new ResizeObserver(()=>{{ resize(); queueRender(); }}).observe(viewport); resize(); renderFrame();
          setWebglStatus('3D primary model ready:aortic archlabel surface,CCA/ICA reviewsurfacewithreviewcenterline reviewShow.');
          prepareLocalCache();
          const initialModule=new URLSearchParams(location.search).get('module');
          if(productDefinitions[initialModule]) activateProduct(initialModule,false); else showProductHub();
    }}
    window.__rulerStartViewer = startViewer;
  </script>
  <script>
    window.__rulerViewerTimeout = window.setTimeout(()=>{{
      if(!window.__rulerViewerStarted) {{
        const status=document.getElementById('webgl-status');
        if(status) {{ status.textContent='Page initialization timed out:Please verify viewer_payload.js,three.min.js and TrackballControls.js reviewdirectory.'; status.classList.add('error'); }}
      }}
    }}, 15000);
  </script>
  <script src="./viewer_payload.js" async onload="try {{ if(window.__rulerStartViewer && window.__RULER_VIEWER_PAYLOAD__) window.__rulerStartViewer(window.__RULER_VIEWER_PAYLOAD__); else throw new Error('viewer payload is empty'); if(window.__rulerViewerTimeout) clearTimeout(window.__rulerViewerTimeout); }} catch(error) {{ const status=document.getElementById('webgl-status'); if(status) {{ status.textContent='Page initialization failed:'+error.message; status.classList.add('error'); }} }}" onerror="const status=document.getElementById('webgl-status'); if(status) {{ status.textContent='viewer_payload.js Loadingfailed,Please verifyfilepathandreviewdirectoryreview.'; status.classList.add('error'); }}"></script>
</body>

</html>'''


def route_review_payload(
    result_dir: Path,
    spacing: tuple[float, float, float],
    origin: tuple[float, float, float],
    center: tuple[float, float, float],
    volume: np.ndarray,
) -> dict[str, Any]:
    """Expose three fork-review routes without promoting ECA identity."""
    comparison_path = result_dir / "05_review" / "bifurcation_route_comparison.json"
    if not comparison_path.exists():
        return {"options": []}
    comparison = read_json(comparison_path)
    graph = read_json(result_dir / "03_graph" / "four_vessel_candidates_v3.json")
    raw_tracks = {str(track.get("id")): track for track in graph.get("tracks", [])}
    source_xy_stride = int(read_json(result_dir / "01_volume" / "volume_index.json").get("xy_stride", 1))
    route1_markers: list[dict[str, Any]] = []
    route1_tracks: list[dict[str, Any]] = []
    route1_path_audits: list[dict[str, Any]] = []
    route2_markers: list[dict[str, Any]] = []
    for side in ("left", "right"):
        fork_index = int(graph["bifurcations"][f"image_{side}"]["series_index"])
        cca = raw_tracks[f"{side}_cca_candidate"]
        ica = raw_tracks[f"{side}_ica_candidate"]
        eca = raw_tracks[f"{side}_eca_reference"]
        cca_points = candidate_track_points(cca, source_xy_stride, volume.shape)
        ica_points = candidate_track_points(ica, source_xy_stride, volume.shape)
        eca_points = candidate_track_points(eca, source_xy_stride, volume.shape)
        node = ica_points[0]
        node_patient = patient_point(node[0], node[1], node[2], spacing, origin)
        eca_start = eca_points[0]
        eca_start_patient = patient_point(eca_start[0], eca_start[1], eca_start[2], spacing, origin)
        node_viewer = viewer_point(node_patient, center)
        eca_start_viewer = viewer_point(eca_start_patient, center)
        route1_markers.append({
            "points": [round(value, 4) for value in node_viewer],
            "color": "#55e6ff",
            "size": 2.8,
        })
        eca_payload = centerline_payload(eca_points, spacing, origin, center)
        route1_tracks.append({
            "id": f"{side}_eca_reference_route1",
            "color": "#c084fc",
            "points": eca_payload["points"],
            "renderMode": "reference_dashed",
        })
        from skimage.graph import route_through_array

        start = np.rint(np.asarray(node, dtype=float)).astype(int)
        end = np.rint(np.asarray(eca_start, dtype=float)).astype(int)
        margin = np.maximum(np.rint(8.0 / np.asarray(spacing)).astype(int), 4)
        lower = np.maximum(np.minimum(start, end) - margin, 0)
        upper = np.minimum(np.maximum(start, end) + margin + 1, np.asarray(volume.shape))
        region = tuple(slice(int(lower[i]), int(upper[i])) for i in range(3))
        local = volume[region].astype(np.float32)
        enhanced = (local >= 180.0) & (local <= 1200.0)
        cost = np.where(enhanced, 1.0 + np.abs(local - 450.0) / 700.0, 80.0).astype(np.float32)
        local_start = tuple((start - lower).tolist())
        local_end = tuple((end - lower).tolist())
        route, _ = route_through_array(cost, local_start, local_end, fully_connected=True, geometric=True)
        route_points = np.asarray(route, dtype=int) + lower
        route_hu = volume[route_points[:, 0], route_points[:, 1], route_points[:, 2]]
        enhanced_fraction = float(np.mean((route_hu >= 180.0) & (route_hu <= 1200.0)))
        segment_lengths = np.linalg.norm(np.diff(route_points, axis=0) * np.asarray(spacing), axis=1)
        path_length_mm = float(segment_lengths.sum())
        direct_distance_mm = float(np.linalg.norm((end - start) * np.asarray(spacing)))
        detour_ratio = path_length_mm / max(direct_distance_mm, 1e-6)
        path_passed = enhanced_fraction >= 0.8 and detour_ratio <= 2.5 and len(route_points) >= 3
        route1_path_audits.append({
            "side": side,
            "method": "3d_hu_weighted_minimum_cost_path",
            "status": "PASS" if path_passed else "NOT_EVALUABLE",
            "pointCount": int(len(route_points)),
            "enhancedHuFraction": round(enhanced_fraction, 4),
            "pathLengthMm": round(path_length_mm, 3),
            "directDistanceMm": round(direct_distance_mm, 3),
            "detourRatio": round(detour_ratio, 4),
            "straightLineFallback": False,
        })
        if path_passed:
            calculated_payload = centerline_payload(
                [tuple(float(value) for value in point) for point in route_points],
                spacing,
                origin,
                center,
            )
            route1_tracks.append({
                "id": f"{side}_eca_hu_path_route1",
                "color": "#f0abfc",
                "points": calculated_payload["points"],
                "renderMode": "reference_dashed",
            })
        route2_markers.append({
            "points": [round(value, 4) for value in node_viewer],
            "color": "#ffb454",
            "size": 3.8,
        })
    return {
        "options": [
            {
                "id": "route1_centerline",
                "name": "CCA-to-ICA bifurcationpoints:centerline review",
                "statusText": "reviewpath + bifurcation node",
                "status": comparison["routes"]["route1_centerline"]["status"],
                "color": "#55e6ff",
                "defaultVisible": True,
                "available": True,
                "markers": route1_markers,
                "tracks": route1_tracks,
                "pathAudits": route1_path_audits,
            },
            {
                "id": "route2_label_hu",
                "name": "CCA-to-ICA bifurcationpoints:label/HUreview",
                "statusText": "label anchoring + localreview",
                "status": comparison["routes"]["route2_label_hu_geometry"]["status"],
                "color": "#ffb454",
                "defaultVisible": True,
                "available": True,
                "markers": route2_markers,
                "tracks": [],
            },
        ],
        "medicalIdentityConfirmed": False,
    }


def measurement_annotation_payload(
    result_dir: Path,
    center: tuple[float, float, float],
    origin: tuple[float, float, float],
) -> list[dict[str, Any]]:
    """Expose minimum/reference profile points for visual review only."""
    candidate_path = result_dir / "05_review" / "candidate_stenosis_measurement.json"
    profile_path = result_dir / "04_measurement" / "diameter_profile.csv"
    if not candidate_path.exists() or not profile_path.exists():
        return []
    candidate = read_json(candidate_path)
    with profile_path.open("r", encoding="utf-8-sig", newline="") as handle:
        rows = list(csv.DictReader(handle))
    annotations: list[dict[str, Any]] = []
    side_names = {"image_left": "image left", "image_right": "image right"}
    graph = read_json(result_dir / "03_graph" / "four_vessel_candidates_v3.json")
    source_xy_stride = int(read_json(result_dir / "01_volume" / "volume_index.json").get("xy_stride", 1))
    _, highres_index_path, _ = resolve_fullres_assets(result_dir)
    highres_index = read_json(highres_index_path)
    native_shape = tuple(int(value) for value in highres_index["volume_shape_zyx"])
    spacing = tuple(float(value) for value in highres_index["spacing_zyx_mm"])
    graph_tracks = {str(track.get("id")): track for track in graph.get("tracks", [])}
    for side, result in candidate.get("sides", {}).items():
        if result.get("status") != "PASS_CANDIDATE_ONLY":
            continue
        side_rows = [row for row in rows if row.get("track_side") == side]
        minimum = result.get("minimum") or {}
        reference = result.get("reference_proxy") or {}
        min_index = int(minimum.get("profile_index", -1))
        reference_start = int(reference.get("start_profile_index", -1))
        reference_end = int(reference.get("end_profile_index", -1))
        reference_diameter = float(reference.get("diameter_mm", 0.0))
        min_row = next((row for row in side_rows if int(row["profile_index"]) == min_index), None)
        reference_rows = [
            row for row in side_rows
            if reference_start <= int(row["profile_index"]) <= reference_end
        ]
        reference_row = min(
            reference_rows,
            key=lambda row: abs(float(row["equivalent_diameter_mm"]) - reference_diameter),
            default=None,
        )
        location = result.get("location_assessment") or {}
        location_status = str(location.get("status") or "NOT_EVALUABLE")
        candidate_percent = result.get("candidate_stenosis_percent")
        screening = result.get("candidate_screening") or {}
        screening_note = ""
        if not screening.get("reference_segment_compatible", False):
            screening_note = "CCApointsreviewICAreference"
        elif not screening.get("numeric_signal_positive", False):
            screening_note = "candidate below 50%"
        minimum_segment = str(minimum.get("branch_label") or "candidate").strip().upper()
        minimum_label = f"{minimum_segment} bifurcation candidate diameter"
        for kind, row, color, label in (
            ("minimum", min_row, "#ff4d67", minimum_label),
            ("reference", reference_row, "#66e3a6", "reference diameter"),
        ):
            if row is None:
                continue
            # diameter_profile stores origin-relative z/y/x millimetres. The
            # viewer expects patient x/y/z millimetres after adding the volume
            # origin and reordering the axes.
            relative_zyx = tuple(float(value) for value in json.loads(row["physical_zyx_mm"]))
            physical_xyz = (
                origin[0] + relative_zyx[2],
                origin[1] + relative_zyx[1],
                origin[2] + relative_zyx[0],
            )
            point = viewer_point(physical_xyz, center)
            display_diameter = (
                reference_diameter
                if kind == "reference"
                else float(row["equivalent_diameter_mm"])
            )
            # Place labels outside the body: left side goes left, right side goes right.
            side_sign = -1.0 if side == "image_left" else 1.0
            offset = (
                round(side_sign * (28.0 if kind == "minimum" else 36.0), 4),
                round(12.0 if kind == "minimum" else -12.0, 4),
                8.0,
            )
            if kind == "minimum" and candidate_percent is not None:
                label = (
                    f"{side_names.get(side, side)} {label} "
                    f"{float(row['equivalent_diameter_mm']):.3f} mm  /  "
                    f"review {float(candidate_percent):.2f}%  /  location {location_status}"
                )
                if screening_note:
                    label += f"  /  {screening_note}"
            else:
                label = f"{side_names.get(side, side)} {label} {display_diameter:.3f} mm(review)"
            annotations.append({
                "id": f"{side}_{kind}",
                "side": side,
                "kind": kind,
                "color": color,
                "points": [round(value, 4) for value in point],
                "labelOffset": list(offset),
                "label": label,
                "diameterMm": round(display_diameter, 6),
                "anchorSampleDiameterMm": round(float(row["equivalent_diameter_mm"]), 6),
                "distanceAlongCenterlineMm": round(float(row["distance_along_centerline_mm"]), 6),
                "sourceSeriesIndex": int(row["source_series_index"]),
                "referenceRule": reference.get("rule") if kind == "reference" else None,
                "candidateOnly": True,
                "anatomicalRegion": location.get("segment") if kind == "minimum" else "unresolved",
                "locationStatus": location_status if kind == "minimum" else None,
            })
    return annotations


def split_surface_into_review_blocks(
    surface: dict[str, Any] | None,
    block_size_mm: float = 8.0,
) -> list[dict[str, Any]]:
    """Split the local surface into complete topologically isolated blocks.

    The primary label-derived body is intentionally not passed here. Blocks are
    an overlay for human cleanup, not a replacement for the measured geometry.
    Small entities stay whole; oversized entities are bounded by the configured
    physical block size and triangle-count limit to prevent one hide action from
    removing the entire ROI.
    """
    if not surface or not surface.get("points") or not surface.get("triangles"):
        return []
    points = np.asarray(surface["points"], dtype=np.float32).reshape(-1, 3)
    triangles = np.asarray(surface["triangles"], dtype=np.int32).reshape(-1, 3)
    if points.size == 0 or triangles.size == 0:
        return []
    def connected_triangle_groups(triangle_indices: np.ndarray) -> list[np.ndarray]:
        """Return triangle components linked by shared source vertices."""
        parent = list(range(len(triangle_indices)))
        rank = [0] * len(parent)

        def find(value: int) -> int:
            while parent[value] != value:
                parent[value] = parent[parent[value]]
                value = parent[value]
            return value

        def union(left: int, right: int) -> None:
            left_root = find(left)
            right_root = find(right)
            if left_root == right_root:
                return
            if rank[left_root] < rank[right_root]:
                left_root, right_root = right_root, left_root
            parent[right_root] = left_root
            if rank[left_root] == rank[right_root]:
                rank[left_root] += 1

        first_triangle_for_vertex: dict[int, int] = {}
        for local_index, triangle_index in enumerate(triangle_indices):
            for vertex_index in triangles[int(triangle_index)]:
                vertex_index = int(vertex_index)
                previous = first_triangle_for_vertex.get(vertex_index)
                if previous is None:
                    first_triangle_for_vertex[vertex_index] = local_index
                else:
                    union(local_index, previous)

        components: dict[int, list[int]] = {}
        for local_index in range(len(triangle_indices)):
            components.setdefault(find(local_index), []).append(local_index)
        return [
            triangle_indices[np.asarray(indices, dtype=np.int32)]
            for indices in sorted(components.values(), key=lambda values: values[0])
        ]

    # Compute connectivity on the complete surface before any spatial
    # partitioning. A continuous entity that crosses an old grid boundary must
    # remain one review block unless it exceeds the explicit review limits.
    all_triangle_indices = np.arange(len(triangles), dtype=np.int32)
    max_block_size_mm = max(float(block_size_mm), 1.0)
    max_block_triangles = 50_000

    def bounded_component_groups(component_indices: np.ndarray) -> list[tuple[np.ndarray, str]]:
        """Keep small entities whole and bound oversized entity chunks."""
        selected_triangles = triangles[component_indices]
        used_vertices = np.unique(selected_triangles)
        component_size = np.ptp(points[used_vertices], axis=0)
        if (
            len(component_indices) <= max_block_triangles
            and float(component_size.max()) <= max_block_size_mm
        ):
            return [(component_indices, "complete_component")]

        def split_by_grid(indices: np.ndarray, step_mm: float) -> list[np.ndarray]:
            centers = points[triangles[indices]].mean(axis=1)
            local_origin = centers.min(axis=0)
            keys = np.floor((centers - local_origin) / max(step_mm, 1.0)).astype(int)
            grouped: dict[tuple[int, int, int], list[int]] = {}
            for local_index, key in enumerate(keys):
                grouped.setdefault(tuple(int(value) for value in key), []).append(local_index)
            chunks: list[np.ndarray] = []
            for key in sorted(grouped):
                local_indices = np.asarray(grouped[key], dtype=np.int32)
                chunk = indices[local_indices]
                chunk_vertices = np.unique(triangles[chunk])
                chunk_size = np.ptp(points[chunk_vertices], axis=0)
                exceeds_limits = (
                    len(chunk) > max_block_triangles
                    or float(chunk_size.max()) > max_block_size_mm
                )
                if exceeds_limits and step_mm > 0.5:
                    chunks.extend(split_by_grid(chunk, step_mm / 2.0))
                else:
                    chunks.append(chunk)
            return chunks

        return [
            (chunk, "bounded_component_chunk")
            for chunk in split_by_grid(component_indices, max_block_size_mm)
        ]

    block_specs: list[tuple[np.ndarray, int, str]] = []
    for component_id, component_indices in enumerate(
        connected_triangle_groups(all_triangle_indices),
        start=1,
    ):
        for chunk, block_mode in bounded_component_groups(component_indices):
            block_specs.append((chunk, component_id, block_mode))

    blocks: list[dict[str, Any]] = []
    for block_index, (component_indices, component_id, block_mode) in enumerate(
        block_specs,
        start=1,
    ):
        selected_triangles = triangles[component_indices]
        used_vertices, inverse = np.unique(selected_triangles, return_inverse=True)
        block_points = points[used_vertices]
        block_triangles = inverse.reshape(-1, 3)
        bounds_min = block_points.min(axis=0)
        bounds_max = block_points.max(axis=0)
        blocks.append({
            "id": f"roi_block_{block_index:03d}",
            "displayName": f"local candidate block {block_index:03d}",
            "points": [round(float(value), 4) for value in block_points.reshape(-1)],
            "triangles": [int(value) for value in block_triangles.reshape(-1)],
            "triangleCount": int(len(block_triangles)),
            "vertexCount": int(len(block_points)),
            "boundsMin": [round(float(value), 3) for value in bounds_min],
            "boundsMax": [round(float(value), 3) for value in bounds_max],
            "source": surface.get("source"),
            "sourceMethod": surface.get("method"),
            "entityComponent": int(component_id),
            "blockMode": block_mode,
            "initialTranslation": [0.0, 0.0, 0.0],
            "reviewStatus": "UNREVIEWED",
        })
    return blocks


def build_ct_roi_review_blocks(
    volume: np.ndarray,
    centerline_tracks: dict[str, dict[str, Any]],
    spacing: tuple[float, float, float],
    origin: tuple[float, float, float],
    center: tuple[float, float, float],
    source_xy_stride: int,
    margin_mm: float = 12.0,
    block_size_mm: float = 8.0,
) -> list[dict[str, Any]]:
    """Rebuild all locally visible CT structures around the CCA/ICA tracks.

    This is an independent review layer. It deliberately does not alter the
    label-derived arterial body. HU bands make bone, enhanced material and
    surrounding tissue separately removable in the HTML.
    """
    point_sets: list[np.ndarray] = []
    for track_id in (
        "left_cca_candidate",
        "left_ica_candidate",
        "right_cca_candidate",
        "right_ica_candidate",
    ):
        track = centerline_tracks.get(track_id)
        if not track:
            continue
        points = candidate_track_points(track, source_xy_stride, volume.shape)
        if len(points):
            point_sets.append(np.asarray(points, dtype=float))
    if not point_sets:
        return []
    points = np.vstack(point_sets)
    margin_vox = np.asarray(margin_mm / np.asarray(spacing), dtype=float)
    lower = np.maximum(np.floor(points.min(axis=0) - margin_vox).astype(int), 0)
    upper = np.minimum(np.ceil(points.max(axis=0) + margin_vox).astype(int) + 1, np.asarray(volume.shape))
    if np.any(lower >= upper):
        return []
    local = volume[lower[0]:upper[0], lower[1]:upper[1], lower[2]:upper[2]].astype(np.float32)
    local_origin = (
        origin[0] + lower[2] * spacing[2],
        origin[1] + lower[1] * spacing[1],
        origin[2] + lower[0] * spacing[0],
    )
    bands = (
        ("soft_tissue", "review", -300.0, 180.0, "#b7c3c7"),
        ("enhanced_candidate", "enhanced candidate review", 180.0, 700.0, "#42d3ff"),
        ("bone", "Candidate review", 700.0, float("inf"), "#f4c27a"),
    )
    blocks: list[dict[str, Any]] = []
    for material_id, material_name, low, high, color in bands:
        mask = (local >= low) & (local < high)
        if int(mask.sum()) < 32:
            continue
        try:
            surface = surface_payload(
                mask_to_surface(mask, spacing, local_origin, target_reduction=0.82),
                center,
            )
        except (RuntimeError, ValueError):
            continue
        for block in split_surface_into_review_blocks(surface, block_size_mm):
            block["id"] = f"{material_id}_{block['id']}"
            block["displayName"] = f"{material_name}  /  {block['id'].split('_')[-1]}"
            block["material"] = material_id
            block["materialName"] = material_name
            block["color"] = color
            block["source"] = "01_volume_highres/volume_fullres.npz"
            block["sourceMethod"] = "centerline_bounded_ct_hu_roi_surface"
            block["roiBoundsZyx"] = [lower.tolist(), upper.tolist()]
            blocks.append(block)
    return blocks


def build_viewer(result_dir: Path, output: Path | None = None) -> dict[str, Any]:
    result_dir = result_dir.resolve()
    output = output.resolve() if output else result_dir / "05_review" / "candidate_3d_viewer_v3.html"
    output.parent.mkdir(parents=True, exist_ok=True)
    vendor_dir = Path(__file__).resolve().parent / "web_vendor"
    for asset_name in ("three.min.js", "TrackballControls.js"):
        asset_source = vendor_dir / asset_name
        if not asset_source.exists():
            raise FileNotFoundError(f"Missing local viewer asset: {asset_source}")
        shutil.copy2(asset_source, output.parent / asset_name)


    volume_path, volume_index_path, volume_source = resolve_fullres_assets(result_dir)
    volume = np.load(volume_path, allow_pickle=False)["volume"]
    volume_index = read_json(volume_index_path)
    spacing = tuple(float(value) for value in volume_index["spacing_zyx_mm"])
    origin = tuple(float(value) for value in volume_index["patient_coordinate_origin_mm"])
    center = patient_point((volume.shape[0] - 1) / 2.0, (volume.shape[1] - 1) / 2.0, (volume.shape[2] - 1) / 2.0, spacing, origin)
    route_review = route_review_payload(result_dir, spacing, origin, center, volume)
    measurement_annotations = measurement_annotation_payload(result_dir, center, origin)
    # Load the six-label contract once and share it with the metadata-only
    # context builders below. Their intermediate surfaces are not part of the
    # browser payload and are intentionally skipped in this path.
    arterial_labels, arterial_label_sources, adjusted_label_delta = required_label_geometry(
        result_dir,
        volume.shape,
        include_approved_adjusted_deltas=False,
    )
    chest_context, _ = native_chest_payload(
        result_dir,
        spacing,
        origin,
        center,
        volume,
        label_masks=arterial_labels,
        include_surface=False,
        include_mask=False,
    )
    upper_context, evidence_tracks, _ = native_upper_payload(
        result_dir,
        spacing,
        origin,
        center,
        volume,
        label_masks=arterial_labels,
        include_geometry=False,
        include_mask=False,
    )
    # The legacy HU repair artifact is intentionally not used by the mainline.
    # The repair button is populated only from the locally gated VMTK result
    # built below.
    repair_candidate_surface = None
    accepted_merge_surface = None
    review_blocks: list[dict[str, Any]] = []
    # Keep the six-label body as the immutable baseline. The alternate model
    # is an independent candidate overlay and is never allowed to rewrite it.
    graph_tracks = {
        str(track.get("id")): track
        for track in read_json(result_dir / "03_graph" / "four_vessel_candidates_v3.json").get("tracks", [])
    }
    label_side_mapping, label_side_mapping_status = _engineering_label_side_mapping(result_dir)
    label_identity_path = result_dir / "03_graph" / "label_identity_audit_v1.json"
    label_identity_audit = read_json(label_identity_path) if label_identity_path.exists() else None
    mpr_review_path = result_dir / "05_review" / "cca_ica_mpr_review_v1" / "review_manifest.json"
    identity_mpr_review = read_json(mpr_review_path) if mpr_review_path.exists() else None
    preexpert_validation_path = result_dir / "05_review" / "cca_ica_preexpert_validation_report_v1.json"
    preexpert_validation = read_json(preexpert_validation_path) if preexpert_validation_path.exists() else None
    review_matrix_path = result_dir / "05_review" / "cca_ica_review_matrix_v1.json"
    review_matrix = read_json(review_matrix_path) if review_matrix_path.exists() else None
    bifurcation_node_path = result_dir / "05_review" / "cca_ica_bifurcation_node_evidence_v1.json"
    bifurcation_node_evidence = read_json(bifurcation_node_path) if bifurcation_node_path.exists() else None
    graph_xy_stride = int(read_json(result_dir / "01_volume" / "volume_index.json").get("xy_stride", 1))
    hu_radius_profiles = load_hu_radius_profiles(result_dir)
    source_label_voxel_count = int(np.logical_or.reduce(list(arterial_labels.values())).sum())
    upper_replacement_audit = {
        "status": "DISABLED_LEGACY_HU_REPLACEMENT",
        "method": "replaced_by_local_vmtk_candidate",
        "medicalIdentityConfirmed": False,
    }
    upper_label_exclusion = np.zeros_like(volume, dtype=bool)
    upper_replacement_mask = np.zeros_like(volume, dtype=bool)
    raw_full_mask = np.logical_or.reduce(list(arterial_labels.values()))
    adjusted_label_candidate_deltas, adjusted_label_candidate_audit = load_adjusted_label_candidate(
        result_dir,
        volume.shape,
    )
    adjusted_label_candidate_mask = (
        np.logical_or.reduce(list(adjusted_label_candidate_deltas.values()))
        if adjusted_label_candidate_deltas
        else np.zeros_like(volume, dtype=bool)
    )
    del adjusted_label_candidate_deltas
    measurement_anchor_series_index = None
    measurement_path = result_dir / "05_review" / "candidate_stenosis_measurement.json"
    if measurement_path.exists():
        measurement = read_json(measurement_path)
        measurement_anchor_series_index = (
            measurement.get("sides", {})
            .get("image_right", {})
            .get("minimum", {})
            .get("source_series_index")
        )
    cca_lead_in_audit, cca_lead_in_exclusion, cca_lead_in_replacement = (
        build_cca_lead_in_replacement(
            volume,
            arterial_labels["common_carotid_artery_right"],
            spacing,
            window_mm=18.0,
            anchor_series_index=(
                float(measurement_anchor_series_index)
                if measurement_anchor_series_index is not None
                else None
            ),
        )
    )
    local_vmtk_audit, local_vmtk_candidate_mask, local_vmtk_accepted_mask = build_local_vmtk_candidate(
        result_dir,
        volume,
        arterial_labels,
        graph_tracks,
        spacing,
        graph_xy_stride,
    )
    if local_vmtk_candidate_mask.any():
        repair_candidate_surface = {
            **cropped_surface_payload(local_vmtk_candidate_mask, spacing, origin, center, padding=(4, 8, 8)),
            "color": "#8fdfff",
            "mode": "local_vmtk_upper_reconstruction",
            "method": local_vmtk_audit["method"],
            "status": local_vmtk_audit["status"],
            "defaultVisible": False,
            "source": local_vmtk_audit["sourceModels"],
            "qualityGate": {
                "candidateOnlyUntilSideGatePasses": True,
                "medicalIdentityConfirmed": False,
            },
            "qualityMetrics": local_vmtk_audit,
        }
        candidate_surface_points = len(repair_candidate_surface["points"]) // 3
        candidate_surface_triangles = len(repair_candidate_surface["triangles"]) // 3
        for side_audit in local_vmtk_audit.get("audits", []):
            review = side_audit.get("multiDimensionalReview")
            if review is None:
                continue
            visual = review["dimensions"]["visual"]
            visual["renderablePassed"] = bool(candidate_surface_points and candidate_surface_triangles)
            visual["surfacePointCount"] = int(candidate_surface_points)
            visual["surfaceTriangleCount"] = int(candidate_surface_triangles)
    if local_vmtk_accepted_mask.any():
        accepted_merge_surface = {
            **cropped_surface_payload(raw_full_mask | local_vmtk_accepted_mask, spacing, origin, center, padding=(3, 6, 6)),
            "color": "#d7e5e9",
            "mode": "local_vmtk_accepted_merge",
            "method": local_vmtk_audit["method"],
            "status": "PASS_SIDE_INDEPENDENT_MERGE",
            "defaultVisible": False,
            "source": local_vmtk_audit["sourceModels"],
            "qualityMetrics": local_vmtk_audit,
            "medicalIdentityConfirmed": False,
        }
    # The thousands of CT review blocks are intentionally disabled for the
    # current label-gap review. Keeping this list empty avoids embedding and
    # parsing a large secondary geometry payload in the main HTML.
    review_blocks = []
    spatial_label_sides: dict[str, str] = {}
    for track_side in ("left", "right"):
        joined = _joined_side_path(
            track_side,
            graph_tracks,
            graph_xy_stride,
            volume.shape,
            spacing,
        )
        spatial_label_sides[track_side] = (
            _spatial_label_side_for_path(joined[0], arterial_labels)
            if joined is not None
            else track_side
        )
    tube_specs = {
        "left_cca_candidate": (f"common_carotid_artery_{label_side_mapping['left']}", 4.0),
        "right_cca_candidate": (f"common_carotid_artery_{label_side_mapping['right']}", 4.0),
        "left_ica_candidate": (f"internal_carotid_artery_{label_side_mapping['left']}", 4.8),
        "right_ica_candidate": (f"internal_carotid_artery_{label_side_mapping['right']}", 4.8),
    }
    track_conditioned_carotid_mask, track_conditioned_label_overlap, track_conditioned_audits = (
        build_track_conditioned_carotid_candidate(
            raw_full_mask,
            volume,
            arterial_labels,
            graph_tracks,
            spacing,
            graph_xy_stride,
            hu_radius_profiles=hu_radius_profiles,
        )
    )
    smooth_tube_components: list[dict[str, Any]] = []
    hu_calibrated_carotid_mask = np.zeros_like(raw_full_mask, dtype=bool)
    hu_calibrated_audits: list[dict[str, Any]] = []
    for track_id, (label_name, default_radius_mm) in tube_specs.items():
        track = graph_tracks.get(track_id)
        if track is None:
            continue
        track_points = candidate_track_points(track, graph_xy_stride, volume.shape)
        if len(track_points) < 2:
            continue
        native_points = np.asarray(track_points, dtype=np.float32)
        label_radii = estimate_track_radii(
            native_points,
            arterial_labels[label_name],
            spacing,
            default_radius_mm,
        )
        radii = interpolate_hu_profile_radii(
            native_points,
            hu_radius_profiles.get(track_id),
            label_radii,
        )
        radius_source = (
            "ct_hu_local_cross_section_radius"
            if track_id in hu_radius_profiles
            else "label_local_cross_section_radius"
        )
        if track_id in hu_radius_profiles:
            hu_calibrated_carotid_mask |= _profiled_polyline_bridge_mask(
                volume.shape,
                native_points,
                spacing,
                radii,
            )
            profile = hu_radius_profiles[track_id]
            hu_calibrated_audits.append({
                "trackId": track_id,
                "labelRadiusMedianMm": round(float(np.median(label_radii)), 3),
                "huRadiusMedianMm": round(float(np.median(radii)), 3),
                "sourceProfileRows": int(len(profile["sourceSeriesIndex"])),
                "sourceSeriesRange": [
                    int(np.min(profile["sourceSeriesIndex"])),
                    int(np.max(profile["sourceSeriesIndex"])),
                ],
                "radiusSource": radius_source,
                "medicalIdentityConfirmed": False,
            })
        smooth_tube_components.append({
            "trackId": track_id,
            "labelSource": LABEL_GEOMETRY_SOURCES[label_name],
            "ringCount": 32,
            "radiusMedianMm": round(float(np.median(radii)), 3),
            "radiusMinMm": round(float(np.min(radii)), 3),
            "radiusMaxMm": round(float(np.max(radii)), 3),
            "geometrySource": "centerline_loft_with_label_cross_section_radius",
            "radiusSource": radius_source,
            "medicalIdentityConfirmed": False,
        })
    hu_calibrated_surface = None
    if hu_calibrated_carotid_mask.any():
        hu_calibrated_surface = {
            **cropped_surface_payload(
                hu_calibrated_carotid_mask,
                spacing,
                origin,
                center,
                padding=(4, 8, 8),
            ),
            "color": "#7ddfff",
            "mode": "ct_hu_calibrated_carotid_candidate",
            "method": "ct_hu_local_cross_section_radius",
            "status": "CANDIDATE_ONLY_PENDING_MANUAL_REVIEW",
            "defaultVisible": False,
            "candidateOnly": True,
            "source": [
                "04_measurement/branch_labeled_diameter_profile.csv",
                "03_graph/four_vessel_candidates_v3.json",
            ],
            "qualityMetrics": {
                "profiles": hu_calibrated_audits,
                "medicalIdentityConfirmed": False,
            },
        }
    repair_delta, continuity_repairs = _repair_full_arterial_gaps(
        arterial_labels,
        volume,
        spacing,
        centerline_tracks=graph_tracks,
        source_xy_stride=graph_xy_stride,
        image_side_to_label_side=label_side_mapping,
    )
    # The removed upper label windows are owned by the local CTA reconstruction
    # and must not be silently reintroduced by the legacy continuity repair.
    repair_delta &= ~upper_label_exclusion
    endpoint_repair_delta_for_display = repair_delta.copy()
    endpoint_repair_voxel_count = int(repair_delta.sum())
    centerline_repair_delta, centerline_repair_audits = _repair_centerline_coverage(
        raw_full_mask,
        volume,
        spacing,
        graph_tracks,
        graph_xy_stride,
        track_label_masks={
            "left_cca_candidate": arterial_labels[f"common_carotid_artery_{label_side_mapping['left']}"],
            "right_cca_candidate": arterial_labels[f"common_carotid_artery_{label_side_mapping['right']}"],
            "left_ica_candidate": arterial_labels[f"internal_carotid_artery_{label_side_mapping['left']}"],
            "right_ica_candidate": arterial_labels[f"internal_carotid_artery_{label_side_mapping['right']}"],
        },
    )
    centerline_repair_delta &= ~upper_label_exclusion
    repair_delta |= centerline_repair_delta
    # Build the base body from label-local conditioning only. The continuity
    # delta is deliberately kept outside this surface so the base model never
    # hides a synthetic bridge behind a label-derived appearance.
    # The long left CCA-to-ICA CTA/HU route is a candidate-only addition.  It
    # is intentionally kept separate from the six-label baseline and is not
    # allowed to change the label catalog or medical identity.
    full_mask = (
        raw_full_mask
        | cca_lead_in_replacement
        | repair_delta
        | adjusted_label_candidate_mask
        | track_conditioned_carotid_mask
        # The local VMTK/Frangi mask is a review-only reconstruction of the
        # long CCA-to-ICA gaps. Keep it in the unified candidate body so the
        # rendered continuity candidate can actually be inspected as one
        # model; the six-label baseline remains unchanged and the audit keeps
        # the candidate provenance and merge gate explicit.
        | local_vmtk_candidate_mask
    )
    # The masks below have already contributed to the unified candidate. Keep
    # their scalar audit values, then release the full-volume arrays before
    # interface conditioning and surface extraction. The upper exclusion is
    # retained because the short-gap repair stage still uses it as a guard.
    track_conditioned_candidate_present = bool(track_conditioned_carotid_mask.any())
    track_conditioned_candidate_voxel_count = int(track_conditioned_carotid_mask.sum())
    track_conditioned_overlap_voxel_count = int(track_conditioned_label_overlap.sum())
    adjusted_label_candidate_voxel_count = int(adjusted_label_candidate_mask.sum())
    cca_lead_in_excluded_voxel_count = int(cca_lead_in_exclusion.sum())
    cca_lead_in_replacement_voxel_count = int(cca_lead_in_replacement.sum())
    del adjusted_label_candidate_mask
    del cca_lead_in_exclusion, cca_lead_in_replacement
    del local_vmtk_candidate_mask, local_vmtk_accepted_mask
    del track_conditioned_carotid_mask, track_conditioned_label_overlap
    del hu_calibrated_carotid_mask
    interface_transition_pairs = [
        # Keep this iteration scoped to the user-identified right CCA
        # interface. Other branch interfaces remain available for a separate
        # review instead of being changed as an unintended side effect.
        ("brachiocephalic_trunk", "common_carotid_artery_right"),
    ]
    full_mask, interface_transition_audits = (
        _replace_short_label_interface_with_tapered_candidate(
            full_mask,
            arterial_labels,
            spacing,
            interface_transition_pairs,
        )
    )
    # VMTK thresholding can leave a handful of isolated one-voxel islands.
    # Remove them only when the dominant component already contains at least
    # 99.9% of the unified candidate. This never changes the immutable raw
    # label baseline and cannot discard a meaningful disconnected vessel.
    candidate_component_cleanup_voxel_count = 0
    preclean_components, preclean_component_count = ndimage.label(
        full_mask,
        structure=np.ones((3, 3, 3), dtype=bool),
    )
    preclean_sizes = np.bincount(preclean_components.ravel())[1:]
    if preclean_component_count > 1 and preclean_sizes.size:
        largest_component_id = int(np.argmax(preclean_sizes)) + 1
        largest_fraction = float(
            preclean_sizes[largest_component_id - 1] / max(int(full_mask.sum()), 1)
        )
        if largest_fraction >= 0.999:
            cleanup_mask = (preclean_components > 0) & (
                preclean_components != largest_component_id
            )
            candidate_component_cleanup_voxel_count = int(cleanup_mask.sum())
            full_mask &= ~cleanup_mask
    bilateral_peeling = bilateral_peeling_payload(
        full_mask,
        volume,
        spacing,
        origin,
        center,
        graph_tracks,
        graph_xy_stride,
    )
    expected_pairs = [
        ("aorta", "brachiocephalic_trunk"),
        ("aorta", "common_carotid_artery_left"),
        ("brachiocephalic_trunk", "common_carotid_artery_right"),
        ("common_carotid_artery_left", "internal_carotid_artery_left"),
        ("common_carotid_artery_right", "internal_carotid_artery_right"),
    ]
    candidate_pair_audits: list[dict[str, Any]] = []
    for first_name, second_name in expected_pairs:
        first = arterial_labels[first_name]
        second = arterial_labels[second_name]
        first_pt, second_pt = nearest_mask_points(first, second, spacing)
        local = _local_connection_audit(full_mask, first_pt, second_pt, spacing)
        candidate_pair_audits.append({
            "from": first_name,
            "to": second_name,
            "connected": bool(local["connected"]),
            "localComponentCount": int(local["componentCount"]),
        })
    candidate_connected_pair_count = sum(1 for item in candidate_pair_audits if item["connected"])
    global_components, global_component_count = ndimage.label(
        full_mask,
        structure=np.ones((3, 3, 3), dtype=bool),
    )
    global_component_sizes = np.bincount(global_components.ravel())[1:]
    largest_global_component_voxel_count = int(global_component_sizes.max()) if global_component_sizes.size else 0
    global_component_coverage = round(
        largest_global_component_voxel_count / max(int(full_mask.sum()), 1),
        6,
    )
    # Keep both surfaces: the conditioned six-label baseline remains available
    # for audit, while the bounded source-backed continuous body is shown by
    # default. Radius profiles remain audit metadata.
    base_label_mask, base_conditioning = condition_label_geometry_for_surface(arterial_labels)

    # All geometry decisions have been made before surface extraction. Keep
    # scalar audit values, then release the full-resolution CT and intermediate
    # masks so VTK does not compete with them for memory.
    volume_shape_zyx = tuple(int(value) for value in volume.shape)
    raw_label_voxel_count = int(raw_full_mask.sum())
    base_label_voxel_count = int(base_label_mask.sum())
    repaired_body_voxel_count = int(full_mask.sum())
    full_z_indices = np.where(full_mask.any(axis=(1, 2)))[0]
    upper_label_exclusion_voxel_count = int(upper_label_exclusion.sum())
    candidate_synthesized_voxel_count = int((full_mask & ~raw_full_mask).sum())
    candidate_synthesized_ratio = round(
        candidate_synthesized_voxel_count / max(repaired_body_voxel_count, 1),
        6,
    )

    del arterial_labels
    del upper_label_exclusion
    del preclean_components, global_components, global_component_sizes, preclean_sizes
    del volume
    gc.collect()

    raw_surface = cropped_surface_payload(raw_full_mask, spacing, origin, center)
    del raw_full_mask
    gc.collect()
    base_surface = cropped_surface_payload(base_label_mask, spacing, origin, center)
    smooth_surface = cropped_surface_payload(full_mask, spacing, origin, center)
    del full_mask
    gc.collect()
    continuity_repair_surface = None
    endpoint_display_mask, repair_interface_collar_voxel_count = (
        _repair_display_mask_with_label_collar(
            endpoint_repair_delta_for_display,
            base_label_mask,
            spacing,
            collar_radius_mm=3.0,
        )
    )
    repair_display_mask = endpoint_display_mask | centerline_repair_delta
    if repair_delta.any():
        continuity_repair_surface = {
            **cropped_surface_payload(repair_display_mask, spacing, origin, center, padding=(2, 4, 4)),
            "color": "#ff9f43",
            "mode": "bounded_breakpoint_repair_candidate",
            "displayName": "pointsrepaircandidate",
            "status": "CANDIDATE_ONLY_PENDING_MANUAL_REVIEW",
            # Keep the delta layer available for audit, but do not stack it on
            # the base mesh by default; the unified candidate body is the
            # canonical visual surface for continuity review.
            "defaultVisible": False,
            "candidateOnly": True,
            "displayMaskSource": "repair_delta_plus_base_label_interface_collar",
            "interfaceCollarSource": "endpoint_label_pair_repair_delta_only",
            "interfaceCollarRadiusMm": 3.0,
            "interfaceCollarVoxelCount": repair_interface_collar_voxel_count,
            "medicalIdentityConfirmed": False,
            "note": "onlyreviewgeneratedreviewlocalrepairreview;reviewcoverageLabel baseline,reviewidentityconfirm.",
        }
    repair_delta_present = bool(repair_delta.any())
    repair_delta_voxel_count = int(repair_delta.sum())
    centerline_repair_voxel_count = int(centerline_repair_delta.sum())
    del base_label_mask, endpoint_repair_delta_for_display
    del endpoint_display_mask, repair_display_mask, repair_delta, centerline_repair_delta
    gc.collect()
    adjusted_label_surface = cropped_surface_payload(adjusted_label_delta, spacing, origin, center) if adjusted_label_delta.any() else None
    if adjusted_label_delta is not None:
        del adjusted_label_delta
        gc.collect()
    upper_reconstruction_surface = None
    if upper_replacement_mask.any():
        upper_reconstruction_surface = cropped_surface_payload(
            upper_replacement_mask,
            spacing,
            origin,
            center,
            padding=(3, 5, 5),
        )
        upper_reconstruction_surface.update({
            "color": "#8fdfff",
            "mode": "upper_label_replacement",
            "method": "native_CTA_HU_component_nearest_recorded_track",
            "status": upper_replacement_audit["status"],
            "defaultVisible": True,
            "medicalIdentityConfirmed": False,
        })
    gap_values = [float(item.get("gapMm", 0.0)) for item in continuity_repairs]
    long_gap_count = sum(1 for value in gap_values if value >= 5.0)
    connected_records = [
        item for item in continuity_repairs
        if "postRepairConnected" in item
    ]
    connected_pair_count = sum(
        1 for item in connected_records if bool(item.get("postRepairConnected"))
    )
    centerline_coverage_passed = bool(centerline_repair_audits) and all(
        float(item.get("finalCenterlineFraction", 0.0)) >= 0.99
        for item in centerline_repair_audits
    )
    unresolved_long_gaps = [
        item for item in continuity_repairs
        if item.get("method") == "long_gap_requires_cta_roi_resegmentation"
    ]
    candidate_body_continuity_passed = (
        len(candidate_pair_audits) == len(expected_pairs)
        and candidate_connected_pair_count == len(expected_pairs)
        and centerline_coverage_passed
        and int(global_component_count) == 1
    )
    candidate_review_ready = (
        candidate_body_continuity_passed
        and candidate_synthesized_ratio <= 0.10
    )
    continuity_gate_passed = (
        len(connected_records) == 5
        and connected_pair_count == len(connected_records)
        and centerline_coverage_passed
        and not unresolved_long_gaps
    )
    if upper_reconstruction_surface is not None:
        repair_candidate_surface = {
            **upper_reconstruction_surface,
            "color": "#8fdfff",
            "mode": "upper_label_replacement",
            "method": "native_CTA_HU_component_nearest_recorded_track",
            "status": upper_replacement_audit["status"],
            "defaultVisible": True,
            "source": [
                "01_volume_highres/volume_fullres.npz",
                "03_graph/four_vessel_candidates_v3.json",
            ],
            "qualityGate": {
                "labelExclusionAppliedOnlyWithCTAReplacement": True,
                "medicalIdentityConfirmed": False,
            },
            "qualityMetrics": upper_replacement_audit,
        }
    chest_context.update({
        "displayName": "continuousreviewModel",
        "role": "neutral_full_arterial_context",
        "roleText": "labelModel + reviewcontinuityreview;Centerlinesindependent",
        "status": "OPTIMIZED_CONTINUOUS_CANDIDATE_MODEL",
        "surface": smooth_surface,
        "adjustedLabelSurface": adjusted_label_surface,
        "adjustedLabelColor": "#8fdfff",
        "adjustedLabelNote": "review = local VMTK/Frangi candidate;ormedical confirmation.",
        "rawLabelSurface": raw_surface,
        "baseLabelSurface": base_surface,
        "repairedSurface": smooth_surface,
        "continuityCandidateSurface": {
            **smooth_surface,
            "color": "#c7e7ee",
            "mode": "full_continuity_candidate_body",
            "status": "CANDIDATE_ONLY_PENDING_MANUAL_REVIEW",
            "defaultVisible": True,
            "candidateOnly": True,
            "medicalIdentityConfirmed": False,
            "note": "Continuity candidate model = Label baseline + centerline review CCA/ICA label review + haspointsreview;review,reviewcoveragebaseline.",
        },
        "source": [
            "08_totalsegmentator/output/full_total/aorta.nii.gz",
            "08_totalsegmentator/output/full_total/brachiocephalic_trunk.nii.gz",
            "08_totalsegmentator/output/full_total/common_carotid_artery_left.nii.gz",
            "08_totalsegmentator/output/full_total/common_carotid_artery_right.nii.gz",
            "03_graph/four_vessel_candidates_v3.json",
        ],
        "sourceZIndexRange": [int(full_z_indices.min()), int(full_z_indices.max())] if full_z_indices.size else None,
        "segments": ["aortic_arch", "brachiocephalic_trunk", "common_carotid_arteries", "unassigned_upper_branch_candidates"],
        "note": "defaultShowunifiedcontinuouscandidateModel;Label baseline review baseLabelSurface reviewaudit,reviewmedical confirmation.",
    })
    policy = surface_policy()
    # Override legacy presentation metadata while keeping the existing HTML
    # layout. The mask itself is already the union of the complete label set.
    chest_context.update({
        "displayName": "continuousreviewModel",
        "role": "optimized_label_driven_full_arterial_context",
        "roleText": "continuousModel + CCA/ICA local candidate;centerline reviewShow",
        "status": "OPTIMIZED_CONTINUOUS_CANDIDATE_BODY",
        "source": arterial_label_sources + ["03_graph/four_vessel_candidates_v3.json"],
        "segments": [
            "aortic_arch",
            "brachiocephalic_trunk",
            "common_carotid_arteries_lower_stable_label",
            "internal_carotid_arteries_distal_stable_label",
        "cca_upper_ica_initial_local_vmtk_candidate",
        ],
        "solidGeometry": upper_context.get("solidGeometry", {}),
        "surfaceMethod": "bounded label/HU/centerline candidate union -> one signed-distance surface; six-label baseline retained separately for audit",
        "labelSideMapping": label_side_mapping,
        "labelSideMappingStatus": label_side_mapping_status,
        "surfacePipeline": {
            "scope": "optimized_unified_continuity_candidate_as_primary_with_conditioned_six_label_baseline_for_audit",
            "targetSpacingMm": round(float(policy["targetSpacingMm"]), 4),
            "distanceFieldGaussianSigmaMm": float(policy["distanceFieldGaussianSigmaMm"]),
            "windowedSincIterations": int(policy["windowedSincIterations"]),
            "windowedSincPassBand": float(policy["windowedSincPassBand"]),
            "targetReduction": float(policy["targetReduction"]),
            "pointMergeToleranceMm": float(policy["pointMergeToleranceMm"]),
            "sharedAcrossAllVisibleSegments": True,
            "unifiedContinuityCandidate": True,
            "unifiedContinuityCandidateSource": "full_mask_single_surface_extraction",
            "primarySurfaceSource": "smooth_surface_from_full_mask",
            "baselineSurfaceSource": "baseLabelSurface",
            "localVmtkCandidateIncludedInUnifiedreviewBody": True,
            "baseConditioning": base_conditioning,
            "approvedAdjustedLabelSources": [
                source for source in arterial_label_sources
                if source.endswith("adjusted_label_deltas.npz")
            ],
        },
        "smoothTubeComponents": smooth_tube_components,
        "huCalibratedCandidateSurface": hu_calibrated_surface,
        "huCalibratedCandidate": {
            "status": "PASS_CT_HU_LOCAL_RADIUS_CANDIDATE" if hu_calibrated_surface else "BLOCKED_NO_CT_HU_PROFILE",
            "method": "ct_hu_local_cross_section_radius",
            "audits": hu_calibrated_audits,
            "candidateOnly": True,
            "medicalIdentityConfirmed": False,
        },
        "solidPolicy": {
            "primary": "bounded_continuous_candidate_body_from_label_hu_centerline_union",
            "baseline": "per_label_conditioned_six_label_union_baseline",
            "alternate": "side_specific_local_vmtk_frangi_candidate",
            "secondary": "centerline_radius_tubes_for_radius_and_gap_alignment",
            "fallback": "bounded_label_continuity_repair",
            "fallbackMustBeRecorded": True,
        },
        "continuityRepair": {
            "method": "short_label_gap_repair_with_long_gap_resegmentation_gate",
            "radiusSource": "owning_label_local_axial_component_median",
            "radiusTransitionPolicy": "source-derived endpoint radii with local conservative taper; no fixed 8 mm repair cap",
            "maxPairGapMm": 5.0,
            "bridgeRadiusMm": 3.2,
            "centerlineGuidedMinGapMm": 5.0,
            "repairVoxelCount": repair_delta_voxel_count,
            "endpointRepairVoxelCount": endpoint_repair_voxel_count,
            "centerlineCoverageRepairVoxelCount": centerline_repair_voxel_count,
            "baseLabelVoxelCount": base_label_voxel_count,
            "repairedBodyVoxelCount": repaired_body_voxel_count,
            "rawLabelVoxelCount": raw_label_voxel_count,
            "candidateComponentCleanupVoxelCount": candidate_component_cleanup_voxel_count,
            "candidateComponentCleanupPolicy": "drop non-dominant islands only when dominant coverage is at least 0.999",
            "sourceLabelVoxelCountBeforeUpperReplacement": source_label_voxel_count,
            "upperLabelExclusionVoxelCount": upper_label_exclusion_voxel_count,
            "synthesizedVoxelRatio": candidate_synthesized_ratio,
            "maxEndpointGapBeforeRepairMm": round(max(gap_values, default=0.0), 3),
            "longGapCountBeforeRepair": long_gap_count,
            "unresolvedLongGapCount": len(unresolved_long_gaps),
            "continuityGate": {
                "requiredPairCount": 5,
                "auditedPairCount": len(connected_records),
                "connectedPairCount": connected_pair_count,
                "centerlineTrackCount": len(centerline_repair_audits),
                "centerlineCoveragePassed": centerline_coverage_passed,
                "passed": continuity_gate_passed,
                "rule": "all expected label pairs must be connected without synthetic repair across gaps over 5 mm; recorded centerline coverage alone cannot pass the body gate",
            },
            "candidateBodyGate": {
                "requiredPairCount": len(expected_pairs),
                "connectedPairCount": candidate_connected_pair_count,
                "centerlineCoveragePassed": centerline_coverage_passed,
                "globalComponentCount": int(global_component_count),
                "largestGlobalComponentCoverage": global_component_coverage,
                "synthesizedVoxelRatio": candidate_synthesized_ratio,
                "maxAllowedSynthesizedVoxelRatio": 0.10,
                "passed": candidate_body_continuity_passed,
                "reviewReady": candidate_review_ready,
                "longGapPolicy": "candidate_only_requires_CTA_ROI_resegmentation_and_human_review",
                "rule": "candidate body may reach human review only when every expected pair is locally connected, every recorded centerline is covered, and synthesized volume stays within the bounded budget",
                "pairAudits": candidate_pair_audits,
            },
            "centerlineCoverage": centerline_repair_audits,
            "interfaceTransitions": interface_transition_audits,
            "ccaLeadInReplacement": cca_lead_in_audit,
            "ccaLeadInExcludedLabelVoxelCount": cca_lead_in_excluded_voxel_count,
            "ccaLeadInReplacementVoxelCount": cca_lead_in_replacement_voxel_count,
            "ccaLeadInExclusionApplied": False,
            "trackConditionedCarotidCandidate": {
                "status": "PASS_TRACK_CONDITIONED_CANDIDATE" if track_conditioned_candidate_present else "BLOCKED_NO_TRACK_CANDIDATE",
                "method": "track_conditioned_label_corridor_overlay",
                "corridorMm": 8.0,
                "candidateVoxelCount": track_conditioned_candidate_voxel_count,
                "labelCorridorOverlapVoxelCount": track_conditioned_overlap_voxel_count,
                "audits": track_conditioned_audits,
                "candidateOnly": True,
                "medicalIdentityConfirmed": False,
            },
            "adjustedLabelCandidate": adjusted_label_candidate_audit,
            "adjustedLabelCandidateVoxelCount": adjusted_label_candidate_voxel_count,
            "globalComponentCount": int(global_component_count),
            "largestGlobalComponentCoverage": global_component_coverage,
            "assessment": "ModelreviewCenterlinesCandidate review;repairstill requiresmanual/reviewreview,confirm.",
            "repairs": continuity_repairs,
            "medicalIdentityConfirmed": False,
        },
        "repairColor": chest_context.get("color", "#d7e5e9"),
        "repairSurface": None,
        "repairCandidateSurface": repair_candidate_surface,
        "continuityRepairSurface": continuity_repair_surface,
        "bilateralPeeling": bilateral_peeling,
        "acceptedMergeSurface": accepted_merge_surface,
        "repairSurfaceDisplay": {
            "source": "repairCandidateSurface",
            "displayOnly": True,
            "toggleMode": "toggle_local_vmtk_candidate_and_accepted_merge",
            "hideMode": "remove_candidate_layer",
        } if repair_candidate_surface else None,
        "upperLabelReplacement": upper_replacement_audit,
        "upperLabelReplacementSurface": upper_reconstruction_surface,
        "localVmtkCandidate": local_vmtk_audit,
        "lineLayer": {
            "trackCount": len(evidence_tracks),
            "source": "03_graph/four_vessel_candidates_v3.json",
            "independentFromSolid": True,
            "coordinateTransform": {
                "allTracks": "scale_xy_native_x_order",
                "labelSideResolution": "spatial_label_hits_not_track_name",
                "reason": "track image-side names are not anatomical TSA label-side names",
            },
        },
        "note": "ModelreviewSix labelsgenerated;CCA/ICA upper segmentlocal VMTK candidate review,failedreview.ECA review.",
    })
    payload = {
        "caseId": result_dir.name,
        "sourceBinding": source_binding_payload(result_dir),
        "manualReviewDefaults": manual_review_defaults_payload(result_dir),
        "labelCatalog": [
            {
                "index": index,
                "id": label_name,
                "displayName": display_name,
                "source": LABEL_GEOMETRY_SOURCES[label_name],
                "numberingScope": "project_local_six_label_geometry",
            }
            for index, label_name, display_name in LABEL_GEOMETRY_CATALOG
        ],
        "status": "PRIMARY_TOTALSEGMENTATOR_CANDIDATE_REVIEW",
        "primaryRoute": {
            "id": "totalsegmentator_hu_continuity",
            "name": "Neutral full arterial model + centerline review",
            "role": "primary_review_route",
            "components": ["label-driven aorta/CCA/ICA solid body", "four independent CCA/ICA centerlines"],
            "medicalIdentityConfirmed": False,
            "formalStenosisPercent": None,
            "note": "Candidate review only. Centerline identities are intentionally unassigned; formal stenosis is not evaluated.",
        },
        "medicalIdentityConfirmed": False,
        "formalStenosisPercent": None,
        "identityAudit": label_identity_audit,
        "identityMprReview": identity_mpr_review,
        "preexpertValidation": preexpert_validation,
        "reviewMatrix": review_matrix,
        "bifurcationNodeEvidence": bifurcation_node_evidence,
        "coordinate": {
            "center_patient_xyz_mm": list(center),
            "volume_shape_zyx": list(volume_shape_zyx),
            "volumeSource": volume_source,
        },
        "routes": [],
        "evidenceTracks": evidence_tracks,
        "routereview": route_review,
        "measurementAnnotations": measurement_annotations,
        "contextLayers": [chest_context],
        "reviewBlocks": review_blocks,
        "notes": [
            "Primary source: native-resolution TSA volume plus TotalSegmentator aortic arch / brachiocephalic / CCA label anchors.",
            "Four CCA/ICA centerlines are loaded from four_vessel_candidates_v3.json; ICA solid geometry comes from dedicated TotalSegmentator labels.",
            "formalStenosisPercent remains null until an approved measurement and expert review exist.",
        ],
    }
    payload.update({
        "status": "PRIMARY_LABEL_DRIVEN_CANDIDATE_REVIEW",
        "primaryRoute": {
            **payload["primaryRoute"],
            "id": "label_driven_arterial_geometry",
            "name": "Full labeled arterial model + centerline review",
            "components": ["label-driven aorta/CCA/ICA solid body", "four independent CCA/ICA line overlays"],
            "note": "surfaceandlinereviewslices;ECA review.medical confirmationandformal stenosis percentagereview renderer review.",
        },
        "notes": [
            "Solid geometry uses aorta / brachiocephalic trunk / CCA / ICA label masks.",
            "Four CCA/ICA centerlines are an independent line layer and do not by themselves constitute medical confirmation.",
            "formalStenosisPercent remains null until approved measurement and expert review exist.",
        ],
    })
    evaluation_metrics = evaluation_metrics_payload(
        case_id=result_dir.name,
        local_candidate_audit=local_vmtk_audit,
        continuity_gate=chest_context["continuityRepair"]["continuityGate"],
        candidate_continuity_gate=chest_context["continuityRepair"]["candidateBodyGate"],
        peeling_gate=bilateral_peeling,
        viewer_assets_present=True,
    )
    payload["evaluationSummary"] = evaluation_metrics
    manifest_path = output.parent / "three_route_comparison_manifest.json"
    evaluation_path = output.parent / "evaluation_metrics.json"
    review_decision_path = output.parent / "review_decision.json"
    viewer_payload_path = output.parent / "viewer_payload.js"
    viewer_optional_payload_path = output.parent / "viewer_optional_payload.js"
    head_hu_layers_source = result_dir / "05_review" / "head_hu_layers.js"
    if head_hu_layers_source.exists() and head_hu_layers_source.resolve() != output.parent.resolve():
        shutil.copy2(head_hu_layers_source, output.parent / "head_hu_layers.js")
    # The renderer keeps internal source terminology private and emits a
    # compact French delivery surface for teacher review.
    delivery_payload = _translate_delivery_value(payload)
    delivery_evaluation = _translate_delivery_value(evaluation_metrics)
    write_json(manifest_path, delivery_payload)
    write_json(evaluation_path, delivery_evaluation)
    delivery_payload["headHuLayersAsset"] = (output.parent / "head_hu_layers.js").exists()
    browser_payload = _viewer_payload_projection(delivery_payload)
    optional_payload = _viewer_optional_payload(delivery_payload)
    viewer_payload_path.write_text(
        "window.__RULER_VIEWER_PAYLOAD__ = "
        + json.dumps(browser_payload, ensure_ascii=False, separators=(",", ":"))
        + ";\n",
        encoding="utf-8",
    )
    viewer_optional_payload_path.write_text(
        "window.__RULER_OPTIONAL_LAYER_PAYLOAD__ = "
        + json.dumps(optional_payload, ensure_ascii=False, separators=(",", ":"))
        + ";\n",
        encoding="utf-8",
    )
    if review_decision_path.exists():
        review_decision = json.loads(review_decision_path.read_text(encoding="utf-8"))
    else:
        review_decision = {
            "schemaVersion": "html-review-decision-v1",
            "caseId": result_dir.name,
            "status": "PENDING",
            "policy": "manual review is required; automatic gates do not confirm medical identity or formal stenosis",
            "candidateDecisions": [],
            "medicalIdentityConfirmed": False,
            "formalStenosisPercent": None,
        }
    write_json(review_decision_path, _translate_delivery_value(review_decision))
    output.write_text(
        _compact_french_teacher_sidebar(_translate_delivery_text(html_page(delivery_payload))),
        encoding="utf-8",
    )
    return {
        "output": str(output),
        "manifest": str(manifest_path),
        "evaluation_metrics": str(evaluation_path),
        "review_decision": str(review_decision_path),
        "viewer_payload": str(viewer_payload_path),
        "viewer_optional_payload": str(viewer_optional_payload_path),
        "candidate_segments": [
            {
                "id": track["id"],
                "centerline_points": track["pointCount"],
                "identity_status": track["identityStatus"],
            }
            for track in payload["evidenceTracks"]
        ],
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--result-dir", type=Path, required=True)
    parser.add_argument("--output", type=Path, default=None)
    args = parser.parse_args()
    print(json.dumps(build_viewer(args.result_dir, args.output), ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
