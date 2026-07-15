"""
scheduled_briefings.py — time-of-day proactive briefings beyond the morning one.

Complements actions/proactive.py (silence-triggered check-ins) with
clock-triggered ones:
  - Evening wrap-up: fires once/day at a configured hour, summarizing the
    day (calendar for tomorrow if available, a headline, system health).
  - Hourly digest: optional lightweight "still here" digest, off by default.

Wire into main.py's run() TaskGroup as a background task:

    from actions.scheduled_briefings import ScheduledBriefings
    self._scheduled = ScheduledBriefings(speak_fn=self.speak, ui=self.ui)
    ...
    tg.create_task(self._scheduled.run())

Config (optional) in config/briefings.json:
    { "evening_hour": 20, "hourly_digest": false }
"""

import asyncio
import json
from datetime import datetime
from pathlib import Path

BASE_DIR    = Path(__file__).resolve().parent.parent
CONFIG_PATH = BASE_DIR / "config" / "briefings.json"

_DEFAULTS = {"evening_hour": 20, "hourly_digest": False}


def _load_config():
    if not CONFIG_PATH.exists():
        return dict(_DEFAULTS)
    try:
        cfg = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
        return {**_DEFAULTS, **cfg}
    except Exception:
        return dict(_DEFAULTS)


class ScheduledBriefings:
    def __init__(self, speak_fn, ui, web_search_fn=None, system_status_fn=None):
        self._speak  = speak_fn
        self._ui     = ui
        self._search = web_search_fn
        self._status = system_status_fn
        self._cfg    = _load_config()
        self._last_evening_date = None
        self._last_hour_fired   = None

    async def run(self):
        """Long-running background loop — checks the clock once a minute."""
        while True:
            try:
                now = datetime.now()

                # Evening wrap-up — once per day at the configured hour
                if now.hour == self._cfg["evening_hour"] and self._last_evening_date != now.date():
                    self._last_evening_date = now.date()
                    await self._evening_wrapup()

                # Optional hourly digest
                if self._cfg.get("hourly_digest") and self._last_hour_fired != now.hour:
                    self._last_hour_fired = now.hour
                    if 9 <= now.hour <= 22:  # don't ping overnight
                        await self._hourly_digest()

            except Exception as e:
                if self._ui:
                    self._ui.write_log(f"SYS: Scheduled briefing error: {e}")

            await asyncio.sleep(60)

    async def _evening_wrapup(self):
        loop = asyncio.get_event_loop()
        parts = ["Here's your evening wrap-up."]

        if self._status:
            try:
                status = await loop.run_in_executor(None, self._status)
                parts.append(f"System is running fine: {status}" if status else "")
            except Exception:
                pass

        if self._search:
            try:
                headline = await loop.run_in_executor(
                    None, lambda: self._search(parameters={"query": "today's top headline", "mode": "news"}, player=self._ui)
                )
                if headline:
                    parts.append(f"Top story today: {headline.splitlines()[0]}")
            except Exception:
                pass

        message = " ".join(p for p in parts if p)
        if self._ui:
            self._ui.write_log("SYS: Evening briefing delivered.")
        if self._speak:
            self._speak(message)

    async def _hourly_digest(self):
        if self._ui:
            self._ui.write_log("SYS: (hourly digest tick — silent, no announcement)")
        # Intentionally quiet by default; hook additional logic here if desired
        # (e.g. only speak up if something notable changed).
