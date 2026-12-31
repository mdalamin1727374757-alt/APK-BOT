"""Large apps are written file by file, so one AI reply does not limit the app size."""
import base64
import asyncio, hashlib, json, os, re
import logging
import config
import experts
import games
from pathlib import Path
from ai import ask, pref, truncated

RULES = ("The app runs from file:// inside an Android WebView: plain HTML/CSS/classic JS only, no ES modules, "
         "no fetch of local files, no CDN, mobile-first, localStorage for data, never embed API keys.")
RULES += (" For 3D games load <script src=\"three.min.js\"></script> (three.js r149, global THREE, already bundled: "
          "never write that file). Build models from basic geometries in code, no image or model files, add on-screen "
          "touch controls, render with requestAnimationFrame.")
RULES += (" The app must fill the whole screen: html and body height 100%, margin 0, the root container 100vw wide and at "
          "least 100vh tall with no max-width, centered card or empty areas; use flex:1 and grid 1fr rows so content "
          "grows. Every visible button, link and menu item must really work: no placeholders or 'coming soon'. "
          "Do not use external links.")
RULES += (" <input type=file> works and opens the phone picker: use it (accept=image/*, video/*, audio/*) for any "
          "photo, video or audio feature and read files with URL.createObjectURL. Photo editing must really change "
          "pixels on a canvas, with undo. A video editor needs a real <video> preview, timeline, trim range, speed, "
          "filters and text overlay applied during playback.")
RULES += (" To save or export any file call the built-in global saveFile(blob, filename), never define it yourself; "
          "window.onSaved(ok) reports the result. Export edited photos with canvas.toBlob. Export edited video by "
          "drawing each frame (trim, filters, text) on a canvas and recording canvas.captureStream() plus the audio "
          "track with MediaRecorder as webm, with a progress bar.")
RULES += (" The WebView cannot record or screenshot the screen, draw over other apps or run in the background. Never "
          "fake these: leave their buttons out and list them on an About screen as not available in this version.")
RULES += (" Every game must show a full, colourful world at once: the whole player character or vehicle seen from "
          "behind or above, ground, sky, lights and many scenery objects (houses, trees, roads or platforms) in "
          "different colours, at least two different areas or levels, a start button and always-visible touch controls. "
          "Never a few plain boxes on an empty plane.")
RULES += (" Never ask the user for a URL, server address or API key, and add no field or screen for them: leave such a "
          "feature out and build everything else. An 'AI' feature must work offline with built-in rules and data.")
RULES += (" In driving games with water or mud, a vehicle that leaves the road into them sinks and stops; "
          "the game does not end, and the vehicle is put back on the road after a few seconds.")
RULES += (" A driving game has 50 large maps with different roads, each with a hard mission; finishing the mission "
          "opens the next map and progress is saved.")
RULES += (" GAMES ARE LANDSCAPE ONLY (this overrides mobile-first for games): put <meta name=\"game\" content=\"1\"> "
          "in index.html, design for a wide short screen (about 800x360), fill it completely, never make a portrait "
          "layout, put steering or movement on the left and action buttons on the right. Keep menus short enough for "
          "360px height. Keep it light and smooth: pixelRatio at most 1.5, reuse geometries and materials.")
RULES += (" Make each game fit its genre and feel real: vehicle simulators need steering, pedals, gears, cameras, "
          "traffic and missions; shooting and adventure games need aiming or jumping, enemies and health; sports "
          "games need correct rules and an opponent; puzzle games need several levels. All need sound made with "
          "WebAudio, pause, score, game over, restart and saved progress.")
RULES += (" Make games look realistic: perspective 3D where the genre allows, shadows, textures painted on a canvas "
          "in code, detailed models built from many parts, sky and fog, smooth acceleration and collisions. Size is "
          "not a limit: split the code into several files and finish every part.")
RULES += (" Every app is delivered complete, like a published store app: every requested feature and version in full, "
          "all screens, navigation, settings, saved data, empty and error states, input checks and an About screen. "
          "Never a demo, a sample or a reduced version. When asked for a new version, keep all existing features.")
RULES += (" Driving and racing games use an open map with branching winding roads, a minimap with the next destination, "
          "working on-screen buttons and a garage where colours and upgrades are bought with earned coins.")
