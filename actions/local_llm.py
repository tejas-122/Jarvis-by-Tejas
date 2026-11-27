"""
local_llm.py — offline fallback assistant using a local Ollama model.

When the Gemini Live connection is down (network outage, API issue), TEJAS
normally just retries with backoff and stays silent. This module gives it
a degraded-but-functional offline mode instead: a small set of hardcoded
commands (time, system status, open app) work with zero dependencies, and
free-form questions are answered by a local model through Ollama if one is
installed and running.

Setup (optional — offline mode works without it for basic commands):
1. Install Ollama: https://ollama.com
2. Pull a small model, e.g.:  ollama pull llama3.2:3b
3. Make sure `ollama serve` is running (it usually auto-starts).

No API key needed — Ollama runs entirely on your machine.
"""

import platform
import re
from datetime import datetime

import requests

OLLAMA_URL   = "http://localhost:11434/api/generate"
OLLAMA_MODEL = "llama3.2:3b"


def is_ollama_available() -> bool:
    try:
        r = requests.get("http://localhost:11434/api/tags", timeout=1.5)
        return r.status_code == 200
    except requests.RequestException:
        return False


def ask_local_model(prompt: str, model: str = OLLAMA_MODEL, timeout: int = 20) -> str:
    """Blocking call to a local Ollama model. Raises on failure — caller
    should catch and fall back to the hardcoded command set."""
    resp = requests.post(
        OLLAMA_URL,
        json={"model": model, "prompt": prompt, "stream": False},
        timeout=timeout,
    )
    resp.raise_for_status()
    return resp.json().get("response", "").strip()


class OfflineAssistant:
    """Minimal command handler used while the Gemini Live session is down.
    Intentionally simple and dependency-free for the built-in commands so
    it still works even if Ollama isn't installed."""

    def __init__(self, open_app_fn=None, system_status_fn=None):
        self._open_app_fn = open_app_fn
        self._system_status_fn = system_status_fn
        self._ollama_checked = False
        self._ollama_ok = False

    def _check_ollama(self):
        if not self._ollama_checked:
            self._ollama_ok = is_ollama_available()
            self._ollama_checked = True
        return self._ollama_ok

    def handle(self, text: str) -> str:
        t = text.lower().strip()

        if any(w in t for w in ("what time", "what's the time", "saat kaç")):
            return f"It's {datetime.now().strftime('%H:%M')}."

        if any(w in t for w in ("what date", "today's date", "bugün tarih")):
            return f"Today is {datetime.now().strftime('%A, %B %d, %Y')}."

        if "system status" in t or "cpu" in t or "ram" in t:
            if self._system_status_fn:
                try:
                    return str(self._system_status_fn())
                except Exception as e:
                    return f"Couldn't read system status: {e}"
            return "System status isn't available offline."

        m = re.search(r"open ([a-zA-Z0-9 ]+)", t)
        if m and self._open_app_fn:
            app_name = m.group(1).strip()
            try:
                self._open_app_fn({"app_name": app_name})
                return f"Opened {app_name} (offline mode)."
            except Exception as e:
                return f"Couldn't open {app_name}: {e}"

        if self._check_ollama():
            try:
                offline_prompt = (
                    "You are ULTRON, a helpful voice assistant currently running in "
                    "offline fallback mode (no internet). Be concise (2-3 sentences max). "
                    f"User said: {text}"
                )
                return ask_local_model(offline_prompt)
            except Exception:
                pass

        return (
            "I'm offline right now and can't reach the main assistant. "
            "I can still tell the time, report system status, or open apps."
        )
