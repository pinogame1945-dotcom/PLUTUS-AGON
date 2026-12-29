"""Offline regression tests; all modified snapshots live in temporary directories."""
import copy
import datetime as dt
import json
from pathlib import Path
import shutil
import sys
import tempfile
import unittest

from lxml import html

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from sources import parse_sessions, find_clb_url, check_session
from refresh import validate, combine, read, write


class DiscoveryTests(unittest.TestCase):
    def test_latest_started_session_and_future_clamp(self):
        doc = html.fromstring("""<table>
        <tr><td>第224回（臨時会）</td><td>令和9年10月1日</td><td></td></tr>
        <tr><td>第２２３回（常会）</td><td>令和9年1月22日</td><td>令和9年6月20日</td></tr>
        <tr><td>第222回（臨時会）</td><td>令和8年10月5日</td><td>令和8年12月23日</td></tr>
        </table>""")
        s = parse_sessions(doc, dt.date(2026, 12, 30))
        self.assertEqual((s["session"], s["until"]), (222, "2026-12-23"))
        s = parse_sessions(doc, dt.date(2027, 2, 1))
        self.assertEqual((s["session"], s["until"], s["scheduledEnd"]), (223, "2027-02-01", "2027-06-20"))

    def test_open_session_and_opaque_cabinet_url(self):
        doc = html.fromstring("<table><tr><td>第223回</td><td>令和9年1月22日</td><td>—</td></tr></table>")
        self.assertEqual(parse_sessions(doc, dt.date(2027, 1, 23))["until"], "2027-01-23")
        index = html.fromstring('<a href="/recent-laws/diet_bill/id=9999">第223回国会での内閣提出法律案</a><a href="/recent-laws/diet_bill/id=8888">第222回</a>')
        self.assertEqual(find_clb_url(index, 223), "https://www.clb.go.jp/recent-laws/diet_bill/id=9999")
        self.assertIsNone(find_clb_url(index, 224))

    def test_wrong_session_rejected(self):
        doc=html.fromstring("<h1>第222回国会</h1>")
        check_session(doc,222,"fixture")
        with self.assertRaises(ValueError): check_session(doc,223,"fixture")


class SnapshotTests(unittest.TestCase):
    def test_repository_snapshot(self):
        validate(ROOT / "data")

    def test_missing_shard_and_source_decrease_rejected(self):
        with tempfile.TemporaryDirectory() as temp:
            data = Path(temp)/"data"
            shutil.copytree(ROOT/"data",data)
            previous=read(data/"meta.json")
            meta=copy.deepcopy(previous)
            meta["counts"]["meetings"]["meetings"]-=1
            write(data/"meta.json",meta)
            with self.assertRaisesRegex(ValueError,"Source data declined"):
                validate(data,previous)
            (data/meta["files"]["lower"][0]).unlink()
            with self.assertRaises(FileNotFoundError):
                validate(data)

    def test_rollover_preserves_previous_snapshot(self):
        # Synthetic next-session metadata tests archiving only, not data extraction.
        with tempfile.TemporaryDirectory() as temp:
            temp=Path(temp); current=temp/"current"; fresh=temp/"fresh"; target=temp/"publish"
            shutil.copytree(ROOT/"data",current)
            fresh.mkdir()
            for file in current.glob("*.json"):
                if file.name!="sessions.json":shutil.copy2(file,fresh/file.name)
            previous=read(current/"meta.json")
            meta=copy.deepcopy(previous);meta["session"]+=1
            write(fresh/"meta.json",meta)
            combine(current,fresh,target,previous,meta)
            archive=target/"archive"/str(previous["session"])
            self.assertEqual(read(archive/"meta.json"),previous)
            self.assertEqual(read(target/"meta.json")["session"],meta["session"])
            index=read(target/"sessions.json")
            self.assertEqual(index["latest"],meta["session"])
            self.assertTrue(index["sessions"][1]["archived"])
            self.assertEqual(read(current/"meta.json"),previous)


if __name__=="__main__":unittest.main()
