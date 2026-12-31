"""Godot-first game project scaffolding and optional real CLI exports."""
import io, shutil, subprocess, tempfile, zipfile
from pathlib import Path

class EngineUnavailable(RuntimeError): pass

def detect_engines():
    return {"godot": shutil.which("godot") or shutil.which("godot4"), "unity": shutil.which("Unity") or shutil.which("unity-editor")}

PRESET = """[preset.0]
name="Android"
platform="Android"
runnable=true
export_filter="all_resources"
include_filter=""
exclude_filter=""
export_path="build/android.apk"

[preset.0.options]
architectures/armeabi-v7a=false
architectures/arm64-v8a=true
package/unique_name="%s"
package/signed=true
"""

def create_godot_project(name="MAX Game", game_type="bus"):
    """Drivable 3D starter (box models): bus, truck, car, bike or open world."""
    safe = "".join(c for c in name if c.isalnum() or c in " _-")[:40].strip() or "MAX Game"
    kind = game_type if game_type in ("bus", "truck", "car", "bike", "world") else "bus"
    files = {
        "project.godot": ('config_version=5\n\n[application]\nconfig/name="' + safe + '"\n'
                          'run/main_scene="res://main.tscn"\n\n[display]\nwindow/size/viewport_width=1280\n'
                          'window/size/viewport_height=720\nwindow/stretch/mode="canvas_items"\n'
                          'window/stretch/aspect="expand"\nwindow/handheld/orientation=4\n\n'
                          '[game]\nvehicle="' + kind + '"\n\n[rendering]\n'
                          'renderer/rendering_method="mobile"\n'
                          'textures/vram_compression/import_etc2_astc=true\n'),
        "main.tscn": ('[gd_scene load_steps=2 format=3]\n\n[ext_resource type="Script" path="res://main.gd" id="1"]\n\n'
                      '[node name="Main" type="Node3D"]\nscript = ExtResource("1")\n'),
        "main.gd": (Path(__file__).parent / "vehicle.gd").read_text(encoding="utf-8"),
        "systems.gd": (Path(__file__).parent / "systems.gd").read_text(encoding="utf-8"),
        "export_presets.cfg": PRESET % "com.maxeditor.game",
        "README_ENGINE.md": f"# {safe}\n\nGodot 4.5 starter ({kind}): box-model vehicle with physics, touch controls, "
                            "two cameras, traffic, missions, weather, save/load, graphics presets and LAN play. It is a starting point with box models, not a finished simulator.\n",
    }
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        for n, v in files.items():
            z.writestr(n, v)
    return out.getvalue()

def export_godot(project_zip, output, preset="Android"):
    exe=detect_engines()["godot"]
    if not exe: raise EngineUnavailable("Godot 4 CLI is not installed on this worker")
    if len(project_zip)>250_000_000: raise ValueError("Project ZIP exceeds 250 MB")
    with tempfile.TemporaryDirectory(prefix="max-godot-") as td:
        root=Path(td).resolve()
        with zipfile.ZipFile(io.BytesIO(project_zip)) as z:
            for info in z.infolist():
                target=(root/info.filename).resolve()
                if root not in target.parents and target!=root: raise ValueError("Unsafe ZIP path")
                if info.file_size>100_000_000: raise ValueError("Oversized project member")
                z.extract(info,root)
        proj=next(root.rglob("project.godot"),None)
        if not proj: raise ValueError("project.godot missing")
        r=subprocess.run([exe,"--headless","--path",str(proj.parent),"--export-debug",preset,output],capture_output=True,text=True,timeout=1800)
        if r.returncode: raise RuntimeError((r.stdout+"\n"+r.stderr)[-12000:])
        if not Path(output).is_file() or Path(output).stat().st_size<1024: raise RuntimeError("Godot export output missing/invalid")
        return output

def export_unity(project_dir, output, build_method):
    exe=detect_engines()["unity"]
    if not exe: raise EngineUnavailable("Unity Editor CLI and Android Build Support are not installed")
    if not build_method or any(x in build_method for x in (";","&&","|","`")): raise ValueError("Invalid Unity method")
    r=subprocess.run([exe,"-batchmode","-quit","-projectPath",str(Path(project_dir).resolve()),"-executeMethod",build_method,"-logFile","-"],capture_output=True,text=True,timeout=3600)
    if r.returncode: raise RuntimeError((r.stdout+"\n"+r.stderr)[-12000:])
    if not Path(output).is_file(): raise RuntimeError("Unity export output missing")
    return output

def create_unity_starter():
    """Scripts to drop into a new Unity project. Never compiled here: there is no Unity Editor."""
    folder = Path(__file__).parent
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("Assets/Scripts/BusController.cs", (folder / "BusController.cs").read_text(encoding="utf-8"))
        z.writestr("Assets/Editor/BuildScript.cs", (folder / "BuildScript.cs").read_text(encoding="utf-8"))
        z.writestr("README.txt", "নতুন Unity 3D project-এ Assets ফোল্ডারটি কপি করুন। BusController-এ চারটি "
                   "WheelCollider যুক্ত করুন। Android build: BuildScript.Apk বা BuildScript.Aab। "
                   "এই script-গুলো Unity-তে compile করে পরীক্ষা করা হয়নি।\n")
    return out.getvalue()
