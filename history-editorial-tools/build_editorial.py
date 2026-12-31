#!/usr/bin/env python3
"""Build static annual explanations after exact rank and evidence validation."""
from pathlib import Path
import argparse, html, json, shutil
from urllib.parse import quote, urlparse

def read(p): return json.loads(p.read_text(encoding="utf-8"))
def write(p, value): p.write_text(json.dumps(value, ensure_ascii=False, separators=(",",":"))+"\n",encoding="utf-8")
def e(s): return html.escape(str(s),quote=True)
def external(url):
    u=urlparse(url)
    assert u.scheme=="https" and u.netloc and not u.username
    return e(url)
def link(label,href,cls=""):
    return f'<a class="{cls}" href="{e(href)}">{e(label)}</a>'
def shell(title,body):
    return f'''<!doctype html>
<html lang="ja"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><meta name="robots" content="noindex,nofollow"><meta name="theme-color" content="#202124"><title>{e(title)} | 国会トレンド</title><link rel="stylesheet" href="../style.css?v=6e1"></head>
<body><header class="mast"><div class="head inner"><a class="brand" href="../">PLUTUS <span>国会</span></a><a class="back" href="../../">議員活動ランキング</a></div></header>
<nav class="explore-nav" aria-label="国会トレンドを探索"><div class="inner explore-tabs"><a href="../">年別</a><a href="../timeline.html">歴史年表</a><a href="../themes.html">テーマ別</a><a href="../compare.html">ワード比較</a><a aria-current="page" href="./">年別解説</a></div></nav>
<main class="inner story-page">{body}</main><footer class="inner footer">運営：<a href="https://plutus-jp.com/">PLUTUS</a>　出典：<a href="https://kokkai.ndl.go.jp/">国会会議録検索システム</a></footer></body></html>'''
def validate(a, idx, annual, root):
    y=a["year"]
    assert a["analysis_revision"]==idx["analysis_revision"]==6
    assert a["source_run"]==idx["source_run"]
    assert a["period"]==annual[y]["period"]
    d=read(root/"data"/"years"/f"{y}.json")
    rows=d["distinctive"][:100]; assert len(rows)==a["source_rank_count"]==100
    indexed={r["word"]:(i,r) for i,r in enumerate(rows,1)}
    seen=set()
    for t in a["themes"]:
        assert t["body"] and t["sources"] and t["ranked_words"]
        for s in t["sources"]: external(s["url"])
        for w in t["ranked_words"]:
            rank,r=indexed[w["word"]]
            assert (rank,r["count"],r["lift"])==(w["rank"],w["count"],w["lift"]),(y,w["word"])
            assert w["source_candidates"]==d["evidence"][str(r["word_id"])],(y,w["word"],"sources")
            for s in w["source_candidates"]: external(s["url"])
            seen.add(w["word"])
    rest=a["remaining_review_words"]
    assert len(rest)==len({r["word"] for r in rest})
    assert {r["word"] for r in rest}==set(indexed)-seen
    for w in rest: assert w["rank"]==indexed[w["word"]][0]
    assert a["coverage"]=={"analyzed":100,"used_in_themes":len(seen),"remaining":len(rest)}
    return len(seen)
def build(site, source):
    idx=read(site/"data"/"index.json")
    annual={a["year"]:a for a in idx["annual"]}
    articles=sorted([read(p) for p in source.glob("[0-9][0-9][0-9][0-9].json")],key=lambda a:a["year"])
    assert articles and len(articles)==len({a["year"] for a in articles})
    assert {a["year"] for a in articles}=={1947,1954,1960,1970,1989,1995,2011,2017,2019,2020}
    out=site/"stories";out.mkdir(exist_ok=True)
    data=site/"data"/"explanations";data.mkdir(exist_ok=True)
    index=[]; related=0
    for i,a in enumerate(articles):
        y=a["year"]; related+=validate(a,idx,annual,site)
        year_title=f'{y}年'
        index.append({"year":y,"title":a["title"],"summary":a["summary"],"status":a["status"]})
        write(data/f"{y}.json",a)
        intro=f'<div class="story-kicker"><a href="./">年別解説</a> / {year_title}</div><h1>{e(a["title"])}</h1><p class="story-lede">{e(a["summary"])}</p><div class="story-meta"><span>{annual[y]["speech_records"]:,}発言</span><span>編集確認版</span>{link("この年のランキング ›",f"../?year={y}")}</div>'
        topics=[]
        for t in a["themes"]:
            words="".join(f'<a href="../?year={y}&amp;word={quote(w["word"],safe="")}" title="{e(w["count"])}回"><span class="word-rank">{w["rank"]}位</span>{e(w["word"])}</a>' for w in t["ranked_words"])
            sources="".join(f'<li><a href="{external(s["url"])}" target="_blank" rel="noopener">{e(s["label"])}</a></li>' for s in t["sources"])
            topics.append(f'<section class="story-topic"><h2>{e(t["title"])}</h2><p class="story-body">{e(t["body"])}</p><div class="story-words" aria-label="関連する特徴語">{words}</div><details class="story-source"><summary>背景の出典（{len(t["sources"])}件）</summary><ul>{sources}</ul></details></section>')
        prev=link(str(articles[i-1]["year"])+"年の解説 ‹",str(articles[i-1]["year"])+".html") if i else "<span></span>"
        nxt=link(str(articles[i+1]["year"])+"年の解説 ›",str(articles[i+1]["year"])+".html") if i+1<len(articles) else "<span></span>"
        end=f'<section class="story-end"><p>{e(a["method_note"])}</p><p>上位100語のうち、本文で扱った語：{a["coverage"]["used_in_themes"]}語。</p>{link("特徴語ランキングを見る ›",f"../?year={y}","story-link")}<div class="story-prev-next">{prev}{nxt}</div>{link("解説一覧に戻る","./")}</section>'
        (out/f"{y}.html").write_text(shell(year_title+" "+a["title"],intro+"".join(topics)+end),encoding="utf-8")
    write(data/"index.json",index)
    rows="".join(f'<a href="{a["year"]}.html"><time>{a["year"]}</time><div><h2>{e(a["title"])}</h2><p>{e(a["summary"])}</p></div></a>' for a in index)
    (out/"index.html").write_text(shell("年別解説",f'<h1>国会の言葉で読む日本史</h1><p class="subtitle">その年を特徴づけた言葉から、国会が向き合った問題をたどる。編集確認版・{len(index)}年分。</p><div class="story-list">{rows}</div><section class="story-end">{link("80年間のランキングへ ›","../")}</section>'),encoding="utf-8")
    print(f"EDITORIAL_OK years={len(articles)} top_words={len(articles)*100} linked_unique_by_year={related}")
if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("--site",type=Path,required=True);p.add_argument("--source",type=Path,required=True);args=p.parse_args()
    build(args.site,args.source)
