import gzip
import importlib.util
import json
import sys
import tempfile
import unittest
from collections import Counter, defaultdict
from pathlib import Path

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
from trends_core import SudachiTerms
from trends_metrics import MetricsTerms, eligible, collect_metrics, summary, observed_reading
from trends_normalize import PROTECTED
from trends_public import export_public
from trends_stopwords import HARD_NOISE, RANKING_STOP, BOUNDARY_FILLERS, rankable


class StopwordTests(unittest.TestCase):
    def test_exact_labels_do_not_remove_historical_subjects(self):
        self.assertFalse(HARD_NOISE & RANKING_STOP)
        self.assertTrue(BOUNDARY_FILLERS <= HARD_NOISE)
        self.assertTrue(all(rankable(w) for w in PROTECTED))
        for word in ["いま","大体","次第","御存知","從來","拍手","来年度","トン"]:
            self.assertFalse(eligible(word),word)
            self.assertFalse(rankable(word),word)
        for word in ["法律案","審議会","報告書","専門家","段階","関係者"]:
            self.assertTrue(eligible(word),word)
            self.assertFalse(rankable(word),word)
        for word in ["食糧","日本国憲法","警察予備隊","安保条約","公害",
                     "原子力発電所","消費税","宗教法人","不良債権","東日本大震災","環境","情報",
                     "医療関係者","政治資金収支報告書","中央教育審議会","宗教法人法改正案",
                     "会計年度任用職員","来年度予算","段階的撤廃","防衛庁","防衛省"]:
            self.assertTrue(eligible(word),word)
            self.assertTrue(rankable(word),word)

    @unittest.skipUnless(importlib.util.find_spec("sudachipy"),"pinned Sudachi installed in Actions")
    def test_real_morphology_keeps_baseline_and_breaks_fillers(self):
        text=("いま政府はいま日本の経済を議論する。大体いま政府。次第。御存知。"
              "法律案と審議会。中央教育審議会と収支報告書。宗教法人法改正案。"
              "医療関係者。会計年度任用職員。来年度予算。段階的撤廃。"
              "食糧、沖縄、自衛隊、消費税、公害対策、原子力発電所、東日本大震災、環境、情報。")
        t=MetricsTerms()
        self.assertEqual(list(SudachiTerms()(text)),list(t(text)))
        result=t.pending[0]
        for word in ["いま","大体","次第","御存知","いま政府","いま日本","大体いま"]:
            self.assertEqual(result[word],0,word)
        for word in ["法律案","審議会","中央教育審議会","収支報告書","宗教法人法改正案",
                     "医療関係者","会計年度任用職員","来年度予算","段階的撤廃","食糧","沖縄",
                     "自衛隊","消費税","公害対策","原子力発電所","東日本大震災","環境","情報"]:
            self.assertEqual(result[word],1,word)

    def test_rank_only_terms_stay_searchable_and_details_survive(self):
        subjects={"法律案","公害対策"}
        rows=[]
        for month,speaker,counts in [(1,"試験甲",{"法律案":50,"公害対策":30}),
                                     (2,"試験乙",{"法律案":1000,"公害対策":200})]:
            day=f"1970-{month:02}-20"
            mid="100105254X001"+day.replace("-","")
            speech={"speechID":mid+"_001","speaker":speaker,"speakerGroup":"会派A",
                    "tokens":40000,"terms":counts}
            rows.append({"issueID":mid,"date":day,"nameOfHouse":"衆議院",
                         "nameOfMeeting":"本会議","speeches":[speech]})
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);paths=[];readings=defaultdict(set)
            for i,row in enumerate(rows):
                p=root/f"{i}.json.gz";p.write_bytes(gzip.compress(json.dumps(row).encode()));paths.append(p)
                observed_reading(row["speeches"][0],readings)
            result=collect_metrics(paths,subjects,readings,["1970-01","1970-02"])
            self.assertEqual(result["words"]["法律案"]["count"],1050)
            self.assertEqual(result["words"]["公害対策"]["count"],230)
            self.assertEqual(result["tokens"],80000)
            for kind in ["members","caucuses","committees"]:
                for profile in result[kind]:
                    self.assertNotIn("法律案",[x["word"] for x in profile["terms"]])
                    self.assertNotIn("法律案",[x["word"] for x in profile.get("distinctive",[])])
                    self.assertIn("公害対策",[x["word"] for x in profile["terms"]])
            report=summary(result,subjects,{},Counter({"法律案":1050,"公害対策":230}),phrase_words=subjects)
            report.update(period={"from":"1970-01-01","until":"1970-02-28"},meetings=2,speech_records=2,normalization={"version":4})
            out=root/"public";export_public(result,report,out)
            def get(path):return json.loads((out/path).read_text())
            idx=get("index.json");widx=get("words/index.json")
            self.assertEqual(idx["analysis_revision"],4)
            for ranking in ("top_frequent","top_phrases","top_widespread_members","top_widespread_meetings"):
                self.assertEqual([x[1] for x in idx[ranking]],["公害対策"])
            self.assertIn("法律案",idx["ranking_excluded_labels"])
            wid=next(i for i,x in enumerate(widx) if x[0]=="法律案")
            self.assertEqual(widx[wid][1],1050)
            self.assertEqual(get("words/0000.json")["rows"][wid][0],[50,1000])
            trends=get("trends/1970-02.json")
            self.assertIn("公害対策",[r["word"] for r in trends["rising"]])
            self.assertNotIn("法律案",[r["word"] for r in trends["rising"]+trends["emerging"]])


if __name__=="__main__":
    unittest.main()
