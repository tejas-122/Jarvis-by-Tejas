# Friday screen reading and device control

## Ask about your computer screen

Start `python main.py`, connect Friday, and ask:

- "Read my screen and explain this error."
- "What is on monitor 2?"
- "Click the Save button on my computer."
- "Open Notepad and type hello."

Friday captures the screen on demand and sends it to Gemini using the API key in your settings. It does not continuously record the screen. Screen reading needs internet access and Gemini quota. Keep private content off screen when asking for analysis.

Computer control includes mouse clicks, dragging, scrolling, keyboard shortcuts, typing, window focus, browser automation, and the existing system settings tools. Friday operates with the permissions of the running application; it cannot bypass Windows UAC or protected desktops. Move the mouse to a screen corner to trigger PyAutoGUI's failsafe. Escape interrupts speech; it is not a universal cancellation button for actions already running.

## Control your computer from your phone

1. Put both devices on the same trusted Wi-Fi network and keep Friday running on the PC.
2. Click **Remote Control** in Friday and scan its QR code with your phone.
3. Use **VIEW PC SCREEN** for a fresh snapshot. Type commands or questions in the message field and tap **SEND**.
4. Use **CHECK ANDROID** to see whether your phone is available for phone control.

The dashboard controls the PC; the separate `phone_ai` app is standalone chat. Dashboard snapshots are fetched only when requested. Do not expose port 8000 to the public internet. The existing HTTP dashboard does not provide TLS protection for screen previews; use it on a trusted local network.

## Let Friday control your Android phone

1. Install Google's [SDK Platform-Tools](https://developer.android.com/tools/releases/platform-tools). Extract the `platform-tools` directory under this project's `tools` folder, add `adb` to PATH, or set `FRIDAY_ADB` to the full executable path.
2. On Android, enable Developer options, then **USB debugging**. Connect the phone with a USB data cable.
3. Unlock your phone and accept **Allow USB debugging** for this computer. This approval must happen on the phone.
4. Ask Friday: "List connected Android devices." The device state should be `device`; `unauthorized` means approval is still needed.
5. Try "Read my phone screen", "Open Settings on my phone", "Swipe up on my phone", or "Press Home on my phone".

For wireless control on Android 11 or later, follow Google's [wireless ADB instructions](https://developer.android.com/tools/adb#wireless): enable Wireless debugging on the same Wi-Fi network, choose Pair device with pairing code, then run `adb pair PHONE_IP:PAIRING_PORT` and enter the code when prompted. Use `adb connect PHONE_IP:CONNECTION_PORT` if it does not connect automatically. The pairing and connection ports can differ. Do not paste pairing codes into chat or commit them.

If multiple devices are connected, include the serial in the command or set `FRIDAY_ANDROID_SERIAL` before starting Friday. Phone screen reading, tap, swipe, typing, Home/Back/Recents, app listing, and app launch are supported. ADB text input currently supports printable ASCII; use the phone keyboard for other scripts. Protected apps may block screenshots or injected input, and lock screens still require you to unlock the phone. Disable debugging or revoke this computer's authorization in Android settings when you want to disconnect it.

Optional environment variables: `FRIDAY_VISION_MODEL` selects the Gemini image model, `FRIDAY_ADB` locates ADB, and `FRIDAY_ANDROID_SERIAL` chooses a device. No phone credentials are stored in this repository.

## Phone calls

Say "Call +91 followed by the number on my phone", "Open the dialer with this number", or "End the call on my phone". Friday needs an explicit recipient and never invents a contact number. Calls use the phone SIM and audio; this does not relay call audio to the PC. Android may require unlocking, selecting a SIM, or accepting a permission prompt. If direct calling is denied, ask Friday to open the dialer and tap Call yourself. Service codes and extensions are not accepted.

## Wireless setup through Friday

With an authorized phone attached by USB and both devices on the same trusted Wi-Fi, say "Connect my phone wirelessly". Friday discovers its Wi-Fi address, enables ADB TCP port 5555, verifies the phone identity, and saves the connection locally in ignored `config/android_wireless.json`. After success you can unplug USB. Future phone commands prefer this verified wireless connection and attempt reconnection if it is the only saved connection and no device is online.

This USB-bootstrapped method uses local-network ADB, not Android's TLS wireless-pairing mode. Keep it on trusted Wi-Fi and do not forward port 5555. Say "Disconnect wireless phone control" to disable TCP ADB. Phone reboots or Wi-Fi address changes may require USB setup again. For Android's pairing-based alternative, use the official instructions linked above. Google's [ADB documentation](https://developer.android.com/tools/adb) describes USB-to-Wi-Fi setup, and [Android common intents](https://developer.android.com/guide/components/intents-common) documents dial and call behavior.

## Calling a saved contact by name

Say "Call Mom on my phone" or "Call Rahul". Friday queries matching Android contacts and calls when there is one unambiguous match. Exact saved names take priority. If a name matches several contacts or one contact has multiple numbers, Friday asks which one. It does not copy or save your address book. Android must allow contact-provider access; if blocked, Friday reports the restriction instead of guessing. Restart Friday after updating to load the new tool schema.

Contact matching ignores capitalization and whitespace, including nonbreaking spaces: `papaji`, `Papa Ji`, and `PAPA JI` resolve alike. Friday compares normalized names on the phone contact list in memory because Android search may omit these matches. Only matches are returned, and the list is not saved. Multiple contacts or numbers with the same normalized name still require selection.