END = "<<END>>"
LIB = Path(__file__).with_name("three.min.js")

def vendor(files):
    """Add the bundled 3D library to an app that uses it. It is not stored with the project or sent to the AI."""
    fill = b"<script>" + (Path(__file__).parent / "fill.js").read_bytes() + b"</script>"
    files = dict(files)
    for name, body in files.items():
        if name.endswith(".html") and fill not in body:
            head, tag, tail = body.rpartition(b"</body>")
            files[name] = head + fill + tag + tail if tag else body + fill
    uses = any(b"three.min.js" in body for name, body in files.items() if name.endswith(".html"))
    if uses and "three.min.js" not in files:
        files["three.min.js"] = LIB.read_bytes()
    if any(b'"bus_model.js"' in body for name, body in files.items() if name.endswith(".html")):
        files["bus_model.js"] = bus_model()     # too big to store with the project or send to the AI
    return files

def bus_model():
    here = Path(__file__).parent
    data = base64.b64encode((here / "london_bus.glb").read_bytes())
    return (here / "GLTFLoader.js").read_bytes() + b'\nwindow.BUS_MODEL="' + data + b'";\n'

def safe(path):
    return bool(re.fullmatch(r"[A-Za-z0-9_\-]+(/[A-Za-z0-9_\-]+)*\.(html|css|js|json|svg)", path))

WAITS = (30, 90, 180)

def checkpoint(uid):
    return config.DATA_DIR / "wip" / f"{uid}.json"

def load(uid):
    try:
        return json.loads(checkpoint(uid).read_text())
    except (OSError, ValueError):
        return None

def store(uid, data):
    path = checkpoint(uid)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False))
    tmp.replace(path)

def related(files, path, budget=40000):
    """Names defined in every file, plus full text of as many recent files as fit."""
    texts = {k: v.decode("utf-8", "ignore") for k, v in files.items()
             if k != path and k.endswith((".html", ".css", ".js", ".json", ".svg"))}
    names = "".join(f"\n{k}: " + ", ".join(dict.fromkeys(
        "".join(m) for m in re.findall(r"(?:function|class)\s+(\w+)|(?:window\.|^(?:const|let|var)\s+)(\w+)|id=\"([\w-]+)\"", t, re.M)))[:600]
        for k, t in texts.items())
    full = ""
    for k in sorted(texts, key=lambda k: (k != "index.html", -list(texts).index(k))):
        if len(full) + len(texts[k]) <= budget:
            full += f"\n=== {k}\n{texts[k]}"
    return f"Defined names per file:{names[:12000]}\n{full}"

async def write_app(request, per_call, max_files, progress, on_usage, can_continue, existing=None, uid=None):
    spent = []
    def count(n):
        spent.append(n)
        on_usage(n)
    try:
        return await _write_app(request, per_call, max_files, progress, count, can_continue, existing, uid)
    except Exception:
        if sum(spent):
            on_usage(-sum(spent))
            await progress("কাজটা ব্যর্থ হয়েছে, তাই খরচ হওয়া token ফেরত দেওয়া হলো।")
        raise

