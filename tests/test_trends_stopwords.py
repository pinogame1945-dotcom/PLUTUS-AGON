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
from trends_metrics import MetricsTerms, eligible, component_eligible, compound_candidate, span_counts, prune_nested, collect_metrics, summary, observed_reading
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
        for word in ["法律案","審議会","報告書","専門家","段階","関係者","情報","環境","事情聴取","全部改正","前年度比","実態把握","調査方法"]:
            self.assertTrue(eligible(word),word)
            self.assertFalse(rankable(word),word)
        for word in ["食糧","日本国憲法","警察予備隊","安保条約","公害",
                     "原子力発電所","消費税","宗教法人","不良債権","東日本大震災",
                     "医療関係者","政治資金収支報告書","中央教育審議会","宗教法人法改正案",
                     "会計年度任用職員","来年度予算","段階的撤廃","防衛庁","防衛省"]:
            self.assertTrue(eligible(word),word)
            self.assertTrue(rankable(word),word)

    def test_constituent_vs_label_eligibility(self):
        for a,b in [("事情","聴取"),("全部","改正"),("前年度","比"),("実態","把握"),("調査","方法")]:
            word=a+b
            self.assertTrue(eligible(word),word)
            self.assertFalse(rankable(word),word)
            self.assertEqual(compound_candidate([a,b]),word)
            hits,_=span_counts([(a,a),(b,b)])
            self.assertEqual(hits[word],1)
            for part in (a,b):
                if not eligible(part):self.assertEqual(hits[part],0,part)
        self.assertTrue(component_eligible("前年度"))
        self.assertFalse(eligible("前年度"))
        self.assertIsNone(compound_candidate(["いま","政府"]))
        self.assertIsNone(compound_candidate(["大体","経済"]))

    def test_rank_only_cannot_prune_other_topics_or_disappear(self):
        # Generic parent cannot hide a rankable label; rank-only child stays
        # searchable even when all hits belong to a longer retained term.
        c=Counter({"前年度比":100,"前年度比調査":99,"環境":80,"環境基準":80})
        r=prune_nested(c,Counter({("前年度比","前年度比調査"):99,("環境","環境基準"):80}),Counter())
        self.assertNotIn("前年度比",r)
        self.assertNotIn("環境",r)
        c=Counter({"専門":100,"専門家":100})
        self.assertNotIn("専門",prune_nested(c,Counter({("専門","専門家"):100}),Counter()))

    @unittest.skipUnless(importlib.util.find_spec("sudachipy"),"pinned Sudachi installed in Actions")
    def test_real_morphology_keeps_baseline_and_breaks_fillers(self):
        text=("いま政府はいま日本の経済を議論する。大体いま政府。次第。御存知。"
              "法律案と審議会。中央教育審議会と収支報告書。宗教法人法改正案。"
              "医療関係者。会計年度任用職員。来年度予算。段階的撤廃。事情聴取。全部改正。前年度比。実態把握。調査方法。重量トン。環境基準。情報公開。"
              "食糧、沖縄、自衛隊、消費税、公害対策、原子力発電所、東日本大震災、環境、情報。")
        t=MetricsTerms()
        self.assertEqual(list(SudachiTerms()(text)),list(t(text)))
        result=t.pending[0]
        for word in ["いま","大体","次第","御存知","いま政府","いま日本","大体いま"]:
            self.assertEqual(result[word],0,word)
        for word in ["法律案","審議会","中央教育審議会","収支報告書","宗教法人法改正案",
                     "医療関係者","会計年度任用職員","来年度予算","段階的撤廃","食糧","沖縄",
                     "自衛隊","消費税","公害対策","原子力発電所","東日本大震災","事情聴取","全部改正","前年度比","実態把握","調査方法","重量トン","環境基準","情報公開"]:
            self.assertEqual(result[word],1,word)
        for word in ("環境","情報"):
            self.assertEqual(result[word],2,word)

    def test_empty_profiles_are_exported_for_all_observed_entities(self):
        day="1970-01-20";mid="100105254X001"+day.replace("-","")
        base={"speechID":mid+"_001","speaker":"試験甲","speakerGroup":"会派A","tokens":100,"terms":{"公害":30}}
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);paths=[];readings=defaultdict(set)
            for i,(speaker,group,terms,n) in enumerate([("試験甲","会派A",{"公害":30},100),
                        ("試験乙","会派B",{},1),("試験丙","会派C",{"情報":30},40)]):
                date=f"1970-01-{20+i}";issue="100105254X001"+date.replace("-","")
                speech={**base,"speechID":issue+"_001","speaker":speaker,"speakerGroup":group,"tokens":n,"terms":terms}
                rec={"issueID":issue,"date":date,"nameOfHouse":"衆議院","nameOfMeeting":f"試験委員会{i}","speeches":[speech]}
                path=root/f"{i}.gz";path.write_bytes(gzip.compress(json.dumps(rec).encode()));paths.append(path)
                observed_reading(speech,readings)
            result=collect_metrics(paths,{"公害","情報"},readings,["1970-01"])
            for kind in ("members","caucuses","committees"):
                self.assertEqual(len(result[kind]),3)
                self.assertEqual(sum(r["tokens"] for r in result[kind]),141)
                self.assertEqual(sum(not r["terms"] for r in result[kind]),2)
            self.assertEqual(result["words"]["情報"]["count"],30)
            report=summary(result,{"公害","情報"},{},Counter({"公害":30,"情報":30}),phrase_words=set())
            report.update(period={"from":"1970-01-01","until":"1970-01-31"},meetings=3,speech_records=3,normalization={"version":5})
            out=root/"public";export_public(result,report,out)
            index=json.loads((out/"index.json").read_text());self.assertEqual(index["entity_count"],{"members":3,"caucuses":3,"committees":3})
            for kind in ("members","caucuses","committees"):
                rows=json.loads((out/kind/"0000.json").read_text())
                self.assertEqual(len(rows),3)
                self.assertEqual(sum(not r[0] for r in rows),2)
            bad={**result,"members":result["members"][:-1]}
            with self.assertRaisesRegex(ValueError,"Profile coverage mismatch"):export_public(bad,report,root/"bad")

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
            report.update(period={"from":"1970-01-01","until":"1970-02-28"},meetings=2,speech_records=2,normalization={"version":5})
            out=root/"public";export_public(result,report,out)
            def get(path):return json.loads((out/path).read_text())
            idx=get("index.json");widx=get("words/index.json")
            self.assertEqual(idx["analysis_revision"],5)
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
