"""Control an explicitly authorized Android device through Android platform-tools."""
import io
import ipaddress
import json
import os
from pathlib import Path
import re
import shlex
import shutil
import subprocess
import time
import unicodedata
from urllib.parse import quote

BASE = Path(__file__).resolve().parent.parent
WIRELESS_CONFIG = BASE / "config" / "android_wireless.json"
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
    if not selected:
        saved = _wireless_config()
        if saved:
            endpoint = saved["endpoint"]
            if endpoint not in ready and not ready:
                _run(["connect", endpoint])
                ready = [row["serial"] for row in devices() if row["state"] == "device"]
            if endpoint in ready:
                _verify_phone(endpoint, saved["identity"])
                return endpoint
    if selected:
        if selected not in ready:
            raise RuntimeError("Selected phone is offline or unauthorized. Unlock it and approve USB debugging.")
        return selected
    if len(ready) != 1:
        raise RuntimeError("Connect and authorize one Android phone, or specify serial when multiple devices are connected.")
    return ready[0]


def _wireless_config():
    try:
        saved = json.loads(WIRELESS_CONFIG.read_text(encoding="utf-8"))
        host, port = saved["endpoint"].split(":")
        address = ipaddress.IPv4Address(host)
        if not address.is_private or address.is_loopback or int(port) != 5555 or not saved["identity"]:
            return None
        return saved
    except (OSError, ValueError, KeyError, TypeError):
        return None


def _verify_phone(endpoint, identity):
    actual = _run(["shell", "getprop ro.serialno"], endpoint).strip()
    if not actual or actual != identity:
        raise RuntimeError("Wireless device identity differs from the saved phone. Reconnect the intended phone by USB and set up wireless again.")


def connect_wireless(serial=None):
    """Enable USB-bootstrapped Wi-Fi ADB and remember only a verified endpoint."""
    source = _device(serial)
    identity = _run(["shell", "getprop ro.serialno"], source).strip()
    if not identity:
        raise RuntimeError("Cannot verify this phone's identity.")
    routes = _run(["shell", "ip -4 route show dev wlan0"], source)
    match = re.search(r"\bsrc\s+(\d+\.\d+\.\d+\.\d+)", routes)
    if not match:
        raise RuntimeError("Connect the phone to the same Wi-Fi as this PC, then retry.")
    address = ipaddress.IPv4Address(match.group(1))
    if not address.is_private or address.is_loopback:
        raise ValueError("Use a private local Wi-Fi network for wireless control.")
    endpoint = f"{address}:5555"
    _run(["tcpip", "5555"], source)
    for attempt in range(5):
        time.sleep(1)
        _run(["connect", endpoint])
        if any(row["serial"] == endpoint and row["state"] == "device" for row in devices()):
            _verify_phone(endpoint, identity)
            WIRELESS_CONFIG.parent.mkdir(parents=True, exist_ok=True)
            WIRELESS_CONFIG.write_text(json.dumps({"endpoint": endpoint, "identity": identity}), encoding="utf-8")
            return "Phone connected over Wi-Fi. USB can be unplugged. Wireless control requires this local network; reconnect USB after a phone reboot or IP change."
    raise RuntimeError("Wireless connection failed. Keep USB connected and check that both devices share Wi-Fi and port 5555 is reachable.")


def _phone_number(value):
    if not isinstance(value, str) or not re.fullmatch(r"\+?[0-9 ()-]+", value.strip()):
        raise ValueError("Provide a phone number with digits and optional leading +; service codes and extensions are not supported.")
    number = re.sub(r"[ ()-]", "", value.strip())
    if not re.fullmatch(r"\+?[0-9]{3,15}", number):
        raise ValueError("Phone numbers must contain 3 to 15 digits.")
    return number


def _contact_name_key(value):
    return "".join(unicodedata.normalize("NFKC", value).casefold().split())


