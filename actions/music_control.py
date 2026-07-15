"""
music_control.py — Spotify voice control via spotipy.

Requires Spotify Premium (playback control needs Premium) and an active
device (Spotify open somewhere — desktop app, phone, or web player).

Setup:
1. https://developer.spotify.com/dashboard -> Create app.
   Redirect URI: http://127.0.0.1:8888/callback
2. Save config/spotify.json:
   { "client_id": "...", "client_secret": "...",
     "redirect_uri": "http://127.0.0.1:8888/callback" }
3. First call opens a browser for one-time Spotify login consent; the
   token is cached at config/.spotify_cache.

Actions: play | pause | resume | next | previous | queue | set_volume |
         current_track | search_play | list_devices | transfer_device
"""

import json
from pathlib import Path

BASE_DIR    = Path(__file__).resolve().parent.parent
CONFIG_PATH = BASE_DIR / "config" / "spotify.json"
CACHE_PATH  = BASE_DIR / "config" / ".spotify_cache"

SCOPES = (
    "user-modify-playback-state user-read-playback-state "
    "user-read-currently-playing"
)

_client = None


def _get_client():
    global _client
    if _client is not None:
        return _client

    try:
        import spotipy
        from spotipy.oauth2 import SpotifyOAuth
    except ImportError:
        raise RuntimeError("spotipy not installed. Run: pip install spotipy")

    if not CONFIG_PATH.exists():
        raise RuntimeError(
            "Spotify not configured. Create config/spotify.json with "
            "client_id, client_secret, redirect_uri (see actions/music_control.py docstring)."
        )
    cfg = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))

    auth = SpotifyOAuth(
        client_id=cfg["client_id"],
        client_secret=cfg["client_secret"],
        redirect_uri=cfg.get("redirect_uri", "http://127.0.0.1:8888/callback"),
        scope=SCOPES,
        cache_path=str(CACHE_PATH),
        open_browser=True,
    )
    _client = spotipy.Spotify(auth_manager=auth)
    return _client


def _active_device_id(sp):
    devices = sp.devices().get("devices", [])
    for d in devices:
        if d.get("is_active"):
            return d["id"]
    return devices[0]["id"] if devices else None


def music_control(parameters: dict, player=None) -> str:
    action = (parameters.get("action") or "play").lower()

    try:
        sp = _get_client()
    except RuntimeError as e:
        return str(e)

    try:
        if action == "list_devices":
            devices = sp.devices().get("devices", [])
            if not devices:
                return "No Spotify devices found. Open Spotify somewhere first."
            return "\n".join(f"- {d['name']} ({d['type']}){' [active]' if d['is_active'] else ''}" for d in devices)

        device_id = _active_device_id(sp)

        if action == "search_play":
            query = parameters.get("query", "")
            if not query:
                return "What should I play?"
            results = sp.search(q=query, type="track", limit=1)
            tracks = results.get("tracks", {}).get("items", [])
            if not tracks:
                return f"Couldn't find '{query}' on Spotify."
            track = tracks[0]
            if not device_id:
                return "No active Spotify device. Open Spotify on a device first."
            sp.start_playback(device_id=device_id, uris=[track["uri"]])
            name = track["name"]
            artist = track["artists"][0]["name"] if track["artists"] else ""
            result = f"Playing '{name}' by {artist}."

        elif action in ("play", "resume"):
            if not device_id:
                return "No active Spotify device. Open Spotify on a device first."
            sp.start_playback(device_id=device_id)
            result = "Resumed playback."

        elif action == "pause":
            sp.pause_playback(device_id=device_id)
            result = "Paused."

        elif action == "next":
            sp.next_track(device_id=device_id)
            result = "Skipped to next track."

        elif action == "previous":
            sp.previous_track(device_id=device_id)
            result = "Went back a track."

        elif action == "queue":
            query = parameters.get("query", "")
            if not query:
                return "What should I queue?"
            results = sp.search(q=query, type="track", limit=1)
            tracks = results.get("tracks", {}).get("items", [])
            if not tracks:
                return f"Couldn't find '{query}' on Spotify."
            sp.add_to_queue(tracks[0]["uri"], device_id=device_id)
            result = f"Queued '{tracks[0]['name']}'."

        elif action == "set_volume":
            pct = int(parameters.get("value", 50))
            sp.volume(pct, device_id=device_id)
            result = f"Set volume to {pct}%."

        elif action == "current_track":
            current = sp.current_playback()
            if not current or not current.get("item"):
                return "Nothing is playing right now."
            item = current["item"]
            artist = item["artists"][0]["name"] if item["artists"] else ""
            result = f"Now playing: '{item['name']}' by {artist}."

        elif action == "transfer_device":
            devices = sp.devices().get("devices", [])
            name_hint = parameters.get("device", "").lower()
            target = next((d for d in devices if name_hint in d["name"].lower()), None)
            if not target:
                return f"No device matching '{name_hint}' found."
            sp.transfer_playback(target["id"], force_play=True)
            result = f"Switched playback to {target['name']}."

        else:
            return f"Unknown music action: {action}"

        if player:
            player.write_log(f"MUSIC: {result}")
        return result

    except Exception as e:
        return f"Spotify error: {e}"
