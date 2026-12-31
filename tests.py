"""All tests in one file. Run: python tests.py   (or one: python tests.py core)
Each test is written out to its own temporary file and run in a separate process. Needs: pip install pytest"""
import pathlib
import subprocess
import sys

ROOT = pathlib.Path(__file__).resolve().parent
TESTS = {}

TESTS['apk'] = r'''import shutil, subprocess, tempfile
import pytest
import test_core  # sets the environment
import localapk

def test_local_apk_is_valid():
    apk = localapk.build({"index.html": b"<h1>Hi</h1>" * 200000}, "আমার অ্যাপ", 12)
    assert localapk.signing_identity()[1] == localapk.signing_identity()[1]
    if not shutil.which("apksigner"):
        pytest.skip("Android tools not installed")
    f = tempfile.NamedTemporaryFile(suffix=".apk", delete=False)
    f.write(apk)
    f.close()
    check = subprocess.run(["apksigner", "verify", "-v", f.name], capture_output=True, text=True)
    assert check.returncode == 0, check.stdout + check.stderr
    info = subprocess.run(["aapt", "dump", "xmltree", f.name, "AndroidManifest.xml"], capture_output=True, text=True).stdout
    assert "com.appbuilder.p12" in info and "আমার অ্যাপ" in info and "MainActivity" in info, info

def test_busy_is_retried(monkeypatch):
    import asyncio, ai
    calls = []
    async def fake(*a):
        calls.append(1)
        if len(calls) < 3:
            raise ai.Busy("HTTP 429", 0)
        return "ok", 1
    monkeypatch.setattr(ai, "_call", fake)
    assert asyncio.run(ai._retry()) == ("ok", 1)

def test_logo_and_alignment():
    import io, zipfile, struct, flow, apktemplate
    from PIL import Image
    src = io.BytesIO()
    Image.new("RGB", (640, 480), "red").save(src, "JPEG")
    icon = flow.to_icon(src.getvalue())
    apk = localapk.build({"index.html": b"x", "app-icon.png": icon}, "Logo", 3)
    z = zipfile.ZipFile(io.BytesIO(apk))
    info = z.getinfo("resources.arsc")
    n, e = struct.unpack_from("<HH", apk, info.header_offset + 26)
    assert info.compress_type == 0 and (info.header_offset + 30 + n + e) % 4 == 0
    assert z.read(apktemplate.ICON_PATH) == icon
    if shutil.which("apksigner"):
        f = tempfile.NamedTemporaryFile(suffix=".apk", delete=False)
        f.write(apk)
        f.close()
        assert subprocess.run(["apksigner", "verify", f.name]).returncode == 0
        out = subprocess.run(["aapt", "dump", "badging", f.name], capture_output=True, text=True).stdout
        assert f"icon='{apktemplate.ICON_PATH}'" in out, out

def test_package_and_own_key():
    import project_tools as t
    assert t.valid_package("com.me.app") and not t.valid_package("com.new.app") and not t.valid_package("App")
    assert t.dependencies({"a.html": '<script src="https://x.com/a.js"></script>'}) == ["https://x.com/a.js"]
    assert localapk.signing_identity("p1")[1] != localapk.signing_identity()[1]
    apk = localapk.build({"index.html": b"x"}, "A", 1, "com.me.app", True)
    if shutil.which("apksigner"):
        f = tempfile.NamedTemporaryFile(suffix=".apk", delete=False)
        f.write(apk)
        f.close()
        assert subprocess.run(["apksigner", "verify", f.name]).returncode == 0
        out = subprocess.run(["aapt", "dump", "badging", f.name], capture_output=True, text=True).stdout
        assert "name='com.me.app'" in out, out

def test_look_version_and_check():
    import studio
    from db import q
    q("INSERT OR REPLACE INTO prefs VALUES('look:44','{\"theme\":\"dark\",\"splash\":\"on\"}')")
    out = studio.styled({"index.html": b"<html></html>"}, 44, "A<b>")
    assert b"invert(1)" in out["index.html"] and b"<b>" not in out["index.html"]
    assert studio.check({"index.html": "<img src=a.png>"})
    apk = localapk.build(out, "A", 44, version="2.5.0")
    if shutil.which("aapt"):
        f = tempfile.NamedTemporaryFile(suffix=".apk", delete=False)
        f.write(apk)
        f.close()
        info = subprocess.run(["aapt", "dump", "badging", f.name], capture_output=True, text=True).stdout
        assert "versionName='2.5.0'" in info, info
'''

TESTS['apkimport'] = r'''import test_core
import pytest
import apkimport, localapk

def test_only_our_apk_is_accepted():
    apk = localapk.build({"index.html": b"<html></html>"}, "Test", 7)
    pid, assets = apkimport.read(apk)
    assert b"<html>" in assets["index.html"] and apkimport.signed_by(apk)
    changed = bytearray(apk); changed[40] ^= 1
    assert not apkimport.signed_by(bytes(changed))
    assert not apkimport.signed_by(localapk.build({"index.html": b"x"}, "T", 8, own_key=True))

def test_new_version_keeps_project_and_renames(monkeypatch):
    import asyncio, io
    from unittest.mock import AsyncMock, MagicMock
    import apphandlers, handlers
    from db import q
    pid = q("INSERT INTO projects(owner,name,version) VALUES(1,'Old',1) RETURNING id")[0][0]
    apk = localapk.build({"index.html": b"<html></html>"}, "Old", pid, package=apphandlers.package_name(pid))
    m = MagicMock(caption="নাম: New Name")
    m.from_user.id = m.chat.id = 1
    m.document.file_size, m.document.file_name = len(apk), "old.apk"
    m.answer = AsyncMock()
    bot = MagicMock(download=AsyncMock(return_value=io.BytesIO(apk)))
    built = AsyncMock()
    monkeypatch.setattr(apphandlers, "run_build", built)
    asyncio.run(handlers.new_version(m, bot))
    assert built.await_count == 1, m.answer.await_args_list
    assert any(n == "New Name" for _, n, _ in apphandlers.drafts.values())
    assert any(p == pid and n == "New Name" for p, n, _ in apphandlers.drafts.values())
'''

TESTS['autosetup'] = r'''"""A token alone sets up GitHub (against a fake GitHub on localhost)."""
import asyncio, os, tempfile
os.environ.setdefault("BOT_TOKEN", "1:test")
os.environ.setdefault("OWNER_ID", "1")
os.environ.setdefault("DATA_DIR", tempfile.mkdtemp())
from aiohttp import web
from nacl import encoding, public
import apkbuild, play, vault

def test_token_alone_is_enough():
    state = {"repo": False, "secrets": set(), "workflow": False}
    async def handle(req):
        p, method = req.path, req.method
        if p == "/user":
            return web.json_response({"login": "someone"})
        if p == "/user/repos":
            state["repo"] = True
            return web.json_response({}, status=201)
        if not state["repo"]:
            return web.json_response({}, status=404)
        if p.endswith("/public-key"):
            key = public.PrivateKey.generate().public_key.encode(encoding.Base64Encoder()).decode()
            return web.json_response({"key": key, "key_id": "1"})
        if "/secrets/" in p:
            name = p.rsplit("/", 1)[1]
            if method == "PUT":
                state["secrets"].add(name)
                return web.json_response({}, status=201)
            return web.json_response({}, status=200 if name in state["secrets"] else 404)
        if "/contents/" in p:
            if method == "PUT":
                state["workflow"] = True
                return web.json_response({})
            return web.json_response({}, status=404)
        return web.json_response({"private": True})

    class M:
        async def answer(self, *a, **k): pass
        async def answer_document(self, *a, **k): pass

    async def go():
        app = web.Application()
        app.router.add_route("*", "/{tail:.*}", handle)
        runner = web.AppRunner(app)
        await runner.setup()
        site = web.TCPSite(runner, "127.0.0.1", 0)
        await site.start()
        old, apkbuild.API = apkbuild.API, f"http://127.0.0.1:{runner.addresses[0][1]}"
        try:
            vault.put("GitHub", "ghp_" + "x" * 36)
            assert await play.autosetup(M())
            assert vault.get("repo") == "someone/appbuilder-build"
            assert state["workflow"] and state["secrets"] == {"KEYSTORE_B64", "KEYSTORE_PASSWORD"}
        finally:
            apkbuild.API = old
            for name in ("GitHub", "repo", "keystore", "keystore_pass"):
                vault.delete(name)
            await runner.cleanup()
    asyncio.run(go())
'''

