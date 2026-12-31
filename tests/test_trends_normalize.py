import importlib.util
import sys
import unittest
from collections import Counter
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
import trends_metrics as m
import trends_normalize as n
from trends_core import SudachiTerms

def run(*pieces):
    return [(p,p if len(p)>1 else None) for p in pieces]

class NormalizeTests(unittest.TestCase):
    def test_law_full_name_dedup_and_fragment(self):
        d=Counter();aliases=Counter()
        c,contained=m.span_counts(run("政治","資金","規正","法"),diagnostics=d,alias_hits=aliases)
        self.assertEqual(c["政治資金規正法"],1)
        self.assertEqual(c["資金規正法"],0)
        self.assertEqual(c["政治資金"],1)
        self.assertEqual(contained["政治資金規正","政治資金規正法"],1)
        self.assertEqual(aliases["資金規正法","政治資金規正法"],1)
        self.assertEqual(d["overlapping_same_term_removed"],1)
        # The incomplete expression is NOT treated as a law without evidence.
        c,_=m.span_counts(run("政治","資金","規正"))
        self.assertEqual(c["政治資金規正法"],0)

    def test_domestic_council_vs_qualified_organization(self):
        c,_=m.span_counts(run("日本","学術","会議"))
        self.assertEqual(c["日本学術会議"],1)
        self.assertEqual(c["学術会議"],0)
        c,_=m.span_counts(run("学術","会議"))
        self.assertEqual(c["日本学術会議"],1)
        c,_=m.span_counts(run("国際","学術","会議"))
        self.assertEqual(c["日本学術会議"],0)
        self.assertEqual(c["国際学術会議"],1)
        c,_=m.span_counts(run("学術会議","学術会議"))
        # Adjacent exact repetitions are disjoint. The second is qualified
        # ambiguously by the first, so it is *not* automatically merged.
        self.assertEqual(c["日本学術会議"]+c["学術会議"],2)

    def test_exact_abbreviation_and_repeated_mentions(self):
        d=Counter()
        c,_=m.span_counts(run("経済","安保","経済","安保"),diagnostics=d)
        self.assertEqual(c["経済安全保障"],2)
        self.assertEqual(c["経済安保"],0)
        c,_=m.span_counts(run("経済","安全","保障"))
        self.assertEqual(c["経済安全保障"],1)
        self.assertEqual(c["安全保障"],1)

    def test_agency_name_only_with_suffix(self):
        c,_=m.span_counts(run("子ども","家庭"))
        self.assertEqual(c["こども家庭庁"],0)
        c,_=m.span_counts(run("子ども","家庭","庁"))
        self.assertEqual(c["こども家庭庁"],1)
        self.assertEqual(c["子ども家庭庁"],0)
        self.assertEqual(c["子ども家庭"],1)

    def test_long_phrases_constrained(self):
        self.assertEqual(m.compound_candidate(["重要","経済","安全","保障","情報","法"]),"重要経済安全保障情報法")
        self.assertIsNone(m.compound_candidate(["経済","学校","地方","価格"]))
        self.assertIsNone(m.compound_candidate(["重要","経済","安全","保障","情報","保護","法"]))

    def test_actual_lexical_independence_and_protection(self):
        c=Counter({"政治資金規正":100,"政治資金規正法":99,"政治資金":100,"経済安全保障":99,"安全保障":100})
        nested=Counter({("政治資金規正","政治資金規正法"):99,("政治資金","政治資金規正法"):99,("安全保障","経済安全保障"):99})
        lexical=Counter({"政治資金規正":99,"政治資金":99,"安全保障":99})
        ln=Counter({("政治資金規正","政治資金規正法"):99,("政治資金","政治資金規正法"):99,("安全保障","経済安全保障"):99})
        pr=m.prune_nested(c,nested,lexical,lexical_nested=ln)
        self.assertIn("政治資金規正",pr);self.assertNotIn("政治資金",pr);self.assertNotIn("安全保障",pr)
        ln["政治資金規正","政治資金規正法"]=90
        self.assertNotIn("政治資金規正",m.prune_nested(c,nested,lexical,lexical_nested=ln))

    def test_retained_parent_direct_evidence_only(self):
        counts=Counter({"架空語":100,"架空語中":99,"架空語中長":98,"架空語別長":95})
        nested=Counter({("架空語","架空語中"):99,("架空語中","架空語中長"):98,("架空語","架空語別長"):95})
        r=m.prune_nested(counts,nested,Counter())
        self.assertEqual(r["架空語中"]["parent"],"架空語中長")
        self.assertEqual(r["架空語"]["parent"],"架空語別長")

    def test_historical_spelling_scope(self):
        self.assertEqual(n.modern_spelling("經濟政策・日本國憲法・勞働組合法・國民健康保險"),
                         "経済政策・日本国憲法・労働組合法・国民健康保険")
        self.assertEqual(n.modern_spelling("辨辯瓣 防衛庁 防衛省"),"辨辯瓣 防衛庁 防衛省")
        for word in ("昭和","平成","令和","明治","積極的"):
            self.assertFalse(m.eligible(word),word)
        self.assertTrue(m.eligible("昭和恐慌"))
        self.assertTrue(m.eligible("平成不況"))

    @unittest.skipUnless(importlib.util.find_spec("sudachipy"),"pinned Sudachi installed in Actions")
    def test_dictionary_compounds_ranked_without_double_counting(self):
        from sudachipy import tokenizer
        t=m.MetricsTerms()
        list(t("東日本大震災。東日本大震災。原子力発電所、消費税、放射線。社会保障と安全保障。経済、地方、積極的。"))
        counts=t.pending[0]
        phrases=t.topic_phrases(set(counts))
        for word in ("東日本大震災","原子力発電所","消費税","放射線","社会保障","安全保障"):
            self.assertIn(word,phrases)
            self.assertEqual(counts[word],2 if word=="東日本大震災" else 1)
        for word in ("経済","地方","積極的"):
            self.assertNotIn(word,phrases)
        self.assertFalse(n.lexical_topic_phrase("景気の回復",t.engine,tokenizer.Tokenizer.SplitMode.A,m.eligible))
        self.assertFalse(n.lexical_topic_phrase("間接的",t.engine,tokenizer.Tokenizer.SplitMode.A,m.eligible))

    @unittest.skipUnless(importlib.util.find_spec("sudachipy"),"pinned Sudachi installed in Actions")
    def test_historical_text_and_punctuation_variants(self):
        t=m.MetricsTerms()
        list(t("經濟政策と経済政策。日本國憲法と日本国憲法。勞働組合法と労働組合法。警察予備隊。"
               "リーマン・ショックとリーマンショック。昭和恐慌と昭和。"))
        counts=t.pending[0]
        for word in ("経済政策","日本国憲法","労働組合法","リーマンショック"):
            self.assertEqual(counts[word],2,word)
        for word in ("昭和恐慌","警察予備隊"):
            self.assertEqual(counts[word],1,word)
        self.assertEqual(counts["昭和"],0)
        self.assertEqual(counts["リーマン・ショック"],0)
        self.assertEqual(t.diagnostics["surface_variants_normalized"],1)
        self.assertGreater(t.diagnostics["historical_characters_normalized"],0)
        self.assertEqual(sum(t.base.values()),sum(len(v) for v in list(SudachiTerms()(n.modern_spelling("經濟政策と経済政策。日本國憲法と日本国憲法。勞働組合法と労働組合法。警察予備隊。リーマンショックとリーマンショック。昭和恐慌と昭和。")))))

    def test_nominal_suffix_without_baseline_change(self):
        class Morph:
            def __init__(self,word,pos):self.word=word;self.pos=pos
            def normalized_form(self):return self.word
            def part_of_speech(self):return self.pos
        class Engine:
            def tokenize(self,part,mode):
                noun=("名詞","普通名詞","一般","*","*","*")
                suffix=("接尾辞","名詞的","一般","*","*","*")
                part=("助詞","格助詞","*","*","*","*")
                return [Morph("政治",noun),Morph("資金",noun),Morph("規正",noun),Morph("法",suffix),
                        Morph("を",part),Morph("議論",noun)]
        old=SudachiTerms.__new__(SudachiTerms);old.engine=Engine();old.mode=None
        new=m.MetricsTerms.__new__(m.MetricsTerms);new.engine=Engine();new.mode=None
        new.pending=[];new.phrase_words=set();new.person_terms=Counter();new.name_protected=set()
        for name in ("base","nested","lexical","lexical_nested","alias_hits","diagnostics"):
            setattr(new,name,Counter())
        self.assertEqual(list(old("fixture")),list(new("fixture")))
        self.assertEqual(new.pending[0]["政治資金規正法"],1)

    @unittest.skipUnless(importlib.util.find_spec("sudachipy"),"pinned Sudachi installed in Actions")
    def test_real_tokenizer_and_exact_baseline(self):
        old=SudachiTerms();new=m.MetricsTerms()
        body="政治資金規正法を審議する。日本学術会議と学術会議。経済安保と経済安全保障。"
        self.assertEqual(list(old(body)),list(new(body)))
        counts=new.pending[0]
        self.assertEqual(counts["政治資金規正法"],1)
        self.assertEqual(counts["日本学術会議"],2)
        self.assertEqual(counts["経済安全保障"],2)
        self.assertEqual(counts["資金規正法"],0)

if __name__=="__main__":unittest.main()


