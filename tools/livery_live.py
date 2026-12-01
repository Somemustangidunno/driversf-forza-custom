"""Live police livery editor: a page in the browser that redraws a car's white paint as you edit the shapes.

    uv run python tools/livery_live.py [--port 8765]      then open http://127.0.0.1:8765

Pick a police car (tools/batches/police.txt) and a LOD; the page shows the converter's own result (police.apply) from the driver's
side, front on the left. Draw, with a click for each point and Enter (or a double click) to close a shape:
  door   the door's outline (police-livery.json "door_poly": no door finder, the badge in its middle)
  add    white goes here ("fill")        remove   the white is cut out of here ("clear")
Drag a point to move it, right-click a point to delete it. Every change converts the car again (a few seconds) and redraws it.
Save writes the car's entry in tools/batches/police-livery.json, which the next police build reads. The picture is a flat shaded view
of the mesh, not the game's lighting: the in-game look still needs an install.
"""

from __future__ import annotations

import argparse
import base64
import io
import json
import re
import sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

from dsfforza import REPO
from dsfforza.convert import forza_materials as fm
from dsfforza.convert import police
from dsfforza.convert.forza2dsf.car import load_car

PPM = 420  # picture pixels per metre
MARGIN = 20
CACHE_DIR = REPO / "out" / "cache"
CARS: dict = {}  # media -> (ForzaCar, extent)


def police_list() -> list[tuple[str, str]]:
    out = []
    for line in (REPO / "tools" / "batches" / "police.txt").read_text(encoding="utf-8").splitlines():
        parts = line.split("#")[0].split()
        if len(parts) >= 2:
            out.append((parts[0], parts[1]))
    return out


def find_folder(name: str) -> Path:
    for game in ("fm4", "fh1", "fh2"):
        for p in (CACHE_DIR / game).iterdir():
            if p.name.lower() == name.lower():
                return p
    raise FileNotFoundError(name)


def car_of(name: str):
    if name not in CARS:
        car = load_car(find_folder(name), name.lower())
        pts = []
        for s in car.body:
            for sub in s.subsections:
                if sub.lod == 1:
                    pts.append(police._positions(s, sub))
        p = np.concatenate([q for q in pts if len(q)])
        CARS[name] = (car, (float(p[:, 2].min()), float(p[:, 2].max()), float(p[:, 1].min()), float(p[:, 1].max())))
    return CARS[name]


def editable(tweaks: dict) -> dict:
    """The shapes of a tweaks dict as the page edits them: {"door": [[z, y]...] | None, "fill": [...], "clear": [...]}."""
    return {
        "door": tweaks.get("door_poly"),
        "fill": [b["poly"] for b in tweaks.get("fill", ()) if "poly" in b],
        "clear": [b["poly"] for b in tweaks.get("clear", ()) if "poly" in b],
    }


def merged(name: str, shapes: dict) -> dict:
    """The car's tweaks with the page's shapes in place of its polygon ones (boxes in door fractions are kept)."""
    tw = json.loads(json.dumps(police.tweaks_for(name)))
    for key in ("fill", "clear"):
        tw[key] = [b for b in tw.get(key, ()) if "poly" not in b] + [{"poly": p} for p in shapes.get(key, ()) if len(p) >= 3]
    if shapes.get("door") and len(shapes["door"]) >= 3:
        tw["door_poly"] = shapes["door"]
    else:
        tw.pop("door_poly", None)
    return tw


def draw(body, lod: int, extent) -> Image.Image:
    navy = police._star_masks(police.vanilla_assets())[2]
    z0, z1, y0, y1 = extent
    W, H = int((z1 - z0) * PPM) + 2 * MARGIN, int((y1 - y0) * PPM) + 2 * MARGIN
    tris = []
    for s in body:
        n = s.name.lower()
        for sub in s.subsections:
            if sub.lod != lod and not (lod == 1 and sub.lod == 0):
                continue
            pool = s.vertices_for(sub)
            if sub.material == "dsf_paintpanel":
                base, layer = (240, 240, 244), 2
            elif n == "police_star":
                base, layer = (tuple(navy) if sub.material == police.panel_name(navy) else (240, 240, 244)), 3
            else:
                m = fm.resolve(s, sub)
                layer = 0
                if "glass" in n or "lexan" in n:
                    base = (70, 90, 110)
                elif m.role == fm.PAINT:
                    base = (60, 60, 66)
                else:
                    base = (110, 90, 70) if n.startswith("mirror") else (95, 95, 95)
            for t in sub.triangles():
                p = np.array([pool[i].position for i in t])
                nrm = np.cross(p[1] - p[0], p[2] - p[0])
                ln = np.linalg.norm(nrm)
                if ln < 1e-12 or p[:, 0].mean() >= 0:  # the driver's side (-x)
                    continue
                shade = 0.55 + 0.45 * abs(nrm[0] / ln)
                tris.append((layer, float(-p[:, 0].mean()), p, tuple(int(c * shade) for c in base)))
    img = Image.new("RGB", (W, H), (150, 160, 170))
    d = ImageDraw.Draw(img)
    tris.sort(key=lambda r: (r[0], r[1]))
    for _, _, p, col in tris:
        d.polygon([((z - z0) * PPM + MARGIN, (y1 - y) * PPM + MARGIN) for z, y in zip(p[:, 2], p[:, 1])], fill=col)
    return img


