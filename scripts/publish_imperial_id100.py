#!/usr/bin/env python3
"""Publish verified ID-1.0.0 static data; no raw fetch or tokenization."""
import argparse, collections, functools, hashlib, html, json, re, shutil
from pathlib import Path
from urllib.parse import quote, urlparse

REV = "ID-1.0.0"
NORMALIZATION = "ID-0.21.0"
KINDS = ("distinctive", "frequent", "rising_yoy", "rising_5y", "newly_retained", "concentrated")
YEARS = list(range(1890, 1948))
def read(p): return json.loads(p.read_text(encoding="utf-8"))
def write(p, data):
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(data, ensure_ascii=False, separators=(",", ":")) + "\n", encoding="utf-8")
def esc(v): return html.escape(str(v), quote=True)
def shard(v): return hashlib.sha256(v.encode()).hexdigest()[:2]
def link(y,w): return f'../?year={y}&amp;word={quote(w,safe="")}'
def number(n): return f"{n:,}"

def build(release, source, site):
    final = release / "id100-history"
    manifest = read(release / "release-audit/manifest.json")
    ix = read(final / "index.json")
    assert ix["analysis_revision"] == REV and ix["normalization_revision"] == NORMALIZATION
    assert manifest["version"] == REV and manifest["word_year_rows"] == 718449
    assert manifest["top100_slots_unchanged"] == 5800 and manifest["top200_slots"] == 11600
    annual = {a["year"]:a for a in ix["annual"]}
    assert list(annual)==YEARS
    data = site / "data"
    # Replace all public derived indexes; do not leave any retired shards.
    for d in ("series","catalog","years"):
        shutil.rmtree(data/d, ignore_errors=True)
        (data/d).mkdir(parents=True)
    series = {}
    catalog = collections.defaultdict(list)
    for key in ix["series_shards"]:
        rows = read(final/"series"/f"{key}.json")
        assert all(shard(w)==key and w not in series for w,_ in rows)
        for w, counts in rows:
            assert w and counts and len(dict(counts))==len(counts)
            series[w] = dict(counts)
            catalog[shard(w[0])].append(w)
        shutil.copyfile(final/"series"/f"{key}.json", data/"series"/f"{key}.json")
    assert len(series)==76671==ix["unique_retained_words"]
    assert sum(map(len, series.values()))==718449
    for k,words in catalog.items(): write(data/"catalog"/f"{k}.json", sorted(words))
    ix["catalog_shards"] = sorted(catalog)
    ix["preview_evidence"] = "Representative source links from the same-year ID-0.21.0 annual word ID; only ranking/preselected topic words."
    write(data/"index.json", ix)

    @functools.lru_cache(maxsize=58)
    def public(year): return source/f"imperial-diet-id-0.21.0-year-{year}"/"public"
    @functools.lru_cache(maxsize=58)
    def words(year): return read(public(year)/"words/index.json")
    @functools.lru_cache(maxsize=58)
    def meta(year): return read(public(year)/"index.json")
    @functools.lru_cache(maxsize=120)
    def detail(year, n): return read(public(year)/"words"/f"{n:04}.json")
    def evidence(year, wid):
        m=meta(year)
        assert m["word_detail_fields"][-1]=="sources"
        assert m["source_fields"]==["speechID","date","speaker","url_override"]
        size=m["word_shard"]
        block=detail(year,wid//size)
        result=[]
        for sid,count in block["rows"][wid%size][-1]:
            speech, date, speaker, override=block["sources"][sid]
            assert date.startswith(str(year)) and count>0
            if override: url=override
            else:
                meeting, offset=speech.rsplit("_",1)
                url=f"https://teikokugikai-i.ndl.go.jp/txt/{meeting}/{int(offset)}"
            u=urlparse(url)
            assert u.scheme=="https" and u.hostname=="teikokugikai-i.ndl.go.jp", url
            result.append({"date":date,"speaker":speaker or "発言者不明","count":count,"url":url})
        return result
    # Verify entire search corpus against all 58 independent annual indexes.
    reverse = {}
    for y in YEARS:
        m=meta(y); a=annual[y]; rows=words(y)
        assert m["analysis_revision"]==NORMALIZATION and m["tokens"]==a["tokens"]
        assert m["word_index_fields"][:4]==["word","count","speech_count","meeting_count"]
        assert len(rows)==a["word_count"]
        ids={}
        for i, row in enumerate(rows):
            w,c,_,mc,*_=row
            assert w not in ids and series[w][y]==c
            ids[w]=i
        reverse[y]=ids
    assert sum(map(len,reverse.values()))==718449
    audit={"analysis_revision":REV,"normalization_revision":NORMALIZATION,"years":58,
           "series_rows":718449,"retained_words":len(series),"speech_records":sum(a["speech_records"] for a in annual.values()),
           "meetings":sum(a["meetings"] for a in annual.values()),"rank_rows":0,"feature_top100_slots":0,"feature_top200_slots":0,
           "evidence_words":0,"evidence_links":0,"samples":{},"source_release_run":53254584542,
           "source_artifact":18447644746,"source_annual_artifact":18448097940}
    timeline=[]; stories=[]; year_data={}
    for y in YEARS:
        r=read(final/"years"/f"{y}.json"); assert r["year"]==y
        selected={}
        for kind in KINDS:
            rows=r[kind]; assert len(rows)<=200 and len({i["word"] for i in rows})==len(rows)
            audit["rank_rows"]+=len(rows)
            for x in rows:
                w, wid=x["word"],x["word_id"]
                assert reverse[y][w]==wid
                row=words(y)[wid]
                assert (row[0],row[1],row[3])==(w,x["count"],x["meeting_count"])
                assert w not in ix["ranking_excluded_labels"] and w not in ix["ranking_excluded_by_year"].get(str(y),[])
                assert abs(x["per_10000"]-x["count"]/annual[y]["tokens"]*10000)<1.1e-6
                if wid not in selected: selected[wid]=evidence(y,wid)
        assert len(r["distinctive"])==200
        audit["feature_top100_slots"]+=len(r["distinctive"][:100])
        audit["feature_top200_slots"]+=len(r["distinctive"])
        r["evidence"]={str(wid):ls for wid,ls in selected.items()}
        assert all(ls for ls in selected.values()), (y, [k for k,v in selected.items() if not v])
        audit["evidence_words"]+=len(selected);audit["evidence_links"]+=sum(map(len,selected.values()))
        write(data/"years"/f"{y}.json",r)
        year_data[y]=r
        a=annual[y]
        timeline.append({"year":y,"speech_records":a["speech_records"],"partial":a["partial_calendar_year"],"coverage":a["coverage"],"distinctive":r["distinctive"][:5]})
        tops=[x["word"] for x in r["distinctive"][:5]]
        stories.append({"year":y,"title":f"{y}年　"+"、".join(tops[:3]),"summary":"特徴語上位："+"・".join(tops)})
        if y in (1890,1905,1915,1925,1927,1933,1942,1945,1947):
            audit["samples"][str(y)]={k:[r["word"] for r in r[k][:8]] for k in KINDS}
    write(data/"timeline.json", timeline)
    write(data/"explanations/index.json",stories)

    def source_html(ls):
        if not ls: return ""
        return '<details><summary>代表発言候補</summary><ul class="evidence">'+"".join(
            f'<li><a target="_blank" rel="noopener" href="{esc(s["url"])}">{esc(s["date"])}　{esc(s["speaker"])}</a><span>発言内 {number(s["count"])}回</span></li>' for s in ls
        )+"</ul></details>"
    # Existing stories are data previews, not historical narrative. Refresh their
    # numeric cards and titles, preserving all 58 URLs and site navigation.
    template=(site/"stories/1890.html").read_text(encoding="utf-8")
    before,rest=template.split('<main class="inner imperial-content">',1)
    _,after=rest.split("</main>",1)
    before=re.sub(r"<title>.*?</title>","<title>{TITLE} | PLUTUS 帝国議会</title>",before,flags=re.S)
    for s in stories:
        y=s["year"];a=annual[y];r=year_data[y]
        c=a["coverage"]
        body=[f'<h1>{esc(s["title"])}</h1><p class="subtitle">{esc(s["summary"])}</p>',
              f'<p class="imperial-meta">{number(a["speech_records"])}発言・{number(a["meetings"])}会議・収録{c["active_months"]}か月（{c["first_month"]}〜{c["last_month"]}、最多月 {c["peak_month"]} {c["peak_share"]:.0%}）</p>',
              '<p>確定版の特徴語と代表発言。歴史的背景・争点の年別解説は準備中です。</p>']
        if a["partial_calendar_year"] or c["peak_share"]>=.5: body.append('<p class="imperial-meta">収録期間・会期の偏りがあるため、年間全体の社会情勢を代表する値ではありません。</p>')
        for rank,x in enumerate(r["distinctive"][:5],1):
            body.append(f'<section class="imperial-card"><h2>{rank}位　<a href="{link(y,x["word"])}">{esc(x["word"])}</a></h2><p>{number(x["count"])}回・{number(x["meeting_count"])}会議・名詞1万語当たり {x["per_10000"]:.3f}・他の収録年の {x["lift"]:.2f}倍</p>{source_html(r["evidence"][str(x["word_id"])])}</section>')
        body.append(f'<div class="imperial-navigation"><a href="../?year={y}">この年のランキング ›</a>')
        if y>YEARS[0]:body.append(f'<a href="{y-1}.html">‹ {y-1}年</a>')
        if y<YEARS[-1]:body.append(f'<a href="{y+1}.html">{y+1}年 ›</a>')
        body.append('<a href="./">解説一覧</a></div>')
        (site/"stories"/f"{y}.html").write_text(before.replace("{TITLE}",esc(s["title"]))+'<main class="inner imperial-content">'+"".join(body)+"</main>"+after,encoding="utf-8")
    p=site/"stories/index.html"
    s=p.read_text(encoding="utf-8")
    before,rest=s.split('<div class="imperial-grid">',1)
    _,after=rest.split("</div>",1)
    s=before.replace("特徴語と原典で読む1890〜1947年","1890〜1947年の特徴語と代表発言（編集解説は準備中）")+'<div class="imperial-grid">'+''.join(f'<a class="imperial-tile" href="{s["year"]}.html"><strong>{esc(s["title"])}</strong><small>{esc(s["summary"])}</small></a>' for s in stories)+"</div>"+after
    p.write_text(s,encoding="utf-8")

    # Keep the existing topic choices, update the actual peak-year metrics and sources.
    topic_words=set(); missing=set()
    def update_card(match):
        card=match.group(0)
        m=re.search(r'<h2><a[^>]*>(.*?)</a></h2>',card,re.S)
        assert m, card[:200]
        w=html.unescape(m[1]); topic_words.add(w)
        if w not in series:
            missing.add(w)
            return f'<section class="imperial-card"><h2>{esc(w)}</h2><p>確定版の検索索引では未収録。</p></section>'
        y,c=max(series[w].items(),key=lambda yc:(yc[1]/annual[yc[0]]["tokens"],-yc[0]))
        wid=reverse[y][w]; row=words(y)[wid]; rate=c/annual[y]["tokens"]*10000
        return f'<section class="imperial-card"><h2><a href="{link(y,w)}">{esc(w)}</a></h2><p>収録期間中の出現率最高：{y}年・{number(c)}回・{number(row[3])}会議・名詞1万語当たり {rate:.3f}</p>{source_html(evidence(y,wid))}</section>'
    for sub in ("themes","debates","discovery"):
        for p in (site/sub).glob("*.html"):
            s=p.read_text(encoding="utf-8")
            s=re.sub(r'<section class="imperial-card">.*?</section>',update_card,s,flags=re.S)
            p.write_text(s,encoding="utf-8")
    audit["overview_topic_words"]=len(topic_words);audit["overview_missing_words"]=sorted(missing)
    audit["release_manifest"]=manifest
    write(data/"audit.json",audit)
    for p in site.rglob("*.html"):
        s=p.read_text(encoding="utf-8")
        s=s.replace("ID-0.12.0",REV)
        s=s.replace("ID-1.0.0の固定集計です。","ID-1.0.0（正規化 ID-0.21.0）の確定集計です。特徴語・頻出語などは最大200位まで表示します。")
        s=s.replace("history.js?v=6e1","history.js?v=id100").replace("explorer.js?v=6e1","explorer.js?v=id100")
        assert 'name="robots" content="noindex,nofollow"' in s,p
        p.write_text(s,encoding="utf-8")
    for name in ("history.js","explorer.js"):
        p=site/name
        s=p.read_text(encoding="utf-8")
        # Cache-bust across the data revision.
        s=s.replace('fetch("data/"+path)','fetch("data/"+path+"?v=id100")')
        if name=="history.js":
            s=s.replace('+"語";', '+"語 · ID-1.0.0";',1)
            s=s.replace('収録済みワードが見つかりませんでした','収録済みワードが見つかりませんでした')
        p.write_text(s,encoding="utf-8")
    assert audit["feature_top100_slots"]==5800 and audit["feature_top200_slots"]==11600
    print(json.dumps({k:v for k,v in audit.items() if k not in ("samples","release_manifest")},ensure_ascii=False))
if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("--release",type=Path,required=True)
    p.add_argument("--annual",type=Path,required=True)
    p.add_argument("--site",type=Path,required=True)
    a=p.parse_args()
    build(a.release,a.annual,a.site)
