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
    scanned={}
    for y in range(2017,2027):
        shards=[read(evidence/f"{y}-{i}.json") for i in range(8)]
        merged={k:v for k,v in shards[0].items() if k!='results'}
        assert all({k:v for k,v in d.items() if k!='results'}==merged for d in shards)
        results={}
        for d in shards:
            assert results.keys().isdisjoint(d['results'])
            results.update(d['results'])
        scanned[y]={**merged,'results':results}
    assert all(d["records"]==annual[y]["speech_records"] and d["meetings"]==annual[y]["meetings"] and d["raw_artifact_id"]==annual[y]["source_snapshot"]["raw_artifact_id"] for y,d in scanned.items())
    assert len(items)>=15 and len({x["id"] for x in items})==len(items)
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
    total_terms=scanned[2017]["terms"]
    # Extend the exact deployed first two decades page rather than regenerate or alter earlier articles.
    dest=root/"discovery"
    original=(dest/"index.html").read_text(encoding="utf-8")
    html_text=original
    def replace_once(old,new):
        nonlocal html_text
        assert html_text.count(old)==1,old
        html_text=html_text.replace(old,new,1)
    n0=len(re.findall(r'<article class="found-item"', original));assert n0==573
    assert years and years==list(range(2017,2027))
    assert not any(f'id="{x["id"]}"' in original for x in items)
    replace_once('1947–2016年 <span>·</span> 573件',f'1947–2026年 <span>·</span> {n0+len(items)}件')
    replace_once('<option value="2016">2016年</option></select>',f'<option value="2016">2016年</option>{year_opts}</select>')
    replace_once('role="status">573件</span>',f'role="status">{n0+len(items)}件</span>')
    replace_once('</div><p id="found-empty"',f'{"".join(rows)}</div><p id="found-empty"')
    replace_once('対象は1947〜2016年。保存済み会議録の計10,096,764発言レコードを照合しました。1947〜1956年は156種類の候補文字列から32件、1957〜1966年は348種類から46件、1967〜1976年は611種類から60件、1977〜1986年は986種類から82件、1987〜1996年は1583種類から100件を原文に基づき選び、1997〜2006年は2505種類から135件を原文に基づき選び、2007〜2016年は4153種類から118件を原文に基づき選び、計573件を収録しています。',f'対象は1947〜2026年（2026年は12月30日までの収録分）。保存済み会議録の計{10096764+raw_count:,}発言レコードを照合しました。1947〜1956年は156種類の候補文字列から32件、1957〜1966年は348種類から46件、1967〜1976年は611種類から60件、1977〜1986年は986種類から82件、1987〜1996年は1583種類から100件を原文に基づき選び、1997〜2006年は2505種類から135件を原文に基づき選び、2007〜2016年は4153種類から118件を原文に基づき選び、2017〜2026年は{total_terms}種類から{len(items)}件を原文に基づき選び、計{n0+len(items)}件を収録しています。')
    # Published prose: direct style, natural attribution and no boilerplate disclaimers.
    assert not any(re.search(r"ではない|わけでは|ただし|という意味では|事実認定",x["body"]) for x in items)

    # The complete original 573 article bodies must remain byte-for-byte identical.
    before=re.findall(r'<article class="found-item".*?</article>',original,re.S)
    after=re.findall(r'<article class="found-item".*?</article>',html_text,re.S)
    assert len(after)==n0+len(items) and before==after[:n0]
    (dest/"index.html").write_text(html_text,encoding="utf-8")
    print("DISCOVERY_BUILD_OK",len(items),raw_count,total_terms)
if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("--site",type=Path,required=True);p.add_argument("--source",type=Path,required=True);p.add_argument("--evidence",type=Path,required=True);a=p.parse_args();main(a.site,a.source,a.evidence)
