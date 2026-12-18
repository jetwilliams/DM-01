#!/usr/bin/env python3
"""George recipe editor. Runs on the camera, used from a browser.

Pick a frame the camera has shot (its flat copy, the raw negative), move the
sliders, and see it developed with the real pipeline (dmlook). Save the
result as the camera's recipe, or as a named preset to come back to.

The camera keeps working while this runs: editing reads the flat copies on the
card and never touches the sensor. LIVE is the exception. It borrows the
sensor from dm01.service for as long as it's on, and hands it back when you
switch it off, leave the page, or after LIVE_IDLE seconds without a request.

  views    RAW        the flat copy as shot
           DEVELOPED  the whole frame, developed at preview size
           100%       the centre, developed at full resolution: the only
                      view where grain and sharpening look as they print

    python3 dmedit.py          then open http://dm01.local:8080/
"""

import io
import json
import os
import re
import subprocess
import threading
import time
import urllib.parse
from http import server
from pathlib import Path
from socketserver import ThreadingMixIn

from PIL import Image

import dmlook

PORT = 8080
FLAT = Path("/photos/V2/FLAT")
PRESETS = Path(dmlook.__file__).with_name("presets")
PREVIEW = 4              # JPEG draft scale: 4056x3040 -> 1014x760, fast to decode
CROP = (1200, 900)       # the 100% view
LIVE_IDLE = 60.0
NEG = re.compile(r"(?:DM|GEORGE)_\d{4,}_FLAT\.jpg$")
NAME = re.compile(r"^[A-Za-z0-9 _-]{1,40}$")

LOOK = dmlook.LOOK
develop_lock = threading.Lock()
_cache = {}


def frames():
    try:
        return sorted((n for n in os.listdir(FLAT) if NEG.match(n)), reverse=True)
    except OSError:
        return []


