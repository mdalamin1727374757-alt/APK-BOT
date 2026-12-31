"""Ready-made 3D games: they need no AI and no internet."""
import json, re
from pathlib import Path

GAMES = {"calc": "🧮 পূর্ণ ক্যালকুলেটর", "bus": "🚌 3D বাস গেম", "truck": "🚚 3D ট্রাক গেম", "car": "🏎 3D কার রেস", "bike": "🏍 3D বাইক রেস"}
HTML = """<!doctype html><html><head><meta charset="utf-8">
<meta name="game" content="1"><meta name="viewport" content="width=device-width,initial-scale=1,user-scalable=no">
<style>body{margin:0;overflow:hidden;font-family:sans-serif;user-select:none;touch-action:none}
canvas{display:block}#hud{position:fixed;top:4px;left:8px;font-size:13px;line-height:16px;white-space:pre;color:#fff;text-shadow:0 1px 3px #000}
#cab{display:none;position:fixed;left:0;right:0;bottom:0;height:34%;background:linear-gradient(#37474f,#151b1f);border-radius:40% 40% 0 0/22% 22% 0 0;pointer-events:none}
#cab svg{opacity:.9;position:absolute;left:50%;margin-left:-90px;top:8px;width:180px;height:180px}#wheel{transition:transform .2s}
#start{position:fixed;inset:0;display:flex;flex-direction:column;align-items:center;justify-content:center;gap:10px;overflow:auto;background:#000a;color:#fff;z-index:2}
#start button{position:static;width:70vw}#start span{text-align:center;width:80vw}#start span button{width:22vw;margin:4px}
button{position:fixed;bottom:24px;width:21vw;height:64px;border:0;border-radius:14px;background:#0008;color:#fff;font-size:22px;touch-action:none}
#L,#R{width:76px}button.s{width:46px;height:44px;bottom:auto;padding:0;font-size:20px;border-radius:9px}
#GD,#GR{top:auto}button.blink{background:#ffab00}
button.pedal{bottom:18px;color:#222;font-size:16px;font-weight:bold;border:3px solid #90a4ae;background:radial-gradient(circle,#546e7a 3px,transparent 4px) 0 0/17px 17px,#cfd8dc}
#S{position:fixed;left:10px;bottom:14px;width:150px;height:150px;border-radius:50%;background:#0006;touch-action:none}#S svg{width:100%;height:100%}
#msg{display:none;position:fixed;top:40%;left:8%;right:8%;padding:20px;background:#000c;color:#fff;text-align:center;border-radius:12px}
#bar{position:fixed;bottom:10px;left:50%;transform:translateX(-50%);display:flex;gap:4px}#bar button{position:static;width:44px}#bar button.on{background:#2e7d32}
#shop{display:none;position:fixed;z-index:3;left:8%;right:8%;top:20%;padding:10px;background:#000e;color:#fff;text-align:center;border-radius:12px}
#map{position:fixed;left:50%;top:50px;margin-left:-45px;border-radius:50%;background:#0008;pointer-events:none}
#toast{display:none;position:fixed;top:146px;left:20%;right:20%;padding:6px;background:#000c;color:#fff;text-align:center;border-radius:8px;font-size:13px}
#wip{display:none;position:fixed;inset:0;pointer-events:none}#wip i{position:absolute;bottom:20%;left:30%;width:5px;height:45%;background:#111;transform-origin:bottom;animation:w 1s ease-in-out infinite alternate}#wip i+i{left:65%}
@keyframes w{from{transform:rotate(-55deg)}to{transform:rotate(55deg)}}
@media (orientation:portrait){#map{top:158px;left:auto;right:8px;margin:0}#OIL{top:104px!important;right:8px!important}
#CL{left:8px!important;top:154px!important}#T{right:auto!important;left:60px;top:154px!important}
#bar{top:204px;bottom:auto;left:8px;transform:none;width:200px;flex-wrap:wrap}#toast{top:360px}}
@media (orientation:landscape) and (max-width:750px){#map{left:248px;margin:0}#OIL{width:104px!important}
#bar{width:310px;gap:2px;justify-content:center}#bar button{width:30px!important;min-width:0;padding:0}}
@media (orientation:landscape){#bar button{width:38px}#start{gap:4px;justify-content:safe center;font-size:14px}#start h1{margin:4px;font-size:22px}
#start button{height:40px;font-size:16px;width:40vw}#start span{width:96vw}#start span button{width:14vw;margin:2px}}</style></head>
<body><div id="start"><h1>TITLE</h1>COLORS<div>জায়গা বাছুন</div><span><button data-a="0">শহর</button><button data-a="1">গ্রাম</button><button data-a="4">সেতু</button><button data-a="5">বৃষ্টি</button></span>
<button id="go" style="background:#e53935">▶ খেলা শুরু</button></div>
<div id="cab"><svg id="wheel" viewBox="0 0 100 100" fill="none" stroke="#cfd8dc" stroke-width="7"><circle cx="50" cy="50" r="42"/><path d="M9 50H91M50 50V92"/><circle cx="50" cy="50" r="11" fill="#90a4ae"/></svg></div>
<div id="shop"></div><button class="s" id="CL" style="left:164px;top:54px">🎨</button><div id="hud"></div><canvas id="map" width="90" height="90"></canvas><div id="toast"></div><div id="wip"><i></i><i></i></div>
<button class="s" id="H3" style="left:112px;top:54px">🎺</button>
<div id="bar"><button class="s" id="DR">🚪</button><button class="s" id="LG">🧳</button><button class="s" id="HD">🔧</button><button class="s" id="W">🌧</button><button class="s" id="RD">📻</button><button class="s" id="EYE">👁</button><button class="s" id="CM">📷</button><button class="s" id="WF">📶</button><button class="s" id="AC">❄</button></div><div id="msg"></div>
<button class="s" id="H" style="left:8px;top:54px">📢</button><button class="s" id="H2" style="left:60px;top:54px">📯</button>
<button class="s" id="IL" style="left:8px;top:104px">⬅</button><button class="s" id="HZ" style="left:60px;top:104px;color:#f44">▲</button><button class="s" id="IR" style="left:112px;top:104px">➡</button>
<button class="s" id="P" style="right:8px;top:54px">⏸</button><button class="s" id="V" style="right:60px;top:54px">🎥</button><button class="s" id="N" style="right:112px;top:54px">💡</button><button class="s" id="T" style="right:164px;top:54px">🛞</button>
<button class="s" id="OIL" style="right:216px;top:54px;width:120px;font-size:16px">⛽ তেল নিন</button>
<button class="s" id="GD" style="right:8px;bottom:200px;color:#40c4ff">D</button><button class="s" id="GR" style="right:8px;bottom:150px;color:#ff9100">R</button>
<div id="S"><svg viewBox="0 0 100 100" fill="none" stroke="#eceff1" stroke-width="8"><circle cx="50" cy="50" r="44"/><path d="M8 50H92M50 50V94"/><circle cx="50" cy="50" r="13" fill="#b0bec5"/><circle cx="50" cy="6" r="4" fill="#e53935" stroke="none"/></svg></div>
<button id="L" style="left:8px;display:none">◀</button><button id="R" style="left:92px;display:none">▶</button>
<button class="pedal" id="B" style="right:88px;width:90px;height:66px">ব্রেক</button><button class="pedal" id="A" style="right:12px;width:66px;height:118px">গতি</button>
<script>window.GAME=CONFIG</script><script src="three.min.js"></script><script src="drive.js"></script><script>
(function () {   // button layout editor: drag, resize, hide, save
  var KEY = window.GAME.type + ":layout", saved = null, on = false, picked = null, drag = null, items = [], bar;
  try { saved = JSON.parse(localStorage.getItem(KEY)); } catch (e) {}
  function freeze() {
    if (items.length) return;
    var found = [].slice.call(document.querySelectorAll("button[id], #S, #map")).filter(function (e) {
      return !e.closest("#start, #msg, #layout") && e.getBoundingClientRect().width > 0; });
    var rects = found.map(function (e) { var c = getComputedStyle(e); return [e.getBoundingClientRect(), c.fontSize]; });
    found.forEach(function (e, i) {
      var r = rects[i][0];
      var it = { el: e, x: r.left / innerWidth, y: r.top / innerHeight, w: r.width, h: r.height, s: 1, hide: false };
      document.body.appendChild(e);
      e.style.cssText += ";position:fixed!important;right:auto!important;bottom:auto!important;margin:0!important;transform-origin:0 0;width:" + r.width + "px!important;height:" + r.height + "px!important;font-size:" + rects[i][1];
      var k = saved && saved[e.id];
      if (k) { it.x = k.x; it.y = k.y; it.s = k.s; it.hide = k.hide; }
      items.push(it); draw(it);
    });
  }
  function draw(it) {
    var st = it.el.style;
    st.setProperty("left", Math.max(0, Math.min(innerWidth - 20, it.x * innerWidth)) + "px", "important");
    st.setProperty("top", Math.max(0, Math.min(innerHeight - 20, it.y * innerHeight)) + "px", "important");
    st.scale = it.s;
    st.visibility = it.hide && !on ? "hidden" : "visible";
    st.opacity = it.hide && on ? "0.25" : "";
    st.outline = on ? (it === picked ? "3px solid #ffeb3b" : "1px dashed #fff") : "";
  }
  function find(t) { return items.filter(function (it) { return it.el.contains(t); })[0]; }
  ["pointerdown", "pointermove", "pointerup", "pointercancel", "click"].forEach(function (name) {
    addEventListener(name, function (e) {
      if (!on || (!drag && bar && bar.contains(e.target))) return;
      e.stopPropagation(); e.preventDefault();
      if (name === "pointerdown") {
        var it = find(e.target);
        if (!it) return;
        picked = it; drag = { dx: e.clientX - it.x * innerWidth, dy: e.clientY - it.y * innerHeight };
        items.forEach(draw);
      } else if (name === "pointermove" && drag) {
        picked.x = (e.clientX - drag.dx) / innerWidth; picked.y = (e.clientY - drag.dy) / innerHeight; draw(picked);
      } else if (name !== "pointermove") drag = null;
    }, true);
  });
  function close() { on = false; picked = null; bar.remove(); items.forEach(draw); document.getElementById("start").style.display = ""; }
  function act(what) {
    if (what === "reset") { try { localStorage.removeItem(KEY); } catch (e) {} location.reload(); return; }
    if (what === "save") {
      saved = {};
      items.forEach(function (it) { saved[it.el.id] = { x: it.x, y: it.y, s: it.s, hide: it.hide }; });
      try { localStorage.setItem(KEY, JSON.stringify(saved)); } catch (e) {}
      return close();
    }
    if (!picked) return;
    if (what === "hide") picked.hide = !picked.hide;
    else picked.s = Math.max(0.6, Math.min(2, picked.s + (what === "big" ? 0.1 : -0.1)));
    draw(picked);
  }
  var start = document.getElementById("start");
  if (!start) return;
  var open = document.createElement("button");
  open.textContent = "🛠 বাটন সাজান"; open.style.background = "#455a64";
  start.appendChild(open);
  open.addEventListener("click", function () {
    var shown = start.style.display; start.style.display = "none"; freeze(); on = true;
    bar = document.createElement("div"); bar.id = "layout";
    bar.style.cssText = "position:fixed;left:50%;top:40%;transform:translate(-50%,-50%);z-index:99;background:#000d;color:#fff;padding:8px;border-radius:10px;text-align:center;width:300px";
    bar.innerHTML = "<div>বাটন টেনে সরান। বেছে নিয়ে ছোট, বড় বা লুকান।</div>";
    [["small", "➖ ছোট"], ["big", "➕ বড়"], ["hide", "🙈 লুকান/দেখান"], ["reset", "↺ আগের মতো"], ["save", "✅ সেভ"]].forEach(function (a) {
      var b = document.createElement("button"); b.textContent = a[1]; b.style.cssText = "position:static;display:inline-block;width:auto;height:auto;margin:3px;padding:8px;font-size:15px";
      b.addEventListener("click", function () { act(a[0]); }); bar.appendChild(b);
    });
    document.body.appendChild(bar); items.forEach(draw);
  });
  if (saved) freeze();
  addEventListener("resize", function () { items.forEach(draw); });
})();
</script></body></html>"""

