# New Features — Setup Guide

Eight new capabilities have been added, each as its own module in `actions/`,
declared as a Gemini tool in `main.py`, and wired into the dispatcher.

```bash
pip install -r requirements.txt --break-system-packages   # if needed for your setup
```

Every feature degrades gracefully: if it isn't configured, FRIDAY will speak
a clear "not configured" message instead of crashing.

---

## 1. Calendar (`calendar_tool.py`) & 2. Email (`email_tool.py`)

Both share one Google OAuth setup (`actions/google_auth.py`):

1. Go to https://console.cloud.google.com/ → create a project.
2. Enable **Google Calendar API** and **Gmail API**.
3. Create OAuth client credentials → type **Desktop app**.
4. Download the JSON, save as `config/google_client_secret.json`.
5. First time you use a calendar or email command, a browser window opens
   for one-time consent. The token is cached at `config/google_token.json`.

Try: *"What's on my calendar today?"*, *"Schedule a meeting tomorrow at 3pm
called Team Sync"*, *"Check my unread emails"*, *"Send an email to
alex@example.com saying I'll be 10 minutes late"*.

---

## 3. Smart Home (`smart_home.py`)

Uses **Home Assistant** as a hub — works with Hue, smart plugs, thermostats,
locks, etc. without a separate integration per brand.

1. In Home Assistant: Profile → Security → Long-Lived Access Tokens → Create.
2. Create `config/home_assistant.json`:
   ```json
   { "base_url": "http://homeassistant.local:8123", "token": "YOUR_TOKEN" }
   ```

Try: *"Turn on the living room lamp"*, *"Dim the bedroom light to 30%"*,
*"What smart devices do I have?"*.

