"""
google_auth.py — shared OAuth2 helper for Calendar + Gmail tools.

Setup (one-time):
1. Go to https://console.cloud.google.com/ -> create a project.
2. Enable "Google Calendar API" and "Gmail API".
3. Create OAuth client credentials (type: Desktop app).
4. Download the JSON and save it as: config/google_client_secret.json
5. First time a calendar/email tool runs, a browser window opens for consent.
   The resulting token is cached at config/google_token.json so you only do
   this once per scope set.
"""

from pathlib import Path

try:
    from google.auth.transport.requests import Request
    from google.oauth2.credentials import Credentials
    from google_auth_oauthlib.flow import InstalledAppFlow
    _GOOGLE_LIBS_OK = True
except ImportError:
    _GOOGLE_LIBS_OK = False

BASE_DIR     = Path(__file__).resolve().parent.parent
CLIENT_FILE  = BASE_DIR / "config" / "google_client_secret.json"
TOKEN_FILE   = BASE_DIR / "config" / "google_token.json"

# Superset of scopes used by calendar_tool.py and email_tool.py.
# Both tools request this same scope list so they can share one cached token.
SCOPES = [
    "https://www.googleapis.com/auth/calendar",
    "https://www.googleapis.com/auth/gmail.modify",
    "https://www.googleapis.com/auth/gmail.send",
]


class GoogleAuthError(Exception):
    pass


def get_credentials():
    """Returns valid google.oauth2.credentials.Credentials, refreshing or
    running the interactive consent flow as needed. Raises GoogleAuthError
    with a human-readable message on any setup problem."""
    if not _GOOGLE_LIBS_OK:
        raise GoogleAuthError(
            "Google API libraries not installed. Run: "
            "pip install google-api-python-client google-auth-httplib2 google-auth-oauthlib"
        )

    if not CLIENT_FILE.exists():
        raise GoogleAuthError(
            "No Google OAuth client file found. Download OAuth credentials from "
            "Google Cloud Console and save them as config/google_client_secret.json"
        )

    creds = None
    if TOKEN_FILE.exists():
        creds = Credentials.from_authorized_user_file(str(TOKEN_FILE), SCOPES)

    if not creds or not creds.valid:
        if creds and creds.expired and creds.refresh_token:
            creds.refresh(Request())
        else:
            flow = InstalledAppFlow.from_client_secrets_file(str(CLIENT_FILE), SCOPES)
            creds = flow.run_local_server(port=0)
        TOKEN_FILE.write_text(creds.to_json(), encoding="utf-8")

    return creds


def get_service(api_name: str, api_version: str):
    """api_name: 'calendar' (v3) or 'gmail' (v1)."""
    try:
        from googleapiclient.discovery import build
    except ImportError:
        raise GoogleAuthError(
            "google-api-python-client not installed. Run: pip install google-api-python-client"
        )
    creds = get_credentials()
    return build(api_name, api_version, credentials=creds)
