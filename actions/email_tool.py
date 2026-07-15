"""
email_tool.py — Gmail voice control.

Actions: list_unread | summarize_inbox | read_email | send_email | search

Shares OAuth setup with calendar_tool.py — see actions/google_auth.py.
"""

import base64
from email.mime.text import MIMEText

from actions.google_auth import get_service, GoogleAuthError


def _get_header(headers, name):
    for h in headers:
        if h["name"].lower() == name.lower():
            return h["value"]
    return ""


def _snippet_summary(service, msg_id):
    msg = service.users().messages().get(
        userId="me", id=msg_id, format="metadata",
        metadataHeaders=["From", "Subject", "Date"]
    ).execute()
    headers = msg["payload"]["headers"]
    return {
        "id": msg_id,
        "from": _get_header(headers, "From"),
        "subject": _get_header(headers, "Subject"),
        "date": _get_header(headers, "Date"),
        "snippet": msg.get("snippet", ""),
    }


def email_tool(parameters: dict, player=None) -> str:
    action = (parameters.get("action") or "list_unread").lower()

    try:
        service = get_service("gmail", "v1")
    except GoogleAuthError as e:
        return f"Email not configured: {e}"

    try:
        if action in ("list_unread", "summarize_inbox"):
            max_results = int(parameters.get("limit", 5))
            resp = service.users().messages().list(
                userId="me", labelIds=["INBOX", "UNREAD"], maxResults=max_results
            ).execute()
            ids = [m["id"] for m in resp.get("messages", [])]
            if not ids:
                return "No unread emails."
            summaries = [_snippet_summary(service, mid) for mid in ids]
            lines = [f"- {s['from']}: {s['subject']} — {s['snippet'][:80]}" for s in summaries]
            if player:
                player.write_log(f"MAIL: {len(summaries)} unread")
                if hasattr(player, "show_content"):
                    player.show_content("Inbox", "\n".join(lines))
            return "\n".join(lines)

        elif action == "search":
            query = parameters.get("query", "")
            if not query:
                return "Missing 'query' for email search."
            max_results = int(parameters.get("limit", 5))
            resp = service.users().messages().list(userId="me", q=query, maxResults=max_results).execute()
            ids = [m["id"] for m in resp.get("messages", [])]
            if not ids:
                return f"No emails matching '{query}'."
            summaries = [_snippet_summary(service, mid) for mid in ids]
            lines = [f"- {s['from']}: {s['subject']} — {s['snippet'][:80]}" for s in summaries]
            return "\n".join(lines)

        elif action == "read_email":
            query = parameters.get("query") or parameters.get("subject", "")
            if not query:
                return "Tell me who or what subject to look for."
            resp = service.users().messages().list(userId="me", q=query, maxResults=1).execute()
            ids = resp.get("messages", [])
            if not ids:
                return f"No email found matching '{query}'."
            s = _snippet_summary(service, ids[0]["id"])
            return f"From {s['from']}, subject '{s['subject']}': {s['snippet']}"

        elif action == "send_email":
            to      = parameters.get("to")
            subject = parameters.get("subject", "(no subject)")
            body    = parameters.get("body", "")
            if not to:
                return "Missing 'to' address for send_email."
            message = MIMEText(body)
            message["to"] = to
            message["subject"] = subject
            raw = base64.urlsafe_b64encode(message.as_bytes()).decode()
            service.users().messages().send(userId="me", body={"raw": raw}).execute()
            if player:
                player.write_log(f"MAIL: Sent to {to}")
            return f"Email sent to {to}."

        else:
            return f"Unknown email action: {action}"

    except GoogleAuthError as e:
        return f"Email auth error: {e}"
    except Exception as e:
        return f"Email error: {e}"
