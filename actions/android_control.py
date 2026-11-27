"""Control an explicitly authorized Android device through Android platform-tools."""
import io
import os
from pathlib import Path
import re
import shlex
import shutil
import subprocess

BASE = Path(__file__).resolve().parent.parent
KEYS = {"home": 3, "back": 4, "enter": 66, "backspace": 67,
        "recent": 187, "wake": 224, "volume_up": 24, "volume_down": 25}


def _adb_path():
    path = os.environ.get("FRIDAY_ADB") or shutil.which("adb")
    local = BASE / "tools" / "platform-tools" / ("adb.exe" if os.name == "nt" else "adb")
    if not path and local.exists():
        path = str(local)
    if not path:
        raise RuntimeError("Install Android platform-tools in tools/platform-tools or set FRIDAY_ADB. See DEVICE_SETUP.md.")
    return path


def _run(args, serial=None, binary=False):
    command = [_adb_path()]
    if serial:
        command += ["-s", serial]
    command += args
    result = subprocess.run(command, capture_output=True, timeout=20,
                            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    if result.returncode:
        raise RuntimeError(result.stderr.decode("utf-8", errors="replace").strip() or "ADB command failed")
    return result.stdout if binary else result.stdout.decode("utf-8", errors="replace").strip()


def devices():
    rows = []
    for line in _run(["devices", "-l"]).splitlines()[1:]:
        parts = line.split()
        if len(parts) >= 2:
            rows.append({"serial": parts[0], "state": parts[1], "details": " ".join(parts[2:])})
    return rows


def _device(serial=None):
    rows = devices()
    selected = serial or os.environ.get("FRIDAY_ANDROID_SERIAL")
    ready = [row["serial"] for row in rows if row["state"] == "device"]
    if selected:
        if selected not in ready:
            raise RuntimeError("Selected phone is offline or unauthorized. Unlock it and approve USB debugging.")
        return selected
    if len(ready) != 1:
        raise RuntimeError("Connect and authorize one Android phone, or specify serial when multiple devices are connected.")
    return ready[0]


def capture_android(serial=None):
    data = _run(["exec-out", "screencap", "-p"], _device(serial), binary=True)
    if not data.startswith(b"\x89PNG\r\n\x1a\n"):
        raise RuntimeError("Phone did not return a screenshot. Unlock it and retry.")
    return data, "image/png"


def _point(params, x, y, width, height):
    px, py = int(params[x]), int(params[y])
    if not (0 <= px < width and 0 <= py < height):
        raise ValueError(f"Coordinates outside phone screen ({width} x {height})")
    return str(px), str(py)


def android_control(parameters, **kwargs):
    p = parameters or {}
    action = p.get("action", "devices")
    if action == "devices":
        import json
        return json.dumps(devices())
    if action == "read_screen":
        from actions.screen_read import screen_read
        return screen_read({"target": "phone", "question": p.get("text", "Describe this screen."), "serial": p.get("serial")})
    serial = _device(p.get("serial"))
    if action in {"tap", "swipe"}:
        from PIL import Image
        data, _ = capture_android(serial)
        with Image.open(io.BytesIO(data)) as image:
            width, height = image.size
        if action == "tap":
            args = ["input", "tap", *_point(p, "x", "y", width, height)]
        else:
            duration = max(100, min(3000, int(p.get("duration_ms", 400))))
            args = ["input", "swipe", *_point(p, "x", "y", width, height),
                    *_point(p, "x2", "y2", width, height), str(duration)]
    elif action == "press":
        key = p.get("key", "back")
        if key not in KEYS:
            raise ValueError("Supported keys: " + ", ".join(KEYS))
        args = ["input", "keyevent", str(KEYS[key])]
    elif action == "type":
        value = p.get("text", "")
        if not value or len(value) > 2000 or not value.isascii() or any(ord(c) < 32 for c in value) or "%s" in value:
            raise ValueError("Android typing supports 1–2000 printable ASCII characters without literal %s. Use the phone keyboard for other text.")
        args = ["input", "text", value.replace(" ", "%s")]
    elif action == "open_app":
        package = p.get("package", "")
        if not re.fullmatch(r"[A-Za-z][A-Za-z0-9_]*(?:\.[A-Za-z][A-Za-z0-9_]*)+", package):
            raise ValueError("Provide an Android package name, such as com.android.settings")
        args = ["monkey", "-p", package, "-c", "android.intent.category.LAUNCHER", "1"]
    elif action == "list_apps":
        args = ["pm", "list", "packages"]
    else:
        raise ValueError("Unknown Android action")
    # adb shell uses a remote shell: quote each argument even with shell=False locally.
    output = _run(["shell", " ".join(shlex.quote(arg) for arg in args)], serial)
    if "error" in output.lower() or "exception" in output.lower() or "aborted" in output.lower():
        raise RuntimeError(output)
    return output or f"Android {action} completed. Read the phone screen to verify the result."