def render(name: str, lod: int, shapes: dict | None) -> dict:
    car, extent = car_of(name)
    kind = dict(police_list()).get(name.lower(), "regular")
    base = police.tweaks_for(name)
    tw = merged(name, shapes) if shapes is not None else base
    body, rep = police.apply(car.body, kind=kind, tweaks=tw)
    img = draw(body, lod, extent)
    buf = io.BytesIO()
    img.save(buf, "PNG")
    return {
        "png": base64.b64encode(buf.getvalue()).decode(),
        "extent": extent,
        "ppm": PPM,
        "margin": MARGIN,
        "shapes": editable(tw),
        "white": rep["white_triangles"],
        "frame": rep.get("frame", {}).get("door"),
    }


def save(name: str, shapes: dict) -> None:
    path = police.LIVERY_FILE
    data = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
    entry = data.setdefault(name.lower(), {})
    tw = merged(name, shapes)
    for key in ("fill", "clear"):
        entry[key] = tw.get(key, [])
    if "door_poly" in tw:
        entry["door_poly"] = [[round(z, 3), round(y, 3)] for z, y in tw["door_poly"]]
    else:
        entry.pop("door_poly", None)
    for key in ("fill", "clear"):
        entry[key] = [{"poly": [[round(z, 3), round(y, 3)] for z, y in b["poly"]]} if "poly" in b else b for b in entry[key]]
    path.write_text(json.dumps(data), encoding="utf-8")


class Handler(BaseHTTPRequestHandler):
    def _send(self, code: int, body: bytes, ctype: str) -> None:
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):  # noqa: N802
        if self.path == "/":
            self._send(200, PAGE.replace("/*CARS*/[]", json.dumps(police_list())).encode(), "text/html; charset=utf-8")
        else:
            self._send(404, b"not found", "text/plain")

    def do_POST(self):  # noqa: N802
        try:
            req = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))))
            if self.path == "/render":
                out = render(req["car"], int(req.get("lod", 1)), req.get("shapes"))
            elif self.path == "/save":
                save(req["car"], req["shapes"])
                out = {"saved": True}
            else:
                return self._send(404, b"not found", "text/plain")
            self._send(200, json.dumps(out).encode(), "application/json")
        except Exception as e:  # noqa: BLE001
            self._send(500, json.dumps({"error": repr(e)}).encode(), "application/json")

    def log_message(self, *args):  # quiet
        pass