TESTS['big'] = r'''import asyncio, json
import test_core
import appwriter

def test_large_app_resumes(monkeypatch):
    names = [f"m{i}.js" for i in range(60)]
    plan = json.dumps({"design": "d", "files": [{"path": "index.html"}] + [{"path": n} for n in names]})
    calls, stop = [], [True]
    async def ask(system, prompt, n):
        if "architect" in system:
            calls.append("plan")
            return plan, 1
        if "code reviewer" in system:
            return "OK", 1
        if "QA tester" in system:
            return '{"fix": []}', 1
        path = system.split("complete file ")[1].split(". ")[0]
        if path == "m30.js" and stop[0]:
            raise RuntimeError("Gemini: HTTP 401")
        calls.append(path)
        tags = "".join(f'<script src="{x}"></script>' for x in names)
        body = f"<!doctype html><html>{tags}</html>" if path == "index.html" else f"function f_{path[:-3]}(){{}}"
        return body + "<<END>>", 1
    monkeypatch.setattr(appwriter, "ask", ask)
    async def quiet(_): pass
    run = lambda: asyncio.run(appwriter.write_app("big", 8000, 150, quiet, lambda n: None, lambda n: True, uid=99))
    try:
        run()
    except RuntimeError:
        pass
    stop[0] = False
    assert len(run()) == 61
    assert calls.count("plan") == 1 and calls.count("m0.js") == 1
    assert appwriter.load(99) is None

def test_missing_feature_is_fixed_before_delivery(monkeypatch):
    reports = ['{"fix": [{"path": "index.html", "problem": "no restart"}]}', '{"fix": []}']
    async def ask(system, prompt, n):
        if "architect" in system:
            return '{"design": "game", "files": [{"path": "index.html"}]}', 1
        if "QA tester" in system:
            return reports.pop(0), 1
        word = "restart" if "Rewrite" in system else "draft"
        return f"<!doctype html><html>{word}</html><<END>>", 1
    monkeypatch.setattr(appwriter, "ask", ask)
    async def quiet(_): pass
    files = asyncio.run(appwriter.write_app("g", 8000, 40, quiet, lambda n: None, lambda n: True))
    assert b"restart" in files["index.html"] and not reports
'''

TESTS['bus_model'] = r'''import test_core  # noqa: sets up the test environment
import appwriter, games


def test_bus_gets_the_model_only_when_built():
    stored = games.assets("bus")
    assert "bus_model.js" not in stored
    built = appwriter.vendor(stored)
    assert b"BUS_MODEL" in built["bus_model.js"]
    assert "Vasyl Pavlyuchok" in built["index.html"].decode()
    assert "bus_model.js" not in appwriter.vendor(games.assets("truck"))
'''

TESTS['chat'] = r'''import test_core
import experts, flow

def test_hundred_distinct_experts():
    assert len(experts.ROLES) == len(set(experts.ROLES)) == 100

def test_build_words():
    for text in ("অ্যাপ বানাও", "হ্যাঁ এখন অ্যাপ বানাও", "বানাও", "build app"):
        assert flow.BUILD.fullmatch(text), text
    for text in ("অ্যাপ বানাও না", "কীভাবে অ্যাপ বানাও?", "লাল রং দিয়ে বানাও"):
        assert not flow.BUILD.fullmatch(text), text

def test_missing_ids():
    import appwriter
    files = {"index.html": b'<div id="a"></div><script>getElementById("a");getElementById("b")</script>'}
    assert appwriter.missing_ids(files) == ["b"]

def test_uploaded_pages_get_saver():
    import appwriter
    out = appwriter.add_saver({"index.html": b"<!DOCTYPE html><html><head></head></html>", "a.js": b"x"})
    assert out["index.html"].startswith(b"<!DOCTYPE html><html><head><script>window.saveFile")
    assert appwriter.add_saver(out) == out and out["a.js"] == b"x"

def test_raw_json_is_never_shown():
    assert flow.read_reply('{"plan": "হিসাবের অ্যাপ\\nবানাব", "screen": {"ti') == "হিসাবের অ্যাপ\nবানাব"
    assert "{" not in flow.read_reply('{"screen": {')

def test_switching_app_drops_the_old_one(monkeypatch):
    import asyncio
    from unittest.mock import AsyncMock, MagicMock
    async def fake(uid, idea, notes, screen=None, last=""):
        flow.switched.add(uid)
        return "ok", None
    monkeypatch.setattr(flow, "propose", fake)
    state, store = MagicMock(), {"seen": 0}
    state.set_state = AsyncMock()
    state.get_data = AsyncMock(return_value=store)
    state.set_data = AsyncMock()
    m = MagicMock(); m.chat.id = 5; m.answer = AsyncMock()
    asyncio.run(flow.consult(m, state, "calculator app", "ফটো এডিটর অ্যাপ চাই", {"x": 1}))
    saved = state.set_data.await_args.args[0]
    assert saved["idea"] == "ফটো এডিটর অ্যাপ চাই" and saved["notes"] == "" and saved["screen"] is None

import flow

def test_only_a_command_builds():
    for text in ("একটা সাপের গেম বানাও", "একটি গাড়ির গেম বানিয়ে দাও।", "make me a racing game"):
        assert flow.MAKE_GAME.search(text), text
    for text in ("কোন গেম সবচেয়ে ভালো?", "গেম কীভাবে বানাও?", "আজ আবহাওয়া কেমন", "how do people make a game?"):
        assert not flow.MAKE_GAME.search(text), text
    assert flow.BUILD.fullmatch("গেম বানাও")

def test_big_game_requests_go_to_building():
    for text in ("বাস সিমুলেটর বানিয়ে দেন", "বাস গেমের মতো একটা বড় রিয়ালিটি গেম বানিয়ে দাও, শহর আর যাত্রী থাকবে",
                 "গেম ইঞ্জিন সহ একটা গেম তৈরি করে দিন"):
        assert flow.MAKE_GAME.search(text), text
    assert flow.games.match("বাস সিমুলেটর বানিয়ে দেন") == "bus"
'''

TESTS['consult'] = r'''import asyncio
import test_core
import flow, games

class State:
    state, data = None, {}
    async def set_state(self, s): self.state = s
    async def set_data(self, d): self.data = d
    async def get_data(self): return self.data

class Msg:
    class chat: id = 1
    def __init__(self): self.sent = []
    async def answer(self, text, **kw): self.sent.append(text)
    async def answer_photo(self, photo, **kw): self.sent.append(photo)

class Call:
    def __init__(self): self.message = Msg()
    async def answer(self): pass

def test_nothing_is_built_before_approval():
    s, m = State(), Msg()
    asyncio.run(flow.ask_name(m, s, request="বাস গেম"))
    assert s.state == "consult" and s.data["plan"] == flow.READY
    asyncio.run(flow.approved(Call(), s))
    assert s.state == "appname" and s.data["assets"]

def test_bengali_word_boundaries():
    assert games.kind_of("লুডু গেম দরকার") is None
    assert games.kind_of("বাসের গেম") == "bus"

def test_preview_follows_changes(monkeypatch):
    import appwriter
    replies = ['{"plan": "p1", "screen": {"title": "দোকান", "blocks": [{"type": "button", "text": "যোগ"}]}}',
               '{"plan": "p2", "screen": {"title": "দোকান", "colors": {"primary": "#ff0000"}, "blocks": []}}']
    async def ask(system, prompt, n): return replies.pop(0), 1
    monkeypatch.setattr(appwriter, "ask", ask)
    s, m = State(), Msg()
    asyncio.run(flow.ask_name(m, s, request="দোকানের হিসাব অ্যাপ"))
    asyncio.run(flow.consult(m, s, s.data["idea"], "লাল রং, ছবি দাও", s.data["screen"]))
    assert s.data["screen"]["colors"]["primary"] == "#ff0000" and s.state == "consult"
    assert sum(not isinstance(x, str) for x in m.sent) == 1   # only when asked for

def test_ready_previews_are_pictures():
    import base64, previews
    assert set(previews.PNG) == set(games.GAMES)
    assert all(base64.b64decode(v).startswith(b"\x89PNG") for v in previews.PNG.values())
'''

