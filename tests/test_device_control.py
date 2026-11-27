import io
import shlex
import unittest
from unittest.mock import patch, MagicMock
from PIL import Image
from actions import android_control as android


class AndroidTests(unittest.TestCase):
    def test_device_selection_requires_authorization(self):
        with patch.object(android, "devices", return_value=[{"serial": "one", "state": "unauthorized"}]):
            with self.assertRaises(RuntimeError):
                android._device("one")

    def test_multiple_devices_require_selection(self):
        rows = [{"serial": s, "state": "device"} for s in ("one", "two")]
        with patch.dict(android.os.environ, {}, clear=True), patch.object(android, "devices", return_value=rows):
            with self.assertRaises(RuntimeError):
                android._device()
            self.assertEqual(android._device("two"), "two")

    def test_text_is_one_remote_shell_argument(self):
        value = "hello; $(touch /sdcard/no) ' quoted"
        with patch.object(android, "_device", return_value="one"), patch.object(android, "_run", return_value="") as run:
            android.android_control({"action": "type", "text": value})
            command = run.call_args.args[0]
            self.assertEqual(shlex.split(command[1]), ["input", "text", value.replace(" ", "%s")])

    def test_reject_out_of_screen_taps(self):
        output = io.BytesIO()
        Image.new("RGB", (100, 200)).save(output, format="PNG")
        with patch.object(android, "_device", return_value="one"), patch.object(android, "capture_android", return_value=(output.getvalue(), "image/png")), patch.object(android, "_run") as run:
            with self.assertRaises(ValueError):
                android.android_control({"action": "tap", "x": 100, "y": 20})
            run.assert_not_called()

    def test_reject_shell_in_package(self):
        with patch.object(android, "_device", return_value="one"), patch.object(android, "_run") as run:
            with self.assertRaises(ValueError):
                android.android_control({"action": "open_app", "package": "app;reboot"})
            run.assert_not_called()

    def test_bad_screenshot_is_reported(self):
        with patch.object(android, "_device", return_value="one"), patch.object(android, "_run", return_value=b"error"):
            with self.assertRaises(RuntimeError):
                android.capture_android()


class DashboardTests(unittest.TestCase):
    def test_screen_and_device_endpoints_require_auth(self):
        from fastapi.testclient import TestClient
        from dashboard.server import DashboardServer
        server = DashboardServer()
        with TestClient(server.app) as client:
            for route in ("/api/screen", "/api/android/devices"):
                self.assertEqual(client.get(route).status_code, 401)
            server._tokens.add("test-only-token")
            with patch("actions.screen_read.capture_desktop", return_value=(b"image", "image/png")):
                response = client.get("/api/screen", headers={"Authorization": "Bearer test-only-token"})
                self.assertEqual(response.content, b"image")
                self.assertEqual(response.headers["cache-control"], "no-store")
            with patch.object(android, "devices", return_value=[]):
                response = client.get("/api/android/devices", headers={"Authorization": "Bearer test-only-token"})
                self.assertEqual(response.json(), {"devices": []})
            with patch("actions.screen_read.capture_desktop", side_effect=RuntimeError("capture unavailable")):
                self.assertEqual(client.get("/api/screen", headers={"Authorization": "Bearer test-only-token"}).status_code, 503)


class ScreenReadTests(unittest.TestCase):
    def test_phone_image_and_question_reach_model(self):
        from actions.screen_read import screen_read
        output = io.BytesIO()
        Image.new("RGB", (108, 240)).save(output, format="PNG")
        client = MagicMock()
        client.models.generate_content.return_value.text = "Settings is open."
        with patch.object(android, "capture_android", return_value=(output.getvalue(), "image/png")) as capture, patch("pathlib.Path.read_text", return_value='{"gemini_api_key":"test-only"}'), patch("google.genai.Client") as factory:
            factory.return_value.__enter__.return_value = client
            answer = screen_read({"target": "phone", "serial": "one", "question": "What app is open?"})
            capture.assert_called_once_with("one")
            call = client.models.generate_content.call_args.kwargs
            self.assertEqual(call["contents"][0].inline_data.data, output.getvalue())
            self.assertEqual(call["contents"][1], "What app is open?")
            self.assertIn("108 x 240", answer)
            self.assertIn("Settings is open.", answer)

    def test_invalid_target_is_rejected(self):
        from actions.screen_read import screen_read
        with self.assertRaises(ValueError):
            screen_read({"target": "other"})


if __name__ == "__main__":
    unittest.main()
