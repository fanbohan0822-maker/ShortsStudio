import json
import tempfile
import unittest
from pathlib import Path

from seasons import PAGE, Store


class SeasonTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.path = Path(temp.name)/"studio.sqlite"
        self.call = Store(self.path).request

    def create(self, **kwargs):
        return self.call(dict(op="save", title="同名", season=1, **kwargs))

    def read(self, ref):
        return self.call(dict(op="open", id=ref["id"]))

    def test_identity(self):
        first = self.create()
        other = self.create()
        self.assertNotEqual(self.read(first)["project"], self.read(other)["project"])
        data = dict(op="save", title="同名", parent=first["id"], season=2)
        second = self.call(data)
        self.assertEqual(self.read(first)["project"], self.read(second)["project"])
        with self.assertRaises(ValueError):
            self.call(data)
        self.assertEqual(len(self.call({"op":"list"})), 3)

    def test_versions(self):
        ref = self.create(story="原文")
        old = self.read(ref)
        new = dict(old, op="save", archived=True, title="新名", story="修订")
        self.call(new)
        with self.assertRaises(ValueError):
            self.call(new)
        self.assertTrue(self.call({"op":"list"})[0]["archived"])
        self.call(dict(old, op="save", rev=2))
        restored = self.read(ref)
        self.assertEqual((restored["story"], restored["rev"], restored["archived"]), ("原文",3,False))
        self.assertEqual(self.call(dict(op="open",version=2,**ref))["story"], "修订")

    def test_insert(self):
        ref = self.create(episodes=[{"title":"结尾"}])
        before = self.read(ref)
        ep = before["episodes"][0]
        self.call(dict(before, op="save", episodes=[{}, ep]))
        self.assertEqual(self.read(ref)["episodes"][1], ep)
        with self.assertRaises(ValueError):
            self.call(dict(before, op="save", rev=2, episodes=[ep,ep]))

    def test_capacity(self):
        self.create(episodes=[{}]*100)
        with self.assertRaises(ValueError):
            self.create(episodes=[{}]*101)
        extra = Store(self.path, limit=200)
        ref = extra.request(dict(op="save", title="扩展", season=2, episodes=[{}]*200))
        self.assertEqual(len(self.read(ref)["episodes"]), 200)

    def test_resume(self):
        body = "甲\n"*PAGE*5
        ref = self.create(story=body)
        task = dict(op="step", id=ref["id"], source=self.read(ref)["source"])
        self.assertEqual(self.call(task)["done"], 8)
        self.call = Store(self.path).request
        self.assertEqual(self.read(ref)["progress"]["done"], 8)
        self.assertEqual(self.call(task)["done"], 10)
        self.assertEqual(self.call(task)["done"], 10)
        self.assertEqual(self.read(ref)["story"], body)
        self.call(dict(self.read(ref), op="save", story="新版"))
        with self.assertRaises(ValueError):
            self.call(task)

    def test_manifest(self):
        ref = self.create(story="private_story", brief="private_brief", token="private_token")
        export = self.call(dict(op="export", **ref))
        self.assertEqual(export["schema"], 1)
        self.assertNotIn("private", json.dumps(export))
        self.assertEqual(self.read(ref)["scope"], "local")
