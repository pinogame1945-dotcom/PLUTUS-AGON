"""Network-free portrait tests. Fixture pixels are synthetic and never published."""
import datetime as dt
import io
import json
from pathlib import Path
import tempfile
import sys
import unittest
from unittest import mock

from PIL import Image

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"scripts"))
import refresh_photos as r

DAY=dt.date(2026,12,30)
MEMBER={"id":"衆議院-123456789abc","name":"架空 太郎","kana":"かくう たろう","house":"衆議院"}
OTHER={"id":"衆議院-abcdef123456","name":"架空 次郎","kana":"かくう じろう","house":"衆議院"}


def claim(value,rank="normal"):
    return {"rank":rank,"mainsnak":{"datavalue":{"value":value}}}


def entity(member,qid="Q123456",image="Example portrait.jpg"):
    return {"id":qid,"labels":{"ja":{"value":member["name"]}},"claims":{
        "P31":[claim({"id":"Q5"})],"P39":[claim({"id":"Q17506823"})],
        "P1814":[claim(member["kana"])],"P18":[claim(image)]}}


def wiki_page(member,qid):
    return {"title":r.norm(member["name"]),"pageprops":{"wikibase_item":qid},"pageimage":"Example portrait.jpg"}


def metadata(**overrides):
    values={"Artist":"<a href='https://example.org'>Example author</a>","LicenseShortName":"CC BY-SA 4.0",
            "LicenseUrl":"https://creativecommons.org/licenses/by-sa/4.0/","Attribution":"Example author",
            "Credit":"Example source","ObjectName":"Example portrait","ImageDescription":"Portrait","Restrictions":""}
    values.update(overrides)
    return {"sha1":"1"*40,"mime":"image/jpeg","size":10000,
            "thumburl":"https://upload.wikimedia.org/wikipedia/commons/thumb/a/aa/example.jpg/330px-example.jpg",
            "extmetadata":{k:{"value":v} for k,v in values.items()}}


class FakeClient:
    def __init__(self,members,info=None):
        self.members=members;self.info=info or metadata();self.downloads=0
        self.qids={m["id"]:f"Q{100+i}" for i,m in enumerate(members)}
    def check(self):pass
    def api(self,endpoint,**params):
        if endpoint==r.WP:return {"query":{"pages":[wiki_page(m,self.qids[m["id"]]) for m in self.members]}}
        if endpoint==r.WD:return {"entities":{self.qids[m["id"]]:entity(m,self.qids[m["id"]]) for m in self.members}}
        if endpoint==r.WC:return {"query":{"pages":[{"title":"File:Example portrait.jpg","imageinfo":[self.info]}]}}
        raise AssertionError(endpoint)
    def request(self,url,image=False):
        self.downloads+=1
        b=io.BytesIO();Image.new("RGB",(240,300),(50,80,110)).save(b,"JPEG");return b.getvalue()


class RetryTests(unittest.TestCase):
    def test_maxlag_recovers_after_old_retry_limit(self):
        c=r.Client(1100)
        bad=json.dumps({"error":{"code":"maxlag","lag":6}}).encode()
        good=b'{"query":{"pages":[]}}'
        with mock.patch.object(c,"request",side_effect=[bad]*4+[good]) as req, mock.patch.object(c,"delay") as delay:
            self.assertEqual(c.api(r.WP,action="query"),{"query":{"pages":[]}})
            self.assertTrue(all("maxlag=5" in call.args[0] for call in req.call_args_list))
            self.assertEqual([call.args[0] for call in delay.call_args_list],[15,30,60,120])

    def test_server_retry_after_and_lag_are_lower_bounds(self):
        self.assertEqual(r.retry_delay(0,"95",lag=6),95)
        self.assertEqual(r.retry_delay(0,"7",lag="180"),180)
        self.assertEqual(r.retry_delay(2,"invalid",lag="unknown"),60)
        self.assertEqual(r.retry_after_seconds("nan"),0)
        future=r.dt.datetime.now(r.dt.timezone.utc)+r.dt.timedelta(seconds=180)
        from email.utils import format_datetime
        self.assertGreater(r.retry_after_seconds(format_datetime(future,usegmt=True)),170)

    def test_json_error_respects_response_retry_after(self):
        c=r.Client(1100);c.last_retry_after="95"
        bad=b'{"error":{"code":"maxlag","lag":6}}'
        with mock.patch.object(c,"request",side_effect=[bad,b'{}']), mock.patch.object(c,"delay") as delay:
            self.assertEqual(c.api(r.WD,action="wbgetentities"),{})
            delay.assert_called_once_with(95)

    def test_http_rate_limit_recovers_and_reads_retry_header(self):
        c=r.Client(1100);u=r.WC+"?format=json"
        error=r.urllib.error.HTTPError(u,429,"Too Many Requests",{"Retry-After":"75"},None)
        response=mock.MagicMock();response.__enter__.return_value=response
        response.geturl.return_value=u;response.read.return_value=b'{}';response.headers={"Retry-After":"90"}
        with mock.patch.object(c.opener,"open",side_effect=[error,response]), mock.patch.object(c,"delay") as delay:
            self.assertEqual(c.request(u),b'{}')
            self.assertEqual([call.args[0] for call in delay.call_args_list],[75,.35])
            self.assertEqual(c.last_retry_after,"90")

    def test_persistent_overload_stops_after_bounded_waits(self):
        c=r.Client(1100);bad=b'{"error":{"code":"maxlag"}}'
        with mock.patch.object(c,"request",return_value=bad) as req, mock.patch.object(c,"delay") as delay:
            with self.assertRaisesRegex(r.Deferred,"retry limit reached"):
                c.api(r.WC,action="query")
            self.assertEqual(req.call_count,len(r.RETRY_BACKOFF)+1)
            self.assertEqual([call.args[0] for call in delay.call_args_list],list(r.RETRY_BACKOFF))

    def test_budget_does_not_shorten_server_wait(self):
        c=r.Client(100)
        with mock.patch.object(r.time,"sleep") as sleep:
            with self.assertRaisesRegex(r.Deferred,"time budget"):
                c.retry("API maxlag",r.WP,0,retry_after="300")
            sleep.assert_not_called()


