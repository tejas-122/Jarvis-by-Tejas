"""
web_automation.py — voice-driven browser interaction: navigate, click
anything by its visible text, fill in forms, log in to sites, subscribe to
channels, and similar "do this on the page" commands.

Built on Playwright (already in requirements.txt). Keeps ONE persistent,
visible browser window open across the whole session so multi-step voice
commands ("open youtube" -> "search for X" -> "subscribe") act on the same
page instead of relaunching a browser every time.

Actions:
  navigate         — open a URL
  click             — click any element matched by its visible text/label
  fill              — type text into a field matched by label/placeholder
  press_enter       — press Enter (submit search boxes, etc.)
  login             — fill + submit a login form, using saved or given creds
  save_login        — encrypt-store a username/password for a site
  subscribe         — convenience wrapper for "subscribe to this channel"
  describe_page     — list visible clickable elements (for grounding)
  screenshot        — save a screenshot for debugging

SAFETY: actions whose visible text matches a sensitive-action keyword
(buy, purchase, pay, checkout, delete account, remove, unsubscribe,
confirm order, place order) are BLOCKED unless the caller passes
"confirm": true. This stops a misheard voice command from accidentally
completing a purchase or destructive action.
"""

import re
from pathlib import Path

from actions.credential_vault import get_credentials, save_credentials

_SENSITIVE_PATTERNS = [
    "buy", "purchase", "pay", "checkout", "place order", "confirm order",
    "delete account", "remove account", "unsubscribe", "cancel subscription",
    "transfer", "send money", "donate",
]

BASE_DIR = Path(__file__).resolve().parent.parent
SCREENSHOT_DIR = BASE_DIR / "memory" / "screenshots"

_playwright = None
_browser    = None
_page       = None


def _is_sensitive(text: str) -> bool:
    t = (text or "").lower()
    return any(p in t for p in _SENSITIVE_PATTERNS)


def _ensure_page():
    """Lazily launches one persistent, visible browser + page, reused
    across calls so the assistant keeps acting on the same tab."""
    global _playwright, _browser, _page

    if _page is not None and not _page.is_closed():
        return _page

    from playwright.sync_api import sync_playwright

    if _playwright is None:
        _playwright = sync_playwright().start()
    if _browser is None or not _browser.is_connected():
        _browser = _playwright.chromium.launch(headless=False)

    context = _browser.new_context()
    _page = context.new_page()
    return _page


def _find_and_click(page, text: str, timeout_ms: int = 5000):
    """Tries several Playwright strategies to find a clickable element
    matching the given visible text, in order of specificity."""
    strategies = [
        lambda: page.get_by_role("button", name=re.compile(re.escape(text), re.I)),
        lambda: page.get_by_role("link", name=re.compile(re.escape(text), re.I)),
        lambda: page.get_by_label(re.compile(re.escape(text), re.I)),
        lambda: page.get_by_text(re.compile(re.escape(text), re.I), exact=False),
    ]
    last_error = None
    for strategy in strategies:
        try:
            locator = strategy().first
            locator.wait_for(state="visible", timeout=timeout_ms)
            locator.click(timeout=timeout_ms)
            return True
        except Exception as e:
            last_error = e
            continue
    raise RuntimeError(f"Could not find a clickable element matching '{text}': {last_error}")


def _find_and_fill(page, label_hint: str, value: str, timeout_ms: int = 5000):
    strategies = [
        lambda: page.get_by_label(re.compile(re.escape(label_hint), re.I)),
        lambda: page.get_by_placeholder(re.compile(re.escape(label_hint), re.I)),
        lambda: page.locator(f"input[name*='{label_hint}' i]"),
        lambda: page.locator(f"input[type='{label_hint.lower()}']") if label_hint.lower() in ("email", "password", "text") else None,
    ]
    last_error = None
    for strategy in strategies:
        try:
            locator = strategy()
            if locator is None:
                continue
            locator = locator.first
            locator.wait_for(state="visible", timeout=timeout_ms)
            locator.fill(value, timeout=timeout_ms)
            return True
        except Exception as e:
            last_error = e
            continue
    raise RuntimeError(f"Could not find a field matching '{label_hint}': {last_error}")


