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

    def test_wikidata_search_requires_verified_identity_and_rejects_ambiguity(self):
        class SearchClient:
            def api(self,endpoint,**params):
                if params["action"]=="wbsearchentities":return {"search":[{"id":"Q10"},{"id":"Q11"}]}
                return {"entities":{"Q10":entity(MEMBER,"Q10"),"Q11":entity(OTHER,"Q11")}}
        pages=[];entities={}
        r.search_verified_people(SearchClient(),MEMBER,pages,entities)
        self.assertEqual(r.choose_candidate(MEMBER,pages,entities)[0]["wikidata_id"],"Q10")
        self.assertEqual(len(pages),1)
        class AmbiguousClient(SearchClient):
            def api(self,endpoint,**params):
                if params["action"]=="wbgetentities":return {"entities":{"Q10":entity(MEMBER,"Q10"),"Q11":entity(MEMBER,"Q11")}}
                return super().api(endpoint,**params)
        pages=[];entities={}
        r.search_verified_people(AmbiguousClient(),MEMBER,pages,entities)
        self.assertEqual(r.choose_candidate(MEMBER,pages,entities)[1],"ambiguous_identity")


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

    def test_cc0_localized_deed_is_canonicalized(self):
        for suffix in ("", "deed.en", "deed.ja", "legalcode"):
            url="http://creativecommons.org/publicdomain/zero/1.0/"+suffix
            lic,reason=r.eligible_license(metadata(LicenseShortName="CC0",LicenseUrl=url))
            self.assertIsNone(reason)
            self.assertEqual(lic["license_url"],"https://creativecommons.org/publicdomain/zero/1.0/")
        for url in ("https://example.com/publicdomain/zero/1.0/deed.en",
                    "https://creativecommons.org.evil.test/publicdomain/zero/1.0/deed.en",
                    "https://example.com@creativecommons.org/publicdomain/zero/1.0/deed.en",
                    "https://creativecommons.org/publicdomain/zero/1.0/unknown",
                    "https://creativecommons.org/publicdomain/zero/1.0/deed.en?redirect=evil",
                    "ftp://creativecommons.org/publicdomain/zero/1.0/deed.en"):
            self.assertEqual(r.eligible_license(metadata(LicenseShortName="CC0",LicenseUrl=url))[1],"cc0_url_not_verified")

    def test_ported_cc_license_localized_deed(self):
        lic,reason=r.eligible_license(metadata(LicenseShortName="CC BY-SA 3.0 pl",LicenseUrl="https://creativecommons.org/licenses/by-sa/3.0/pl/deed.en"))
        self.assertIsNone(reason)
        self.assertEqual(lic["license_url"],"https://creativecommons.org/licenses/by-sa/3.0/pl/")
        self.assertIsNone(r.eligible_license(metadata(LicenseShortName="CC BY-SA 3.0 pl",LicenseUrl="https://creativecommons.org/licenses/by-sa/3.0/de/deed.en"))[0])

    def test_personality_warning_is_separate_review_not_permission(self):
        self.assertEqual(r.eligible_license(metadata(Restrictions="personality rights")),(None,"personality_rights_review"))
        self.assertEqual(r.eligible_license(metadata(Restrictions="personality rights; other restrictions")),(None,"restrictions_or_group_photo"))
        self.assertEqual(r.eligible_license(metadata(Restrictions="personality rights",ImageDescription="group photo")),(None,"restrictions_or_group_photo"))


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
        self.assertTrue(r.allowed_url("https://thumb.wikimedia.org/wikipedia/commons/thumb/a/aa/example.jpg/330px-example.jpg",True))
        self.assertFalse(r.allowed_url("https://thumb.wikimedia.org.evil.test/wikipedia/commons/thumb/a.jpg",True))
        self.assertFalse(r.allowed_url("https://thumb.wikimedia.org/wikipedia/en/thumb/a.jpg",True))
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