class IdentityTests(unittest.TestCase):
    def test_name_house_and_reading(self):
        e=entity(MEMBER)
        self.assertTrue(r.verify_identity(MEMBER,e))
        self.assertFalse(r.verify_identity(dict(MEMBER,house="参議院"),e))
        self.assertFalse(r.verify_identity(dict(MEMBER,kana="ちがう"),e))
        e["claims"]["P570"]=[claim({"time":"+2020-01-01T00:00:00Z"})]
        self.assertFalse(r.verify_identity(MEMBER,e))

    def test_official_public_and_legal_names(self):
        m=dict(MEMBER,name="架空 太郎[本名 太郎]")
        self.assertIn("架空太郎",r.page_candidates(m))
        self.assertIn("本名太郎",r.page_candidates(m))
        self.assertTrue(r.verify_identity(m,entity(MEMBER)))
        self.assertTrue(r.verify_identity(m,entity(dict(MEMBER,name="本名太郎"))))
        self.assertFalse(r.verify_identity(m,entity(OTHER)))

    def test_disambiguation_and_multiple_identities(self):
        a=entity(MEMBER,"Q10");b=entity(MEMBER,"Q11")
        pages=[wiki_page(MEMBER,"Q10"),wiki_page(MEMBER,"Q11")]
        self.assertEqual(r.choose_candidate(MEMBER,pages,{"Q10":a,"Q11":b})[1],"ambiguous_identity")
        pages[1]["pageprops"]["disambiguation"]=""
        self.assertEqual(r.choose_candidate(MEMBER,pages,{"Q10":a,"Q11":b})[0]["wikidata_id"],"Q10")

    def test_image_must_be_person_property(self):
        e=entity(MEMBER,"Q10")
        e["claims"].pop("P18")
        self.assertEqual(r.choose_candidate(MEMBER,[wiki_page(MEMBER,"Q10")],{"Q10":e})[1],"no_unique_person_image")

    def test_multiple_p18_skips_explicit_group_photo(self):
        e=entity(MEMBER,"Q10")
        e["claims"]["P18"].append(claim("group photo.jpg"))
        candidate,reason=r.choose_candidate(MEMBER,[wiki_page(MEMBER,"Q10")],{"Q10":e})
        self.assertIsNone(reason)
        self.assertEqual(candidate["source_file"],"File:Example portrait.jpg")


class LicenseTests(unittest.TestCase):
    def test_credit_and_sharealike(self):
        lic,reason=r.eligible_license(metadata())
        self.assertIsNone(reason)
        self.assertEqual(lic["author"],"Example author")
        self.assertEqual(lic["license_url"],"https://creativecommons.org/licenses/by-sa/4.0/")

    def test_no_ambiguous_or_restricted_license(self):
        for changes in ({"LicenseShortName":"Fair use"},{"LicenseUrl":"https://example.com/by/4.0/"},
                        {"Artist":"","Attribution":""},{"Restrictions":"personality rights"},
                        {"ImageDescription":"group photo of politicians"}):
            self.assertIsNone(r.eligible_license(metadata(**changes))[0])

    def test_public_domain_must_be_explicit(self):
        self.assertIsNone(r.eligible_license(metadata(LicenseShortName="Public domain",LicenseUrl="",Copyrighted="True"))[0])
        self.assertIsNotNone(r.eligible_license(metadata(LicenseShortName="Public domain",LicenseUrl="",Copyrighted="False"))[0])


