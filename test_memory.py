import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

from seasons import Store, uid


class MemoryTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.path = Path(temp.name)/"studio.sqlite"
        ep = uid()
        self.note = dict(ep=ep, shot=1, time=1, source="林夏左手受伤。", events=[
            dict(kind="伤势", key="林夏/左手", value="受伤", op="set")])
        self.request = dict(op="save", title="演示", story=self.note["source"],
                            episodes=[dict(id=ep)], season=1, rules=[], memory=[self.note])

    def test_saved_and_private(self):
        first = Store(self.path).request(self.request)
        call = Store(self.path).request
        self.assertEqual(call(dict(op="open", **first))["memory"], [self.note])
        self.assertNotIn("林夏", str(call(dict(op="export", **first))))
        second = call(dict(self.request, **first, memory=[]))
        self.assertEqual(call(dict(op="open", **second))["memory"], [])
        self.assertEqual(call(dict(op="open", **second, version=1))["memory"],[self.note])

    def test_validate(self):
        call = Store(self.path).request
        for bad in [[self.note]*2,[dict(self.note,time=-1)],[dict(self.note,events=[
                dict(kind="伤势",key="左手",op="invalid",value="受伤")])]]:
            with self.assertRaises(ValueError):
                call(dict(self.request,memory=bad))
        self.assertEqual(call(dict(op="list")), [])

    @unittest.skipUnless(shutil.which("node"), "Requires Node")
    def test_continuity(self):
        subprocess.run(["node", str(Path(__file__).with_name("test_continuity.js"))],check=True)
