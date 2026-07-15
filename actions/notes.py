"""
notes.py — quick voice notes / journal, stored locally as JSON.

Distinct from the long-term memory system (memory/memory_manager.py), which
stores structured facts about the user. This is a free-form, timestamped
log — good for "note to self", journaling, or capturing fleeting thoughts.

Actions: add | list | search | delete | today
"""

import json
import uuid
from datetime import datetime
from pathlib import Path

BASE_DIR   = Path(__file__).resolve().parent.parent
NOTES_PATH = BASE_DIR / "memory" / "notes.json"


def _load():
    if not NOTES_PATH.exists():
        return []
    try:
        return json.loads(NOTES_PATH.read_text(encoding="utf-8"))
    except Exception:
        return []


def _save(notes):
    NOTES_PATH.parent.mkdir(parents=True, exist_ok=True)
    NOTES_PATH.write_text(json.dumps(notes, indent=2, ensure_ascii=False), encoding="utf-8")


def notes_tool(parameters: dict, player=None) -> str:
    action = (parameters.get("action") or "add").lower()
    notes  = _load()

    if action == "add":
        text = parameters.get("text", "").strip()
        if not text:
            return "Nothing to note — what should I write down?"
        note = {
            "id": uuid.uuid4().hex[:8],
            "text": text,
            "tag": parameters.get("tag", "general"),
            "created": datetime.now().isoformat(timespec="seconds"),
        }
        notes.append(note)
        _save(notes)
        if player:
            player.write_log(f"NOTE: {text[:60]}")
        return "Noted."

    elif action in ("list", "today"):
        items = notes
        if action == "today":
            today = datetime.now().date().isoformat()
            items = [n for n in notes if n["created"].startswith(today)]
        if not items:
            return "No notes found."
        items = items[-int(parameters.get("limit", 15)):]
        lines = [f"[{n['created'][:16]}] ({n['tag']}) {n['text']}" for n in items]
        if player and hasattr(player, "show_content"):
            player.show_content("Notes", "\n".join(lines))
        return "\n".join(lines)

    elif action == "search":
        query = parameters.get("query", "").lower()
        if not query:
            return "What should I search your notes for?"
        matches = [n for n in notes if query in n["text"].lower() or query in n.get("tag", "").lower()]
        if not matches:
            return f"No notes matching '{query}'."
        lines = [f"[{n['created'][:16]}] {n['text']}" for n in matches[-10:]]
        return "\n".join(lines)

    elif action == "delete":
        note_id = parameters.get("id", "")
        query   = parameters.get("query", "")
        before  = len(notes)
        if note_id:
            notes = [n for n in notes if n["id"] != note_id]
        elif query:
            ql = query.lower()
            notes = [n for n in notes if ql not in n["text"].lower()]
        else:
            return "Tell me which note to delete (id or matching text)."
        _save(notes)
        removed = before - len(notes)
        return f"Deleted {removed} note(s)." if removed else "No matching note found."

    else:
        return f"Unknown notes action: {action}"
