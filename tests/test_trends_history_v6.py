import json
import sys
import tempfile
import unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import trends_history_v6 as h


def year(y, words, tokens=100000):
    return {"year":y,"tokens":tokens,"speech_records":100,"meetings":100,
            "word_count":len(words),"period":h.expected_period(y),
            "partial_calendar_year":False,"terms_min_count":20,
            "excluded":{"検索専用"},"words":{w:(n,5,i) for i,(w,n) in enumerate(words.items())}}


class HistoryTests(unittest.TestCase):
    def test_absence_is_unknown_and_exact_comparisons(self):
        data={}
        for y in range(2000,2007):
            words={"常用語":100,"特徴語":50,"検索専用":800}
            if y >= 2002: words["急増語"]=50
            if y == 2006: words.update({"常用語":200,"特徴語":1000,"急増語":300,"新収録語":500})
            data[y]=year(y,words,200000 if y==2006 else 100000)
        with tempfile.TemporaryDirectory() as d:
            dest=Path(d)/"history"
            idx=h.build(data,dest)
            result=h.read(dest/"years/2006.json")
            self.assertEqual(idx["total_word_year_rows"],sum(len(y["words"]) for y in data.values()))
            self.assertEqual(result["distinctive"][0]["word"],"特徴語")
            self.assertEqual(result["distinctive"][0]["reference_years"],list(range(2000,2006)))
            self.assertEqual(result["rising_yoy"][0]["word"],"特徴語")
            self.assertEqual([r["word"] for r in result["rising_5y"]],["特徴語"])
            self.assertNotIn("常用語",[r["word"] for r in result["distinctive"]])
            self.assertNotIn("検索専用",[r["word"] for r in result["distinctive"]])
            row=result["newly_retained"][0]
            self.assertEqual(row["word"],"新収録語")
            self.assertIsNone(row["previous_count"])
            self.assertEqual(row["first_retained_year"],2006)
            self.assertFalse(any(r["word"]=="新収録語" for r in result["rising_yoy"]))
            series={w:pairs for f in (dest/"series").glob("*.json") for w,pairs in h.read(f)}
            self.assertEqual(series["新収録語"],[[2006,500]])
            self.assertIn("検索専用",series)
            self.assertEqual(series["急増語"][0],[2002,50])
            self.assertEqual(idx["unique_retained_words"],5)
            with self.assertRaises(ValueError): h.build(data,dest)

    def test_missing_year_rejected(self):
        with tempfile.TemporaryDirectory() as d:
            with self.assertRaisesRegex(ValueError,"Nonconsecutive"):
                h.build({2000:year(2000,{}),2002:year(2002,{})},Path(d)/"out")

    def test_real_v6_schema_fixture(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d); folder=root/(h.PREFIX+"2026"); (folder/"public/words").mkdir(parents=True)
            period=h.expected_period(2026)
            snapshot={"run_id":52753397773,"raw_artifact_id":123,"baseline_artifact_id":456,"baseline_run_id":52924030646,"baseline_revision":5}
            s={"period":period,"normalization":{"version":6},"source_mode":"archive",
               "api_requests":0,"source_snapshot":snapshot,"baseline_tokens":1000,
               "speech_records":30,"meetings":4,"retained_count":1,"terms_min_count":20}
            m={"period":period,"analysis_revision":6,"source_snapshot":snapshot,
               "tokens":1000,"month_tokens":[1000],"speech_records":30,"meetings":4,
               "word_count":1,"word_index_fields":["word","count","speech_count","meeting_count"],
               "ranking_excluded_labels":[]}
            h.write(folder/"summary.json",s); h.write(folder/"public/index.json",m)
            h.write(folder/"public/words/index.json",[["安全保障",25,20,4]])
            self.assertTrue(h.load_year(root,2026)["partial_calendar_year"])
            h.write(folder/"public/words/index.json",[["安全保障",25,20,21]])
            with self.assertRaisesRegex(ValueError,"inconsistent"):h.load_year(root,2026)


if __name__=="__main__":unittest.main()
