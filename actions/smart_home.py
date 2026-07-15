"""
smart_home.py — Home Assistant voice control.

Works with any device exposed through Home Assistant (Hue, smart plugs,
thermostats, locks, etc.) via its REST API, so you don't need a separate
integration per vendor.

Setup:
1. In Home Assistant: Profile -> Security -> Long-Lived Access Tokens -> Create.
2. Save config/home_assistant.json:
   { "base_url": "http://homeassistant.local:8123", "token": "YOUR_TOKEN" }

Actions: turn_on | turn_off | toggle | set_brightness | set_color |
         set_temperature | list_devices | get_state
"""

import json
from pathlib import Path

import requests

BASE_DIR    = Path(__file__).resolve().parent.parent
CONFIG_PATH = BASE_DIR / "config" / "home_assistant.json"


def _load_config():
    if not CONFIG_PATH.exists():
        return None
    return json.loads(CONFIG_PATH.read_text(encoding="utf-8"))


def _headers(token):
    return {"Authorization": f"Bearer {token}", "Content-Type": "application/json"}


def _find_entity(base_url, headers, name_hint, domain_filter=None):
    """Fuzzy-match a device name (e.g. 'living room lamp') to a HA entity_id."""
    r = requests.get(f"{base_url}/api/states", headers=headers, timeout=8)
    r.raise_for_status()
    states = r.json()
    name_hint_l = name_hint.lower()
    best = None
    for s in states:
        eid = s["entity_id"]
        if domain_filter and not eid.startswith(domain_filter + "."):
            continue
        friendly = s.get("attributes", {}).get("friendly_name", "").lower()
        if name_hint_l in friendly or name_hint_l in eid.lower():
            best = s
            if friendly == name_hint_l:
                break
    return best


def smart_home(parameters: dict, player=None) -> str:
    cfg = _load_config()
    if not cfg or not cfg.get("base_url") or not cfg.get("token"):
        return (
            "Smart home not configured. Create config/home_assistant.json with "
            "your Home Assistant URL and a long-lived access token."
        )

    base_url = cfg["base_url"].rstrip("/")
    headers  = _headers(cfg["token"])
    action   = (parameters.get("action") or "").lower()
    device   = parameters.get("device", "")

    try:
        if action == "list_devices":
            r = requests.get(f"{base_url}/api/states", headers=headers, timeout=8)
            r.raise_for_status()
            states = r.json()
            controllable = [
                s for s in states
                if s["entity_id"].split(".")[0] in ("light", "switch", "climate", "lock", "fan", "cover")
            ]
            if not controllable:
                return "No controllable devices found."
            lines = [
                f"- {s['attributes'].get('friendly_name', s['entity_id'])} ({s['state']})"
                for s in controllable
            ]
            if player and hasattr(player, "show_content"):
                player.show_content("Smart Home Devices", "\n".join(lines))
            return "\n".join(lines[:25])

        if not device:
            return "Which device? Say the device name, e.g. 'living room lamp'."

        entity = _find_entity(base_url, headers, device)
        if not entity:
            return f"Couldn't find a device matching '{device}'. Try list_devices first."
        entity_id = entity["entity_id"]
        domain    = entity_id.split(".")[0]
        friendly  = entity["attributes"].get("friendly_name", entity_id)

        def call_service(service, data=None):
            payload = {"entity_id": entity_id, **(data or {})}
            resp = requests.post(
                f"{base_url}/api/services/{domain}/{service}",
                headers=headers, json=payload, timeout=8,
            )
            resp.raise_for_status()

        if action == "turn_on":
            call_service("turn_on")
            result = f"Turned on {friendly}."
        elif action == "turn_off":
            call_service("turn_off")
            result = f"Turned off {friendly}."
        elif action == "toggle":
            call_service("toggle")
            result = f"Toggled {friendly}."
        elif action == "set_brightness":
            pct = int(parameters.get("value", 100))
            call_service("turn_on", {"brightness_pct": pct})
            result = f"Set {friendly} brightness to {pct}%."
        elif action == "set_color":
            color = parameters.get("value", "white")
            call_service("turn_on", {"color_name": color})
            result = f"Set {friendly} color to {color}."
        elif action == "set_temperature":
            temp = float(parameters.get("value", 21))
            call_service("set_temperature", {"temperature": temp})
            result = f"Set {friendly} to {temp} degrees."
        elif action == "get_state":
            result = f"{friendly} is currently {entity['state']}."
        else:
            return f"Unknown smart home action: {action}"

        if player:
            player.write_log(f"HOME: {result}")
        return result

    except requests.RequestException as e:
        return f"Could not reach Home Assistant: {e}"
    except Exception as e:
        return f"Smart home error: {e}"
