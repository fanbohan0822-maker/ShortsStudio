import base64
import json
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

from cast import candidates
from seasons import Store, uid


class CastTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.path = Path(temp.name)/"studio.sqlite"
        self.call = Store(self.path).request
        self.ep = uid()
        self.look = dict(id=uid(), label="基本", face="短发", outfit="蓝衣", voice="低沉",
                         image="", sound="", imageScope="none", soundScope="none")
        self.ref = dict(episode=self.ep, shot=1, look=self.look["id"], dirty=False)
        self.role = dict(id=uid(), name="林夏", aliases="Lily", looks=[self.look], refs=[self.ref])
        self.req = dict(op="save", title="示例", season=1, story="林夏说道：走吧。",
                        rules=[], episodes=[dict(id=self.ep)], cast=[self.role])

    def test_extract(self):
        result = candidates("\n林夏（Lily）留着短发，身穿白衣，声音低沉。\n林夏问道：“谁？”")
        person = result["items"][0]
        self.assertEqual(person["aliases"], ["Lily"])
        self.assertEqual(person["evidence"], [2,3])
        self.assertIn("短发", person["face"])
        self.assertIn("白衣", person["outfit"])
        self.assertIn("低沉", person["voice"])

    def test_revision(self):
        v1 = self.call(self.req)
        self.look["outfit"] = "红衣"
        v2 = self.call(dict(self.req, **v1))
        read = Store(self.path).request
        self.assertEqual(read(dict(op="open", **v2))["cast"], [self.role])
        old = read(dict(op="open", version=1, **v2))
        self.assertEqual(old["cast"][0]["looks"][0]["outfit"], "蓝衣")
        self.assertNotIn("Lily", json.dumps(read(dict(op="export", **v2))))

    def test_invalid_reference(self):
        for key, val in [("episode",uid()),("shot",2),("look",uid()),("shot",-1)]:
            with self.subTest(key=key):
                ref = dict(self.ref, **{key:val})
                with self.assertRaises(ValueError):
                    self.call(dict(self.req,cast=[dict(self.role,refs=[ref])]))
        self.look["image"]="missing"
        with self.assertRaises(ValueError):
            self.call(self.req)
        self.assertEqual(self.call(dict(op="list")), [])

    def test_media(self):
        png = "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNk+A8AAQUBAScY42YAAAAASUVORK5CYII="
        req = dict(op="media",mime="image/png",bytes=png)
        key = self.call(req)["key"]
        self.assertEqual(self.call(req)["key"], key)
        self.look["image"] = key
        self.call(self.req)
        self.look["sound"] = key
        with self.assertRaises(ValueError):
            self.call(self.req)
        with self.assertRaises(ValueError):
            self.call(dict(req,bytes=base64.b64encode(b"<html>").decode()))

    @unittest.skipUnless(shutil.which("node"), "Node required for browser logic tests")
    def test_role_actions(self):
        subprocess.run(["node",str(Path(__file__).with_name("test_roles.js"))],check=True)