async def _write_app(request, per_call, max_files, progress, on_usage, can_continue, existing=None, uid=None):
    """Returns {path: bytes}. Raises instead of returning a half-written app."""
    files = dict(existing or {})
    asked = request.split("Agreed plan:")[0]
    # driving games: the tested game is delivered as it is, because rewriting its 3D engine breaks it
    if not files and (kind := games.kind_of(asked)):
        if not games.match(asked):
            await progress("পরীক্ষিত গেমটাই দিচ্ছি। রং বা লেখার মতো বাড়তি বদল চাইলে তৈরির পর লিখে জানান।")
        return games.assets(kind)
    if tested_game(files):
        return await add_to_game(files, request, per_call, on_usage, can_continue, progress)

    async def call(system, prompt):
        if not can_continue(per_call + len(prompt) // 3):
            raise RuntimeError("Auto-Pause: token quota যথেষ্ট নয়। /buy দিয়ে Premium নিন।")
        if RULES in system:           # planning and writing steps follow the owner's quality file
            import standard
            system = f"{system}\n\n{standard.text()}"
        for wait in (*WAITS, None):
            try:
                text, used = await ask(system, prompt, per_call)
                break
            except RuntimeError as e:
                if wait is None or not re.search(r"429|50[023]|529|Timeout", str(e)):
                    raise
                await progress(f"AI ব্যস্ত, {wait} সেকেন্ড পর আবার চেষ্টা করছি...")
                await asyncio.sleep(wait)
        on_usage(used)
        return text

    async def extra(system, prompt):
        """A checking step: if every AI is busy, keep the finished app instead of losing it."""
        try:
            return await call(system, prompt)
        except RuntimeError as e:
            logging.warning("check skipped: %s", e)
            await progress("AI ব্যস্ত, এই যাচাই বাদ দিয়ে APK-র দিকে যাচ্ছি।")
            return ""

    request = request[:30000]
    tag = hashlib.sha256(request.encode()).hexdigest()
    saved = load(uid) if uid else None
    resume = bool(saved) and saved["tag"] == tag
    if resume:
        files = {k: v.encode() for k, v in saved["files"].items()}
    current = "Existing files: " + ", ".join(files) if files else "New app."
    # a customised driving game starts from the tested one, so the world is visible and the controls work
    if not files and not resume and (kind := games.kind_of(request.split("Agreed plan:")[0])):
        files = games.assets(kind)
        current = ("Existing files: index.html, drive.js. They are a working 3D driving game with houses, trees, roads and "
                   "touch controls. Plan changes to them so that every detail of the request is followed; keep the rest.")
    if resume:
        plan = saved["plan"]
    else:
        reply = await call(
            f"You are the app architect. {experts.prompt()} Work those requirements into the design. {RULES} The request may be only an app's name: then include every feature, screen and setting that a popular real app of that kind has and that works offline, and write that feature list into 'features'. Put every feature the user listed there too, except those the rules say are impossible. Never deliver a bare demo. For a large app, plan every screen and module as its own file and leave nothing as a placeholder. Reply with JSON only: "
            '{"features": ["one feature each"], "design": "shared names, data model, how files connect", "files": [{"path": "index.html", "purpose": "..."}]}. '
            f"List only files to create or rewrite, at most {max_files}, each small and focused (under 250 lines; split CSS and JS from HTML).",
            f"{current}\nRequest: {request}")
        try:
            plan = json.loads(reply[reply.index("{"):reply.rindex("}") + 1])
        except ValueError:
            reply = await call("Repair this into valid JSON. Output JSON only.", reply)
            plan = json.loads(reply[reply.index("{"):reply.rindex("}") + 1])
    todo = [f for f in plan["files"] if safe(f["path"]) and not f["path"].endswith("three.min.js")]
    if not todo:
        raise RuntimeError("ফাইলের পরিকল্পনা পাওয়া যায়নি")
    if len(todo) > max_files:
        raise RuntimeError(f"অ্যাপে {len(todo)}টি ফাইল লাগবে, সীমা {max_files}। Limit বাড়ান।")
    overview = json.dumps(plan, ensure_ascii=False)
    finished = list(saved["done"]) if resume else []

    def keep():
        if uid:
            store(uid, {"tag": tag, "request": request, "plan": plan, "done": finished,
                        "files": {k: v.decode("utf-8", "ignore") for k, v in files.items()}})
    keep()
    for n, item in enumerate(todo, 1):
        path, out = item["path"], ""
        if path in finished:
            continue
        done = 10 * (n - 1) // len(todo)
        await progress(f"[{'█' * done}{'░' * (10 - done)}] ফাইল {n}/{len(todo)}: {path}")
        budget = 40000             # characters of other files sent along; cut when the AI says 413
        context = related(files, path, budget)
        old = files.get(path, b"").decode("utf-8", "ignore")
        for _ in range(8):
            more = f"\nContinue exactly after this, no repetition:\n{out[-3000:]}" if out else ""
            while True:
                try:
                    text = await call(
                        f"Write the complete file {path}. {RULES} Output only file content, then {END} when the file is finished.",
                        f"Request: {request}\nPlan: {overview}\nOther files:{context}\nCurrent version (change it as requested, keep what works):\n{old}{more}")
                    break
                except RuntimeError as e:
                    if "413" not in str(e) or not budget:
                        raise
                    budget = 6000 if budget > 6000 else 0
                    context = related(files, path, budget)
            text = re.sub(r"^\s*```\w*\n|\n```\s*(?=(<<END>>)?\s*$)", "", text)
            # some models restart the file instead of continuing it
            out = text if out and text.lstrip().lower().startswith("<!doctype") else out + text
            body = out.split(END)[0].rstrip()
            closed = path.endswith(".html") and body.lower().endswith("</html>")
            done = not truncated.get() and (not path.endswith(".html") or closed)
            if END in out or closed or (done and body):
                break
        else:
            raise RuntimeError(f"{path} শেষ করা যায়নি, তাই অসম্পূর্ণ APK দেওয়া হয়নি")
        code = out.split(END)[0].rstrip()
        review = "" if not (os.getenv("AGENT_TEAM") == "1" or pref("team") == "1") else await extra(
            f"You are a strict code reviewer. {RULES} Find syntax errors, undefined names, broken references "
            f"and missing features. If correct reply exactly OK. Otherwise output the whole corrected file, then {END}.",
            f"Request: {request}\nPlan: {overview}\nOther files:{context}\nFile {path}:\n{code}")
        if END in review:
            code = re.sub(r"^\s*```\w*\n|\n```\s*$", "", review.split(END)[0].strip())
        files[path] = code.encode()
        finished.append(path)
        keep()
        for ref in missing(files):
            if len(todo) < max_files and all(t["path"] != ref for t in todo):
                todo.append({"path": ref, "purpose": "referenced by another file"})
    await progress("সব ফিচার ঠিকমতো আছে কিনা যাচাই করছি...")
    for _ in range(3):
        report = await extra(
            "You are a strict QA tester. Check every item in the plan's features list against the code. Find missing features, placeholders, "
            "buttons that do nothing, syntax errors and, in games, anything that stops it being playable (start, controls, "
            "score, game over, restart, a player or camera that is off screen, a bare or single-colour world). Reply with JSON only: "
            '{"fix": [{"path": "file", "problem": "..."}]}. Use an empty list if it is complete.',
            f"Request: {request[:12000]}\nPlan: {overview}\nElement ids used but never created: "
            f"{', '.join(missing_ids(files)) or 'none'}\n{related(files, '')}")
        if not report:             # the AI was out of quota: say so instead of passing silently
            await progress("⚠️ AI-র সীমার কারণে পুরো যাচাই হয়নি। অ্যাপের সব বাটন নিজে পরীক্ষা করুন।")
            break
        try:
            problems = json.loads(report[report.index("{"):report.rindex("}") + 1])["fix"]
            problems = [(x["path"], x["problem"]) for x in problems if x["path"] in files][:8]
        except (ValueError, KeyError, TypeError):
            break
        if not problems:
            break
        for path, problem in problems:
            await progress(f"ঠিক করছি: {path}")
            text = await extra(
                f"Rewrite the complete file {path}. {RULES} Keep all working features. Output only file content, then {END}.",
                f"Request: {request[:6000]}\nProblem: {problem}\n{related(files, path)}\nCurrent file:\n"
                + files[path].decode("utf-8", "ignore"))
            code = re.sub(r"^\s*```\w*\n|\n```\s*$", "", text.split(END)[0].strip())
            # a cut-off rewrite must not replace a finished file
            if END in text and code and (not path.endswith(".html") or code.lower().endswith("</html>")):
                files[path] = code.encode()
                keep()
    if dead := dead_handlers(files):
        await progress("কিছু বাটন কাজ করছিল না, ঠিক করছি...")
        fixed = await extra(
            f"Write a plain classic JS file that defines these missing global functions so they work in this app: "
            f"{', '.join(dead)}. {RULES} Output only the code, then {END}.",
            f"Request: {request[:6000]}\n{related(files, 'fix.js')}")
        fixed = re.sub(r"^\s*```\w*\n|\n```\s*$", "", fixed.split(END)[0].strip())
        if fixed and "index.html" in files:
            files["fix.js"] = fixed.encode()
            head, tag, tail = files["index.html"].rpartition(b"</body>")
            link = b'<script src="fix.js"></script>'
            files["index.html"] = head + link + tag + tail if tag else files["index.html"] + link
    for _ in range(2):      # errors found by actually running the code, fixed by the AI
        errors = js_errors(files) or await browser_errors(files)
        if not errors:
            break
        path, problem = errors[0]
        await progress(f"কোডে ভুল পাওয়া গেছে, ঠিক করছি: {path}")
        text = await extra(
            f"Rewrite the complete file {path}. {RULES} Declare every let/const before anything uses it. "
            f"Keep all working features. Output only file content, then {END}.",
            f"Error: {problem}\nCurrent file:\n" + files[path].decode("utf-8", "ignore"))
        code = re.sub(r"^\s*```\w*\n|\n```\s*$", "", text.split(END)[0].strip())
        if END in text and code:
            files[path] = code.encode()
            keep()
    if missing(files):
        raise RuntimeError("কিছু ফাইল বাকি: " + ", ".join(missing(files)))
    if "index.html" not in files:
        raise RuntimeError("index.html তৈরি হয়নি")
    page = files["index.html"]
    if REPORTER not in page:
        head = re.search(rb"<head[^>]*>", page, re.I)
        at = head.end() if head else 0
        files["index.html"] = page[:at] + REPORTER + page[at:]
    page = files["index.html"]
    if SAVER not in page:
        at = page.index(REPORTER) + len(REPORTER) if REPORTER in page else 0
        files["index.html"] = page[:at] + SAVER + page[at:]
    if uid:
        checkpoint(uid).unlink(missing_ok=True)
    return files

BUILTIN = {"saveFile", "if", "return", "alert", "confirm", "prompt", "setTimeout", "setInterval", "parseInt", "parseFloat",
           "Number", "String", "eval", "print", "open", "close", "scrollTo", "encodeURIComponent"}

# A stand-in browser: every unknown property or call succeeds, so only real code errors show up.
STUB = """var __later = [];
function __any() {
  var store = {}, p = new Proxy(function () {}, {
    get: function (t, k) {
      if (k === Symbol.toPrimitive) return function () { return 0; };
      if (k === Symbol.iterator) return function* () {};
      if (k === "length") return 0;
      if (k === "then") return undefined;
      if (k === "addEventListener") return addEventListener;
      if (!(k in store)) store[k] = __any();
      return store[k];
    },
    set: function (t, k, v) { store[k] = v; if (/^on(load|click|touchstart|pointerdown)$/.test(k)) __later.push(v); return true; },
    apply: function () { return __any(); }, construct: function () { return __any(); }
  });
  return p;
}
var window = globalThis, self = globalThis;
["document","navigator","localStorage","sessionStorage","location","screen","history","console","THREE","Image","Audio",
 "AudioContext","webkitAudioContext","requestAnimationFrame","cancelAnimationFrame","setTimeout","setInterval","clearTimeout",
 "clearInterval","matchMedia","getComputedStyle","fetch","performance","alert","Path2D","ResizeObserver"
].forEach(function (n) { globalThis[n] = __any(); });
var innerWidth = 800, innerHeight = 400, devicePixelRatio = 2;
function addEventListener(n, f) { if (/^(load|DOMContentLoaded|click|touchstart|pointerdown)$/.test(n)) __later.push(f); }
requestAnimationFrame = function (f) { __later.push(f); };
function removeEventListener() {}
"""

def js_errors(files):
    """(file, problem) for errors that stop a page at start-up: syntax errors and use before 'let'/'const'."""
    try:
        import quickjs
    except ImportError:
        return []
    page = files.get("index.html", b"").decode("utf-8", "ignore")
    engine = quickjs.Context()
    engine.set_memory_limit(64 * 1024 * 1024)
    engine.set_time_limit(2)
    engine.eval(STUB)
    found = []
    def run(path, code):
        try:
            engine.eval(code)
        except Exception as e:
            text = str(e)
            if "SyntaxError" in text or "is not initialized" in text:
                line = re.search(r":(\d+)", text)
                found.append((path, f"{text.splitlines()[0]}" + (f" (line {line[1]})" if line else "")))
    for tag in re.finditer(r"<script\b([^>]*)>(.*?)</script>", page, re.S | re.I):
        attrs, body = tag[1], tag[2]
        kind = re.search(r"""type\s*=\s*["']([^"']*)""", attrs, re.I)
        if kind and kind[1].lower() not in ("", "text/javascript", "application/javascript"):
            continue
        src = re.search(r"""\bsrc\s*=\s*["']([^"']+)""", attrs, re.I)
        if not src:
            run("index.html", "\n" * page.count("\n", 0, tag.start(2)) + body)
        else:
            name = src[1].removeprefix("./")
            if name in files and not name.endswith(".min.js"):
                run(name, files[name].decode("utf-8", "ignore"))
    for click in re.findall(r"""\bonclick\s*=\s*"([^"<>]+)\"""", page)[:10]:
        run("index.html", "__later.push(function () { " + click + " });")
    for _ in range(40):      # each step may queue the next animation frame
        run("index.html", "(function () { var f = __later.shift(); if (typeof f === 'function') f(__any()); })();")
    return list(dict.fromkeys(found))

async def browser_errors(files):
    """Open the app in a real headless browser, press its start button and collect crashes.
    Runs only with BROWSER_TEST=1 (needs Playwright and Chromium)."""
    if os.getenv("BROWSER_TEST") != "1" or "index.html" not in files:
        return []
    try:
        from playwright.async_api import async_playwright
        async with async_playwright() as p:
            browser = await p.chromium.launch(args=["--no-sandbox", "--use-gl=swiftshader", "--enable-unsafe-swiftshader"])
            try:
                context = await browser.new_context(viewport={"width": 800, "height": 360}, offline=True)
                page = await context.new_page()
                errors = []
                page.on("pageerror", lambda e: errors.append(str(e)))
                await page.set_content(preview(files).decode("utf-8", "ignore"), timeout=20000)
                start = page.locator("button", has_text=re.compile("start|play|শুরু", re.I))
                if await start.count() and await start.first.is_visible():
                    await start.first.click(timeout=3000)
                await page.wait_for_timeout(3000)
            finally:
                await browser.close()
    except Exception:
        logging.warning("browser test skipped", exc_info=True)
        return []
    # storage is blocked on a test page, so those messages are not the app's fault
    return [("index.html", e) for e in errors if "localStorage" not in e and "sessionStorage" not in e][:3]

def tested_game(files):
    head = files.get("drive.js", b"")[:300]
    return bool(head) and any(games.assets(k)["drive.js"][:300] == head for k in ("bus", "truck", "car", "bike"))

async def add_to_game(files, request, per_call, on_usage, can_continue, progress):
    """Changes to a tested game go in a small extra file, so the engine and controls stay whole."""
    if not can_continue(per_call):
        raise RuntimeError("Auto-Pause: token quota যথেষ্ট নয়। /buy দিয়ে Premium নিন।")
    await progress("গেমের মূল অংশ না ভেঙে বদল যোগ করছি...")
    old = files.get("mod.js", b"").decode("utf-8", "ignore")
    page = files["index.html"].decode("utf-8", "ignore")
    text, used = await ask(
        "You add a change to a working 3D driving game. You cannot edit its files. Write the complete mod.js, which runs "
        "after the game and may only change the page through the DOM and CSS (texts, colours, layout, extra buttons). "
        "Never remove or hide the canvas or the controls. Keep earlier changes. If the change needs the 3D engine, "
        f"write only the comment // not possible. Output only file content, then {END}.",
        f"Change: {request}\nCurrent mod.js:\n{old}\nPage:\n{page[:12000]}", per_call)
    on_usage(used)
    code = re.sub(r"^\s*```\w*\n|\n```\s*$", "", text.split(END)[0].strip())
    trial = {**files, "mod.js": code.encode()}
    if "mod.js" not in page:
        trial["index.html"] = page.replace("</body>", '<script src="mod.js"></script></body>').encode()
    if END not in text or "// not possible" in code or js_errors(trial):
        await progress("এই বদলটা গেম না ভেঙে করা গেল না, তাই আগের গেমটাই রাখলাম।")
        return files
    return trial

def dead_handlers(files):
    """Functions that buttons call (onclick="name(...)") but no file defines."""
    code = "\n".join(v.decode("utf-8", "ignore") for k, v in files.items() if k.endswith((".html", ".js")))
    called = dict.fromkeys(re.findall(r"""\bon[a-z]+=\\?["']\s*([A-Za-z_$][\w$]*)\s*\(""", code))
    return [n for n in called if n not in BUILTIN and not re.search(
        rf"function\s+{re.escape(n)}\b|(?<![\w$]){re.escape(n)}\s*[=:]\s*(?:async\b|function\b|\(|[\w$]+\s*=>)", code)]

def missing_ids(files):
    """Element ids that the code looks up but nothing creates."""
    code = "\n".join(v.decode("utf-8", "ignore") for k, v in files.items() if k.endswith((".html", ".js")))
    used = dict.fromkeys(re.findall(r"""getElementById\(\s*["']([\w-]+)["']\s*\)""", code))
    return [i for i in used if not re.search(rf"""\bid\s*(?:=|:)\s*\\?["'`]?{re.escape(i)}(?![\w-])""", code)]

# shows any runtime error on screen, so the user can send a screenshot of it
REPORTER = (b"<script>addEventListener('error',function(e){var d=document.createElement('div');"
            b"d.style.cssText='position:fixed;left:0;right:0;bottom:0;z-index:99999;background:#b00;color:#fff;"
            b"padding:8px;font:12px monospace';d.textContent='Error: '+e.message+' @ '+(e.filename||'').split('/').pop()"
            b"+':'+e.lineno;d.onclick=function(){d.remove()};(document.body||document.documentElement).appendChild(d)})</script>")

# saveFile(blob, name): through the Android shell, or a normal download in the web preview
SAVER = (b"<script>window.saveFile=function(blob,name){var B=window.AppBridge;if(!B){var a=document.createElement('a');"
         b"a.href=URL.createObjectURL(blob);a.download=name;a.click();return}var at=0,r=new FileReader();B.begin();"
         b"r.onload=function(){B.chunk(r.result.split(',')[1]||'');at+=524288;next()};"
         b"function next(){if(at<blob.size)r.readAsDataURL(blob.slice(at,at+524288));else B.end(name,blob.type)}next()}"
         b"(function(){if(!window.AppBridge)return;function take(a){if(!a.hasAttribute('download')||!/^(blob|data):/.test(a.href))return false;"
         b"var n=a.getAttribute('download')||'file';fetch(a.href).then(function(x){return x.blob()}).then(function(b){saveFile(b,n)});return true}"
         b"var click=HTMLAnchorElement.prototype.click;HTMLAnchorElement.prototype.click=function(){if(!take(this))click.call(this)};"
         b"addEventListener('click',function(e){var a=e.target.closest&&e.target.closest('a');if(a&&take(a))e.preventDefault()},true)})()</script>")

def add_saver(files):
    """Give every page, uploaded ones too, working saveFile() and download links."""
    out = dict(files)
    for name, body in files.items():
        if name.endswith(".html") and SAVER not in body:
            start = re.search(rb"<head(\s[^>]*)?>", body, re.I) or re.search(rb"<!doctype[^>]*>", body, re.I)
            at = start.end() if start else 0
            out[name] = body[:at] + SAVER + body[at:]
    return out

def missing(files):
    """Local scripts and stylesheets that HTML files point to but do not exist."""
    out = []
    for name, body in files.items():
        if name.endswith(".html"):
            base = name.rpartition("/")[0]
            for ref in re.findall(r'<(?:script|link)\b[^>]*?(?:src|href)="([^":?#]+\.(?:js|css))"',
                                  body.decode("utf-8", "ignore")):
                path = "/".join(x for x in (base, ref.removeprefix("./")) if x)
                if safe(path) and not path.endswith(("three.min.js", "bus_model.js")) and path not in files and path not in out:
                    out.append(path)
    return out

def preview(assets):
    """Inline local CSS/JS so the preview works as a single file."""
    assets = vendor(assets)
    html = assets["index.html"].decode("utf-8", "ignore")
    def inline(tag):
        def repl(m):
            body = assets.get(m.group(1).removeprefix("./"))
            return f"<{tag}>{body.decode('utf-8', 'ignore')}</{tag}>" if body is not None else m.group(0)
        return repl
    html = re.sub(r'<link\b[^>]*href="([^"]+\.css)"[^>]*>', inline("style"), html)
    return re.sub(r'<script\b[^>]*src="([^"]+\.js)"[^>]*>\s*</script>', inline("script"), html).encode()