def _query_contacts(uri, serial, name_key=None):
    args = ["content", "query", "--uri", uri, "--projection", "contact_id:data1:display_name"]
    try:
        output = _run(["shell", shlex.join(args)], serial)
    except RuntimeError as exc:
        raise RuntimeError("Android contact lookup failed. Unlock the phone and check Contacts access; do not guess the number.") from exc
    if any(marker in output.lower() for marker in ("exception", "permission denial", "error while", "error:")):
        raise RuntimeError("Android blocked contact lookup. Unlock the phone and use its Contacts app to find the recipient.")
    contacts, seen = [], set()
    row_count = 0
    for line in output.splitlines():
        if not line.startswith("Row:"):
            continue
        row_count += 1
        match = re.fullmatch(r"Row: \d+ contact_id=(\d+), data1=(.*?), display_name=(.*)", line)
        if not match:
            raise RuntimeError("Could not safely parse Android contact results; no call was placed.")
        contact_id, raw_number, display_name = match.groups()
        # Filter before interpreting numbers: unrelated contacts must not affect lookup.
        if name_key is not None and _contact_name_key(display_name) != name_key:
            continue
        try:
            number = _phone_number(raw_number.replace("\u00a0", " ").replace(".", ""))
        except ValueError:
            raise RuntimeError("A matching contact has an unsupported phone-number format. Open Contacts to choose the number.")
        key = (contact_id, number)
        if key not in seen:
            seen.add(key)
            contacts.append({"name": display_name, "number": number, "contact_id": contact_id})
    if not row_count and output.strip() and "No result found" not in output:
        raise RuntimeError("Unexpected contact lookup response; no call was placed.")
    return contacts


def find_contacts(name, serial):
    """Resolve names without case/spacing differences; never persist contacts."""
    if not isinstance(name, str) or not name.strip() or len(name) > 120 or any(ord(c) < 32 for c in name):
        raise ValueError("Provide a contact name of 1?120 characters.")
    key = _contact_name_key(name)
    uri = "content://com.android.contacts/data/phones"
    filtered = uri + "/filter/" + quote(name.strip(), safe="")
    filtered += "?search_display_name=1&search_phone_number=0"
    contacts = _query_contacts(filtered, serial)
    # Android's own filter may omit Papa Ji for papaji. Scan in memory for
    # normalized exact matches before considering partial provider matches.
    exact = _query_contacts(uri, serial, name_key=key)
    return exact or contacts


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
        return json.dumps(devices())
    if action == "connect_wireless":
        return connect_wireless(p.get("serial"))
    if action == "read_screen":
        from actions.screen_read import screen_read
        return screen_read({"target": "phone", "question": p.get("text", "Describe this screen."), "serial": p.get("serial")})
    serial = _device(p.get("serial"))
    if action == "find_contacts":
        return json.dumps({"matches": find_contacts(p.get("contact_name"), serial)}, ensure_ascii=False)
    if action == "disconnect_wireless":
        saved = _wireless_config()
        if not saved:
            return "No saved wireless connection."
        _verify_phone(saved["endpoint"], saved["identity"])
        _run(["usb"], saved["endpoint"])
        _run(["disconnect", saved["endpoint"]])
        WIRELESS_CONFIG.unlink(missing_ok=True)
        return "Wireless ADB disabled. Connect USB to control the phone again."
    if action in {"dial", "call"}:
        if p.get("contact_name"):
            matches = find_contacts(p["contact_name"], serial)
            if p.get("number"):
                selected_number = _phone_number(p["number"])
                matches = [c for c in matches if c["number"] == selected_number]
            if not matches:
                return "No matching phone contact found. Ask for the saved contact name or use the phone Contacts app; no call was placed."
            if len(matches) != 1:
                return json.dumps({"status": "needs_selection", "message": "Multiple contacts or phone numbers match. Ask which one; no call was placed.", "matches": matches}, ensure_ascii=False)
            number = matches[0]["number"]
        else:
            number = _phone_number(p.get("number"))
        intent = "android.intent.action.CALL" if action == "call" else "android.intent.action.DIAL"
        args = ["am", "start", "-W", "-a", intent, "-d", "tel:" + number]
    elif action == "end_call":
        args = ["input", "keyevent", "6"]
    elif action in {"tap", "swipe"}:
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
    if action == "call":
        return "Call request sent to Android. Check the phone for SIM selection or permission prompts; this does not confirm the recipient answered. Audio stays on the phone."
    if action == "dial":
        return "Number opened in the phone dialer. The call has not been placed."
    if action == "end_call":
        return "End-call key sent to the phone."
    return output or f"Android {action} completed. Read the phone screen to verify the result."
