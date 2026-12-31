import datetime as dt
import importlib.util
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
from trends_reanalysis import make_plan,audit,validate_baseline,validate_result,reanalyze,expected_period,COUNTS,IDENTITY_COUNTS,SOURCE_RUN
from trends_core import SudachiTerms,archive_bytes,month_ranges
from trends_archive import month_path

class ArchiveReanalysisTests(unittest.TestCase):
    def test_source_pairs_and_missing_year_retry(self):
        artifacts=[]
        for y in range(1947,2027):
            artifacts.extend([{"id":y*2,"name":f"diet-trends-raw-v1-{y}-1-first","expired":False},
                              {"id":y*2+1,"name":f"diet-trends-normalized-v3-{y}","expired":False}])
        matrix=make_plan("1947-2026",artifacts)
        self.assertEqual(len(matrix["include"]),80)
        self.assertEqual(matrix["include"][-1]["until"],"2026-12-30")
        self.assertEqual(matrix["include"][0]["raw_id"],3894)
        names=[f"diet-trends-normalized-v5-{y}" for y in range(1947,2027) if y not in {1952,2026}]
        names.append("diet-trends-normalized-v3-1952")
        self.assertEqual([r["year"] for r in audit(matrix,names)["include"]],[1952,2026])
        artifacts[0]["expired"]=True
        with self.assertRaises(ValueError):make_plan("1947",artifacts)
        with self.assertRaises(ValueError):make_plan("2027",artifacts)

    def test_reject_changed_coverage_and_live_api(self):
        baseline={"normalization":{"version":3},"source_mode":"archive","period":expected_period(1947),
                  **{k:1 for k in COUNTS+IDENTITY_COUNTS}}
        validate_baseline(baseline,1947)
        snapshot={"run_id":SOURCE_RUN,"raw_artifact_id":1,"baseline_artifact_id":2,"baseline_revision":3}
        result={**baseline,"normalization":{"version":5},"api_requests":0,"source_snapshot":snapshot}
        validate_result(result,baseline,snapshot)
        with self.assertRaises(ValueError):validate_result({**result,"api_requests":1},baseline,snapshot)
        with self.assertRaises(ValueError):validate_result({**result,"baseline_tokens":2},baseline,snapshot)
        with self.assertRaises(ValueError):validate_result({**result,"members":2},baseline,snapshot)
        with self.assertRaises(ValueError):validate_baseline({**baseline,"period":expected_period(1948)},1947)

    @unittest.skipUnless(importlib.util.find_spec("sudachipy"),"pinned Sudachi installed in Actions")
    def test_archive_only_full_year(self):
        body="公害対策。法律案。環境。いま。"*25
        mid="100105254X00119470520"
        meeting={"imageKind":"会議録","issueID":mid,"date":"1947-05-20","session":1,
                 "nameOfHouse":"衆議院","nameOfMeeting":"本会議","speechRecord":[
                     {"speechID":mid+"_001","speechOrder":1,"speaker":"試験例","speakerGroup":"会派A","speech":body}]}
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);raw=root/"raw";raw.mkdir();out=root/"out";prior=root/"summary.json"
            first=dt.date(1947,1,1);last=dt.date(1947,12,31)
            for a,b in month_ranges(first,last):
                records=[meeting] if a.month==5 else []
                _,compressed=archive_bytes({"format":1,"from":a.isoformat(),"until":b.isoformat(),
                                            "count":len(records),"meetings":records})
                month_path(raw,a).write_bytes(compressed)
            baseline={"normalization":{"version":3},"source_mode":"archive","period":expected_period(1947),
                      "meetings":1,"speech_records":1,"analyzed_speeches":1,
                      "baseline_tokens":sum(map(len,SudachiTerms()(body)))}
            baseline.update(members=1,caucuses=1,meeting_types=1,member_tokens=baseline["baseline_tokens"],caucus_tokens=baseline["baseline_tokens"])
            prior.write_text(json.dumps(baseline))
            with patch("benchmark_trends_metrics.NDLClient",side_effect=AssertionError("network forbidden")),patch("benchmark_trends_metrics.iter_meetings",side_effect=AssertionError("network forbidden")),patch("builtins.print"):
                reanalyze(1947,raw,prior,out,1,2)
            s=json.loads((out/"summary.json").read_text());self.assertEqual(s["api_requests"],0)
            self.assertEqual(s["source_snapshot"]["run_id"],SOURCE_RUN)
            idx=json.loads((out/"public/index.json").read_text())
            self.assertEqual(idx["analysis_revision"],5)
            self.assertNotIn("法律案",[x[1] for x in idx["top_frequent"]])
            words={x[0] for x in json.loads((out/"public/words/index.json").read_text())}
            self.assertIn("法律案",words);self.assertIn("環境",words);self.assertNotIn("いま",words)
            month_path(raw,first).unlink()
            with self.assertRaises(ValueError):reanalyze(1947,raw,prior,root/"other",1,2)

if __name__=="__main__":unittest.main()