BIKE_COLORS = """<div>গাড়ির রং বাছুন</div><span>
<button data-c="16361765" style="background:#f9a825">হলুদ</button><button data-c="1402304" style="background:#1565c0">নীল</button><button data-c="3046706" style="background:#2e7d32">সবুজ</button></span>
"""
KINDS = (("bus", r"\b(?:bus|bas|buss)\b|(?<![\u0980-\u09ff])বাস(?:ের)?(?![\u0980-\u09ff])"), ("truck", r"\b(?:truck|truk|trak)\b|ট্রাক"), ("car", r"\b(?:car|gari|gadi)\b|(?<![\u0980-\u09ff])(?:কার|গাড়ি)(?:ের|র)?(?![\u0980-\u09ff])"), ("bike", r"\b(?:bike|baik)\b|বাইক"))
FILLER = set("gem gim banao banaw banan dao koro game games গেম গেমস simulator সিমুলেটর দেন বানান তৈরি 3d 4d থ্রিডি বানাও বানিয়ে বানাবে দাও দিন দে করো করে একটা একটি আমাকে আমার চাই make create build a an me race racing রেস".split())

APP_WORDS = set("app apps অ্যাপ অ্যাপস এপস free ফ্রি একটু সুন্দর বানান".split())

def kind_of(request):
    """Which driving game the request is about, or None."""
    text = request.lower()
    if re.search(r"game|\b(?:gem|gim)\b|গেম|simulator|সিমুলেটর", text):
        return next((kind for kind, words in KINDS if re.search(words, text)), None)
    return None

