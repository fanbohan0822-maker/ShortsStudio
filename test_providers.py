import json
import subprocess
import unittest
from unittest.mock import Mock, patch

from providers import Jimeng, cli, discover


class ProviderTests(unittest.TestCase):
    def test_logged_out_stops(self):
        run = Mock(return_value={"logged_in": False})
        self.assertFalse(Jimeng(run).catalog()["connected"])
        run.assert_called_once_with("status")

    def test_partial_and_private(self):
        run = Mock(side_effect=[{"logged_in": True, "user": "private"},
                                {"models": [{"name":"Demo","key":"v.1","team_id":"private"}]},
                                ValueError("private"), {"balance":0}])
        data = Jimeng(run).catalog()
        self.assertEqual(data["balance"], 0)
        self.assertEqual(data["models"][0]["kind"], "video")
        self.assertEqual(len(data["warnings"]), 1)
        self.assertNotIn("private", json.dumps(data))

    def test_parameters(self):
        run = Mock(return_value={"type":"video","durations":{"min":4,"max":15},
                                 "priceHint":{"credits":10,"billedAmount":5,"billedUnit":"second",
                                              "resolution":"720p","extra":"private"}})
        result = Jimeng(run).describe("v.1")
        self.assertEqual(result["duration"]["min"],4)
        self.assertEqual(result["hint"]["credits"],10)
        self.assertNotIn("private", json.dumps(result))
        run.return_value["priceHint"]["credits"] = None
        self.assertIsNone(Jimeng(run).describe("v.1")["hint"])

    def test_reject_unknown_commands(self):
        run = Mock()
        for key in ("--help", "key;cmd", "", None):
            with self.assertRaises(ValueError):
                Jimeng(run).describe(key)
        run.assert_not_called()
        with self.assertRaises(ValueError):
            discover({"provider":"jimeng","op":"submit"})

    @patch("providers.shutil.which", return_value="jimeng-novel")
    @patch("providers.subprocess.run")
    def test_cli_errors_are_sanitized(self, run, which):
        for error in (subprocess.TimeoutExpired("private",15),
                      subprocess.CalledProcessError(1,"private")):
            run.side_effect=error
            with self.assertRaises(ValueError) as context:
                cli("status")
            self.assertNotIn("private",str(context.exception))
        which.return_value=None
        with self.assertRaisesRegex(ValueError,"未找到"):
            cli("status")
