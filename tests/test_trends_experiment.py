import sys
import unittest
from collections import Counter
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
import trends_core as core
import trends_experiment as exp

class Morpheme:
    def __init__(self,value,pos=("名詞","普通名詞","一般","*","*","*")):
        self.value=value;self.pos=pos
    def part_of_speech(self):return self.pos
    def normalized_form(self):return self.value

class FakeTokenizer:
    def tokenize(self,part,mode):
        return [Morpheme("物価"),Morpheme("対策"),Morpheme("を",("助詞","格助詞","*","*","*","*")),
                Morpheme("社会保障"),Morpheme("制度"),Morpheme("大臣"),Morpheme("必要")]

class ExperimentTests(unittest.TestCase):
    def test_experiment_preserves_baseline_and_respects_particles(self):
        original=core.SudachiTerms.__new__(core.SudachiTerms)
        original.engine=FakeTokenizer();original.mode=None
        trial=exp.ExperimentTerms.__new__(exp.ExperimentTerms)
        trial.engine=FakeTokenizer();trial.mode=None;trial.compounds=Counter()
        self.assertEqual(list(original("fixture")),list(trial("fixture")))
        self.assertEqual(trial.compounds["物価対策"],1)
        self.assertEqual(trial.compounds["社会保障制度"],1)
        self.assertNotIn("対策社会保障",trial.compounds)
        self.assertNotIn("社会保障制度大臣",trial.compounds)

    def test_agenda_standalone_stop_keeps_specific_phrase(self):
        result=exp.make_agenda(Counter({"必要":100,"支援":80,"社会保障":40}),Counter({"子育て支援":25}))
        self.assertEqual(result,Counter({"社会保障":40,"子育て支援":25}))

    def test_growth_uses_denominators_and_flags_emergence(self):
        current=Counter({"変わらない語":200,"増加語":100,"新語":40})
        previous=Counter({"変わらない語":100,"増加語":20})
        r,e=exp.monthly_rising(current,200000,previous,100000)
        self.assertNotIn("変わらない語",[x["word"] for x in r])
        self.assertEqual(r[0]["word"],"増加語");self.assertEqual(r[0]["growth_pct"],150)
        self.assertEqual(e[0]["word"],"新語");self.assertIsNone(e[0]["growth_pct"])

    def test_low_volume_not_ranked(self):
        self.assertEqual(exp.monthly_rising(Counter({"新語":100}),29999,Counter(),200000),([],[]))

    def test_baseline_count_not_affected_by_overlapping_compounds(self):
        result=exp.summarize_experiment([("2025-01",100,Counter({"物価":10,"対策":10}),Counter({"物価対策":5}))])
        self.assertEqual(result["baseline_tokens"],100)
        self.assertEqual(result["baseline"][0]["count"],10)
        row=next(x for x in result["agenda"] if x["word"]=="物価対策")
        self.assertEqual(row["per_10000"],500)

if __name__=="__main__":unittest.main()
