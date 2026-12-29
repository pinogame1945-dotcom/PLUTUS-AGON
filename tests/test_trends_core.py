"""Regression fixtures use synthetic utterances; no NDL requests."""
import datetime as dt
import sys
import unittest
from pathlib import Path

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
import trends_core as t

MID="100105254X00119470520"
MEETING={"issueID":MID,"imageKind":"会議録","date":"1947-05-20","session":1,
         "nameOfHouse":"衆議院","nameOfMeeting":"本会議","meetingURL":"https://kokkai.ndl.go.jp/txt/"+MID}
def speech(order, body, **overrides):
    return {"speechID":f"{MID}_{order:03}","speechOrder":order,"speaker":"架空太郎",
            "speakerYomi":"かくうたろう","speech":body,**overrides}
class FakeClient:
    def __init__(self,responses):self.responses=iter(responses);self.calls=[]
    def page(self,params,listing=False):self.calls.append(params);return next(self.responses)
def response(records,total=None,start=1,next_pos=None):
    return {"numberOfRecords":len(records) if total is None else total,"numberOfReturn":len(records),
            "startRecord":start,"nextRecordPosition":next_pos,"meetingRecord":records}
class TrendTests(unittest.TestCase):
    def test_month_ranges(self):
        self.assertEqual(list(t.month_ranges(dt.date(2024,2,27),dt.date(2024,3,2))),
                         [(dt.date(2024,2,27),dt.date(2024,2,29)),(dt.date(2024,3,1),dt.date(2024,3,2))])
    def test_independent_meeting_ids_and_no_duplicates(self):
        second={**MEETING,"issueID":"100105254X00219470520"}
        c=FakeClient([response([MEETING],2,next_pos=2),response([second],2,start=2)])
        self.assertEqual(list(t.iter_meetings(c,dt.date(1947,5,1),dt.date(1947,5,31))),[MEETING,second])
        c=FakeClient([response([MEETING],2,next_pos=2),response([MEETING],2,start=2)])
        with self.assertRaises(ValueError):list(t.iter_meetings(c,dt.date(1947,5,1),dt.date(1947,5,31)))
    def test_unfinished_partition_fails(self):
        c=FakeClient([response([MEETING],2)])
        with self.assertRaises(ValueError):list(t.iter_meetings(c,dt.date(1947,5,1),dt.date(1947,5,31)))
    def test_empty_partition(self):
        c=FakeClient([response([],0,start=0)])
        self.assertEqual(list(t.iter_meetings(c,dt.date(1947,5,1),dt.date(1947,5,31))),[])
    def test_metadata_procedure_and_name_header_removal(self):
        m={**MEETING,"speechRecord":[speech(0,"議事情報",speaker="会議録情報"),
              speech(1,"○委員長　これより会議を開きます。",speakerPosition="委員長"),
              speech(2,"○架空太郎君　教育政策について検討します。〔拍手〕",speakerGroup="架空会派")]}
        result=t.analyze_meeting(m,lambda body:[["教育政策"]] if "教育政策" in body else [[]])
        self.assertEqual(result["excluded"],{"metadata":1,"procedure":1})
        self.assertEqual(result["speeches"][0]["segments"],[["教育政策"]])
        self.assertEqual(result["speeches"][0]["speakerGroup"],"架空会派")
        self.assertNotIn("speech",result["speeches"][0])
    def test_normalization(self):
        self.assertEqual(t.normalize_term("ＡＩ"),"AI")
        self.assertEqual(t.normalize_term("こども"),"子ども")
        self.assertIsNone(t.normalize_term("こと"))
        self.assertEqual(t.rate(25,5000),50)
if __name__=="__main__":unittest.main()
