import tempfile
import unittest
from pathlib import Path

from planner import Analysis, plan, validate_frames
from seasons import Store


STORY = "午夜，渡轮靠岸。\n林夏说道：“我必须找到父亲。”\n但船上只有一封信。"
RULES = [{"line":2, "mode":"auto", "lock":True}, {"line":3, "mode":"cut"}]


class PlannerTest(unittest.TestCase):
    def test_rules(self):
        auto = plan(STORY, [])
        self.assertEqual(len(auto["items"]), 1)
        self.assertEqual(auto["items"][0]["people"], ["林夏"])
        draft = plan(STORY, RULES)
        self.assertEqual(len(draft["items"]), 2)
        self.assertEqual(draft["items"][0]["shots"][1]["text"], STORY.splitlines()[1])
        with self.assertRaisesRegex(ValueError, "已锁定"):
            plan(STORY.replace("父亲","母亲"), draft["rules"])
        revised = plan(STORY+"新的线索。", draft["rules"])
        self.assertEqual(revised["items"][0],draft["items"][0])
        self.assertEqual(revised["items"][1]["shots"][0]["line"],3)

    def test_modes(self):
        draft = plan(STORY,[dict(line=2,mode="episode")])
        self.assertEqual(len(draft["items"]),3)
        self.assertEqual(len(plan("甲\n第二章\n乙",[])["items"]),2)
        self.assertEqual(len(plan("甲\n第二章\n乙",[dict(line=2,mode="join")])["items"]),1)
        self.assertEqual(len(plan("甲"*200,[dict(line=1,mode="shot")])["items"][0]["shots"]),1)
        with self.assertRaisesRegex(ValueError,"换行"):
            plan("甲"*281,[dict(line=1,mode="shot")])

    def test_coverage(self):
        raw = "开头\n\n"+"一"*100000
        result = plan(raw,[])
        self.assertEqual(len(result["items"]),100)
        all_shots = [s for ep in result["items"] for s in ep["shots"]]
        for s in all_shots:
            self.assertEqual(s["text"],raw[s["start"]:s["end"]])
        end = result["remainder"]["start"]
        self.assertEqual("".join(s["text"] for s in all_shots)+raw[end:],raw.replace("\n",""))
        self.assertTrue(all(0 < item["frames"] <= 2100 for item in result["items"]))

    def test_frames(self):
        validate_frames(2100)
        with self.assertRaises(ValueError):
            validate_frames(2101)
        self.assertEqual(plan("甲"*280,[dict(line=1,mode="shot")])["total"],2100)

    def test_analysis(self):
        def analyzer(text):
            return Analysis(text, ["Lily"], "goal", "conflict")
        self.assertEqual(plan(STORY, [], analyze=analyzer)["items"][0]["goal"],"goal")

    def test_reopen(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp)/"test.sqlite"
            call = Store(path).request
            spec = dict(op="save", title="样例", season=1, story=STORY)
            v1 = call(spec)
            self.assertNotIn("draft",call(dict(op="open",**v1)))
            draft = call(dict(op="plan",story=STORY,rules=RULES))
            v2 = call(dict(spec,**v1,rules=draft["rules"],episodes=[{},{}]))
            loaded = Store(path).request(dict(op="open",**v2))
            self.assertEqual(loaded["draft"], draft)
            with self.assertRaises(ValueError):
                call(dict(loaded,op="save",episodes=[]))
            self.assertNotIn("父亲", str(call(dict(op="export", **v2))))