TESTS['control'] = r'''import asyncio
import test_core  # sets the environment
import ai, config, control
from db import q

def test_failover_order_disable_and_stats(monkeypatch):
    q("DELETE FROM prefs"); q("DELETE FROM ai_stats"); ai.cooling.clear(); ai.warned.clear()
    monkeypatch.setattr(config, "PROVIDERS", [(n, n, "k", "m", "f") for n in ("Gemini", "Groq", "OpenAI")])
    calls, alerts = [], []
    async def fake(url, *a):
        calls.append(url)
        if url == "Gemini":
            raise RuntimeError("HTTP 401")
        return url, 1
    async def alert(name):
        alerts.append(name)
    monkeypatch.setattr(ai, "_call", fake)
    monkeypatch.setattr(ai, "on_invalid_key", alert)
    assert asyncio.run(ai.ask("s", "p", 10))[0] == "Groq"
    assert asyncio.run(ai.ask("s", "p", 10))[0] == "Groq"
    assert calls == ["Gemini", "Groq", "Groq"] and alerts == ["Gemini"]
    control.set_flag("off:Groq", "1")
    assert asyncio.run(ai.ask("s", "p", 10))[0] == "OpenAI"
    assert q("SELECT ok FROM ai_stats WHERE name='Groq'")[0][0] == 2

def test_ban_maintenance_flood():
    q("DELETE FROM prefs"); control._hits.clear()
    control.set_flag("ban:5", "1")
    assert control.blocked(5) and not control.blocked(config.OWNER_ID)
    assert [control.blocked(6, now=1.0) for _ in range(21)][-1] == "flood"
    assert control.blocked(6, now=20.0) is None
    control.set_flag("maintenance", "1")
    assert control.blocked(7)
    control.set_flag("maintenance", "0")

def test_plans_expire():
    import member
    q("DELETE FROM prefs"); q("DELETE FROM settings")
    assert member.daily_builds(9) == 5
    q("INSERT OR REPLACE INTO prefs VALUES('plan:9','vip|2999-01-01')")
    assert member.daily_builds(9) == 0
    q("INSERT OR REPLACE INTO prefs VALUES('plan:9','premium|2000-01-01')")
    assert member.plan(9)[0] == "free"

def test_priority_slot_icon_and_templates():
    import slots, extra30, templates
    async def run():
        s, got = slots.PrioritySlot(), []
        await s.acquire(0)
        async def job(p):
            await s.acquire(p)
            got.append(p)
            s.release()
        tasks = [asyncio.create_task(job(p)) for p in (0, 2, 1)]
        await asyncio.sleep(0)
        s.release()
        await asyncio.gather(*tasks)
        assert got == [2, 1, 0] and not s.locked()
    asyncio.run(run())
    assert extra30.make_icon("Calc").startswith(b"\x89PNG")
    tid = templates.add(5, "c", "n", {"index.html": b"x"})
    assert isinstance(templates.load(6, tid), str) and templates.load(5, tid)[2] == {"index.html": b"x"}
    q("UPDATE tmpl SET access='premium' WHERE id=?", tid)
    q("DELETE FROM prefs WHERE key='plan:6'")
    assert isinstance(templates.load(6, tid), str)
'''

TESTS['core'] = r'''import base64, os, tempfile
d = tempfile.mkdtemp()
os.environ.update(DATA_DIR=d, BACKUP_DIR=d + "/bk", OWNER_ID="1",
                  MASTER_KEY=base64.b64encode(b"k" * 32).decode())
import backup, core
from db import q

def test_permissions_and_restore():
    q("INSERT OR REPLACE INTO perms VALUES('user',2,'chat',1)")
    q("INSERT OR REPLACE INTO perms VALUES('kill',0,'chat',0)")
    assert core.allowed(1, 0, "chat") and not core.allowed(2, 0, "chat")
    name = backup.create()
    q("DELETE FROM perms")
    backup.restore(name, apply=True)
    assert not core.allowed(2, 0, "chat")

def test_provider_fallback(monkeypatch):
    import asyncio, ai, config
    monkeypatch.setattr(config, "PROVIDERS", [("A", "u1", "k", "m", "f"), ("B", "u2", "", "m", "f"),
                                              ("C", "u3", "k", "m", "f")])
    async def fake(url, *args):
        if url == "u1":
            raise RuntimeError("HTTP 429")
        return url, 1
    monkeypatch.setattr(ai, "_call", fake)
    assert asyncio.run(ai.ask("s", "p", 10)) == ("u3", 1)

def test_vault():
    import vault
    vault.put("Gemini", "secret-value-1234567890")
    assert vault.get("Gemini") == "secret-value-1234567890"
    assert b"secret-value" not in q("SELECT blob FROM secrets")[0][0]
    vault.delete("Gemini")
    assert vault.get("Gemini") is None

def test_apk_project_and_queue(monkeypatch):
    import apkbuild, asyncio, apphandlers, main
    src = apkbuild.android_project({"index.html": b"<html></html>"}, 'x"<y', 7, 2)
    files = apkbuild.read_zip(src)
    assert apkbuild.find_project(files)[0] == "gradle"
    assert 'label="xy"' in files["app/src/main/AndroidManifest.xml"].decode()
    assert apkbuild.find_project({"a/index.html": b"", "a/s.js": b""}) == ("web", {"index.html": b"", "s.js": b""})
    pid, ver = apphandlers.save(1, "x", src)
    assert ver == 1 and apphandlers.own_project(1, pid) and not apphandlers.own_project(2, pid)
    import yaml
    assert yaml.safe_load(apkbuild.WORKFLOW)["jobs"]["apk"]["steps"][-1]["with"]["name"] == "apk"

def test_user_gate_and_multifile(monkeypatch):
    import asyncio, limits, appwriter
    q("DELETE FROM users")
    q("INSERT OR REPLACE INTO settings VALUES('max_users',1)")
    q("INSERT OR REPLACE INTO settings VALUES('daily_default',123)")
    assert limits.admit(50) and limits.admit(50) and not limits.admit(51) and limits.admit(1)
    assert core.user(50)["daily"] == 123
    replies = ['{"files":[{"path":"index.html"},{"path":"app.js"}]}',
               '<html><script src="app.js"></script>', '</html><<END>>', 'var a=1;<<END>>']
    async def fake(*a):
        return ('{"fix": []}' if "QA tester" in a[0] else "OK" if "reviewer" in a[0] else replies.pop(0)), 1
    async def progress(t):
        pass
    monkeypatch.setattr(appwriter, "ask", fake)
    out = asyncio.run(appwriter.write_app("x", 100, 5, progress, lambda n: None, lambda n: True))
    assert out["index.html"].endswith(b"</html>") and b"<script>var a=1;</script>" in appwriter.preview(out)
'''

