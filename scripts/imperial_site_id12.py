#!/usr/bin/env python3
"""Build the public Imperial Diet edition from the audited aggregate, not raw speeches."""
import argparse, hashlib, html, json, os, re, shutil
from collections import defaultdict
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import urlencode, urlsplit, unquote
from imperial_history_id12 import YEARS, PREFIX, load_year, rate, read, write, check
from imperial_history_audit_id12 import source_rows

E=lambda s:html.escape(str(s),quote=True)
TABS=[("年別",""),("歴史年表","timeline.html"),("テーマ別","themes.html"),("政策論争史","debates/"),("ワード比較","compare.html"),("年別解説","stories/"),("国会発掘録","discovery/")]
TOPICS=[
("政治と選挙",["選挙","普通選挙","政党","議会"]),
("財政と税制",["予算","公債","地租","所得税"]),
("経済と金融",["銀行","金融","物価","会社"]),
("交通と社会基盤",["鉄道","道路","電気","港湾"]),
("労働と農業",["労働者","労働組合","小作","工場"]),
("教育",["学校","教育","大学","教員"]),
("外交と国際関係",["条約","外交","国際連盟","満洲"]),
("帝国と統治",["台湾","朝鮮","満洲","大東亜"]),
("戦時の生活と経済",["配給","統制","増産","食糧"]),
("災害と復興",["震災","復興","救済","地震"]),
("医療と衛生",["衛生","病院","医療","伝染病"]),
("戦後への移行",["憲法","選挙","復員","引揚者"]),
("女性と社会",["婦人","女子","母子","女性"]),
("通信と文化",["電信","電話","放送","映画"]),
]
DISCOVERY=["活動写真","映画","ラジオ","放送","テレビジョン","野球","漫画","蓄音機","自動車","飛行機","飛行船","電話","電灯","百貨店","競馬","オリンピック","結核","温泉","給食","職業紹介"]
CASES=[0,1,4,6,7,8,9,11]
def a(href,label,cls=""):
    return f'<a href="{E(href)}"'+(f' class="{E(cls)}"' if cls else '')+f'>{E(label)}</a>'
def detail(prefix,y,w=None):
    return prefix+"?"+urlencode({"year":y,**({"word":w} if w else {})})
def compare(prefix,words):
    return prefix+"compare.html?"+urlencode({"words":",".join(words)})
def page(out,rel,title,body,active):
    p=out/rel;p.parent.mkdir(parents=True,exist_ok=True)
    prefix="../"*len(Path(rel).parent.parts) or "./"
    nav="".join(f'<a href="{E(prefix+target)}"'+(' aria-current="page"' if label==active else '')+f'>{E(label)}</a>' for label,target in TABS)
    nav+=a(prefix+"../history/","戦後国会編")
    p.write_text(f'''<!doctype html><html lang="ja"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><meta name="robots" content="noindex,nofollow"><meta name="theme-color" content="#202124"><title>{E(title)} | PLUTUS 帝国議会</title><link rel="stylesheet" href="{prefix}style.css"><link rel="stylesheet" href="{prefix}imperial.css"></head><body><header class="mast"><div class="head inner"><a class="brand" href="{prefix}">PLUTUS <span>帝国議会</span></a><a class="back" href="{prefix}../">議員活動ランキング</a></div></header><nav class="explore-nav" aria-label="帝国議会を探索"><div class="inner explore-tabs">{nav}</div></nav><main class="inner imperial-content"><h1>{E(title)}</h1>{body}</main><footer class="inner footer">運営：PLUTUS　出典：<a href="https://teikokugikai-i.ndl.go.jp/">帝国議会会議録検索システム</a>　ID-0.12.0</footer></body></html>''',encoding="utf-8")
def coverage(info):
    c=info["coverage"]
    return f'{info["speech_records"]:,}発言・{info["meetings"]:,}会議・収録{c["active_months"]}か月（{c["first_month"]}〜{c["last_month"]}、最多月 {c["peak_month"]} {c["peak_share"]:.0%}）'