def match(request):
    """Only a plain "bus game" gets the ready game. Any extra wish goes to the AI so that it is followed."""
    plain = [w for w in re.split(r"[\s,.!?।]+", request.lower()) if w and w not in FILLER | APP_WORDS]
    if len(plain) == 1 and re.fullmatch(r"calculator|ক্যালকুলেটর|ক্যালকুলেটার", plain[0]):
        return "calc"
    kind = kind_of(request)
    if not kind:
        return None
    words = re.split(r"[\s,.!?।]+", request.lower())
    rest = [w for w in words if w and w not in FILLER and not re.fullmatch("|".join(x for _, x in KINDS), w)]
    return None if rest else kind

def assets(kind):
    if kind == "calc":
        return {"index.html": (Path(__file__).with_name("calc.html")).read_bytes()}
    config = json.dumps({"type": kind, "title": GAMES[kind]}, ensure_ascii=False)
    bike = kind == "bike"
    html = HTML.replace("COLORS", BIKE_COLORS if bike else '<button id="garage" style="background:#6a1b9a">🎨 গ্যারেজ (রং কিনুন)</button>\n')
    if bike:
        html = html.replace('<div id="shop"></div><button class="s" id="CL" style="left:164px;top:54px">🎨</button>', "")
    html = html.replace("CONFIG", config).replace("TITLE", GAMES[kind])
    if kind == "bus":   # real 3D model; its licence asks for the author's name on screen
        html = html.replace('<script src="drive.js">', '<script src="bus_model.js"></script><script src="drive.js">').replace(
            "▶ খেলা শুরু</button>", "▶ খেলা শুরু</button><small>Bus model: London Bus 3D © Vasyl Pavlyuchok (CC BY 4.0), modified</small>")
    return {"index.html": html.encode(),
            "drive.js": Path(__file__).with_name("drive.js" if bike else "world.js").read_bytes()}