TESTS['double'] = r'''import asyncio
import test_core  # noqa: sets up the test environment
import flow, images, main


class State:
    def __init__(self): self.data = {}
    async def get_data(self): return dict(self.data)
    async def clear(self): self.data = {}


def test_second_tap_does_not_crash():
    async def run():
        await flow.make(None, 1, State(), None)
        await flow.finish(None, 1, State())
        await flow.proceed(None, State())
        await images.step(None, 1, State())
        await images.ask(None, State())
    asyncio.run(run())


def test_error_message_shows_location():
    try:
        {}["name"]
    except KeyError as e:
        assert main.where(e).startswith("test_double.py:")
'''

TESTS['extra'] = r'''import test_core
import backup, games, panel

def test_bus_request_uses_ready_game():
    assert games.match("3D বাস গেম বানাও") == "bus"
    assert games.match("ক্যালকুলেটর বানাও") == "calc"

def test_delete_backups():
    a, b = backup.create("manual"), backup.create("manual")
    assert panel.delete_backups(a) == 1 and a not in [x["name"] for x in backup.index()]
    panel.delete_backups()
    assert backup.index() == []

def test_extra_wishes_are_not_ignored():
    assert games.match("ট্রাক গেম") == "truck"
    assert games.match("বাস গেম, লাল বাস আর নদীর পাশে রাস্তা") is None
    assert games.kind_of("বাস গেম, লাল বাস আর নদীর পাশে রাস্তা") == "bus"

def test_custom_game_starts_from_working_one(monkeypatch):
    import asyncio, appwriter, games
    async def ask(system, prompt, n):
        raise AssertionError("a new driving game must not be rewritten by the AI")
    monkeypatch.setattr(appwriter, "ask", ask)
    async def quiet(_): pass
    files = asyncio.run(appwriter.write_app("বাস গেম, লাল বাস", 8000, 40, quiet, lambda n: None, lambda n: True))
    assert files["drive.js"] == games.assets("bus")["drive.js"]

def test_plain_calculator_uses_ready_one():
    assert games.match("ফ্রি ক্যালকুলেটর অ্যাপ বানাও") == "calc"
    assert games.match("লোন ক্যালকুলেটর বানাও") is None
'''

TESTS['failover'] = r'''import asyncio
import test_core
import ai, config

def test_busy_provider_is_skipped_at_once(monkeypatch):
    calls = []
    async def fake(url, key, model, field, system, prompt, max_tokens):
        calls.append(url)
        if url == "u1":
            raise ai.Busy("HTTP 429", 60)
        return "ok", 1
    monkeypatch.setattr(config, "PROVIDERS", [("A", "u1", "k", "m", "max_tokens"), ("B", "u2", "k", "m", "max_tokens")])
    monkeypatch.setattr(ai, "_call", fake)
    ai.cooling.clear()
    assert asyncio.run(ai.ask("s", "p", 100))[0] == "ok"
    assert asyncio.run(ai.ask("s", "p", 100))[0] == "ok"
    assert calls == ["u1", "u2", "u2"]
    ai.cooling.clear()
'''

TESTS['fallback'] = r'''"""A busy or broken AI hands the work to the next one."""
import asyncio
import pytest
import test_core
import ai, config

def run(behaviour):
    used = []
    async def fake(url, key, model, field, system, prompt, max_tokens):
        used.append(model)
        return behaviour(url, model)
    providers = [("Gemini", "g", "k", "gemini-3.8-flash", "max_tokens"), ("OpenAI", "o", "k", "o-model", "max_tokens")]
    saved = ai._call, config.PROVIDERS, ai.asyncio.sleep
    async def no_wait(_):
        pass
    ai._call, config.PROVIDERS, ai.asyncio.sleep = fake, providers, no_wait
    ai.cooling.clear()
    try:
        return asyncio.run(ai.ask("s", "p", 2000)), used
    finally:
        ai._call, config.PROVIDERS, ai.asyncio.sleep = saved
        ai.cooling.clear()

def test_busy_model_falls_to_the_next_model():
    def behaviour(url, model):
        if model == "gemini-3.8-flash":
            raise ai.Busy("HTTP 429", 5)
        return "ok", 1
    result, used = run(behaviour)
    assert result == ("ok", 1) and used == ["gemini-3.8-flash", "gemini-3.5-flash-lite"]

def test_bad_key_does_not_stop_the_waiting():
    def behaviour(url, model):
        if url == "o":
            raise RuntimeError("HTTP 401")
        raise ai.Busy("HTTP 429", 5)
    with pytest.raises(ai.Busy):
        run(behaviour)

def test_all_busy_tries_every_ai_again():
    calls = []
    def behaviour(url, model):
        calls.append(url)
        if len(calls) <= 4:          # three Gemini models and OpenAI: all busy once
            raise ai.Busy("HTTP 429", 5)
        return "ok", 1
    assert run(behaviour)[0] == ("ok", 1)

def test_key_check_reports_each_ai():
    async def fake(url, *args):
        if url == "o":
            raise RuntimeError("HTTP 401")
        return "OK", 1
    saved = ai._call, config.PROVIDERS
    ai._call, config.PROVIDERS = fake, [("Gemini", "g", "k", "m", "f"), ("OpenAI", "o", "k", "m", "f")]
    try:
        report = asyncio.run(ai.check())
    finally:
        ai._call, config.PROVIDERS = saved
    assert "✅ Gemini" in report and "❌ OpenAI" in report

def test_a_picture_is_not_sent_to_a_text_only_ai():
    urls = []
    async def fake(url, *args):
        urls.append(url)
        return "ok", 1
    saved = ai._call, config.PROVIDERS
    ai._call, config.PROVIDERS = fake, [("Groq", "q", "k", "m", "f"), ("Gemini", "g", "k", "m", "f")]
    ai.cooling.clear()
    try:
        asyncio.run(ai.ask("s", [{"type": "text", "text": "x"}], 100))
    finally:
        ai._call, config.PROVIDERS = saved
    assert urls == ["g"]

def test_the_reason_keeps_no_key():
    error = ai.failed("HTTP 401", '{"error": {"message": "Incorrect API key provided: sk-abc123***xyz."}}')
    assert str(error) == "HTTP 401" and "abc123" not in error.detail and "Incorrect" in error.detail
'''

TESTS['fill'] = r'''import test_core
import appwriter

def test_dead_buttons_are_found():
    html = b'<button onclick="save()">a</button><button onclick="clearAll()">b</button><script>function save(){}</script>'
    assert appwriter.dead_handlers({"index.html": html}) == ["clearAll"]

def test_fill_added_once():
    once = appwriter.vendor({"index.html": b"<html><body></body></html>"})
    assert appwriter.vendor(once) == once and b"whole screen" in once["index.html"]
'''