def web_automation(parameters: dict, player=None) -> str:
    action = (parameters.get("action") or "").lower()

    try:
        page = _ensure_page()
    except Exception as e:
        return f"Could not start browser automation: {e}"

    try:
        if action == "navigate":
            url = parameters.get("url", "")
            if not url:
                return "What URL should I open?"
            if not url.startswith("http"):
                url = "https://" + url
            page.goto(url, wait_until="domcontentloaded", timeout=20000)
            if player:
                player.write_log(f"WEB: Navigated to {url}")
            return f"Opened {url}."

        elif action == "click":
            text = parameters.get("text", "")
            if not text:
                return "What should I click on?"
            if _is_sensitive(text) and not parameters.get("confirm"):
                return (
                    f"'{text}' looks like a purchase or account-changing action, so I won't "
                    f"click it without confirmation. Say it again with confirmation if you're sure."
                )
            _find_and_click(page, text)
            if player:
                player.write_log(f"WEB: Clicked '{text}'")
            return f"Clicked '{text}'."

        elif action == "fill":
            field = parameters.get("field", "")
            value = parameters.get("value", "")
            if not field or value == "":
                return "Tell me which field and what to type."
            _find_and_fill(page, field, value)
            if player:
                player.write_log(f"WEB: Filled '{field}'")
            return f"Filled in {field}."

        elif action == "press_enter":
            page.keyboard.press("Enter")
            return "Pressed Enter."

        elif action == "describe_page":
            title = page.title()
            buttons = page.get_by_role("button").all_text_contents()[:15]
            links = page.get_by_role("link").all_text_contents()[:15]
            buttons = [b.strip() for b in buttons if b.strip()]
            links   = [l.strip() for l in links if l.strip()]
            desc = f"Page: '{title}'\nButtons: {', '.join(buttons) or 'none'}\nLinks: {', '.join(links[:10]) or 'none'}"
            if player and hasattr(player, "show_content"):
                player.show_content("Page Contents", desc)
            return desc

        elif action == "screenshot":
            SCREENSHOT_DIR.mkdir(parents=True, exist_ok=True)
            path = SCREENSHOT_DIR / "latest.png"
            page.screenshot(path=str(path))
            return f"Screenshot saved to {path}."

        elif action == "subscribe":
            # YouTube-style convenience wrapper — tries the common variants
            # of a subscribe button before falling back to generic text search.
            for candidate in ("Subscribe", "SUBSCRIBE", "Subscribed"):
                try:
                    _find_and_click(page, candidate, timeout_ms=3000)
                    if player:
                        player.write_log("WEB: Clicked Subscribe")
                    return "Subscribed."
                except Exception:
                    continue
            return "Couldn't find a Subscribe button on this page."

        elif action == "save_login":
            site     = parameters.get("site", "")
            username = parameters.get("username", "")
            password = parameters.get("password", "")
            if not (site and username and password):
                return "Need a site name, username, and password to save."
            save_credentials(site, username, password)
            return f"Saved login for {site}."

        elif action == "login":
            site = parameters.get("site", "")
            if not site:
                return "Which site should I log into?"
            username = parameters.get("username")
            password = parameters.get("password")
            if not (username and password):
                creds = get_credentials(site)
                if not creds:
                    return (
                        f"I don't have saved credentials for {site}. Tell me the username "
                        f"and password, or say 'save login for {site}' first."
                    )
                username, password = creds

            try:
                _find_and_fill(page, "email", username)
            except Exception:
                try:
                    _find_and_fill(page, "username", username)
                except Exception as e:
                    return f"Couldn't find a username/email field: {e}"

            try:
                _find_and_fill(page, "password", password)
            except Exception as e:
                return f"Couldn't find a password field: {e}"

            for candidate in ("Sign in", "Log in", "Login", "Continue", "Next"):
                try:
                    _find_and_click(page, candidate, timeout_ms=3000)
                    if player:
                        player.write_log(f"WEB: Logged into {site}")
                    return f"Logged into {site}."
                except Exception:
                    continue
            return "Filled in credentials but couldn't find a submit button — you may need to click it yourself."

        else:
            return f"Unknown web automation action: {action}"

    except Exception as e:
        return f"Browser automation error: {e}"


def close_browser():
    """Call on app shutdown to clean up the persistent browser."""
    global _playwright, _browser, _page
    try:
        if _browser:
            _browser.close()
        if _playwright:
            _playwright.stop()
    except Exception:
        pass
    _playwright = _browser = _page = None
