from datetime import date
from decimal import Decimal
import tempfile
from pathlib import Path
import unittest

from pricing import cost, preflight, quote
from seasons import Store, uid


def rate(**changes):
    return dict(dict(provider="演示",model="样例",currency="积分",resolution="720p",date="2020-01-01",
                     step="5", min="0", price="10",enabled=True,round="ceil"),**changes)


class PricingTest(unittest.TestCase):
    def setUp(self):
        self.units="演示 · 积分"
        self.rates={"video":rate()}
        self.caps={self.units:"38"}
        self.config=dict(retry="30",rates=self.rates,limits=self.caps)
        shots=[{"frames":180},{"frames":120}]
        self.data=dict(pricing=self.config,draft=dict(items=[dict(shots=shots,frames=300)]),
                       cast=[],story="原文",episodes=[{"id":"a"}])

    def report(self):
        return quote(self.data)["plans"]["A"]

    def test_acceptance(self):
        q=quote(self.data)
        a=q["plans"]["A"]
        self.assertEqual([Decimal(line["fee"]) for line in a["details"]],[20,10])
        s=a["totals"][self.units]
        self.assertEqual([Decimal(s[k]) for k in ("base","reserve","total","gap")],[30,9,39,-1])
        with self.assertRaisesRegex(ValueError,"超预算"):
            preflight(q,q["revision"],"A",True,"new")
        self.caps[self.units]="39"
        fresh=quote(self.data)
        with self.assertRaisesRegex(ValueError,"变更"):
            preflight(fresh,q["revision"],"A",True,"new")
        for state,auth in [("duplicate",True),("unknown",True),("new",False)]:
            with self.assertRaises(ValueError):
                preflight(fresh,fresh["revision"],"A",auth,state)
        self.assertTrue(preflight(fresh,fresh["revision"],"A",True,"new"))
        self.data["continuity"]=1
        self.assertEqual(self.report()["status"],"暂停")

    def test_categories(self):
        self.rates.update(voice=rate(currency="USD",price="0.25"),other=rate(currency="CNY",price="5"),
                          look=rate(provider="乙",step="1"),alternative=rate(price="2"))
        self.data["cast"]=[dict(name="主角",looks=[dict(id="v",image="ref",imageScope="approved",label="造型")],
                            refs=[dict(episode="a",look="v")]*3)]
        plans=quote(self.data)["plans"]
        totals=plans["A"]["totals"]
        self.assertEqual(len(totals),4)
        self.assertEqual(Decimal(totals["USD"]["base"]),Decimal("0.50"))
        self.assertEqual(Decimal(totals["乙 · 积分"]["saved"]),30)
        self.assertEqual(Decimal(plans["B"]["totals"][self.units]["base"]),6)
        self.data["cast"][0]["looks"][0]["imageScope"]="none"
        self.assertEqual(Decimal(self.report()["totals"]["乙 · 积分"]["base"]),10)

    def test_precision(self):
        self.assertEqual(cost(rate(min="6"),Decimal(2)),20)
        self.assertEqual(cost(rate(round="exact",price="0.1"),Decimal(6)),Decimal("0.12"))
        self.assertEqual(cost(rate(),Decimal(5)),10)
        self.assertEqual(cost(rate(),Decimal(151)/30),20)
        with self.assertRaises(ValueError):
            quote(dict(self.data,pricing=dict(rates={"video":rate(price="-1")})))

    def test_unknown(self):
        for missing in [rate(price=""),rate(date="2099-01-01"),rate(step=""),rate(model="")]:
            self.rates["video"]=missing
            result=quote(self.data,today=date(2026,1,1))
            self.assertIsNone(result["plans"]["A"]["totals"][self.units]["total"])
            with self.assertRaises(ValueError):
                preflight(result,result["revision"],"A",True,"new")

    def test_initial_text(self):
        self.rates["text"]=rate(step="1000",price="1")
        q=quote(dict(self.data,textOnly=True,story="a"*1001))
        self.assertEqual(Decimal(q["plans"]["文字"]["totals"][self.units]["base"]),2)
        with self.assertRaisesRegex(ValueError,"授权"):
            preflight(q,q["revision"],"文字",False,"new")

    def test_store(self):
        with tempfile.TemporaryDirectory() as tmp:
            db=Store(Path(tmp)/"test.sqlite")
            req=dict(title="内测",story="甲"*24+"\n"+"乙"*16,pricing=self.config,season=1,
                     rules=[],cast=[],episodes=[dict(id=uid())])
            result=db.request(dict(op="quote",**req))
            self.assertEqual(Decimal(result["plans"]["A"]["totals"][self.units]["total"]),39)
            v=db.request(dict(op="save",**req))
            self.assertEqual(db.request(dict(op="open",**v))["pricing"],self.config)
            self.assertNotIn("pricing",db.request(dict(op="export",**v)))