TESTS['flow'] = r'''"""Feeds fake Telegram updates through the real dispatcher. AI and GitHub are faked."""
import asyncio, io, time, zipfile
import test_core  # sets the environment
from aiogram import Bot, Dispatcher
from aiogram.client.session.base import BaseSession
from aiogram.types import Chat, Message, Update
import agents, apkbuild, apphandlers, appwriter, extras, flow, handlers, limits, pro

sent = []
class Fake(BaseSession):
    async def make_request(self, bot, method, timeout=None):
        sent.append(method)
        if type(method).__name__.startswith(("Send", "Edit")):
            return Message(message_id=len(sent), date=0, chat=Chat(id=1, type="private")).as_(bot)
        return True
    async def close(self): pass
    async def stream_content(self, *a, **k):
        yield b""

async def fake_ask(system, prompt, n):
    if "architect" in system:
        return '{"files":[{"path":"index.html"}]}', 1
    if "reviewer" in system:
        return "OK", 1
    return "<html><body>Calculator</body></html><<END>>", 1
async def fake_build(source, **kw):
    return b"APK", None

def test_idea_to_apk():
    agents.ask = appwriter.ask = fake_ask
    apkbuild.build = fake_build
    dp = Dispatcher()
    import control
    dp.include_router(control.c)
    import extra30, templates
    dp.include_router(extra30.x3)
    dp.include_router(templates.tp)
    import menu
    dp.include_router(menu.mn)
    import member
    dp.include_router(member.mb)
    import more
    dp.include_router(more.mo)
    import project_tools
    dp.include_router(project_tools.pt)
    import studio
    dp.include_router(studio.st)
    dp.include_router(flow.f)
    dp.include_router(pro.p)
    dp.include_router(extras.x)
    dp.include_router(apphandlers.router)
    dp.include_router(handlers.r)
    dp.message.outer_middleware(limits.Gate())
    dp.callback_query.outer_middleware(limits.Gate())
    bot = Bot("1:a", session=Fake())
    user = {"id": 1, "is_bot": False, "first_name": "o"}
    chat = {"id": 1, "type": "private"}
    def msg(text, i):
        return {"message_id": i, "date": int(time.time()), "chat": chat, "from": user, "text": text}
    async def run():
        steps = [("m", "/start"), ("c", "owner"), ("c", "limits"), ("c", "lim:max_users"), ("m", "5"),
                 ("c", "keys"), ("c", "kset:Gemini"), ("m", "k" * 30), ("m", "/users"), ("m", "/providers"), ("c", "pu:Groq"), ("c", "pt:OpenAI"), ("c", "pt:OpenAI"),
                 ("c", "build:general"), ("m", "calculator app"), ("m", "Calc"), ("c", "nologo"), ("m", "/projects"), ("c", "new"), ("c", "help"), ("c", "apps"), ("c", "app:1"), ("c", "get:1"),
                 ("c", "dup:1"), ("c", "ver:1"), ("m", "/setplan 5 vip 3"), ("m", "/myplan"), ("m", "/support hi"),
                 ("m", "/reply 5 ok"), ("m", "https://example.com"), ("m", "Site"), ("c", "nologo"),
                 ("m", "/history"), ("m", "/search Si"), ("m", "/share 1 1"), ("m", "/package 1 com.me.calc"), ("m", "/signing 1 own"), ("m", "/deps 1"), ("m", "/theme 1 dark"), ("m", "/color 1 #2a9d5c"), ("m", "/font 1 serif"), ("m", "/splash 1 on"),
                 ("m", "/version 1 2.1.0"), ("m", "/check 1"), ("m", "/timeline"), ("m", "/paid 5 100 abc"), ("m", "/payments"),
                 ("m", "/system"), ("m", "/retention 90"), ("m", "/tutorial"), ("c", "page:0"), ("m", "/docs 1"), ("m", "/tsave 1 tools Calc"), ("m", "/templates"), ("c", "tm:view:1"), ("c", "tm:preview:1"),
                 ("m", "/texport 1"), ("m", "/tadmin 1 public"), ("m", "/design 1 export"), ("m", "/buttons 1 round"), ("m", "/component 1 tabs"),
                 ("m", "/config 1"), ("c", "cf:theme:1"), ("m", "/preview 1"), ("m", "/icon 1"), ("m", "/perms 1"), ("m", "/testrun 1"),
                 ("m", "/collab 1 5 edit"), ("m", "/access 5"), ("c", "ac:5:chat"), ("m", "/demo on"), ("m", "/cleanup 2"), ("m", "/analytics"), ("c", "get:1"),
                 ("c", "get:1"), ("c", "ren:1"), ("m", "Calc2"), ("c", "o:users"), ("c", "o:backup"), ("c", "o:audit"), ("c", "o:more"),
                 ("c", "o:maint"), ("c", "o:maint"), ("c", "o:prov"), ("c", "del:1"), ("c", "delyes:1"), ("m", "/apps"), ("m", "/addbutton Help | hello"), ("m", "/start"),
                 ("m", "/stats"), ("m", "/export"), ("m", "/reset"), ("c", "xok"), ("m", "/cancel"), ("m", "/keystore"), 
                 ("m", "/lang bn"), ("c", "build:ai"), ("c", "tpl:chat")]
        for i, (kind, value) in enumerate(steps, 1):
            body = {"message": msg(value, i)} if kind == "m" else {"callback_query": {
                "id": str(i), "from": user, "chat_instance": "x", "data": value, "message": msg("menu", i)}}
            await dp.feed_update(bot, Update.model_validate({"update_id": i, **body}, context={"bot": bot}))
    asyncio.run(run())
    captions = [getattr(m, "caption", "") or "" for m in sent]
    assert any("APK তৈরি" in c for c in captions), [getattr(m, "text", None) for m in sent]
    assert not any("APK তৈরি হয়নি" in c for c in captions)
    assert "Source Code" not in captions

def test_export_reset_import():
    from db import q
    q("INSERT OR REPLACE INTO buttons VALUES('a','b',1)")
    spec = extras.parse_spec(extras.export_spec())
    extras.apply_spec(None)
    assert not q("SELECT * FROM buttons")
    extras.apply_spec(spec)
    assert q("SELECT label FROM buttons") == [("a",)]

def test_keystore_and_cost_cap():
    import base64, core, pro
    from cryptography.hazmat.primitives.serialization import pkcs12
    from db import q
    b64, pw = pro.new_keystore()
    assert pkcs12.load_key_and_certificates(base64.b64decode(b64), pw.encode())[0]
    q("INSERT OR REPLACE INTO settings VALUES('price',100)")
    q("INSERT OR REPLACE INTO settings VALUES('cost_cap',1)")
    assert not core.within_quota(999, 20000)

def test_native_zip_is_converted(monkeypatch):
    import apkbuild
    monkeypatch.setattr(apkbuild, "configured", lambda: False)
    got = {}
    async def fake_name(m, state, request=None, assets=None):
        got["request"] = request
    monkeypatch.setattr(flow, "ask_name", fake_name)
    data = apkbuild.make_zip({"settings.gradle": "", "app/Main.java": "class Main{}"})
    class Doc:
        file_name, file_size = "p.zip", len(data)
    class Msg:
        document = Doc()
        from_user = type("U", (), {"id": 1})
        chat = type("C", (), {"id": 1})
        async def answer(self, *a, **k): pass
        async def answer_document(self, *a, **k): pass
    class FakeBot:
        async def download(self, d):
            return io.BytesIO(data)
    asyncio.run(handlers.document(Msg(), FakeBot(), None))
    assert "class Main" in got["request"]

def test_open_to_all_unlimited_and_never_incomplete(monkeypatch):
    import ai, core
    from db import q
    q("DELETE FROM perms"); q("DELETE FROM settings")
    assert core.allowed(777, 777, "apk")
    core.user(777); q("UPDATE users SET daily=0 WHERE id=777")
    assert core.within_quota(777, 10**9)
    sizes = []
    async def big(*a):
        sizes.append(a[-1])
        if a[-1] > 3000:
            raise ai.TooBig("HTTP 413")
        return "ok", 1
    monkeypatch.setattr(ai, "_call", big)
    assert asyncio.run(ai._retry("s", "p", 10000)) == ("ok", 1) and sizes == [10000, 5000, 2500]
    async def endless(system, prompt, n):
        if "architect" in system:
            return '{"files":[{"path":"index.html"}]}', 1
        return "<html>part", 1
    async def progress(t): pass
    monkeypatch.setattr(appwriter, "ask", endless)
    # an unfinished app is reported, never replaced by a smaller one
    try:
        asyncio.run(appwriter.write_app("x", 100, 5, progress, lambda n: None, lambda n: True))
    except RuntimeError as e:
        assert "index.html" in str(e)
    else:
        raise AssertionError("incomplete app was delivered")
'''

