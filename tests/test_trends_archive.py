import datetime as dt
import json
import tempfile
import unittest
import sys
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
import trends_archive as a
import trends_backfill as b

class ArchiveTests(unittest.TestCase):
    def test_failed_month_does_not_block_later_month_and_resume(self):
        d1=dt.date(1947,1,1);d2=dt.date(1947,3,31)
        calls=[]
        def fetch(client,first,last):
            calls.append(first.month)
            if first.month==2:
                raise OSError("fixture interruption")
            return [{"issueID":"100105254X001"+first.strftime("%Y%m%d"),
                     "date":first.isoformat(),"speechRecord":[]}]
        with tempfile.TemporaryDirectory() as d,patch("builtins.print"):
            root=Path(d)
            with patch.object(a,"iter_meetings",side_effect=fetch):
                with self.assertRaises(RuntimeError):a.collect(d1,d2,root,client=object())
            self.assertEqual(calls,[1,2,3])
            self.assertEqual(sorted(p.name for p in root.iterdir()),["1947-01.json.gz","1947-03.json.gz"])
            calls.clear()
            def resumed(client,first,last):
                calls.append(first.month);return []
            with patch.object(a,"iter_meetings",side_effect=resumed):
                a.collect(d1,d2,root,client=object())
            self.assertEqual(calls,[2])
            self.assertEqual(a.load_month(root,dt.date(1947,2,1),dt.date(1947,2,28)),[])
            with self.assertRaises(ValueError):
                a.load_month(root,dt.date(1947,2,1),dt.date(1947,2,10))

    def test_plan_and_audit(self):
        matrix=b.plan("1947-2026",dt.date(2026,12,30))
        self.assertEqual(len(matrix["include"]),80)
        self.assertEqual([sum(row["block"]==n for row in matrix["include"]) for n in range(1,6)],[16]*5)
        self.assertEqual(matrix["include"][-1]["until"],"2026-12-30")
        names=[b.PREFIX+str(y) for y in range(1947,2027) if y not in [1948,1981]]
        names+=["diet-trends-normalized-v2-1948","diet-trends-raw-v1-1981-1-first"]
        self.assertEqual([r["year"] for r in b.audit(matrix,names)["include"]],[1948,1981])
        with self.assertRaises(ValueError):b.plan("2027",dt.date(2026,12,30))