def source(name, full=False):
    """The flat copy, decoded at preview size (or full) and kept for reuse."""
    if not NEG.match(name or ""):
        raise FileNotFoundError(name)
    key = (name, full)
    if key not in _cache:
        if len(_cache) > 6:
            _cache.clear()
        im = Image.open(FLAT / name)
        if not full:
            im.draft("RGB", (im.width // PREVIEW, im.height // PREVIEW))
        _cache[key] = im.convert("RGB")
    return _cache[key]


def small(name):
    """Half the preview size, for redrawing while a slider is moving."""
    key = (name, "small")
    if key not in _cache:
        im = source(name)
        _cache[key] = im.resize((im.width // 2, im.height // 2), Image.BILINEAR)
    return _cache[key]


def turn(img, rot):
    """Clockwise, in quarter turns. View only: the files are never changed."""
    return img.rotate(-rot, expand=True) if rot in (90, 180, 270) else img


def jpeg(img, q=85):
    buf = io.BytesIO()
    img.save(buf, "JPEG", quality=q)
    return buf.getvalue()


def developed(img):
    with develop_lock:
        return dmlook.develop(img)


def centre(img):
    w, h = CROP
    x, y = (img.width - w) // 2, (img.height - h) // 2
    return img.crop((x, y, x + w, y + h))


# --- live: borrows the sensor from the camera ------------------------------

class Live:
    def __init__(self):
        self.cam = None
        self.lock = threading.Lock()
        self.seen = 0.0
        threading.Thread(target=self._watch, daemon=True).start()

    def start(self):
        with self.lock:
            if self.cam is None:
                subprocess.run(["sudo", "-n", "systemctl", "stop", "dm01"])
                from picamera2 import Picamera2
                self.cam = Picamera2()
                from libcamera import Transform
                self.cam.configure(self.cam.create_video_configuration(
                    main={"size": (1014, 760), "format": "RGB888"},
                    transform=Transform(hflip=1, vflip=1)))   # as capture.py
                self.cam.start()
            self.seen = time.monotonic()

    def stop(self):
        with self.lock:
            if self.cam is not None:
                try:
                    self.cam.stop()
                    self.cam.close()
                finally:
                    self.cam = None
                    subprocess.run(["sudo", "-n", "systemctl", "start", "dm01"])

    def frame(self):
        with self.lock:
            if self.cam is None:
                return None
            self.seen = time.monotonic()
            arr = self.cam.capture_array("main")
        return Image.fromarray(arr[:, :, ::-1])     # BGR -> RGB

    def _watch(self):
        while True:
            time.sleep(5)
            if self.cam is not None and time.monotonic() - self.seen > LIVE_IDLE:
                self.stop()


live = Live()


# --- page --------------------------------------------------------------------

SLIDERS = [
    ("contrast", "CONTRAST", 50, 260, 1), ("black", "BLACK POINT", 0, 90, 1),
    ("white", "WHITE POINT", 160, 255, 1), ("gamma", "GAMMA", 0.4, 2.0, 0.02),
    ("scurve", "S-CURVE", 0, 100, 1), ("sharpen", "SHARPEN", 0, 150, 1),
    ("grain", "GRAIN", 0, 80, 1), ("grainsize", "GRAIN SIZE", 1, 6, 1),
    ("vignette", "VIGNETTE", 0, 100, 1), ("vigsize", "VIG RADIUS", 30, 100, 1),
    ("bloom", "HALATION", 0, 100, 1), ("diffuse", "DIFFUSION", 0, 100, 1),
]
MIX = [("mix_r", "RED", 0, 200, 1), ("mix_g", "GREEN", 0, 200, 1),
       ("mix_b", "BLUE", 0, 200, 1)]
# One-click colour filters, as on black-and-white film. r/g/b weights.
FILTERS = {"NONE": (30, 59, 11), "YELLOW": (45, 50, 5), "ORANGE": (60, 38, 2),
           "RED": (90, 10, 0), "GREEN": (20, 75, 5), "BLUE": (15, 30, 55)}


def page():
    def slider_rows(items):
        return "".join(
            f'<div class="row"><label>{lab}</label>'
            f'<input type="range" id="{k}" min="{lo}" max="{hi}" step="{st}">'
            f'<span class="val" id="v_{k}">–</span></div>'
            for k, lab, lo, hi, st in items)
    rows = slider_rows(SLIDERS)
    mix = slider_rows(MIX)
    filters = "".join(f'<button class="f" data-f="{n}">{n}</button>' for n in FILTERS)
    keys = json.dumps([k for k, *_ in SLIDERS + MIX])
    fjson = json.dumps(FILTERS)
    return f"""<!doctype html>
<html><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>George Recipe</title><style>
  :root {{ --w:#f2f2f2; --m:#8c8c8c; --e:#333; --d:#111; }}
  * {{ box-sizing:border-box; }}
  body {{ margin:0; background:#000; color:var(--w); height:100vh; display:flex; flex-direction:column;
          font-family:"DejaVu Sans Mono",ui-monospace,Menlo,monospace; }}
  header {{ display:flex; justify-content:space-between; align-items:center; gap:12px;
            padding:10px 18px; border-bottom:1px solid var(--e); }}
  .mark {{ font-weight:700; letter-spacing:.18em; }}
  .sub {{ color:var(--m); letter-spacing:.2em; font-size:11px; margin-left:12px; }}
  main {{ flex:1; display:flex; gap:16px; padding:12px 18px; min-height:0; }}
  .stage {{ flex:1; display:flex; flex-direction:column; min-width:0; gap:8px; }}
  .bar {{ display:flex; gap:6px; align-items:center; }}
  button, select {{ font:inherit; font-size:11px; letter-spacing:.14em; color:var(--m);
            background:transparent; border:1px solid var(--e); padding:7px 10px; cursor:pointer; }}
  button.on {{ background:var(--w); color:#000; border-color:var(--w); font-weight:700; }}
  button:hover {{ color:var(--w); }}
  select {{ flex:1; min-width:0; background:#000; color:var(--w); }}
  .imgwrap {{ flex:1; position:relative; display:flex; align-items:center; justify-content:center;
              border:1px solid var(--e); background:#050505; min-height:0; overflow:auto; }}
  .imgwrap img {{ max-width:100%; max-height:100%; display:block; }}
  .imgwrap.full img {{ max-width:none; max-height:none; }}
  #busy {{ position:absolute; top:8px; right:10px; font-size:10px; letter-spacing:.2em; color:var(--m); }}
  aside {{ width:340px; flex:0 0 340px; display:flex; flex-direction:column; overflow-y:auto; }}
  .lab {{ color:var(--m); font-size:10px; letter-spacing:.22em; margin:6px 0; }}
  .row {{ display:grid; grid-template-columns:96px 1fr 42px; align-items:center; gap:8px; margin:4px 0; }}
  .row label {{ font-size:10px; color:var(--m); letter-spacing:.12em; }}
  .val {{ font-size:11px; text-align:right; font-variant-numeric:tabular-nums; }}
  input[type=range] {{ -webkit-appearance:none; appearance:none; height:2px; background:var(--e); outline:none; }}
  input[type=range]::-webkit-slider-thumb {{ -webkit-appearance:none; width:10px; height:16px; background:var(--w); cursor:pointer; }}
  input[type=range]::-moz-range-thumb {{ width:10px; height:16px; background:var(--w); border:0; cursor:pointer; }}
  .save {{ width:100%; margin-top:10px; padding:13px; background:var(--w); color:#000; font-weight:700; border:0; font-size:12px; }}
  .wide {{ width:100%; margin-top:6px; }}
  .presets {{ display:flex; gap:6px; margin-top:6px; }}
  .filters {{ display:grid; grid-template-columns:repeat(3,1fr); gap:4px; margin-bottom:6px; }}
  .filters button {{ padding:5px 4px; font-size:10px; }}
  footer {{ padding:6px 18px; border-top:1px solid var(--e); color:var(--m); font-size:10px;
            letter-spacing:.16em; display:flex; justify-content:space-between; }}
</style></head><body>
<header>
  <div><span class="mark">George</span><span class="sub">RECIPE</span></div>
  <div><button id="rot">ROTATE &#8635; 0&deg;</button> <button id="live">LIVE: OFF</button></div>
</header>
<main>
  <div class="stage">
    <div class="bar">
      <button id="prev">&larr;</button>
      <select id="frame"></select>
      <button id="next">&rarr;</button>
    </div>
    <div class="bar">
      <button data-v="raw">RAW</button>
      <button data-v="dev" class="on">DEVELOPED</button>
      <button data-v="crop">100%</button>
      <button data-v="split">RAW | DEVELOPED</button>
    </div>
    <div class="imgwrap" id="wrap"><img id="img"><span id="busy"></span></div>
  </div>
  <aside>
    <div class="lab">B&amp;W MIX</div>
    <div class="filters">{filters}</div>
    {mix}
    <div class="lab" style="margin-top:12px">RECIPE</div>
    {rows}
    <button class="save" id="save">SAVE TO CAMERA</button>
    <button class="wide" id="revert">REVERT TO CAMERA RECIPE</button>
    <div class="lab" style="margin-top:16px">PRESETS</div>
    <div class="presets"><select id="plist"></select><button id="pload">LOAD</button></div>
    <button class="wide" id="psave">SAVE AS PRESET</button>
  </aside>
</main>
<footer><span id="status">&nbsp;</span><span>George</span></footer>
<script>
const KEYS = {keys};
const $ = id => document.getElementById(id);
let view = 'dev', live = false, timer = null, n = 0, rot = 0;
try {{ rot = parseInt(localStorage.getItem('rot') || '0') || 0; }} catch (e) {{}}
function showRot() {{ $('rot').innerHTML = 'ROTATE &#8635; ' + rot + '&deg;'; }}

function say(t) {{ $('status').textContent = t; }}
function frameName() {{ return $('frame').value; }}

function render() {{
  const t = ++n, f = encodeURIComponent(frameName()), stamp = Date.now() + '&rot=' + rot;
  let src;
  if (live) src = '/live.jpg?raw=' + (view === 'raw' ? 1 : 0) + '&t=' + stamp;
  else if (view === 'split') src = '/split.jpg?f=' + f + '&t=' + stamp;
  else src = '/' + (view === 'raw' ? 'raw' : view === 'crop' ? 'crop' : 'dev') + '.jpg?f=' + f + '&t=' + stamp;
  $('wrap').classList.toggle('full', view === 'crop' && !live);
  $('busy').textContent = view === 'raw' ? '' : 'DEVELOPING';
  const img = new Image();
  img.onload = () => {{ if (t === n) {{ $('img').src = img.src; $('busy').textContent = ''; }}
                        if (live) setTimeout(render, 150); }};
  img.onerror = () => {{ $('busy').textContent = ''; if (live) setTimeout(render, 1000); }};
  img.src = src;
}}

async function loadFrames() {{
  const list = await (await fetch('/frames')).json();
  $('frame').innerHTML = list.map(f => `<option>${{f}}</option>`).join('');
  if (!list.length) say('NO FRAMES ON THE CARD YET');
}}
$('frame').onchange = render;
$('rot').onclick = () => {{
  rot = (rot + 90) % 360; showRot();
  try {{ localStorage.setItem('rot', rot); }} catch (e) {{}}
  if (!live) render();
}};
$('prev').onclick = () => {{ const s = $('frame'); if (s.selectedIndex < s.length - 1) {{ s.selectedIndex++; render(); }} }};
$('next').onclick = () => {{ const s = $('frame'); if (s.selectedIndex > 0) {{ s.selectedIndex--; render(); }} }};

document.querySelectorAll('[data-v]').forEach(b => b.onclick = () => {{
  view = b.dataset.v;
  document.querySelectorAll('[data-v]').forEach(x => x.classList.toggle('on', x === b));
  if (!live) render();
}});

function show(look) {{
  for (const k of KEYS) {{ $(k).value = look[k]; $('v_' + k).textContent = look[k]; }}
}}
async function pull() {{ show(await (await fetch('/look')).json()); }}
const FILTERS = {fjson};
document.querySelectorAll('[data-f]').forEach(b => b.onclick = () => {{
  const [r, g, bl] = FILTERS[b.dataset.f];
  for (const [k, v] of [['mix_r', r], ['mix_g', g], ['mix_b', bl]]) {{
    $(k).value = v; $('v_' + k).textContent = v; pending[k] = v;
  }}
  pump();
}});

// Live while dragging: one request in flight at a time, always with the
// latest slider values. While a slider moves, the DEVELOPED view redraws at
// half size (fast); letting go redraws it sharp.
let pending = {{}}, busy = false;
function loadImg(src) {{
  return new Promise(res => {{ const i = new Image(); i.onload = () => res(i); i.onerror = () => res(null); i.src = src; }});
}}
async function pump() {{
  if (busy || !Object.keys(pending).length) return;
  busy = true;
  const qs = Object.entries(pending).map(([k, v]) => k + '=' + encodeURIComponent(v)).join('&');
  pending = {{}};
  await fetch('/look?' + qs, {{method:'POST'}});
  if (!live && view === 'dev') {{
    const i = await loadImg('/dev.jpg?small=1&f=' + encodeURIComponent(frameName()) + '&rot=' + rot + '&t=' + Date.now());
    if (i) $('img').src = i.src;
  }}
  busy = false;
  if (Object.keys(pending).length) pump();
  else if (!live && view !== 'raw') render();
}}
for (const k of KEYS) {{
  $(k).addEventListener('input', e => {{
    $('v_' + k).textContent = e.target.value;
    pending[k] = e.target.value;
    pump();
  }});
}}

$('save').onclick = async () => {{
  const r = await (await fetch('/save', {{method:'POST'}})).json();
  say(r.ok ? 'SAVED TO CAMERA: NEXT FRAMES DEVELOP WITH THIS RECIPE' : 'SAVE FAILED: ' + r.error);
}};
$('revert').onclick = async () => {{
  show(await (await fetch('/revert', {{method:'POST'}})).json()); render(); say('BACK TO THE CAMERA RECIPE');
}};

async function presets() {{
  const list = await (await fetch('/presets')).json();
  $('plist').innerHTML = list.length ? list.map(p => `<option>${{p}}</option>`).join('') : '<option value="">NONE YET</option>';
}}
$('psave').onclick = async () => {{
  const name = prompt('Preset name');
  if (!name) return;
  const r = await (await fetch('/preset?name=' + encodeURIComponent(name), {{method:'POST'}})).json();
  say(r.ok ? 'PRESET SAVED: ' + name.toUpperCase() : 'PRESET NOT SAVED: ' + r.error);
  presets();
}};
$('pload').onclick = async () => {{
  const name = $('plist').value; if (!name) return;
  show(await (await fetch('/preset/load?name=' + encodeURIComponent(name), {{method:'POST'}})).json());
  render(); say('PRESET LOADED: ' + name.toUpperCase() + ' (NOT ON THE CAMERA UNTIL SAVED)');
}};

$('live').onclick = async () => {{
  live = !live;
  $('live').classList.toggle('on', live);
  $('live').textContent = live ? 'LIVE: ON' : 'LIVE: OFF';
  if (live) {{
    say('LIVE: STARTING THE SENSOR. THE CAMERA IS PAUSED UNTIL YOU SWITCH THIS OFF');
    await fetch('/live/start', {{method:'POST'}});
    render();
  }} else {{
    await fetch('/live/stop', {{method:'POST'}});
    say('LIVE OFF: CAMERA BACK ON'); render();
  }}
}};
addEventListener('pagehide', () => {{ if (live) navigator.sendBeacon('/live/stop'); }});

(async () => {{ showRot(); await pull(); await loadFrames(); await presets(); render(); }})();
</script></body></html>
"""


# --- server ------------------------------------------------------------------

class Handler(server.BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def _send(self, body, ctype="application/json", code=200):
        if isinstance(body, (dict, list)):
            body = json.dumps(body)
        if isinstance(body, str):
            body = body.encode()
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def _q(self):
        path, _, qs = self.path.partition("?")
        return path, {k: v[0] for k, v in urllib.parse.parse_qs(qs).items()}

    def do_GET(self):
        path, q = self._q()
        rot = int(q.get("rot", "0")) if q.get("rot", "0").isdigit() else 0
        try:
            if path == "/":
                self._send(page(), "text/html; charset=utf-8")
            elif path == "/frames":
                self._send(frames())
            elif path == "/look":
                self._send(LOOK)
            elif path == "/presets":
                self._send(sorted(p.stem for p in PRESETS.glob("*.json")))
            elif path == "/raw.jpg":
                self._send(jpeg(turn(source(q.get("f")), rot)), "image/jpeg")
            elif path == "/dev.jpg":
                img = small(q.get("f")) if q.get("small") == "1" else source(q.get("f"))
                self._send(jpeg(turn(developed(img), rot), 80), "image/jpeg")
            elif path == "/crop.jpg":
                self._send(jpeg(turn(developed(centre(source(q.get("f"), full=True))), rot), 92),
                           "image/jpeg")
            elif path == "/split.jpg":
                raw = source(q.get("f"))
                dev = turn(developed(raw).convert("RGB"), rot)
                raw = turn(raw, rot)
                both = Image.new("RGB", (raw.width * 2 + 8, raw.height))
                both.paste(raw, (0, 0))
                both.paste(dev, (raw.width + 8, 0))
                self._send(jpeg(both), "image/jpeg")
            elif path == "/live.jpg":
                img = live.frame()
                if img is None:
                    self._send({"error": "live is off"}, code=409)
                else:
                    self._send(jpeg(turn(img if q.get("raw") == "1" else developed(img), rot), 80),
                               "image/jpeg")
            else:
                self.send_error(404)
        except FileNotFoundError:
            self.send_error(404)

    def do_POST(self):
        path, q = self._q()
        if path == "/look":
            for k, v in q.items():
                if k in LOOK:
                    LOOK[k] = float(v) if "." in v else int(float(v))
            self._send(LOOK)
        elif path == "/save":
            try:
                dmlook.save()
                self._send({"ok": True})
            except OSError as e:
                self._send({"ok": False, "error": str(e)})
        elif path == "/revert":
            dmlook.load()
            self._send(LOOK)
        elif path == "/preset":
            name = q.get("name", "").strip()
            if not NAME.match(name):
                self._send({"ok": False, "error": "letters, numbers, spaces, - and _ only"})
                return
            PRESETS.mkdir(exist_ok=True)
            (PRESETS / f"{name}.json").write_text(json.dumps(LOOK, indent=2))
            self._send({"ok": True})
        elif path == "/preset/load":
            p = PRESETS / f"{q.get('name', '')}.json"
            if NAME.match(p.stem) and p.exists():
                LOOK.update({k: v for k, v in json.loads(p.read_text()).items() if k in LOOK})
            self._send(LOOK)
        elif path == "/live/start":
            live.start()
            self._send({"ok": True})
        elif path == "/live/stop":
            live.stop()
            self._send({"ok": True})
        else:
            self.send_error(404)


class Server(ThreadingMixIn, server.HTTPServer):
    allow_reuse_address = True
    daemon_threads = True


def main():
    dmlook.load()
    print(f"George recipe editor: http://dm01.local:{PORT}/")
    try:
        Server(("", PORT), Handler).serve_forever()
    finally:
        live.stop()


if __name__ == "__main__":
    main()