class CandidateDiscoveryTests(unittest.TestCase):
    Q="Q100"
    NAME="File:架空太郎 2025.jpg"

    def test_structured_depicts_rejects_other_subjects_and_unknown(self):
        media={"statements":{"P180":[claim({"id":self.Q})]}}
        self.assertEqual(r.depictions(media),({self.Q},False))
        media["statements"]["P180"].append(claim({"id":"Q101"}))
        self.assertEqual(r.depictions(media),({self.Q,"Q101"},False))
        media["statements"]["P180"].append({"rank":"normal","mainsnak":{"snaktype":"somevalue"}})
        self.assertTrue(r.depictions(media)[1])

    def test_strict_portrait_name_not_arbitrary_substring(self):
        self.assertTrue(r.portrait_title_match(self.NAME,["架空太郎"]))
        self.assertTrue(r.portrait_title_match("File:Taro Kaku official portrait 2025.jpg",["Taro Kaku"]))
        self.assertFalse(r.portrait_title_match("File:架空太郎と架空次郎.jpg",["架空太郎"]))
        self.assertFalse(r.portrait_title_match("File:Taro Kaku and Jiro Kaku.jpg",["Taro Kaku"]))
        self.assertTrue(r.portrait_title_match("File:Official portrait of Taro Kaku 2026.jpg",["Taro Kaku"]))
        self.assertTrue(r.portrait_title_match("File:Taro Kaku, Parliamentary Vice-Minister for Foreign Affairs 2026.jpg",["Taro Kaku"]))
        self.assertFalse(r.portrait_title_match("File:Taro Kaku, Parliamentary Vice-Minister for Foreign Affairs with Jiro Kaku.jpg",["Taro Kaku"]))

    def test_qualified_routes_and_no_unverified_name_only(self):
        info=metadata();info.update(width=240,height=300)
        page={"title":self.NAME,"pageid":123}
        media={"statements":{"P180":[claim({"id":self.Q})]}}
        self.assertEqual(r.fallback_rank(page,info,media,self.Q,["架空太郎"],{"depicts_search"},[])[0][1],"commons_depicts")
        self.assertIsNone(r.fallback_rank(page,info,{},self.Q,["架空太郎"],{"name_search"},[])[0])
        self.assertEqual(r.fallback_rank(page,info,{},self.Q,["架空太郎"],{"wikipedia_lead"},[])[0][1],"wikipedia_lead_verified_title")
        self.assertEqual(r.fallback_rank(page,info,{},self.Q,["架空太郎"],{"person_category"},[])[0][1],"commons_person_category")
        page["categories"]=[{"title":"Category:Kaku Taro"}]
        self.assertEqual(r.fallback_rank(page,info,{},self.Q,["架空太郎"],{"name_search"},["Category:Kaku Taro"])[0][1],"commons_person_category")
        media["statements"]["P180"].append(claim({"id":"Q101"}))
        self.assertIsNone(r.fallback_rank(page,info,media,self.Q,["架空太郎"],{"wikidata_p18"},[])[0])
        bad=metadata(Restrictions="personality rights");bad.update(width=240,height=300)
        self.assertIsNone(r.fallback_rank(page,bad,{},self.Q,["架空太郎"],{"wikipedia_lead"},[])[0])

    def test_discover_no_p18_from_structured_search_and_publish(self):
        base=self
        class SearchClient(FakeClient):
            def __init__(self):super().__init__([MEMBER]);self.calls=[]
            def api(self,endpoint,**params):
                self.calls.append((endpoint,params))
                if endpoint==r.WP:
                    p=wiki_page(MEMBER,base.Q);p.pop("pageimage");return {"query":{"pages":[p]}}
                if endpoint==r.WD:
                    e=entity(MEMBER,base.Q);e["claims"].pop("P18")
                    return {"entities":{base.Q:e}}
                if endpoint==r.WC:
                    if params.get("list")=="search":
                        return {"query":{"search":[{"title":base.NAME,"pageid":123}] if params["srsearch"]=="haswbstatement:P180="+base.Q else []}}
                    if params.get("action")=="wbgetentities":
                        return {"entities":{"M123":{"statements":{"P180":[claim({"id":base.Q})]}}}}
                    info=metadata();info.update(width=240,height=300)
                    return {"query":{"pages":[{"title":base.NAME,"pageid":123,"imageinfo":[info]}]}}
                raise AssertionError(endpoint)
        with tempfile.TemporaryDirectory() as d:
            c=SearchClient();manifest={};state={}
            r.collect_batch(c,[MEMBER],manifest,state,Path(d),DAY,preserve_existing=True)
            self.assertEqual(state[MEMBER["id"]]["status"],"ready")
            self.assertEqual(manifest[MEMBER["id"]]["candidate_method"],"commons_depicts")
            self.assertEqual(state[MEMBER["id"]]["candidate_search"]["checked"],1)
            self.assertEqual(c.downloads,1)
            r.validate(Path(d),manifest)

    def test_name_search_without_subject_corroboration_is_review_only(self):
        base=self
        class NameClient:
            def api(self,endpoint,**params):
                if params.get("list")=="search":
                    hits=[{"title":base.NAME}] if params["srsearch"].startswith("intitle:") else []
                    return {"query":{"search":hits}}
                if params.get("action")=="wbgetentities":return {"entities":{}}
                info=metadata();info.update(width=240,height=300)
                return {"query":{"pages":[{"title":base.NAME,"pageid":123,"imageinfo":[info]}]}}
        e=entity(MEMBER,self.Q);e["claims"].pop("P18")
        p=wiki_page(MEMBER,self.Q);p.pop("pageimage")
        cand,stats=r.discover_candidate(NameClient(),MEMBER,[p],self.Q,e)
        self.assertIsNone(cand)
        self.assertEqual(stats["rejected"]["insufficient_individual_evidence"],1)

    def test_rejected_primary_p18_uses_independently_verified_alternative(self):
        base=self
        primary="File:Example portrait.jpg"
        class AlternateClient(FakeClient):
            def api(self,endpoint,**params):
                if endpoint!=r.WC:return super().api(endpoint,**params)
                if params.get("list")=="search":return {"query":{"search":[{"title":base.NAME}]}}
                if params.get("action")=="wbgetentities":return {"entities":{"M555":{"statements":{"P180":[claim({"id":base.Q})]}}}}
                images=[]
                for title in params["titles"].split("|"):
                    info=metadata(Restrictions="personality rights") if title==primary else metadata()
                    info.update(width=240,height=300)
                    images.append({"title":title,"pageid":555,"imageinfo":[info]})
                return {"query":{"pages":images}}
        with tempfile.TemporaryDirectory() as d:
            c=AlternateClient([MEMBER]);manifest={};state={}
            r.collect_batch(c,[MEMBER],manifest,state,Path(d),DAY,preserve_existing=True)
            self.assertEqual(manifest[MEMBER["id"]]["source_file"],base.NAME)
            self.assertEqual(state[MEMBER["id"]]["status"],"ready")
            self.assertEqual(c.downloads,1)
            r.validate(Path(d),manifest)

    def test_alternate_explicit_p18_after_ambiguous_lead(self):
        base=self
        class MultiClient:
            def api(self,endpoint,**params):
                if params.get("action")=="wbgetentities":return {"entities":{}}
                info=metadata();info.update(width=240,height=300)
                titles=params["titles"].split("|")
                return {"query":{"pages":[{"title":t,"pageid":i+1,"imageinfo":[info]} for i,t in enumerate(titles)]}}
        e=entity(MEMBER,self.Q,image=self.NAME.removeprefix("File:"))
        e["claims"]["P18"].append(claim("Another image.jpg"))
        p=wiki_page(MEMBER,self.Q);p.pop("pageimage")
        self.assertEqual(r.choose_candidate(MEMBER,[p],{self.Q:e})[1],"no_unique_person_image")
        cand,_=r.discover_candidate(MultiClient(),MEMBER,[p],self.Q,e)
        self.assertEqual(cand["source_file"],self.NAME)
        self.assertEqual(cand["candidate_method"],"alternate_wikidata_p18")

    def test_v4_retries_affected_statuses_only_once(self):
        old={"identity":r.identity(MEMBER),"checked_at":DAY.isoformat(),"retry_after":"2027-01-13","rules_version":3}
        for status in r.RETRY_ON_RULE_CHANGE:
            self.assertTrue(r.status_due(dict(old,status=status),MEMBER,DAY))
            self.assertFalse(r.status_due(dict(old,status=status,rules_version=4),MEMBER,DAY))
        for status in ("ready","shared_multi_person_image","personality_rights_review"):
            self.assertFalse(r.status_due(dict(old,status=status),MEMBER,DAY))

    def test_targeted_conflict_does_not_remove_existing_ready_portrait(self):
        c=FakeClient([MEMBER])
        ready={"wikidata_id":"Q999","source_file":"File:Example portrait.jpg","local_path":"images/"+("a"*64)+".webp"}
        manifest={OTHER["id"]:ready.copy()}
        state={OTHER["id"]:{"status":"ready","source_file":ready["source_file"],"wikidata_id":ready["wikidata_id"]}}
        with tempfile.TemporaryDirectory() as d:
            r.collect_batch(c,[MEMBER],manifest,state,Path(d),DAY,preserve_existing=True)
        self.assertEqual(manifest[OTHER["id"]],ready)
        self.assertEqual(state[OTHER["id"]]["status"],"ready")
        self.assertEqual(state[MEMBER["id"]]["status"],"shared_multi_person_image")
        self.assertEqual(c.downloads,0)


if __name__=="__main__":unittest.main()
