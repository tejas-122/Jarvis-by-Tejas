import re
from datetime import datetime
from typing import Any


VALID_MEMORY_CATEGORIES = {
    "identity",
    "preferences",
    "projects",
    "relationships",
    "wishes",
    "notes",
}

_TOOL_REQUIRED_ARGS = {
    "open_app": ("app_name",),
    "weather_report": ("city",),
    "send_message": ("receiver", "message_text", "platform"),
    "reminder": ("date", "time", "message"),
    "web_search": ("query",),
}

_MEMORY_PATTERNS = [
    ("identity", "name", re.compile(r"\b(?:my name is|i am|i'm)\s+([A-Z][a-zA-Z]{1,30})(?:\b|$)", re.I)),
    ("identity", "city", re.compile(r"\b(?:i live in|i'm from|i am from)\s+([A-Za-z][A-Za-z\s.-]{1,50})(?:[.!?]|$)", re.I)),
    ("identity", "job", re.compile(r"\b(?:i work as|i am a|i'm a|my job is)\s+([A-Za-z][A-Za-z\s.-]{2,60})(?:[.!?]|$)", re.I)),
    ("preferences", "favorite_music", re.compile(r"\b(?:my favorite music is|i like listening to)\s+([A-Za-z0-9][A-Za-z0-9\s&.-]{1,60})(?:[.!?]|$)", re.I)),
    ("preferences", "favorite_game", re.compile(r"\bmy favorite game is\s+([A-Za-z0-9][A-Za-z0-9\s&:.-]{1,60})(?:[.!?]|$)", re.I)),
    ("preferences", "favorite_food", re.compile(r"\bmy favorite food is\s+([A-Za-z][A-Za-z\s&.-]{1,50})(?:[.!?]|$)", re.I)),
    ("projects", "current_project", re.compile(r"\b(?:i'm building|i am building|i'm working on|i am working on)\s+(.{3,100})(?:[.!?]|$)", re.I)),
]


def normalize_tool_args(tool_name: str, args: dict[str, Any]) -> tuple[dict[str, Any], str | None]:
    """Clean model-produced tool args and report missing required fields."""
    clean = {k: v for k, v in dict(args or {}).items() if v is not None}

    for key, value in list(clean.items()):
        if isinstance(value, str):
            clean[key] = value.strip()

    if tool_name == "web_search":
        items = clean.get("items")
        if not clean.get("query") and isinstance(items, list) and items:
            clean["query"] = " vs ".join(str(item).strip() for item in items if str(item).strip())
        clean["mode"] = (clean.get("mode") or "search").strip().lower()

    if tool_name == "screen_process":
        angle = str(clean.get("angle") or "screen").strip().lower()
        clean["angle"] = "camera" if angle in {"camera", "webcam", "cam"} else "screen"
        clean["text"] = clean.get("text") or "What do you see?"

    if tool_name == "save_memory":
        category = str(clean.get("category") or "notes").strip().lower()
        clean["category"] = category if category in VALID_MEMORY_CATEGORIES else "notes"
        clean["key"] = re.sub(r"[^a-z0-9_]+", "_", str(clean.get("key") or "").strip().lower()).strip("_")
        clean["value"] = str(clean.get("value") or "").strip()

    missing = [
        key for key in _TOOL_REQUIRED_ARGS.get(tool_name, ())
        if not clean.get(key)
    ]
    if missing:
        return clean, f"Missing required argument(s): {', '.join(missing)}"
    return clean, None


def infer_memory_updates(user_text: str) -> dict[str, dict[str, dict[str, str]]]:
    """Extract obvious user facts locally so memory does not rely only on tool calls."""
    text = (user_text or "").strip()
    if not text:
        return {}

    updates: dict[str, dict[str, dict[str, str]]] = {}
    for category, key, pattern in _MEMORY_PATTERNS:
        match = pattern.search(text)
        if not match:
            continue
        value = match.group(1).strip(" .,!?:;\"'")
        if len(value) < 2:
            continue
        updates.setdefault(category, {})[key] = {"value": value}

    return updates


def build_turn_context(user_text: str) -> str:
    now = datetime.now().strftime("%A, %B %d, %Y at %I:%M %p")
    return (
        "[TURN_CONTEXT]\n"
        f"User said: {user_text.strip()}\n"
        f"Local time: {now}\n"
        "Use memory naturally and choose tools only when they are needed."
    )
