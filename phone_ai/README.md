# FRIDAY Mobile AI

A separate AI app for your phone.

This is not a desktop remote. It is a standalone mobile PWA that runs in your phone browser, connects directly to Gemini, stores its own memory, and can be installed to the home screen.

## Features

- Standalone Gemini chat with selectable model.
- Phone microphone dictation.
- Spoken replies with phone text-to-speech.
- Image and small text/file attachment analysis.
- Quick action buttons for planning, writing, explaining, and brainstorming.
- Local memory manager.
- Local chat history.
- Export and clear chat.
- Installable PWA with offline app shell caching.

## Start The App

From this folder:

```powershell
python -m http.server 4173
```

Open this on your phone:

```text
http://YOUR_PC_IP:4173
```

Example:

```text
http://192.168.1.20:4173
```

Your phone and PC must be on the same Wi-Fi.

## First Setup

1. Open the app on your phone.
2. Paste your Gemini API key.
3. Choose the model.
4. Tap `Launch AI`.
5. Use typing, `Mic`, or `File`.

The key is stored only in that phone browser with `localStorage`.

## Install To Home Screen

Android Chrome:

1. Open the app URL.
2. Tap the browser menu.
3. Tap `Install app` or `Add to Home screen`.

iPhone Safari:

1. Open the app URL.
2. Tap Share.
3. Tap `Add to Home Screen`.

## If It Does Not Open On Phone

- Make sure the phone and PC are on the same Wi-Fi.
- Use your PC LAN IP, not `localhost`.
- Allow Python through Windows Firewall if prompted.
- Try another port:

  ```powershell
  python -m http.server 8080
  ```

- Then open:

  ```text
  http://YOUR_PC_IP:8080
  ```

## Limits

- AI replies require internet access.
- Browser speech recognition works best on Android Chrome.
- API keys in browser apps are convenient but not production-secure. For a public release, put Gemini calls behind your own backend.
