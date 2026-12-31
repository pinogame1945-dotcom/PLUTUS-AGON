"""Build a unified editorial discovery page from verified archived candidates."""
from pathlib import Path
import argparse, hashlib, html, json, re, os
from urllib.parse import quote, urlparse
def read(p):return json.loads(p.read_text(encoding="utf-8"))
def e(s):return html.escape(str(s),quote=True)
TAGS=["漫画・アニメ","芸能・文化","スポーツ","暮らし・娯楽","意外な議論","先見・技術"]
def main(root,source,evidence):
    items=read(source)
    idx=read(root/"data/index.json"); annual={x["year"]:x for x in idx["annual"]}
    scanned={y:read(evidence/f"{y}.json") for y in range(1947,1957)}
    assert all(d["records"]==annual[y]["speech_records"] and d["meetings"]==annual[y]["meetings"] and d["raw_artifact_id"]==annual[y]["source_snapshot"]["raw_artifact_id"] for y,d in scanned.items())
    assert len(items)>=12 and len({x["id"] for x in items})==len(items)
    assert all(re.fullmatch(r"[a-z0-9-]+",x["id"]) and set(x["tags"])<=set(TAGS) and x["tags"] for x in items)
    rows=[]
    for x in sorted(items,key=lambda z:(z["date"],z["id"])):
        y=int(x["date"][:4]);assert y in scanned
        d=scanned[y];r=d["results"].get(x["term"]);assert r and r["mentions"]>0,(y,x["term"])
        assert x["sources"] and x["body"] and x["title"]
        # Verify the author-selected archived speech ID and exact original metadata.
        match=[a for a in r["examples"] if a["speech_id"]==x["speech_id"]]
        assert len(match)==1,(x["id"],x["speech_id"])
        rec=match[0];assert rec["date"]==x["date"] and rec["speaker"]==x["speaker"]
        assert urlparse(rec["url"]).netloc=="kokkai.ndl.go.jp" and urlparse(rec["url"]).scheme=="https"
        ref=f'<a class="original" href="{e(rec["url"])}" target="_blank" rel="noopener">会議録原典 ›</a>'
        # Other verified original/background links are optional and clearly labelled.
        extra=[]
        for s in x.get("extra_sources",[]):
            u=urlparse(s["url"]);assert u.scheme=="https" and u.netloc and not u.username
            extra.append(f'<a href="{e(s["url"])}" target="_blank" rel="noopener">{e(s["label"])} ›</a>')
        tag_html="".join(f'<span class="found-tag">{e(t)}</span>' for t in x["tags"])
        detail=f'{e(rec["house"])}・{e(rec["meeting"])}　{e(rec["speaker"])}'
        desc=f'{e(x["term"])}：{r["speeches"]:,}発言（延べ{r["mentions"]:,}回）'
        word=quote(x["term"],safe="")
        # An exact literal hit is separate from the existing v6 noun counts.
        key=hashlib.sha256(x["term"].encode()).hexdigest()[:2]
        series=dict(read(root/"data/series"/f"{key}.json"))
        stat=next((n for yr,n in series.get(x["term"],[]) if yr==y),None)
        hist=f'<a href="../?year={y}&amp;word={word}">語の推移 ›</a>' if stat is not None else ""
        note=f'<p class="found-note">{e(x["perspective"])}</p>' if x.get("perspective") else ""
        sources=f'<div class="found-links">{ref}{"".join(extra)}{hist}<a href="#{e(x["id"])}" aria-label="この項目へのリンク">#</a></div>'
        rows.append(f'<article class="found-item" id="{e(x["id"])}" data-year="{y}" data-tags="{e("|".join(x["tags"]))}"><div class="found-meta"><time datetime="{e(x["date"])}">{e(x["date"].replace("-","."))}</time>{tag_html}</div><h2>{e(x["title"])}</h2><p class="found-speaker">{detail}</p><p class="found-body">{e(x["body"])}</p>{note}<p class="found-count">{desc}</p>{sources}</article>')
    years=sorted({int(x["date"][:4]) for x in items})
    year_opts="".join(f'<option value="{y}">{y}年</option>' for y in years)
    tags="".join(f'<button type="button" class="tag-filter" data-tag="{e(t)}" aria-pressed="false">{e(t)}</button>' for t in TAGS)
    raw_count=sum(d["records"] for d in scanned.values())
    total_terms=scanned[1947]["terms"]
    html_text=f'''<!doctype html><html lang="ja"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><meta name="robots" content="noindex,nofollow"><meta name="theme-color" content="#202124"><title>国会発掘録 | PLUTUS</title><meta name="description" content="国会会議録から暮らし、文化、スポーツ、意外な議論と未来への視点を発掘する。"><link rel="stylesheet" href="../style.css?v=6e2"><link rel="stylesheet" href="discovery.css?v=1"><script defer src="discovery.js?v=1"></script></head>
<body><header class="mast"><div class="head inner"><a class="brand" href="../">PLUTUS <span>国会</span></a><a class="back" href="../../">議員活動ランキング</a></div></header><nav class="explore-nav" aria-label="国会トレンドを探索"><div class="inner explore-tabs"><a href="../">年別</a><a href="../timeline.html">歴史年表</a><a href="../themes.html">テーマ別</a><a href="../compare.html">ワード比較</a><a href="../stories/">年別解説</a><a aria-current="page" href="./">国会発掘録</a></div></nav>
<main class="inner discovery"><header class="found-head"><h1>国会発掘録</h1><p class="subtitle">思いがけない発言から、その時代の日本を知る。</p><p class="found-period">1947–1956年 <span>·</span> {len(items)}件</p></header>
<div class="found-controls"><div class="found-lookup"><label for="found-search" class="sr">発言を検索</label><input type="search" id="found-search" placeholder="キーワード・人物を検索"><button id="found-random" type="button">ランダム</button></div><div class="found-filters" role="group" aria-label="カテゴリ"><button type="button" class="tag-filter" data-tag="" aria-pressed="true">すべて</button>{tags}</div><div class="found-sort"><label>年 <select id="found-year"><option value="">すべて</option>{year_opts}</select></label><label>並び順 <select id="found-sort"><option value="asc">古い順</option><option value="desc">新しい順</option></select></label><span id="found-status" role="status">{len(items)}件</span></div></div>
<div id="found-list">{"".join(rows)}</div><p id="found-empty" hidden>一致する発言がありません。</p>
<section class="found-method"><h2>収録・集計について</h2><p>対象は1947〜1956年。保存済み会議録の{raw_count:,}発言レコードを照合し、{total_terms}種類の候補文字列を検索したうえで、原文から編集部が選んだ{len(items)}件を収録しています。網羅的な発言ランキングではありません。</p><p>件数は、その年の発言本文に対するNFKC正規化後の文字列一致（部分一致、異なる語間の重複あり）。会議録情報・見出しは除いています。既存の形態素解析v6の回数とは定義が異なります。掲載内容は当時の発言の紹介であり、当時の主張の真偽や政策との因果を確定するものではありません。</p><p>編集確認版。今後、年代を広げて随時追加します。</p></section></main><footer class="inner footer">運営：<a href="https://plutus-jp.com/">PLUTUS</a>　出典：<a href="https://kokkai.ndl.go.jp/">国会会議録検索システム</a></footer></body></html>'''
    dest=root/"discovery";dest.mkdir(exist_ok=True);(dest/"index.html").write_text(html_text,encoding="utf-8")
    # Add one navigation destination to all existing pages without rewriting other content.
    for p in root.rglob("*.html"):
        if p==dest/"index.html":continue
        data=p.read_text(encoding="utf-8")
        if 'class="inner explore-tabs"' not in data: continue
        nav=re.search(r'(<nav class="explore-nav".*?<div class="inner explore-tabs">)(.*?)(</div></nav>)',data,re.S)
        assert nav and "国会発掘録" not in nav[2],p
        rel=os.path.relpath(dest,p.parent).replace(os.sep,"/")+"/"
        data=data[:nav.start(3)]+f'<a href="{e(rel)}">国会発掘録</a>'+data[nav.start(3):]
        p.write_text(data,encoding="utf-8")
    print("DISCOVERY_BUILD_OK",len(items),raw_count,total_terms)
if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("--site",type=Path,required=True);p.add_argument("--source",type=Path,required=True);p.add_argument("--evidence",type=Path,required=True);a=p.parse_args();main(a.site,a.source,a.evidence)