def refs_html(refs):
    return '<ul class="evidence">'+''.join('<li><a target="_blank" rel="noopener" href="'+E(s["url"])+'">'+E(s["date"]+"　"+(s["speaker"] or "発言"))+'</a><span>発言内 '+str(s["count"])+'回</span></li>' for s in refs)+'</ul>'
def common(s):
    return s.replace("国会トレンド","帝国議会トレンド").replace("1947–2026年","1890–1947年").replace("1947年からの国会議事録","1890年から1947年の帝国議会会議録").replace("80年間","58年間").replace("例：消費税","例：普通選挙").replace("2026年は12月30日まで。","1890年・1947年は部分年。").replace("https://kokkai.ndl.go.jp/","https://teikokugikai-i.ndl.go.jp/").replace("国立国会図書館 国会会議録検索システム","国立国会図書館 帝国議会会議録検索システム").replace("（1947年〜2026年12月30日）","（1890〜1947年、帝国議会のみ）").replace("集計は2026年12月31日作成の固定版です。","ID-0.12.0の固定集計です。戦後国会とは別集計。収録月数や会期による偏りがあります。").replace("PLUTUS <span>国会</span>","PLUTUS <span>帝国議会</span>")
def templates(template,out):
    for name in ("style.css","history.js","explorer.js","index.html","timeline.html","compare.html"):
        s=(template/name).read_text(encoding="utf-8")
        if name.endswith(".html"):
            s=common(s)
            s=re.sub(r'(<div class="inner explore-tabs">.*?)(</div>\s*</nav>)',r'\1<a href="../history/">戦後国会編</a>\2',s,flags=re.S)
        if name=="index.html":
            s=s.replace('<button data-kind="distinctive"', '<button data-kind="frequent" aria-pressed="false">頻出語</button><button data-kind="distinctive"')
        if name=="history.js":
            s=s.replace('const modes={','const modes={\n  frequent:["頻出語","収録・ランキング対象語を出現回数順に表示。","出現回数"],')
            s=s.replace("year=2026","year=1947").replace("[1947,1960,1980,2000,2026]","[1890,1900,1910,1920,1930,1940,1947]")
            s=s.replace('(a.partial_calendar_year?" · 12月30日まで":"")','" · 収録"+a.coverage.active_months+"か月 · 最多月 "+a.coverage.peak_month+" "+Math.round(a.coverage.peak_share*100)+"%"')
            s=s.replace("2026年は12月30日まで。","1890年・1947年は部分年。").replace("国会会議録の原典","帝国議会会議録の原典")
        if name=="explorer.js":
            s=s.replace("start=1947,end=2026","start=1890,end=1947").replace("[1940,1950,1960,1970,1980,1990,2000,2010,2020]","[1890,1900,1910,1920,1930,1940]").replace("let current=1940","let current=1890").replace("p>=1947&&p<=2026","p>=1890&&p<=1947").replace("current===1940","current===1890").replace("current===2020","current===1940").replace('(row.partial?" · 12月30日まで":"")','" · 収録"+row.coverage.active_months+"か月"')
        (out/name).write_text(s,encoding="utf-8")
    (out/"imperial.css").write_text('''.imperial-content{padding-top:20px;padding-bottom:36px}.imperial-content h1{margin:0 0 10px}.imperial-content h2{font-size:1.16rem;margin:0 0 12px}.imperial-card{padding:16px 0;border-bottom:1px solid #d6d9de}.imperial-content p{line-height:1.65}.imperial-card p{margin:7px 0}.imperial-grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(230px,1fr));gap:12px}.imperial-tile{display:block;border:1px solid #d6d9de;border-radius:7px;padding:13px;text-decoration:none;color:inherit}.imperial-tile strong{display:block;margin-bottom:8px}.imperial-tile small{color:#666}.imperial-meta{font-size:.87rem;color:#666}.imperial-content .evidence{margin:8px 0 0;padding:0;list-style:none}.imperial-content .evidence li{display:flex;flex-wrap:wrap;gap:8px;justify-content:space-between;margin:7px 0}.imperial-content .timeline-terms{display:flex;flex-wrap:wrap;gap:8px}.imperial-content .timeline-terms a{border:1px solid #d6d9de;border-radius:4px;padding:4px 8px}.imperial-navigation{display:flex;gap:14px;flex-wrap:wrap;margin:24px 0}''',encoding="utf-8")