PAGE = r"""<!doctype html><meta charset="utf-8"><title>Live livery editor</title>
<style>
body{margin:0;font:14px system-ui,sans-serif;background:#1c1f24;color:#ddd}
#bar{display:flex;gap:8px;align-items:center;padding:8px;background:#2a2f36;flex-wrap:wrap}
button,select{background:#3a424c;color:#eee;border:1px solid #556;padding:5px 10px;border-radius:4px;cursor:pointer}
button.on{background:#2f6fd0}
#wrap{overflow:auto;height:calc(100vh - 92px)}
canvas{display:block;cursor:crosshair}
#st{padding:4px 10px;color:#9ab}
</style>
<div id="bar">
 <select id="car"></select>
 <select id="lod"><option>1</option><option>2</option><option>3</option><option>4</option><option>5</option></select> LOD
 <button data-m="door">door outline</button><button data-m="fill">add white</button><button data-m="clear">remove white</button>
 <button id="undo">undo shape</button><button id="reset">reset to saved</button><button id="save">Save</button>
</div><div id="st"></div><div id="wrap"><canvas id="c"></canvas></div>
<script>
const CARS=/*CARS*/[];
const $=id=>document.getElementById(id), cv=$('c'), ctx=cv.getContext('2d');
let img=new Image(), info=null, shapes={door:null,fill:[],clear:[]}, mode='door', cur=[], drag=null, busy=false, again=false, dirty=false;
const COL={door:'#3af',fill:'#f4f',clear:'#f33'};
for(const [n,k] of CARS){const o=document.createElement('option');o.value=n;o.textContent=n+'  ('+k+')';$('car').appendChild(o)}
function setMode(m){mode=m;cur=[];document.querySelectorAll('[data-m]').forEach(b=>b.classList.toggle('on',b.dataset.m==m));paint()}
document.querySelectorAll('[data-m]').forEach(b=>b.onclick=()=>setMode(b.dataset.m));
const toPx=(z,y)=>[(z-info.extent[0])*info.ppm+info.margin,(info.extent[3]-y)*info.ppm+info.margin];
const toM=(x,y)=>[(x-info.margin)/info.ppm+info.extent[0],info.extent[3]-(y-info.margin)/info.ppm];
function outline(pts,col,closed){if(!pts||!pts.length)return;ctx.strokeStyle=col;ctx.lineWidth=2;ctx.beginPath();
 pts.forEach((p,i)=>{const [x,y]=toPx(p[0],p[1]);i?ctx.lineTo(x,y):ctx.moveTo(x,y)});if(closed)ctx.closePath();ctx.stroke();
 ctx.fillStyle=col;pts.forEach(p=>{const [x,y]=toPx(p[0],p[1]);ctx.fillRect(x-3,y-3,6,6)})}
function paint(){if(!info)return;cv.width=img.width;cv.height=img.height;ctx.drawImage(img,0,0);
 outline(shapes.door,COL.door,true);shapes.fill.forEach(s=>outline(s,COL.fill,true));shapes.clear.forEach(s=>outline(s,COL.clear,true));outline(cur,COL[mode],false)}
async function post(url,body){const r=await fetch(url,{method:'POST',body:JSON.stringify(body)});return r.json()}
async function render(useShapes){if(busy){again=true;return}busy=true;$('st').textContent='converting…';const t=performance.now();
 const r=await post('/render',{car:$('car').value,lod:+$('lod').value,shapes:useShapes?shapes:null});busy=false;
 if(r.error){$('st').textContent=r.error;return}
 info=r;if(!useShapes)shapes=r.shapes;img.onload=()=>{paint();$('st').textContent=r.white+' white triangles, door box '+JSON.stringify(r.frame)+', '+((performance.now()-t)/1000).toFixed(1)+' s'+(dirty?'  (unsaved)':'')};
 img.src='data:image/png;base64,'+r.png;if(again){again=false;render(true)}}
function changed(){dirty=true;render(true)}
function pos(e){const b=cv.getBoundingClientRect();return [e.clientX-b.left,e.clientY-b.top]}
function hit(x,y){const all=[['door',null,shapes.door],...shapes.fill.map((s,i)=>['fill',i,s]),...shapes.clear.map((s,i)=>['clear',i,s])];
 for(const [k,i,s] of all){if(!s)continue;for(let j=0;j<s.length;j++){const [px,py]=toPx(s[j][0],s[j][1]);if(Math.hypot(px-x,py-y)<9)return {k,i,j}}}return null}
const list=h=>h.k=='door'?shapes.door:shapes[h.k][h.i];
cv.onmousedown=e=>{if(!info)return;const [x,y]=pos(e);const h=hit(x,y);
 if(e.button==2&&h){const s=list(h);s.splice(h.j,1);if(s.length<3){if(h.k=='door')shapes.door=null;else shapes[h.k].splice(h.i,1)}changed();return}
 if(e.button==0&&h&&!cur.length){drag=h;return}
 if(e.button==0)cur.push(toM(x,y).map(v=>Math.round(v*1000)/1000));paint()};
cv.onmousemove=e=>{if(!drag)return;const [x,y]=pos(e);list(drag)[drag.j]=toM(x,y).map(v=>Math.round(v*1000)/1000);paint()};
cv.onmouseup=()=>{if(drag){drag=null;changed()}};
cv.oncontextmenu=e=>e.preventDefault();
function close(){if(cur.length>=3){if(mode=='door')shapes.door=cur;else shapes[mode].push(cur);cur=[];changed()}}
cv.ondblclick=()=>{cur.pop();close()};
document.onkeydown=e=>{if(e.key=='Enter')close();if(e.key=='Escape'){cur=[];paint()}};
$('undo').onclick=()=>{if(mode=='door')shapes.door=null;else shapes[mode].pop();changed()};
$('reset').onclick=()=>{dirty=false;render(false)};
$('save').onclick=async()=>{await post('/save',{car:$('car').value,shapes});dirty=false;$('st').textContent='saved to police-livery.json'};
$('car').onchange=()=>{dirty=false;cur=[];render(false)};$('lod').onchange=()=>render(true);
setMode('door');render(false);
</script>"""


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--port", type=int, default=8765)
    args = ap.parse_args()
    server = ThreadingHTTPServer(("127.0.0.1", args.port), Handler)
    print(f"http://127.0.0.1:{args.port}  (Ctrl+C to stop)")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    return 0


if __name__ == "__main__":
    sys.exit(main())
