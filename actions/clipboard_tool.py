"""
clipboard_tool.py — cross-platform clipboard access + named snippet storage.

Actions: get | set | remember | recall | list_saved

'remember'/'recall' let the user stash named snippets ("remember this as
my wifi password") separate from the live OS clipboard.
"""

import json
from pathlib import Path

import pyperclip

BASE_DIR    = Path(__file__).resolve().parent.parent
SAVED_PATH  = BASE_DIR / "memory" / "clipboard_snippets.json"


def _load_saved():
    if not SAVED_PATH.exists():
        return {}
    try:
        return json.loads(SAVED_PATH.read_text(encoding="utf-8"))
    except Exception:
        return {}


def _save_saved(data):
    SAVED_PATH.parent.mkdir(parents=True, exist_ok=True)
    SAVED_PATH.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")


def clipboard_tool(parameters: dict, player=None) -> str:
    action = (parameters.get("action") or "get").lower()

    try:
        if action == "get":
            content = pyperclip.paste()
            if not content:
                return "Clipboard is empty."
            preview = content if len(content) < 200 else content[:200] + "..."
            return f"Clipboard contains: {preview}"

        elif action == "set":
            text = parameters.get("text", "")
            if not text:
                return "What should I copy to the clipboard?"
            pyperclip.copy(text)
            if player:
                player.write_log(f"CLIP: Copied '{text[:40]}'")
            return "Copied to clipboard."

        elif action == "remember":
            name = parameters.get("name", "").strip().lower()
            text = parameters.get("text") or pyperclip.paste()
            if not name:
                return "What should I call this snippet?"
            if not text:
                return "Nothing to save — clipboard is empty and no text was given."
            saved = _load_saved()
            saved[name] = text
            _save_saved(saved)
            if player:
                player.write_log(f"CLIP: Saved snippet '{name}'")
            return f"Saved as '{name}'."

        elif action == "recall":
            name = parameters.get("name", "").strip().lower()
            saved = _load_saved()
            if name not in saved:
                return f"No saved snippet called '{name}'."
            pyperclip.copy(saved[name])
            return f"Copied '{name}' to clipboard."

        elif action == "list_saved":
            saved = _load_saved()
            if not saved:
                return "No saved snippets."
            return "\n".join(f"- {k}" for k in saved)

        else:
            return f"Unknown clipboard action: {action}"

    except Exception as e:
        return f"Clipboard error: {e}"
