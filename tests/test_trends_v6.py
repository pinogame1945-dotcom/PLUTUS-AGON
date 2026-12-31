import sys,unittest,tempfile,json,datetime as dt
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
from trends_metrics import MetricsTerms
from trends_core import SudachiTerms,archive_bytes,month_ranges
from trends_archive import month_path
from trends_stopwords import RANKING_STOP,AUDITED_RANK_ONLY,AUDIT_PROTECTED,rankable
from trends_reanalysis_v6 import plan,reanalyze,expected_period,RAW_RUN
from trends_normalize import modern_spelling

class V6Tests(unittest.TestCase):
    def test_real_pinned_tokenizer(self):
        body="森友学園問題と加計学園問題。袴田事件の再審。安倍晋三、高市早苗、林大臣、菅義偉。伺い。むつ。母体行。"
        t=MetricsTerms()
        tokens=sum(map(len,t(body)))
        before=sum(map(len,SudachiTerms()(modern_spelling(body))))
        self.assertEqual(tokens-t.diagnostics["person_baseline_tokens"],before)
        for word in ("森友学園","加計学園","袴田","袴田事件","安倍","安倍晋三","高市","高市早苗","林","菅","菅義偉","伺い","むつ","母体行"):
            self.assertEqual(t.pending[0][word],1,word)
        for word in ("森友学園","加計学園","袴田事件","安倍晋三","高市早苗"):
            self.assertIn(word,t.name_protected)
        self.assertIn("安倍晋三",t.person_terms)
        self.assertEqual(len(RANKING_STOP),259)
        self.assertEqual(len(AUDITED_RANK_ONLY),179)
        self.assertEqual(len(AUDIT_PROTECTED),72)
        for w in ("伺い","始め","取り"):self.assertFalse(rankable(w))
        for w in ("取り調べ","むつ","母体行","人勧","森友学園","加計学園","安倍"):self.assertTrue(rankable(w))
        before=t.diagnostics["person_baseline_tokens"]
        self.assertEqual(list(t("安倍。")), [["安倍"]])
        self.assertEqual(t.diagnostics["person_only_speeches"],1)
        self.assertEqual(t.diagnostics["person_baseline_tokens"],before+1)
    def test_plan_requires_all_80(self):
        raw=[{"id":y*2,"name":f"diet-trends-raw-v1-{y}-1-first","expired":False} for y in range(1947,2027)]
        v5=[{"id":y*2+1,"name":f"diet-trends-normalized-v5-{y}","expired":False} for y in range(1947,2027)]
        self.assertEqual(len(plan(raw,v5)["include"]),80)
        with self.assertRaises(ValueError):plan(raw[:-1],v5)
        with self.assertRaises(ValueError):plan(raw+[raw[0]],v5)
    def test_archive_full_year_including_name_only_speech(self):
        start=dt.date(1947,1,1);end=dt.date(1947,12,31)
        body="公害対策。森友学園。加計学園。袴田事件。安倍晋三。伺い。むつ。"*25
        mid="100105254X00119470520"
        meeting={"imageKind":"会議録","issueID":mid,"date":"1947-05-20","session":1,
                 "nameOfHouse":"衆議院","nameOfMeeting":"本会議","speechRecord":[
                 {"speechID":mid+"_001","speechOrder":1,"speaker":"試験例","speakerGroup":"会派A","speech":body},
                 {"speechID":mid+"_002","speechOrder":2,"speaker":"試験例","speakerGroup":"会派A","speech":"安倍。"}]}
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);raw=root/"raw";raw.mkdir();prior=root/"prior";(prior/"public/words").mkdir(parents=True)
            for a,b in month_ranges(start,end):
                records=[meeting] if a.month==5 else []
                _,z=archive_bytes({"format":1,"from":a.isoformat(),"until":b.isoformat(),"count":len(records),"meetings":records})
                month_path(raw,a).write_bytes(z)
            count=sum(map(len,SudachiTerms()(modern_spelling(body))))
            base={"normalization":{"version":5},"source_mode":"archive","api_requests":0,
                  "period":expected_period(1947),"meetings":1,"speech_records":2,"analyzed_speeches":1,
                  "baseline_tokens":count,"members":1,"caucuses":1,"meeting_types":1,"member_tokens":count,"caucus_tokens":count,
                  "source_snapshot":{"run_id":RAW_RUN,"raw_artifact_id":1,"baseline_revision":3}}
            (prior/"summary.json").write_text(json.dumps(base))
            (prior/"public/index.json").write_text(json.dumps({"word_index_fields":["word","count"],"word_count":2}))
            (prior/"public/words/index.json").write_text(json.dumps([["伺い",25],["むつ",25]],ensure_ascii=False))
            with patch("benchmark_trends_metrics.NDLClient",side_effect=AssertionError("no API")),patch("benchmark_trends_metrics.iter_meetings",side_effect=AssertionError("no API")),patch("builtins.print"):
                reanalyze(1947,raw,prior,root/"out",1,2)
            out=root/"out";idx=json.loads((out/"public/index.json").read_text())
            self.assertEqual(idx["analysis_revision"],6)
            words={r[0]:r[1] for r in json.loads((out/"public/words/index.json").read_text())}
            for w in ("森友学園","加計学園","袴田事件","安倍晋三","伺い","むつ"):self.assertEqual(words[w],25,w)
            self.assertEqual(words["安倍"],26)
            self.assertNotIn("伺い",[r[1] for r in idx["top_frequent"]])
            audit=json.loads((out/"v6-audit.json").read_text())
            self.assertEqual(audit["person_only_speeches"],1)
            self.assertEqual(audit["api_requests"],0)
if __name__=="__main__":unittest.main()
