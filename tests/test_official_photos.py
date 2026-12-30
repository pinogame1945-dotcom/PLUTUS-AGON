"""Network-free government portrait source checks."""
import datetime as dt
import io
from pathlib import Path
import sys
import tempfile
import unittest
from unittest import mock

from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import refresh_photos as r
import official_portraits as o

MEMBER = {"id":"衆議院-123456789abc", "name":"架空 太郎", "kana":"かくう たろう", "house":"衆議院"}
ENTRY = {"member_id": MEMBER["id"], "identity": r.identity(MEMBER),
         "source_url": o.HOST + "/jp/99_suga/meibo/fukudaijin/example_taro.html",
         "image_url": o.HOST + "/jp/content/example_taro.jpg"}
POLICY = f'<meta charset="utf-8"><main>内閣官房に帰属 公共データ利用規約 PDL1.0 出典を記載 編集・加工 <a href="{o.LICENSE_URL}">規約</a></main>'.encode()
PROFILE = f'<meta charset="utf-8"><title>大臣 架空 太郎（かくう たろう）</title><main><h1>架空 太郎</h1><p>かくう たろう</p><div><img src="{ENTRY["image_url"]}" alt="顔写真：架空 太郎"></div><h2>プロフィール</h2><p>衆議院議員</p></main>'.encode()
DAY = dt.date(2026, 12, 30)


class Client:
    def __init__(self, profile=PROFILE, policy=POLICY):
        self.profile, self.policy = profile, policy
        self.calls = []

    def get(self, url, image=False):
        self.calls.append(url)
        if url == o.POLICY:
            return self.policy
        if url == ENTRY["source_url"]:
            return self.profile
        if url == ENTRY["image_url"] and image:
            buf = io.BytesIO()
            Image.new("RGB", (240, 300), (80, 50, 60)).save(buf, "JPEG")
            return buf.getvalue()
        raise AssertionError(url)


class OfficialPhotoTests(unittest.TestCase):
    def test_policy(self):
        o.verify_policy(POLICY, r)
        with self.assertRaises(o.ReviewRequired):
            o.verify_policy(POLICY.replace(b"PDL1.0", b"PDL2.0"), r)

    def test_identity_and_image(self):
        self.assertIn("架空", o.verify_profile(PROFILE, ENTRY, r))
        for substituted in (
            PROFILE.replace("架空 太郎".encode(), "架空 次郎".encode()),
            PROFILE.replace("かくう たろう".encode(), "かくう じろう".encode()),
            PROFILE.replace("衆議院議員".encode(), "参議院議員".encode()),
            PROFILE.replace(ENTRY["image_url"].encode(), b"https://example.com/photo.jpg"),
            PROFILE.replace(b"</div>", f'<img src="{o.HOST}/jp/content/other.jpg"></div>'.encode()),
            PROFILE.replace(b"</div>", "写真提供：第三者</div>".encode()),
        ):
            with self.assertRaises(o.ReviewRequired):
                o.verify_profile(substituted, ENTRY, r)
        self.assertFalse(o.approved_url("https://www.kantei.go.jp.evil.example/jp/content/foo.jpg", o.IMAGE_RE))
        self.assertFalse(o.approved_url(o.HOST+"/jp/content/foo.jpg?x=1", o.IMAGE_RE))

    def test_collect_and_preserve_verified(self):
        with tempfile.TemporaryDirectory() as t:
            folder = Path(t)/"photos"
            state = Path(t)/"state.json"
            registry = Path(t)/"registry.json"
            r.write(registry, [ENTRY])
            c = Client()
            with mock.patch.object(r, "load_members", return_value=[MEMBER]), mock.patch.object(r, "today_jst", return_value=DAY):
                o.collect(r, Path(t), folder, state, registry, client=c)
                p = r.read(folder/"manifest.json", {})["photos"][MEMBER["id"]]
                self.assertTrue(o.verify_metadata(p))
                self.assertNotIn("wikidata_id", p)
                r.validate(folder)
                n = len(c.calls)
                o.collect(r, Path(t), folder, state, registry, client=c)
                self.assertEqual(n, len(c.calls))
                # A regular Commons refresh must not invalidate a due official portrait.
                with mock.patch.object(r, "today_jst", return_value=DAY+dt.timedelta(days=91)), mock.patch.object(r, "collect_batch") as batch:
                    r.refresh(Path(t), folder, state, 100, 5)
                    batch.assert_not_called()
                self.assertEqual(r.read(folder/"manifest.json", {})["photos"][MEMBER["id"]], p)

    def test_failed_official_attempt_preserves_commons_state(self):
        with tempfile.TemporaryDirectory() as t:
            folder = Path(t)/"photos"
            state = Path(t)/"state.json"
            registry = Path(t)/"registry.json"
            r.write(registry, [ENTRY])
            r.write(state, {"members": {MEMBER["id"]: {"status":"no_unique_person_image","identity":r.identity(MEMBER)}}})
            with mock.patch.object(r, "load_members", return_value=[MEMBER]), mock.patch.object(r, "today_jst", return_value=DAY):
                o.collect(r, Path(t), folder, state, registry, client=Client(profile=PROFILE.replace("架空 太郎".encode(), "架空 次郎".encode())))
            x = r.read(state, {})["members"][MEMBER["id"]]
            self.assertEqual(x["status"], "no_unique_person_image")
            self.assertEqual(x["official_attempt"]["status"], "review_required")


if __name__ == "__main__":
    unittest.main()