If you don't already run Home Assistant, it's a free local hub
(https://www.home-assistant.io/) — the standard way to unify smart-home
brands under one API.

---

## 4. Notes / Journal (`notes.py`)

No setup needed — stores entries locally at `memory/notes.json`. This is
separate from the existing persistent memory system (facts about you); it's
for free-form, timestamped notes.

Try: *"Note this down: call the dentist Monday"*, *"What did I note today?"*,
*"Search my notes for dentist"*.

---

## 5. Music Control (`music_control.py`)

Requires **Spotify Premium** (playback control needs Premium) and an active
device (Spotify open on desktop, phone, or web).

1. https://developer.spotify.com/dashboard → Create app.
   Redirect URI: `http://127.0.0.1:8888/callback`
2. Create `config/spotify.json`:
   ```json
   { "client_id": "...", "client_secret": "...",
     "redirect_uri": "http://127.0.0.1:8888/callback" }
   ```
3. First use opens a browser for one-time Spotify login; cached at
   `config/.spotify_cache`.

Try: *"Play Blinding Lights"*, *"Pause the music"*, *"Skip"*, *"What's
playing?"*.

---

## 6. Clipboard (`clipboard_tool.py`)

No setup needed — uses `pyperclip` (already in requirements). Adds named
snippet storage on top of the raw OS clipboard, at
`memory/clipboard_snippets.json`.

Try: *"What's on my clipboard?"*, *"Copy this: my order number is 4471"*,
*"Remember this as my wifi password"*, *"Recall my wifi password"*.

---

## 7. Local LLM Offline Fallback (`local_llm.py`)

Not a Gemini tool — it activates automatically when the Gemini Live
connection is down. Basic commands (time, date, system status, open app)
work with zero extra setup. For free-form offline Q&A, install Ollama:

1. https://ollama.com → install.
2. `ollama pull llama3.2:3b` (or any model you prefer — change
   `OLLAMA_MODEL` in `actions/local_llm.py`).
3. Ollama runs a local server automatically; no API key needed.

Behavior: while `main.py` is reconnecting after a network error, typed
commands (via the UI's text input) are routed to `OfflineAssistant` instead
of being dropped, so FRIDAY stays minimally useful during an outage.

---

## 8. Scheduled Briefings (`scheduled_briefings.py`)

Extends the existing silence-triggered proactive check-ins
(`actions/proactive.py`) with clock-triggered ones. Runs automatically as a
background task once a session is live — no code changes needed beyond
what's already wired into `main.py`.

Optional config at `config/briefings.json`:
```json
{ "evening_hour": 20, "hourly_digest": false }
```
- `evening_hour`: 24h hour at which the evening wrap-up fires once/day
  (headline + system status; extend `_evening_wrapup()` to also read
  tomorrow's calendar via `calendar_tool` once that's configured).
- `hourly_digest`: if `true`, a silent tick fires every hour between 9 AM
  and 10 PM — currently a no-op hook (`_hourly_digest()`) for you to extend
  without spamming voice announcements every hour by default.

---

## Notes on tool-arg validation

`main.py` runs every tool call's arguments through
`core.agent_intelligence.normalize_tool_args()` before dispatch. That file
wasn't part of what you uploaded, so if you see `needs_clarification`
responses for the six new tools, check whether that function has a
per-tool allow-list that needs the new tool names added.

---

## 9. Web Automation (`web_automation.py`) — click, fill, login, subscribe

Uses Playwright (already in requirements.txt / installed by `setup.py`'s
`playwright install` step). Opens ONE persistent, visible Chromium window
the first time it's used, and reuses it across the whole session — so
"open youtube" then "subscribe" act on the same tab.

No account setup needed. Optional: saved logins are encrypted locally via
`actions/credential_vault.py` using `cryptography` (already installed).

**How the model decides what to click:** it matches by visible text/label,
trying button role, link role, aria-label, then plain text, in that order.
If a command seems ambiguous, it can call `describe_page` first to see
what's clickable.

Try:
- *"Open YouTube"*
- *"Search for lofi hip hop"* → FRIDAY fills the search box + presses enter
  (two calls: `fill` then `press_enter`)
- *"Subscribe to this channel"*
- *"Log into Gmail"* (after you've said *"save login for gmail, username
  is X, password is Y"* once)
- *"Click sign up"*

**Safety guardrail:** clicks on text matching purchase/payment/destructive
keywords (buy, pay, checkout, delete account, unsubscribe, etc.) are
blocked unless `confirm: true` is passed — which the model should only do
after you explicitly confirm out loud. This exists so a misheard word
can't accidentally complete a purchase. If you want this looser or
stricter, edit `_SENSITIVE_PATTERNS` in `actions/web_automation.py`.

**Security note on saved logins:** `config/secret.key` is the encryption
key for `config/credentials.enc`. Keep both files private — anyone with
`secret.key` can decrypt your saved passwords. Don't commit either to
version control (add both to `.gitignore` if you use git).

**Heads up:** this launches its own Chromium instance separate from
whatever `browser_control.py` uses. If `browser_control.py` also manages
a persistent browser, you may end up with two browser windows open at
once — worth checking that file and possibly pointing both modules at the
same Playwright browser/page object if that's not what you want.

---

## 10. Hand Tracking Cursor Control (`hand_tracking.py`)

Webcam-based gesture mouse control: move your index finger to move the
cursor, pinch thumb+index to click. Runs in a background daemon thread so
it never blocks the voice loop.

Built on MediaPipe's **Tasks API** (`HandLandmarker`), not the legacy
`mp.solutions.hands` API — Google deprecated `mp.solutions` in 2023, and
current `mediapipe` pip releases increasingly break it outright
(`AttributeError: module 'mediapipe' has no attribute 'solutions'`). If
you see that error, it means you're on an old version of this file — the
current version doesn't touch `mp.solutions` at all.

Setup:
```bash
pip install mediapipe
```
No API key needed. The first time you start hand tracking, it
auto-downloads the official `hand_landmarker.task` model file (~10MB) to
`config/hand_landmarker.task` — needs internet for that one download,
then works fully offline after.

Try: *"Start hand tracking"*, *"Stop hand tracking"*.

**Tuning** (edit constants at the top of `actions/hand_tracking.py` if

**Safety:** `pyautogui.FAILSAFE` stays enabled — dragging the cursor into
a screen corner (yours or the hand-tracked one) aborts tracking as an
emergency stop, sameneeded):
- `_SMOOTHING_ALPHA` — higher = cursor reacts faster but jitters more;
  lower = smoother but laggier. Default 0.35.
- `_PINCH_THRESHOLD` — how close thumb+index need to be (normalized by
  hand size) to register as a pinch/click. Lower = requires a tighter
  pinch.
- `_FRAME_MARGIN` — how much of the camera frame's edge is "dead space"
  before mapping to screen edges, so you don't need to reach the literal
  edge of the webcam view to reach the edge of your screen.
 as any pyautogui-based automation.

**Camera contention:** this and any webcam-based vision feature
(`screen_processor.py`) can't both hold the camera at the same time on
most systems. Stop hand tracking before asking FRIDAY to look through the
webcam, and vice versa — worth checking `screen_processor.py` to see if
you want automatic mutual exclusion between the two instead of relying on
manual stop/start.
