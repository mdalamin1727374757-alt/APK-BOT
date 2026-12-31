"""Known-vulnerability check of pinned dependencies, using the public OSV database."""
import json, re
import aiohttp
from aiogram import Router
from aiogram.filters import Command, CommandObject
from aiogram.types import Message

vn = Router()
OSV = "https://api.osv.dev/v1/querybatch"

def pinned(files):
    found = set()
    for name, data in files.items():
        base, text = name.rsplit("/", 1)[-1], data.decode("utf-8", "replace")
        if base == "requirements.txt":
            found |= {("PyPI", n, v) for n, v in re.findall(r"^\s*([A-Za-z0-9_.-]+)(?:\[[^\]]*\])?==([\w.+-]+)", text, re.M)}
        elif base == "package.json":
            try:
                deps = json.loads(text).get("dependencies", {})
                found |= {("npm", n, v) for n, v in deps.items() if re.fullmatch(r"\d+\.\d+\.\d+", str(v))}
            except (ValueError, AttributeError):
                pass
        elif base.endswith((".gradle", ".kts")):
            found |= {("Maven", f"{g}:{a}", v) for g, a, v in
                      re.findall(r"""(?:implementation|api)\s*\(?\s*["']([\w.-]+):([\w.-]+):([\d][\w.-]*)["']""", text)}
    return sorted(found)[:200]

async def query(packages):
    body = {"queries": [{"package": {"ecosystem": e, "name": n}, "version": v} for e, n, v in packages]}
    async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=30)) as s:
        async with s.post(OSV, json=body) as r:
            r.raise_for_status()
            return (await r.json())["results"]

async def report(files):
    packages = pinned(files)
    if not packages:
        return "নির্দিষ্ট version-সহ কোনো dependency পাওয়া যায়নি।"
    results = await query(packages)
    bad = [f"{n} {v}: " + ", ".join(x["id"] for x in res["vulns"][:5])
           for (_, n, v), res in zip(packages, results) if res.get("vulns")]
    return "\n".join(bad[:30]) if bad else f"{len(packages)}টি package-এ পরিচিত vulnerability পাওয়া যায়নি।"

@vn.message(Command("vuln"))
async def scan(m: Message, command: CommandObject):
    import autofix
    loaded = autofix.load(m.from_user.id, command.args)
    if not loaded:
        return await m.answer("/vuln প্রজেক্টID")
    try:
        await m.answer((await report(loaded[3]))[:4000])
    except Exception as e:
        await m.answer(f"Scan করা যায়নি: {e}")