class CollectionTests(unittest.TestCase):
    def test_publish_and_reuse_cached_asset(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d);m={};s={};c=FakeClient([MEMBER])
            r.collect_batch(c,[MEMBER],m,s,p,DAY)
            self.assertEqual(s[MEMBER["id"]]["status"],"ready")
            self.assertEqual(c.downloads,1)
            r.validate(p,m)
            self.assertFalse(r.status_due(s[MEMBER["id"]],MEMBER,DAY))
            r.collect_batch(c,[MEMBER],m,s,p,DAY+dt.timedelta(days=90))
            self.assertEqual(c.downloads,1)
            r.checkpoint(p,p/"state.json",m,s,[MEMBER])
            self.assertEqual(json.loads((p/"manifest.json").read_text())["current"]["ready"],1)
            # Definitive restriction on recheck removes the image from the public manifest.
            c.info=metadata(Restrictions="personality rights")
            r.collect_batch(c,[MEMBER],m,s,p,DAY+dt.timedelta(days=180))
            self.assertEqual(m,{})
            r.checkpoint(p,p/"state.json",m,s,[MEMBER])
            self.assertFalse(list((p/"images").glob("*.webp")))

    def test_shared_photo_never_published_for_two_people(self):
        with tempfile.TemporaryDirectory() as d:
            m={};s={};c=FakeClient([MEMBER,OTHER])
            r.collect_batch(c,[MEMBER,OTHER],m,s,Path(d),DAY)
            self.assertEqual(m,{})
            self.assertEqual(c.downloads,0)
            self.assertTrue(all(x["status"]=="shared_multi_person_image" for x in s.values()))

    def test_safe_hosts_and_dimensions(self):
        self.assertFalse(r.allowed_url("https://upload.wikimedia.org.evil.test/wikipedia/commons/x",True))
        self.assertFalse(r.allowed_url("https://commons.wikimedia.org/w/index.php",False))
        b=io.BytesIO();Image.new("RGB",(400,100)).save(b,"JPEG")
        with self.assertRaises(ValueError):r.render_image(b.getvalue())

    def test_missing_or_rejected_thumbnail_uses_other_verified_routes(self):
        original="https://upload.wikimedia.org/wikipedia/commons/a/aa/example.jpg"
        redirect="https://commons.wikimedia.org/wiki/Special:Redirect/file/Example_portrait.jpg?width=330"
        info=metadata();info.update(thumburl="https://example.org/unapproved.jpg",url=original)
        class FallbackClient(FakeClient):
            def __init__(self):
                super().__init__([MEMBER],info);self.urls=[]
            def request(self,url,image=False):
                self.urls.append(url)
                if url==redirect:return None
                return super().request(url,image)
        with tempfile.TemporaryDirectory() as d:
            m={};s={};c=FallbackClient()
            r.collect_batch(c,[MEMBER],m,s,Path(d),DAY)
            self.assertEqual(c.urls,[redirect,original])
            self.assertEqual(s[MEMBER["id"]]["status"],"ready")
        info.pop("thumburl");info.pop("url")
        self.assertEqual(r.download_urls(info,"File:Example portrait.jpg"),[redirect])
        self.assertEqual(r.normalize_upload_url("//upload.wikimedia.org/wikipedia/commons/a/b.jpg"),"https://upload.wikimedia.org/wikipedia/commons/a/b.jpg")
        self.assertIsNone(r.normalize_upload_url("//upload.wikimedia.org.evil.test/wikipedia/commons/a/b.jpg"))
        self.assertTrue(r.allowed_url(redirect,True,allow_file_redirect=True))
        self.assertFalse(r.allowed_url(redirect,True))
        self.assertFalse(r.allowed_url("https://commons.wikimedia.org/wiki/Special:Redirect/file/a.jpg?width=330&target=evil",True,True))

    def test_old_failures_due_once_without_touching_ready(self):
        old={"identity":r.identity(MEMBER),"checked_at":DAY.isoformat(),"retry_after":"2027-01-13"}
        for status in r.RETRY_ON_RULE_CHANGE:
            self.assertTrue(r.status_due(dict(old,status=status),MEMBER,DAY))
            self.assertFalse(r.status_due(dict(old,status=status,rules_version=r.RULES_VERSION),MEMBER,DAY))
        self.assertFalse(r.status_due(dict(old,status="ready"),MEMBER,DAY))


if __name__=="__main__":unittest.main()
