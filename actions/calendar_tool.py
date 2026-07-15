"""
calendar_tool.py — Google Calendar voice control.

Actions: list_events | create_event | find_free_time | delete_event | today

See actions/google_auth.py for the one-time OAuth setup steps.
"""

from datetime import datetime, timedelta, time as dtime

from actions.google_auth import get_service, GoogleAuthError

_TIME_FMT = "%Y-%m-%dT%H:%M:%S"


def _rfc3339(dt: datetime) -> str:
    return dt.astimezone().isoformat()


def _parse_dt(value: str, default_hour: int = 9) -> datetime:
    """Best-effort parse of common date/time strings the model might send
    (e.g. '2026-07-12 15:00', '2026-07-12', 'tomorrow 3pm' is normalized by
    the LLM before it reaches us, so we just need to handle ISO-ish forms)."""
    value = value.strip()
    for fmt in ("%Y-%m-%d %H:%M", "%Y-%m-%dT%H:%M:%S", "%Y-%m-%dT%H:%M", "%Y-%m-%d"):
        try:
            dt = datetime.strptime(value, fmt)
            if fmt == "%Y-%m-%d":
                dt = dt.replace(hour=default_hour, minute=0)
            return dt
        except ValueError:
            continue
    raise ValueError(f"Could not parse date/time: {value!r}. Use YYYY-MM-DD HH:MM.")


def calendar_tool(parameters: dict, player=None) -> str:
    action = (parameters.get("action") or "list_events").lower()

    try:
        service = get_service("calendar", "v3")
    except GoogleAuthError as e:
        return f"Calendar not configured: {e}"

    try:
        if action in ("today", "list_events"):
            days_ahead = int(parameters.get("days_ahead", 1 if action == "today" else 7))
            now   = datetime.utcnow()
            end   = now + timedelta(days=days_ahead)
            events_result = service.events().list(
                calendarId="primary",
                timeMin=now.isoformat() + "Z",
                timeMax=end.isoformat() + "Z",
                singleEvents=True,
                orderBy="startTime",
                maxResults=int(parameters.get("limit", 15)),
            ).execute()
            events = events_result.get("items", [])
            if not events:
                return "No events found in that period."
            lines = []
            for ev in events:
                start = ev["start"].get("dateTime", ev["start"].get("date"))
                lines.append(f"- {ev.get('summary', '(no title)')} at {start}")
            if player:
                player.write_log(f"CAL: {len(events)} event(s) found")
                if hasattr(player, "show_content"):
                    player.show_content("Calendar", "\n".join(lines))
            return "\n".join(lines)

        elif action == "create_event":
            title = parameters.get("title") or parameters.get("summary")
            start_raw = parameters.get("start")
            if not title or not start_raw:
                return "Missing 'title' or 'start' for create_event."
            start_dt = _parse_dt(start_raw)
            duration_min = int(parameters.get("duration_minutes", 60))
            end_dt = start_dt + timedelta(minutes=duration_min)

            body = {
                "summary": title,
                "description": parameters.get("description", ""),
                "location": parameters.get("location", ""),
                "start": {"dateTime": _rfc3339(start_dt)},
                "end":   {"dateTime": _rfc3339(end_dt)},
            }
            attendees = parameters.get("attendees")
            if attendees:
                if isinstance(attendees, str):
                    attendees = [a.strip() for a in attendees.split(",") if a.strip()]
                body["attendees"] = [{"email": a} for a in attendees]

            created = service.events().insert(calendarId="primary", body=body).execute()
            link = created.get("htmlLink", "")
            if player:
                player.write_log(f"CAL: Created '{title}' at {start_dt}")
            return f"Created '{title}' on {start_dt.strftime('%A %b %d at %H:%M')}."

        elif action == "delete_event":
            title = parameters.get("title", "")
            if not title:
                return "Missing 'title' to identify which event to delete."
            now = datetime.utcnow()
            events_result = service.events().list(
                calendarId="primary",
                timeMin=now.isoformat() + "Z",
                q=title,
                singleEvents=True,
                orderBy="startTime",
                maxResults=5,
            ).execute()
            matches = events_result.get("items", [])
            if not matches:
                return f"No upcoming event matching '{title}' found."
            target = matches[0]
            service.events().delete(calendarId="primary", eventId=target["id"]).execute()
            return f"Deleted '{target.get('summary')}'."

        elif action == "find_free_time":
            date_raw = parameters.get("date")
            day = _parse_dt(date_raw) if date_raw else datetime.utcnow()
            day_start = datetime.combine(day.date(), dtime(9, 0))
            day_end   = datetime.combine(day.date(), dtime(18, 0))

            body = {
                "timeMin": _rfc3339(day_start),
                "timeMax": _rfc3339(day_end),
                "items": [{"id": "primary"}],
            }
            fb = service.freebusy().query(body=body).execute()
            busy = fb["calendars"]["primary"]["busy"]
            if not busy:
                return f"You're completely free on {day.strftime('%A %b %d')} between 9 AM and 6 PM."
            gaps, cursor = [], day_start
            for b in busy:
                b_start = datetime.fromisoformat(b["start"].replace("Z", "+00:00")).replace(tzinfo=None)
                b_end   = datetime.fromisoformat(b["end"].replace("Z", "+00:00")).replace(tzinfo=None)
                if b_start > cursor:
                    gaps.append((cursor, b_start))
                cursor = max(cursor, b_end)
            if cursor < day_end:
                gaps.append((cursor, day_end))
            if not gaps:
                return f"No free slots found on {day.strftime('%A %b %d')}."
            desc = "; ".join(f"{g[0].strftime('%H:%M')}-{g[1].strftime('%H:%M')}" for g in gaps)
            return f"Free slots on {day.strftime('%A %b %d')}: {desc}"

        else:
            return f"Unknown calendar action: {action}"

    except GoogleAuthError as e:
        return f"Calendar auth error: {e}"
    except Exception as e:
        return f"Calendar error: {e}"