TESTS['games'] = r'''import io, zipfile
import test_core
import appwriter, games, localapk

def test_game_builds_into_apk_with_library():
    for kind in games.GAMES:
        apk = localapk.build(games.assets(kind), kind, 1)
        names = zipfile.ZipFile(io.BytesIO(apk)).namelist()
        assert "assets/index.html" in names
        assert kind == "calc" or ("assets/three.min.js" in names and "assets/drive.js" in names)

def test_library_is_not_requested_from_ai():
    assert appwriter.missing(games.assets("bus")) == []
'''

TESTS['groq'] = r'''"""Groq's free plan answers 413 when prompt + max_tokens is over its per-minute limit."""
import asyncio
import test_core
import ai

def test_413_shrinks_the_reply_to_fit():
    asked = []
    async def fake(url, key, model, field, system, prompt, max_tokens):
        asked.append(max_tokens)
        if max_tokens + 3000 > 8000:
            error = ai.TooBig("HTTP 413")
            error.fit = ai.fitting(f"Limit 8000, Requested {max_tokens + 3000}", max_tokens)
            raise error
        return "ok", 1
    real, ai._call = ai._call, fake
    try:
        assert asyncio.run(ai._retry("u", "k", "m", "f", "s", "p", 32000)) == ("ok", 1)
    finally:
        ai._call = real
    assert asked == [32000, 4800]
'''

TESTS['jobs'] = r'''import asyncio, io, zipfile
import test_core  # sets the environment
import apphandlers, config, jobs
from db import q

class Bot:
    def __init__(self): self.docs, self.texts = [], []
    async def send_message(self, chat, text, **kw): self.texts.append(text)
    async def send_document(self, chat, document, **kw): self.docs.append(document)

def make_job(uid):
    import apkbuild
    pid = q("INSERT INTO projects(owner,name,version) VALUES(?,'R',0) RETURNING id", uid)[0][0]
    source = apkbuild.android_project({"index.html": b"<html></html>"}, "R", pid, 1)
    apphandlers.save(uid, "R", source, pid)
    return jobs.queue.enqueue(uid, "apk", {"pid": pid, "ver": 1, "name": "R", "chat": uid}, str(pid))

def test_job_left_running_is_rebuilt_after_restart():
    jid = make_job(config.OWNER_ID)
    jobs.queue.mark(jid, "running")           # the process died here
    bot = Bot()
    asyncio.run(jobs.resume_pending(bot))
    assert jobs.queue.get(jid)["status"] == "success", (jobs.queue.get(jid), bot.texts)
    assert bot.docs

def test_cancel_needs_ownership():
    jid = make_job(555)
    assert not jobs.cancel(jid, 556)
    assert jobs.cancel(jid, 555) and jobs.queue.get(jid)["status"] == "cancelled"

def test_restart_loop_is_stopped():
    jid = make_job(777)
    for _ in range(3):
        jobs.queue.mark(jid, "running")
    jobs.queue.recover(force=True)
    assert jobs.queue.get(jid)["status"] == "failed"

def test_monitor():
    assert "Queue" in jobs.monitor_text()

def test_godot_command_sends_project():
    from types import SimpleNamespace as N
    sent = []
    async def doc(d, **kw): sent.append(d)
    m = N(from_user=N(id=config.OWNER_ID), chat=N(id=1), answer_document=doc, answer=doc)
    asyncio.run(jobs.godot_project(m, N(args="car Test")))
    names = zipfile.ZipFile(io.BytesIO(sent[0].data)).namelist()
    assert "main.gd" in names and 'vehicle="car"' in zipfile.ZipFile(io.BytesIO(sent[0].data)).read("project.godot").decode()
'''

TESTS['keys'] = r'''import asyncio
import test_core  # noqa: sets up the test environment
import ai, config, keys


def test_prefixes():
    for prefix, name in (("sk-proj-", "OpenAI"), ("sk-or-", "OpenRouter"), ("sk-ant-", "Anthropic"),
                         ("gsk_", "Groq"), ("AQ.", "Gemini"), ("AIza", "Gemini")):
        key = prefix + "x" * 30
        assert config.detect(key) == name and keys.KEY.fullmatch(key)
    assert not keys.KEY.fullmatch("একটা গেম বানাও")


def test_retired_model_falls_back_to_the_list(monkeypatch):
    async def call(url, key, model, *rest):
        if model != "new-model":
            raise RuntimeError("HTTP 404")
        return "OK", 1

    async def models(*args):
        return ["new-model"]

    monkeypatch.setattr(ai, "_call", call)
    monkeypatch.setattr(ai, "list_models", models)
    assert asyncio.run(ai.try_key("Groq", "gsk_x"))[:2] == ("ok", "new-model")


def test_wrong_key_is_rejected(monkeypatch):
    async def call(*args):
        raise RuntimeError("HTTP 401")

    monkeypatch.setattr(ai, "_call", call)
    assert asyncio.run(ai.try_key("OpenAI", "sk-x"))[0] == "bad"
'''

TESTS['landscape'] = r'''import io, zipfile
import test_core  # noqa: sets up the test environment
import apkbuild, games


def project(assets, name):
    z = zipfile.ZipFile(io.BytesIO(apkbuild.android_project(assets, name, 1, 1)))
    return (z.read("app/src/main/AndroidManifest.xml").decode(),
            z.read("app/src/main/java/com/appbuilder/p1/MainActivity.java").decode())


def test_games_are_landscape_and_fullscreen():
    for kind in ("bus", "truck", "car", "bike"):
        manifest, java = project(games.assets(kind), "x")
        assert "sensorLandscape" in manifest and 'appCategory="game"' in manifest
        assert "onWindowFocusChanged" in java


def test_normal_app_follows_the_phone():
    manifest, java = project({"index.html": b"<html></html>"}, "Notes")
    assert "sensorLandscape" not in manifest and "onWindowFocusChanged" not in java
'''

