import gzip,json,sys,tempfile,unittest
from collections import Counter,defaultdict
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
import trends_metrics as m
import trends_core as core

class Morph:
    def __init__(self,w,pos="名詞"):self.w=w;self.pos=pos
    def normalized_form(self):return self.w
    def part_of_speech(self):return (self.pos,"普通名詞","一般","*","*","*")
class FakeEngine:
    def tokenize(self,part,mode):
        return [Morph("日本"),Morph("学術"),Morph("会議"),Morph("を","助詞"),Morph("物価"),Morph("対策")]

class MetricsTests(unittest.TestCase):
    def test_nested_span_counting_and_substantial_short_term(self):
        counts,nested=m.span_counts([("日本","日本"),("学術","学術"),("会議","会議")])
        self.assertEqual(counts["日本学術"],1)
        self.assertEqual(counts["日本学術会議"],1)
        self.assertEqual(nested["日本学術","日本学術会議"],1)
        self.assertEqual(counts["学術会議"],0)
        self.assertEqual(nested["学術会議","日本学術会議"],0)
        c=Counter({"日本学術":100,"日本学術会議":98,"学術会議":300})
        n=Counter({("日本学術","日本学術会議"):98,("学術会議","日本学術会議"):98})
        result=m.prune_nested(c,n,Counter())
        self.assertIn("日本学術",result);self.assertNotIn("学術会議",result)
        self.assertNotIn("日本学術",m.prune_nested(c,n,Counter({"日本学術":15})))

    def test_identical_base_and_no_phrase_bridging_particle(self):
        old=core.SudachiTerms.__new__(core.SudachiTerms);old.engine=FakeEngine();old.mode=None
        new=m.MetricsTerms.__new__(m.MetricsTerms);new.engine=FakeEngine();new.mode=None
        new.pending=[];new.phrase_words=set();new.nested=Counter();new.base=Counter();new.person_terms=Counter();new.name_protected=set()
        new.lexical=Counter();new.lexical_nested=Counter();new.alias_hits=Counter();new.diagnostics=Counter()
        self.assertEqual(list(old("fixture")),list(new("fixture")))
        self.assertEqual(new.pending[0]["物価対策"],1)
        self.assertNotIn("会議物価",new.pending[0])

    def test_recorded_caucus_and_ambiguous_identity(self):
        readings=defaultdict(set)
        for y in ["タロウ","じろう"]:
            m.observed_reading({"speaker":"架空 太郎","speakerYomi":y,"speakerGroup":"会派A"},readings)
        self.assertIsNone(m.member_key({"speaker":"架空太郎","speakerGroup":"会派A"},readings))
        self.assertEqual(m.member_key({"speaker":"架空太郎","speakerYomi":"タロウ","speakerGroup":"会派A"},readings),("架空太郎","たろう"))
        self.assertIsNone(m.member_key({"speaker":"架空太郎","speakerGroup":"会派A","speakerRole":"参考人"},readings))
        self.assertIsNone(m.group_name({"speakerGroup":"会派A","speakerRole":"公述人"}))

    def test_distinct_members_groups_meetings_source_and_normalization(self):
        w="物価対策"
        def s(mid,order,name,group,count,tokens=100,yomi="たろう",role=None):
            return {"speechID":f"{mid}_{order:03}","speaker":name,"speakerYomi":yomi,
                     "speakerGroup":group,"speakerRole":role,"tokens":tokens,"terms":{w:count},
                     "speechURL":"https://kokkai.ndl.go.jp/txt/"+mid+"/"+str(order)}
        a="100105254X00119470520";b="100105254X00219470520"
        records=[{"issueID":a,"date":"1947-05-20","nameOfHouse":"衆議院","nameOfMeeting":"本会議",
                  "speeches":[s(a,1,"甲太郎","会派A",3),s(a,2,"甲太郎","会派A",2),s(a,3,"参考人","会派C",5,role="参考人")]},
                 {"issueID":b,"date":"1947-06-20","nameOfHouse":"参議院","nameOfMeeting":"予算委員会",
                  "speeches":[s(b,1,"甲太郎","会派B",2),s(b,2,"乙次郎","会派B",5,yomi="じろう")]}]
        with tempfile.TemporaryDirectory() as d:
            paths=[];readings=defaultdict(set)
            for i,rec in enumerate(records):
                q=Path(d)/str(i);q.write_bytes(gzip.compress(json.dumps(rec).encode()));paths.append(q)
                for speech in rec["speeches"]:m.observed_reading(speech,readings)
            r=m.collect_metrics(paths,{w},readings,["1947-05","1947-06","1947-07"])["words"][w]
        self.assertEqual(r["count"],17)
        self.assertEqual(r["member_count"],2);self.assertEqual(r["caucus_count"],2)
        self.assertEqual(r["meeting_count"],2);self.assertEqual(r["meeting_type_count"],2)
        self.assertEqual(r["member_mentions"],12)
        self.assertEqual(r["per_10000"],340)
        self.assertEqual(r["top_members"][0]["count"],7)
        self.assertEqual(r["top_members"][0]["per_10000"],233.333)
        self.assertEqual(r["monthly"][-1],{"month":"1947-07","count":0,"per_10000":None})
        self.assertEqual(len(r["sources"]),2)
        self.assertTrue(all(x["url"].startswith("https://kokkai.ndl.go.jp/txt/") for x in r["sources"]))
        self.assertNotIn("speech",r["sources"][0])

    def test_generic_and_partial_phrases_are_not_topics(self):
        self.assertFalse(m.eligible("異議なし"))
        self.assertFalse(m.eligible("確認"))
        self.assertTrue(m.eligible("価格転嫁"))
        self.assertEqual(m.compound_candidate(["価格","転嫁"]),"価格転嫁")

if __name__=="__main__":unittest.main()


