import io
import shlex
import unittest
from unittest.mock import patch, MagicMock
from PIL import Image
from actions import android_control as android


class AndroidTests(unittest.TestCase):
    def test_joined_name_matches_spaced_saved_name(self):
        row = "Row: 0 contact_id=1, data1=2025550100, display_name=Papa Ji"
        for name in ["papaji", "PAPA JI", "Papa  Ji"]:
            with patch.object(android, "_run", side_effect=["No result found.", row]):
                self.assertEqual(android.find_contacts(name, "one")[0]["name"], "Papa Ji")

    def test_spacing_collisions_remain_ambiguous(self):
        rows = "Row: 0 contact_id=1, data1=2025550100, display_name=Papa Ji\nRow: 1 contact_id=2, data1=2025550101, display_name=Papaji"
        with patch.object(android, "_device", return_value="one"), patch.object(android, "_run", side_effect=["No result found.", rows]) as run:
            answer = android.android_control({"action": "call", "contact_name": "papaji"})
            self.assertIn("needs_selection", answer)
            self.assertEqual(run.call_count, 2)

    def test_normalized_exact_beats_partial_and_ignores_unrelated_number(self):
        partial = "Row: 0 contact_id=3, data1=2025550102, display_name=Papaji Office"
        rows = "Row: 0 contact_id=1, data1=2025550100, display_name=Papa\u00a0Ji\nRow: 1 contact_id=2, data1=*123#, display_name=Other"
        with patch.object(android, "_run", side_effect=[partial, rows]):
            matches = android.find_contacts("papaji", "one")
            self.assertEqual(len(matches), 1)
            self.assertEqual(matches[0]["contact_id"], "1")

    def test_contact_exact_match_priority_and_deduplication(self):
        output = "Row: 0 contact_id=1, data1=2025550100, display_name=Mom\nRow: 1 contact_id=1, data1=2025550100, display_name=Mom\nRow: 2 contact_id=2, data1=2025550101, display_name=Mom Office"
        with patch.object(android, "_run", return_value=output):
            rows = android.find_contacts("mom", "one")
            self.assertEqual(len(rows), 1)
            self.assertEqual(rows[0]["number"], "2025550100")

    def test_unique_contact_call_resolves_number(self):
        with patch.object(android, "_device", return_value="one"), patch.object(android, "find_contacts", return_value=[{"name": "Mom", "number": "2025550100"}]), patch.object(android, "_run", return_value="Status: ok") as run:
            android.android_control({"action": "call", "contact_name": "Mom"})
            self.assertEqual(shlex.split(run.call_args.args[0][1])[-1], "tel:2025550100")

    def test_ambiguous_or_missing_contact_never_calls(self):
        for matches in [[], [{"name": "Sam", "number": "2025550100"}, {"name": "Sam", "number": "2025550101"}]]:
            with patch.object(android, "_device", return_value="one"), patch.object(android, "find_contacts", return_value=matches), patch.object(android, "_run") as run:
                answer = android.android_control({"action": "call", "contact_name": "Sam"})
                self.assertIn("no call was placed", answer)
                run.assert_not_called()

    def test_contact_permission_error_never_calls(self):
        with patch.object(android, "_device", return_value="one"), patch.object(android, "_run", return_value="java.lang.SecurityException: Permission Denial") as run:
            with self.assertRaises(RuntimeError):
                android.android_control({"action": "call", "contact_name": "Mom"})
            self.assertEqual(run.call_count, 1)

    def test_contact_search_escapes_name(self):
        with patch.object(android, "_run", return_value="No result found.") as run:
            self.assertEqual(android.find_contacts("O'Brien; $(reboot)", "one"), [])
            command = shlex.split(run.call_args_list[0].args[0][1])
            self.assertIn("O%27Brien%3B%20%24%28reboot%29", command[3])

    def setUp(self):
        patcher = patch.object(android, "_wireless_config", return_value=None)
        patcher.start()
        self.addCleanup(patcher.stop)

    def test_call_and_dial_intents(self):
        for action, intent in [("call", "CALL"), ("dial", "DIAL")]:
            with patch.object(android, "_device", return_value="one"), patch.object(android, "_run", return_value="Status: ok") as run:
                answer = android.android_control({"action": action, "number": "+1 (202) 555-0100"})
                args = shlex.split(run.call_args.args[0][1])
                self.assertIn("android.intent.action." + intent, args)
                self.assertEqual(args[-1], "tel:+12025550100")
                self.assertNotIn("answered successfully", answer)

    def test_invalid_numbers_never_execute(self):
        for number in ["123;reboot", "*123#", "tel:123", "abc", "12", "1" * 16, None]:
            with patch.object(android, "_device", return_value="one"), patch.object(android, "_run") as run:
                with self.assertRaises(ValueError):
                    android.android_control({"action": "call", "number": number})
                run.assert_not_called()

    def test_call_permission_error_is_not_success(self):
        with patch.object(android, "_device", return_value="one"), patch.object(android, "_run", return_value="SecurityException: Permission Denial"):
            with self.assertRaises(RuntimeError):
                android.android_control({"action": "call", "number": "2025550100"})

    def test_wireless_identity_mismatch_rejected(self):
        with patch.object(android, "_run", return_value="wrong-phone"):
            with self.assertRaises(RuntimeError):
                android._verify_phone("192.168.1.5:5555", "expected-phone")

    def test_wireless_preferred_over_usb_duplicate(self):
        rows = [{"serial": s, "state": "device"} for s in ("usb", "192.168.1.5:5555")]
        with patch.dict(android.os.environ, {}, clear=True), patch.object(android, "devices", return_value=rows), patch.object(android, "_wireless_config", return_value={"endpoint": "192.168.1.5:5555", "identity": "phone"}), patch.object(android, "_verify_phone") as verify:
            self.assertEqual(android._device(), "192.168.1.5:5555")
            verify.assert_called_once_with("192.168.1.5:5555", "phone")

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
