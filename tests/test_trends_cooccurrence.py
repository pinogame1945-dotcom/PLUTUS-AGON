import sys,unittest
from pathlib import Path
from collections import Counter
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
import trends_cooccurrence as c
class CooccurrenceTests(unittest.TestCase):
    def test_speech_presence_and_nested_exclusion(self):
        self.assertEqual(set(c.eligible_pairs({"公害":4,"公害対策":5,"汚染":2,"非候補":1},{"公害"},{"公害","公害対策","汚染"})),{("公害","汚染")})
    def test_rank_lift_and_support(self):
        rows=c.rank_pairs(Counter({("公害","汚染"):20,("公害","環境"):5}),Counter({"公害":40,"汚染":25,"環境":100}),{("公害","汚染"):{"url":"fixture"}},{"公害"},200)
        result=rows["公害"]["related"]
        self.assertEqual(len(result),1);self.assertEqual(result[0]["conditional_pct"],50);self.assertEqual(result[0]["lift"],4)
if __name__=="__main__":unittest.main()
