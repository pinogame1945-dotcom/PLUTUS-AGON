import datetime
import gzip
import importlib.util
import json
import sys
import tempfile
import unittest
from collections import Counter,defaultdict
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
import trends_metrics as metrics
import trends_public as public
from trends_core import rate


class PublicTests(unittest.TestCase):
    def test_exact_stop_words_without_destroying_compounds(self):
        for word in ("最後","御願い","其々","散会","開会","異議","現状","提出","決定"):
            self.assertFalse(metrics.eligible(word),word)
        for parts in (["閣議","決定"],["安全","保障"],["価格","転嫁"],["経済","対策"],["議会","審議"]):
            self.assertEqual(metrics.compound_candidate(parts),"".join(parts))
        self.assertTrue(metrics.eligible("食料価格"))

    @unittest.skipUnless(importlib.util.find_spec("sudachipy"),"pinned Sudachi installed in Actions")
    def test_revision_five_offline_full_pipeline(self):
        import benchmark_trends_metrics as benchmark
        class Client:
            requests=0
        mid="100105254X00119470520"
        meeting={"imageKind":"会議録","issueID":mid,"date":"1947-05-20","session":1,
                 "nameOfHouse":"衆議院","nameOfMeeting":"本会議",
                 "speechRecord":[{"speechID":mid+"_001","speechOrder":1,"speaker":"試験例",
                    "speakerGroup":"会派A","speech":(
                    "東日本大震災。消費税。經濟政策。経済政策。日本國憲法。リーマン・ショック。昭和。")*25}]}
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);work=root/"work";work.mkdir();out=root/"out";raw=root/"raw"
            day=datetime.date(1947,5,20)
            import trends_archive as archive
            with patch.object(archive,"iter_meetings",return_value=[meeting]),patch("builtins.print"):
                archive.collect(day,day,raw,client=Client())
            with patch.object(benchmark,"NDLClient",Client),patch.object(benchmark,"iter_meetings",side_effect=AssertionError("live API forbidden")),patch("builtins.print"):
                benchmark.run(day,day,work,out,raw_archive=raw)
            idx=json.loads((out/"public/index.json").read_text())
            rows={r[1]:r[2] for r in idx["top_phrases"]}
            self.assertEqual(idx["analysis_revision"],5)
            for word,count in {"東日本大震災":25,"消費税":25,"経済政策":50,
                               "日本国憲法":25,"リーマンショック":25}.items():
                self.assertEqual(rows[word],count)
            all_words={r[0] for r in json.loads((out/"public/words/index.json").read_text())}
            self.assertNotIn("昭和",all_words)
            self.assertNotIn("經濟政策",all_words)

    def test_roundtrip_across_shards(self):
        # More than 128 terms to exercise the second word shard.
        words={f"政策語{i:03d}":i+20 for i in range(130)}
        words["安全保障"]=35
        mid="100105254X00119470520"
        sid=mid+"_001"
        rec={"issueID":mid,"date":"1947-05-20","nameOfHouse":"衆議院","nameOfMeeting":"本会議",
             "speeches":[{"speechID":sid,"speaker":"甲太郎","speakerGroup":"会派A","speakerYomi":"たろう",
                          "speakerRole":None,"tokens":40000,"terms":words,"speechURL":public.canonical_source(sid)}]}
        with tempfile.TemporaryDirectory() as d:
            d=Path(d);p=d/"r.gz";p.write_bytes(gzip.compress(json.dumps(rec).encode()))
            readings=defaultdict(set);metrics.observed_reading(rec["speeches"][0],readings)
            result=metrics.collect_metrics([p],set(words),readings,["1947-05","1947-06"])
            report=metrics.summary(result,set(words),{},Counter(words),phrase_words={"安全保障"})
            report.update(period={"from":"1947-05-01","until":"1947-06-30"},meetings=1,speech_records=1)
            root=d/"public";sizes=public.export_public(result,report,root)
            def get(name):return json.loads((root/name).read_text())
            idx=get("index.json");widx=get("words/index.json");entities=get("entities.json")
            self.assertEqual(idx["word_count"],len(words))
            self.assertEqual([r[1] for r in idx["top_phrases"]],["安全保障"])
            self.assertEqual(idx["month_tokens"],[40000,0])
            self.assertEqual(sizes["bytes"],sum(p.stat().st_size for p in root.rglob("*.json")))
            for n,row in enumerate(widx):
                item=dict(zip(idx["word_index_fields"],row));word=item["word"];expected=result["words"][word]
                self.assertEqual(item,{k:expected[k] for k in idx["word_index_fields"]})
                shard=get("words/%04d.json"%(n//idx["word_shard"]))
                detail=shard["rows"][n%idx["word_shard"]]
                self.assertEqual(detail[0],[words[word],0])
                for j,kind,key in [(1,"members","top_members"),(2,"caucuses","top_caucuses"),(3,"committees","top_meetings")]:
                    for (eid,count),prior in zip(detail[j],expected[key]):
                        entity=dict(zip(idx["entity_fields"][kind],entities[kind][eid]))
                        self.assertEqual(count,prior["count"])
                        self.assertEqual(rate(count,entity["tokens"]),prior["per_10000"])
                        self.assertEqual({k:v for k,v in entity.items() if k!="tokens"},{k:prior[k] for k in entity if k!="tokens"})
                srcid,count=detail[4][0];source=shard["sources"][srcid]
                self.assertEqual(source,[sid,"1947-05-20","甲太郎",None])
                self.assertEqual(count,words[word])
            m=get("members/0000.json")[0]
            self.assertEqual([(widx[i][0],n) for i,n in m[0]],[(r["word"],r["count"]) for r in result["members"][0]["terms"]])
            self.assertTrue(get("trends/1947-06.json")["low_volume"])
            self.assertEqual(get("trends/1947-06.json")["rising"],[])
            self.assertFalse(any(p.name=="metrics.json" for p in root.rglob("*")))
            self.assertLess(sizes["index_bytes"],sizes["bytes"])
            with self.assertRaises(ValueError):public.export_public(result,report,root)


if __name__=="__main__":unittest.main()