TESTS['more'] = r'''import asyncio, io, json, shutil, subprocess, zipfile
from types import SimpleNamespace as N
import test_core  # sets the environment
import ai, apphandlers, autofix, config, member, migrate, payments, slots
from db import q

migrate.migrate()

def test_migration_is_repeatable():
    assert migrate.migrate() == len(migrate.MIGRATIONS)

def test_owner_controls_tokens_and_star_plans():
    import core, wallet
    said = []
    async def answer(t, **kw): said.append(t)
    boss = N(from_user=N(id=config.OWNER_ID), answer=answer)
    uid = 9001
    try:
        asyncio.run(payments.free_tokens(boss, N(args="1000")))
        core.add_usage(uid, 900)
        assert core.within_quota(uid, 8000) and wallet.available(uid) == 100   # may use the last of it
        core.add_usage(uid, 100)
        assert not core.within_quota(uid, 1)
        asyncio.run(payments.give(boss, N(args=f"{uid} 50000")))               # owner gives more
        assert wallet.available(uid) == 50000
        core.add_usage(uid, 50000)
        asyncio.run(payments.add_plan(boss, N(args="week 40 7 2000")))
        row = payments.plan_row("week")
        assert payments.parse("p:week:40:7:2000") == row and payments.parse("p:week:1:7:2000") is None
        assert payments.grant(uid, row, "c1") and payments.grant(uid, row, "c1") is None
        assert wallet.available(uid) == 2000 and member.plan(uid)[0] == "premium"
        core.add_usage(uid, 2000)
        assert not core.within_quota(uid, 1)
        payments.grant(uid, ("all", 500, 30, 0), "c2")
        assert wallet.available(uid) is None and core.within_quota(uid, 10**9)
    finally:
        q("DELETE FROM prefs WHERE key='free_tokens'")

def test_expiry_notice_sent_once():
    q("INSERT OR REPLACE INTO prefs VALUES(?,?)", "plan:9002", f"premium|{__import__('core').now().date()}")
    sent = []
    async def send(uid, text): sent.append(uid)
    bot = N(send_message=send)
    asyncio.run(payments.notify_expiring(bot)); asyncio.run(payments.notify_expiring(bot))
    assert sent.count(9002) == 1

def test_checks_find_errors():
    found = autofix.check_files({"a.py": b"def (", "b.json": b"{", "i.html": b'<script src="x.js"></script>',
                                 "ok.py": b"x=1"})
    assert len(found) == 3

def test_fix_saves_new_version_and_rejects_bad_answers(monkeypatch):
    uid = config.OWNER_ID
    pid, _ = apphandlers.save(uid, "F", autofix.rezip({"a.py": b"def ("}))
    said = []
    async def answer(t, **kw): said.append(t)
    m = N(from_user=N(id=uid), answer=answer)
    for reply, version in (({"a.py": "def ("}, 1), ({"a.py": "x = 1"}, 2)):
        async def fake(*a, reply=reply): return json.dumps({"files": reply}), 1
        monkeypatch.setattr(ai, "ask", fake)
        asyncio.run(autofix.scan_fix(m, N(command="fix", args=str(pid))))
        assert q("SELECT version FROM projects WHERE id=?", pid)[0][0] == version, said

def test_git_bundle_has_every_version(tmp_path):
    for i in (1, 2):
        (tmp_path / f"v{i}.zip").write_bytes(autofix.rezip({"a.txt": str(i).encode(), "../evil": b"x"}))
    (tmp_path / "r.bundle").write_bytes(autofix.bundle(tmp_path))
    subprocess.run(["git", "clone", "-q", "r.bundle", "c"], cwd=tmp_path, check=True)
    log = subprocess.run(["git", "log", "--format=%s"], cwd=tmp_path / "c", capture_output=True, text=True).stdout
    assert log.split() == ["v2", "v1"] and not (tmp_path / "evil").exists()

def test_two_workers():
    async def run():
        s = slots.PrioritySlot(2)
        await s.acquire(0); await s.acquire(0)
        third = asyncio.create_task(s.acquire(1)); await asyncio.sleep(0)
        assert s.locked() and not third.done()
        s.release(); await third
        assert s.active == 2
    asyncio.run(run())

def test_gradle_build_delivers_signed_release_files(monkeypatch):
    import apkbuild
    uid = config.OWNER_ID
    async def fake(source, extra=None, progress=None):
        extra["app-release.aab"] = b"AAB"
        return b"APK", None
    monkeypatch.setattr(apkbuild, "configured", lambda: True)
    monkeypatch.setattr(apkbuild, "build", fake)
    pid, _ = apphandlers.save(uid, "G", autofix.rezip({"settings.gradle": b""}))
    apphandlers.drafts[uid] = (pid, "G", autofix.rezip({"settings.gradle": b""}))
    sent = []
    async def doc(d, **kw): sent.append(d.filename)
    async def text(t, **kw): pass
    asyncio.run(apphandlers.run_build(uid, N(chat=N(id=uid), answer=text, answer_document=doc, bot=None)))
    assert sent == [f"app{pid}.apk", "app-release.aab"]

def test_owner_is_never_charged_or_limited():
    import pro, core
    said = []
    async def answer(t, **kw): said.append(t)
    m = N(from_user=N(id=config.OWNER_ID), answer=answer)
    asyncio.run(payments.buy(m))
    assert "ফ্রি" in said[-1]
    assert pro.build_block(config.OWNER_ID) is None and core.within_quota(config.OWNER_ID, 10**9)

def test_vulnerability_report(monkeypatch):
    import vuln
    async def fake(packages): return [{"vulns": [{"id": "X-1"}]} if p[1] == "bad" else {} for p in packages]
    monkeypatch.setattr(vuln, "query", fake)
    out = asyncio.run(vuln.report({"requirements.txt": b"bad==1.0\ngood==2.0\n"}))
    assert "bad 1.0: X-1" in out and "good" not in out

def test_gdscript_errors_with_real_godot():
    import os, pytest, engine_studio
    if not os.getenv("GODOT_BIN"):
        pytest.skip("GODOT_BIN not set")
    files = autofix.unzip(engine_studio.create_godot_project("T", "bus"))
    assert autofix.check_files(files) == []
    files["main.gd"] = b"extends Node\nfunc _ready(:\n"
    assert any(x.startswith("main.gd") for x in autofix.check_files(files))

def test_every_owner_button_has_a_handler():
    """Press every button of every section through the real routers."""
    import panel
    flat = [item for _, items in panel.SECTIONS.values() for item in items]
    assert len({i[0] for i in flat}) == len(flat), "a setting is listed twice"
    every = {b.callback_data for k in panel.SECTIONS for row in panel.section_menu(k).inline_keyboard for b in row}
    every |= {b.callback_data for row in panel.main_panel().inline_keyboard for b in row}
    source = "".join(open(f, encoding="utf-8").read() for f in __import__("glob").glob("*.py") if not f.startswith("test_"))
    for data in every:
        if data.startswith("run:"):
            assert f'"{data[4:]}"' in source and __import__("re").search(rf'Command\([^)]*"{data[4:]}"', source), data
        elif data not in ("home",) and not data.startswith(("g:", "flag:")):
            key = data.split(":")[0]
            assert f'"{data}"' in source or f'"{key}:"' in source or key in ("jobs", "o", "kills"), data
    assert all(len(d.encode()) <= 64 for d in every)

def test_voice_screenshot_website_reach_the_app_flow(monkeypatch):
    import flow, more, extra30, ai
    got = []
    async def ask_name(m, state, request=None, assets=None): got.append((request, assets))
    async def transcribe(audio): return "calculator app"
    async def fake_ai(*a): return "a screen with one button", 10
    monkeypatch.setattr(flow, "ask_name", ask_name)
    monkeypatch.setattr(more, "transcribe", transcribe)
    monkeypatch.setattr(ai, "ask", fake_ai)
    async def download(x): return io.BytesIO(b"x")
    async def answer(t, **kw): pass
    who = N(id=config.OWNER_ID)
    base = dict(from_user=who, chat=N(id=1), answer=answer)
    asyncio.run(more.voice(N(voice=N(duration=5), **base), None, N(download=download)))
    asyncio.run(extra30.screenshot(N(photo=[1], caption=None, **base), None, N(download=download)))
    asyncio.run(more.website(N(text="https://example.com", **base), None))
    assert got[0][0] == "calculator app" and got[1][0].startswith("a screen")
    assert b"https://example.com" in got[2][1]["index.html"]

def test_crash_report_usage_and_unity_zip():
    import reports, engine_studio
    try:
        raise ValueError("boom " + (config.BOT_TOKEN or ""))
    except ValueError as e:
        reports.record_crash(e)
    assert "boom" in reports.crash_text() and (not config.BOT_TOKEN or config.BOT_TOKEN not in reports.crash_text())
    assert "token" in reports.usage_text()
    assert "Assets/Editor/BuildScript.cs" in zipfile.ZipFile(io.BytesIO(engine_studio.create_unity_starter())).namelist()

def test_quality_file_reaches_the_ai_and_can_be_replaced():
    import appwriter, standard
    seen = []
    async def fake(system, prompt, size):
        seen.append(system)
        raise RuntimeError("stop")
    original, appwriter.ask = appwriter.ask, fake
    async def quiet(*a): pass
    try:
        standard.save("MARKER-RULE")
        try:
            asyncio.run(appwriter.write_app("notes app", 100, 5, quiet, lambda n: None, lambda n: True))
        except RuntimeError:
            pass
        assert "MARKER-RULE" in seen[0]
    finally:
        appwriter.ask = original
        q("DELETE FROM prefs WHERE key='quality_standard'")
'''

TESTS['package'] = r'''import test_core
import apphandlers
from db import q

def test_package_is_unique_and_stable():
    q("DELETE FROM prefs WHERE key LIKE 'pkg:90%'")
    first = apphandlers.package_name(901)
    assert first == apphandlers.package_name(901) != apphandlers.package_name(902)
    q("DELETE FROM prefs WHERE key='pkg:901'")   # data lost, same project number again
    assert apphandlers.package_name(901) != first
'''