def run(template,out,source):
    templates(template,out)
    data=out/"data"; index=read(data/"index.json"); infos={r["year"]:r for r in index["annual"]}
    annual={y:load_year(source,y) for y in YEARS}
    series=defaultdict(dict)
    for y in YEARS:
        for w,r in annual[y]["words"].items():series[w][y]=r
    stories=[];timeline=[]
    for y in YEARS:
        info=infos[y]; ranks=read(data/"years"/f"{y}.json"); feature=ranks["distinctive"][:8]
        lead=feature or ranks["frequent"][:8]; label="特徴語" if feature else "頻出語"
        title="、".join(r["word"] for r in lead[:3])
        summary=f'{label}上位：'+ "・".join(r["word"] for r in lead[:5])
        stories.append({"year":y,"title":title,"summary":summary})
        timeline.append({"year":y,"speech_records":info["speech_records"],"partial":info["partial_calendar_year"],"coverage":info["coverage"],"distinctive":feature[:5]})
        body=f'<p class="subtitle">{E(summary)}</p><p class="imperial-meta">{E(coverage(info))}</p><p>{E("特徴語・頻出語を起点とするデータ解説。代表発言を入口に当時の議論を調べられます。歴史的背景・賛否の編集解説は今後追加します。")}</p>'
        if info["coverage"]["peak_share"]>=.8:
            body+='<p class="imperial-meta">収録発言の約'+str(round(info["coverage"]["peak_share"]*100))+'%が最多月に集中しています。年間全体の社会情勢をそのまま代表する値ではありません。</p>'
        for n,r in enumerate(lead,1):
            w=r["word"]; body+=f'<section class="imperial-card"><h2>{n}位　{a(detail("../",y,w),w)}</h2><p>{r["count"]:,}回・{r["meeting_count"]:,}会議・名詞1万語当たり {r["per_10000"]:.3f}'+(f'・他の収録年の {r["lift"]:.2f}倍' if "lift" in r else '')+'</p><details><summary>関連する帝国議会会議録・代表発言候補</summary>'+refs_html(ranks["evidence"][str(r["word_id"])])+'</details></section>'
        body+='<div class="imperial-navigation">'+a(detail("../",y),"この年のランキング ›")+(a(f"{y-1}.html",f"‹ {y-1}年") if y>1890 else "")+(a(f"{y+1}.html",f"{y+1}年 ›") if y<1947 else "")+a("./","解説一覧")+'</div>'
        page(out,f"stories/{y}.html",f"{y}年　{title}",body,"年別解説")
    write(data/"timeline.json",timeline)
    write(data/"explanations/index.json",stories)
    body='<p class="subtitle">特徴語と原典で読む1890〜1947年</p><div class="imperial-grid">'+''.join(f'<a class="imperial-tile" href="{s["year"]}.html"><strong>{s["year"]}年　{E(s["title"])}</strong><small>{E(s["summary"])}</small></a>' for s in stories)+'</div>'
    page(out,"stories/index.html","年別解説",body,"年別解説")
    def peak(w):
        return max(series[w],key=lambda y:(rate(series[w][y][0],infos[y]["tokens"]),-y))
    def evidence(w,y):
        folder=source/f"{PREFIX}{y}"/"public"
        refs=source_rows(folder,read(folder/"index.json"),series[w][y][2],{})
        check(refs and all(r["date"].startswith(str(y)) for r in refs),"Curated source mismatch")
        return refs
    def wordcard(w,prefix):
        y=peak(w); count,meetings,_=series[w][y]
        return f'<section class="imperial-card"><h2>{a(detail(prefix,y,w),w)}</h2><p>収録期間中の出現率最高：{y}年・{count:,}回・{meetings:,}会議・名詞1万語当たり {rate(count,infos[y]["tokens"]):.3f}</p><details><summary>代表発言候補</summary>{refs_html(evidence(w,y))}</details></section>'
    groups=[(name,[w for w in ws if w in series]) for name,ws in TOPICS]
    groups=[(n,ws) for n,ws in groups if ws]
    write(data/"themes.json",[{"title":n,"words":ws} for n,ws in groups])
    body='<p class="subtitle">時代を横断して関連語の推移を比較</p><div class="imperial-grid">'
    for i,(name,ws) in enumerate(groups):
        body+=f'<div class="imperial-tile"><strong>{a(f"themes/{i+1}.html",name)}</strong><p>{E(" / ".join(ws))}</p>{a(compare("./",ws),"ワード比較 ›")}</div>'
        page(out,f"themes/{i+1}.html",name,f'<p>{a(compare("../",ws),"ワード比較 ›")}</p>'+''.join(wordcard(w,"../") for w in ws),"テーマ別")
    page(out,"themes.html","テーマ別",body+'</div>',"テーマ別")
    cases=[(TOPICS[i][0],[w for w in TOPICS[i][1] if w in series]) for i in CASES]
    body='<p class="subtitle">政策上の争点を調べる原典への入口。論争の立場や経緯の編集解説は順次追加します。</p><div class="imperial-grid">'
    for i,(name,ws) in enumerate(cases):
        if not ws:continue
        body+=f'<a class="imperial-tile" href="{i+1}.html"><strong>{E(name)}</strong><small>{E(" / ".join(ws))}</small></a>'
        page(out,f"debates/{i+1}.html",name,f'<p class="subtitle">論争を調べるための代表発言候補</p><p>{a(compare("../",ws),"関連語を比較 ›")}</p>'+''.join(wordcard(w,"../") for w in ws),"政策論争史")
    page(out,"debates/index.html","政策論争史",body+'</div>',"政策論争史")
    ws=[w for w in DISCOVERY if w in series]
    page(out,"discovery/index.html","国会発掘録",'<p class="subtitle">暮らし・文化・技術の言葉から探す帝国議会の記録。下記は発掘候補で、原典を直接閲覧できます。</p>'+''.join(wordcard(w,"../") for w in ws),"国会発掘録")
    check(len(stories)==58 and len(groups)>=10 and len(ws)>=10,"Missing content")
    print(f"SITE: {len(stories)} annual, {len(groups)} themes, {len(cases)} debate-led, {len(ws)} discovery candidates")
    # Cross-edition links point outside this independently built snapshot.
    class Links(HTMLParser):
        def __init__(self):super().__init__();self.links=[]
        def handle_starttag(self,t,attrs):
            for k,v in attrs:
                if k in ("href","src") and v:self.links.append(v)
    for p in out.rglob("*.html"):
        s=p.read_text(encoding="utf-8"); check('name="robots" content="noindex,nofollow"' in s,"Missing robots")
        parser=Links();parser.feed(s)
        for href in parser.links:
            u=urlsplit(href)
            if u.scheme or u.netloc or not u.path:continue
            target=(p.parent/unquote(u.path)).resolve()
            if not target.is_relative_to(out.resolve()):continue
            check(target.is_file() or (target/"index.html").is_file(),f"Bad link {p}: {href}")
    total=sum(p.stat().st_size for p in out.rglob("*") if p.is_file())
    check(total<100*1024*1024,f"Snapshot too large: {total}")
    print(f"SITE VERIFIED {total:,} bytes")

if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("--template",type=Path,required=True);p.add_argument("--output",type=Path,required=True);p.add_argument("--source",type=Path,required=True)
    args=p.parse_args();run(args.template,args.output,args.source)