TESTS['panel'] = r'''import asyncio, datetime
import test_core
import config, control, panel
from aiogram import Bot, Dispatcher, Router
from aiogram.filters import Command
from aiogram.types import CallbackQuery, Chat, Message, Update, User

def test_button_runs_command_as_owner():
    seen, t = [], Router()
    @t.message(Command("system"))
    async def system(m):
        seen.append(m.from_user.id)
    async def go():
        bot, dp = Bot("1:" + "a" * 35), Dispatcher()
        dp.include_router(t)
        chat = Chat(id=config.OWNER_ID, type="private")
        msg = Message(message_id=1, date=datetime.datetime.now(), chat=chat, from_user=User(id=1, is_bot=True, first_name="b"), text="x").as_(bot)
        me = User(id=config.OWNER_ID, is_bot=False, first_name="o")
        await panel.replay(dp, bot, msg, me, "/system")
        await bot.session.close()
    asyncio.run(go())
    assert seen == [config.OWNER_ID]

def test_private_mode():
    control.set_flag("private", "1")
    assert control.blocked(config.OWNER_ID + 5)
    assert control.blocked(config.OWNER_ID) is None
    control.set_flag("private", "0")

def test_every_owner_setting_has_a_button():
    """Each owner command is reachable from Owner Settings."""
    import pathlib, re
    found = set()
    for path in pathlib.Path(__file__).parent.glob("*.py"):
        if not path.name.startswith("test"):
            for line in path.read_text(encoding="utf-8").splitlines():
                if ".message(Command(" in line and ("owner" in line or "OWNER_ID" in line):
                    found |= set(re.findall(r'"(\w+)"', line.split("Command(")[1].split(")")[0]))
    # these have their own screens instead of a run button
    screens = {"providers", "maintenance", "perm", "kill", "chatperm", "chatai", "chats", "stats"}
    assert found - screens - set(panel.COMMANDS) == set()

def test_api_keys_button_on_first_screen():
    assert panel.main_panel().inline_keyboard[0][0].callback_data == "keys"
    import handlers, vault
    for name in ("Gemini", "Groq", "OpenAI", "OpenRouter", "GitHub"):
        vault.put(name, "x" * 30)
        assert vault.get(name) == "x" * 30
        assert f"{name}: ✅ বটে সেভ করা" in handlers.key_menu()[0]
        vault.delete(name)
'''

TESTS['setup'] = r'''import test_core
import config

def test_detect():
    assert config.detect("gsk_x") == "Groq"
    assert config.detect("sk-x") == "OpenAI"
    assert config.detect("AIzaX") == "Gemini"
'''

TESTS['start'] = r'''import asyncio, socket
import test_core  # sets the environment
import aiohttp, main

def test_health_server(monkeypatch):
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    monkeypatch.setenv("PORT", str(port))
    async def run():
        runner = await main.health_server()
        async with aiohttp.ClientSession() as c, c.get(f"http://127.0.0.1:{port}/") as r:
            assert await r.text() == "OK"
        await runner.cleanup()
    asyncio.run(run())
'''

TESTS['ultimate'] = r'''import ast, io, zipfile
from pathlib import Path
from build_queue import BuildQueue
from engine_studio import create_godot_project

def test_supported_ai_providers():
    tree=ast.parse(Path('config.py').read_text())
    node=next(n for n in tree.body if isinstance(n,ast.Assign) and any(isinstance(t,ast.Name) and t.id=='PROVIDERS' for t in n.targets))
    names=[ast.literal_eval(item.elts[0]) for item in node.value.elts]
    assert names == ['Gemini','Groq','OpenAI','OpenRouter']

def test_queue_lifecycle_and_retry(tmp_path):
    q=BuildQueue(tmp_path/'queue.sqlite')
    jid=q.enqueue(88,'apk',{'project':'demo'})
    job=q.claim(); assert job['id']==jid
    q.fail(jid,'transient',retry=True)
    job=q.claim(); assert job['id']==jid
    q.complete(jid,{'file':'demo.apk'})
    assert q.list()[0]['status']=='success'

def test_godot_project_archive():
    blob=create_godot_project('Demo Bus','bus')
    with zipfile.ZipFile(io.BytesIO(blob)) as z:
        assert {'project.godot','main.tscn','main.gd','export_presets.cfg'} <= set(z.namelist())
'''

TESTS['wipe'] = r'''import test_core
import backup, config, core, panel
from db import q

def test_wipe_removes_data_and_backups():
    core.audit(1, "x", "", "y")
    q("INSERT OR REPLACE INTO secrets VALUES('Gemini', x'00')")
    q("INSERT OR REPLACE INTO secrets VALUES('GitHub', x'00')")
    q("INSERT INTO projects(owner,name,version) VALUES(1,'p',1)")
    backup.create("manual")
    panel.wipe_all(True)
    assert not q("SELECT 1 FROM projects") and not q("SELECT 1 FROM audit") and backup.index() == []
    assert q("SELECT name FROM secrets") == [("Gemini",)]
    panel.wipe_all(False)
    assert not q("SELECT 1 FROM secrets")
    core.audit(1, "x", "", "y")          # the log works again and is protected again
    try:
        q("DELETE FROM audit")
    except Exception:
        pass
    assert q("SELECT 1 FROM audit")

def test_one_tap_then_yes():
    import asyncio
    class Message:
        async def edit_text(self, text, reply_markup=None):
            self.markup = reply_markup
    class Tap:
        def __init__(self, data):
            self.data, self.message = data, Message()
        async def answer(self, *a, **k):
            pass
    class State:
        async def clear(self):
            pass
    async def go():
        q("INSERT INTO projects(owner,name,version) VALUES(1,'p',1)")
        ask = Tap("wipe")
        await panel.wipe_menu(ask, State())
        yes = ask.message.markup.inline_keyboard[0][0].callback_data
        await panel.wipe_do(Tap("wp:wrong"))
        assert q("SELECT 1 FROM projects")
        await panel.wipe_do(Tap(yes))
        assert not q("SELECT 1 FROM projects")
    asyncio.run(go())
'''

TESTS['world'] = r'''import test_core  # noqa: sets up the test environment
import flow, games


def test_driving_games_use_the_open_map():
    for kind in ("bus", "truck", "car"):
        files = games.assets(kind)
        assert b"Open-world" in files["drive.js"] and b'id="shop"' in files["index.html"]
    assert b"Open-world" not in games.assets("bike")["drive.js"]


def test_only_the_bus_game_has_its_own_icon():
    assert flow.game_icon(games.assets("bus")).startswith(b"\x89PNG")
    assert flow.game_icon(games.assets("truck")) is None
'''


def main(wanted):
    names = wanted or list(TESTS)
    unknown = [n for n in names if n not in TESTS]
    if unknown:
        sys.exit("Unknown test: " + ", ".join(unknown))
    made, failed = [], []
    try:
        for name in dict.fromkeys(["core", *names]):
            path = ROOT / f"test_{name}.py"
            if path.exists():
                sys.exit(f"{path.name} already exists, not overwriting it")
            path.write_text(TESTS[name], encoding="utf-8")
            made.append(path)
        for name in names:
            code = subprocess.run([sys.executable, "-m", "pytest", "-q", f"test_{name}.py"], cwd=ROOT).returncode
            print(f"{name}: {'OK' if code == 0 else 'FAIL'}", flush=True)
            if code:
                failed.append(name)
    finally:
        for path in made:
            path.unlink(missing_ok=True)
    print(f"{len(names) - len(failed)}/{len(names)} passed", "failed: " + ", ".join(failed) if failed else "")
    sys.exit(1 if failed else 0)


if __name__ == "__main__":
    main(sys.argv[1:])
