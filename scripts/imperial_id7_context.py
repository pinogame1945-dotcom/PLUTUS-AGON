#!/usr/bin/env python3
"""Source-linked audit across 1890–1919, using frozen ID-0.6.0 tokenizer.
Selected contexts and form/neighbor counts are diagnostic samples, not random
population estimates. Retain source-linked evidence separately from rankings.
"""
import json,sys,tempfile
from pathlib import Path
from collections import Counter,defaultdict
import imperial_id6_policy as engine

TARGETS=set("""
ルノデアリマス デアリマスガ 居ルノデアリマス デアリマスカラ デアリマシテ シタイト 座イマスガ
シテハ マス アル テノ マシテ ルベク キマシテモ ソレニ 座イマシテ 座イマスカラ
究 上ゲ 上ゲテ 申上ゲテ 舉区 擧区 採擇 採択 思 名呈出 呈出 拍手起ル 成ベク 於キマシテモ
ル次第 サレテ居 居リマ 已ムヲ シマスガ ラヌ カラウト タル ムヲ シナガラ 希望イタシマス
デモ スト イト アリ ホ 朗 選挙 選挙区 選挙法 普通選挙 選舉法 選擧法 普通選舉 普通選擧
硏究 研究 輕便鉄道 軽便鉄道 抵当 抵当権 鉱業 鉱山 収入 鉄道財団 銀行 公債 朝鮮 台湾
米価 物価 労働 労働者 労働組合 タバコ 学校 刑法 鉄道 請願 開墾
""".split())

def read(p):return json.loads(p.read_text(encoding="utf-8"))

def main():
    repo=Path(__file__).resolve().parents[1]
    with tempfile.TemporaryDirectory(prefix="id7-audit-code-") as d:
        code=Path(d)/engine.VERSION
        engine.stage_code(repo/"scripts",code,engine.VERSION)
        sys.path.insert(0,str(code))
        audit()

def audit():
    from imperial_archive_collect import verify_existing,date_window
    from trends_archive import load_month
    from trends_core import month_ranges,clean_speech,chunks,SudachiTerms,normalize_term
    from trends_metrics import person_label
    from trends_experiment import piece_form
    from trends_normalize import modern_spelling,SURFACE_VARIANTS
    prior=read(Path("comparison/first/comparison.json"))
    assert prior["versions"][-1]==engine.VERSION
    TARGETS.update(r["word"] for r in prior["new_review_candidates"])
    report=read(Path("comparison/second/comparison.json"))
    assert report["version"]==engine.VERSION
    TARGETS.update(r["word"] for r in report["review_candidates"])
    tok=SudachiTerms()
    rows=defaultdict(lambda:{"forms":Counter(),"left":Counter(),"right":Counter(),"samples":[],
                              "selected_sources":0,"matched_sources":0,"years":set(),"matched_years":set()})
    verified=[]
    literal={}
    literal_targets={1905:("抵當","抵當權","抵当","抵当権","鑛業","鉱業","鐵道抵當","鐵道財團"),1919:("選舉","選擧","選挙","普通選舉","普通選擧","普通選挙","硏究","研究","〓究","ルノデアリマス")}
    for year in range(1890,1920):
        raw=Path("raw")/({1890:"1890",1905:"1905"}.get(year,f"imperial-diet-raw-{year}-full"))
        m=verify_existing(raw,year)
        norm=Path("norm")/("first" if year<1910 else "second")/f"imperial-diet-id-0.6.0-year-{year}"
        a=read(norm/"year-audit.json")
        assert a["year"]==year and a["version"]==engine.VERSION and a["speech_records"]==m["speech_records"]
        assert a["provenance"]["rules_blob"]=="897d23a766eabe4e1d3a208b4ebba593dbdbacf6"
        public=norm/"public";idx=read(public/"index.json");word_index=read(public/"words/index.json")
        by_sid=defaultdict(set)
        for wid,row in enumerate(word_index):
            label=row[0]
            if label not in TARGETS:continue
            ag=rows[label];ag["years"].add(year)
            shard=read(public/"words"/("%04d.json"%(wid//idx["word_shard"])))
            refs=shard["rows"][wid%idx["word_shard"]][-1]
            # Sample from several ranks among retained source links, not just
            # the first long speech. The links are still nonrandom.
            seen=set()
            picks=list(range(min(3,len(refs))))+([len(refs)//2,len(refs)-1] if len(refs)>3 else [])
            for k in picks:
                source_id,count=refs[k]
                ref=shard["sources"][source_id];sid=ref[0]
                if sid in seen:continue
                seen.add(sid);by_sid[sid].add(label)
            ag["selected_sources"]+=len(seen)
        found=set();character_counts=Counter()
        first,last=date_window(year)
        for a,b in month_ranges(first,last):
            for meeting in load_month(raw,a,b):
                for speech in meeting.get("speechRecord") or []:
                    sid=speech["speechID"];labels=by_sid.get(sid)
                    if year in literal_targets:
                        cb,cr=clean_speech(speech)
                        if not cr:
                            for key in literal_targets[year]:character_counts[key]+=cb.count(key)
                    if not labels:continue
                    found.add(sid)
                    body,reason=clean_speech(speech)
                    assert not reason,(sid,reason)
                    matched=set()
                    for orig in chunks(body):
                        part=modern_spelling(orig)
                        for x,y in SURFACE_VARIANTS.items():part=part.replace(x,y)
                        if len(part)!=len(orig):continue
                        items=list(tok.engine.tokenize(part,tok.mode))
                        # Only examine surviving ID-0.6 single-token candidates.
                        blocked=set()
                        for i,item in enumerate(items):
                            pos=item.part_of_speech();n=item.normalized_form()
                            if pos[0]=="名詞" and engine.observe_for_run(item.surface(),n,pos,part[item.end():item.end()+4],part[max(0,item.begin()-4):item.begin()]):
                                blocked.add(i)
                        def hit(label,i,j):
                            a,b=items[i].begin(),items[j].end()
                            actual=orig[a:b];analyzed=part[a:b]
                            pos="+".join("/".join(t.part_of_speech()) for t in items[i:j+1])
                            ag=rows[label];ag["forms"][(actual,analyzed,pos)]+=1;matched.add(label)
                            ag["left"][part[max(0,a-3):a]]+=1
                            ag["right"][part[b:b+3]]+=1
                            # Up to two distinct evidence utterances per calendar year.
                            if sum(z["year"]==year for z in ag["samples"])<2 and not any(z["speech_id"]==sid for z in ag["samples"]):
                                ag["samples"].append({"year":year,"speech_id":sid,"url":speech.get("speechURL"),
                                    "context":orig[max(0,a-12):a]+"【"+actual+"】"+orig[b:b+12],
                                    "surface":analyzed,"pos":pos})
                        for i,item in enumerate(items):
                            if i in blocked or item.part_of_speech()[0]!="名詞":continue
                            n=item.normalized_form();pos=item.part_of_speech()
                            term=person_label(n) if pos[1:3]==("固有名詞","人名") else normalize_term(n)
                            for label in {n,term}&labels:hit(label,i,i)
                            cand=piece_form(n)
                            if not cand:continue
                            for j in range(i+1,min(i+6,len(items))):
                                other=items[j]
                                if j in blocked or not (other.part_of_speech()[0]=="名詞" or other.part_of_speech()[:2]==("接尾辞","名詞的")):break
                                p=piece_form(other.normalized_form())
                                if not p:break
                                cand+=p
                                if cand in labels:hit(cand,i,j)
                    for label in matched:
                        rows[label]["matched_sources"]+=1;rows[label]["matched_years"].add(year)
        assert found==set(by_sid),(year,len(found),len(by_sid))
        if year in literal_targets:
            literal[str(year)]=dict(character_counts)
            print("ID7_LITERAL "+json.dumps({"year":year,"counts":literal[str(year)]},ensure_ascii=False),flush=True)
        verified.append(year)
        print("ID7_CONTEXT_YEAR",year,"source_utterances",len(found),flush=True)
    result={}
    for label,ag in sorted(rows.items()):
        row={"word":label,"retained_years":sorted(ag["years"]),"matched_years":sorted(ag["matched_years"]),
             "selected_sources":ag["selected_sources"],"matched_sources":ag["matched_sources"],
             "sample_token_forms":[{"original":x,"analyzed":y,"pos":z,"sample_occurrences":n} for (x,y,z),n in ag["forms"].most_common(10)],
             "left_sample":ag["left"].most_common(24),"right_sample":ag["right"].most_common(24),"examples":ag["samples"]}
        result[label]=row
        # Keep full evidence in the artifact; logs show a distributed subset.
        ex=ag["samples"];sample=[]
        for lo,hi in ((1890,1900),(1900,1910),(1910,1915),(1915,1920)):
            group=[x for x in ex if lo<=x["year"]<hi]
            sample+=group[:1]+(group[-1:] if len(group)>1 else [])
        print("ID7_CONTEXT "+json.dumps({**row,"examples":sample,"sample_token_forms":row["sample_token_forms"][:4],
                                         "left_sample":row["left_sample"][:12],"right_sample":row["right_sample"][:12]},ensure_ascii=False),flush=True)
    out=Path("context-id7");out.mkdir()
    engine.write_json(out/"context-audit.json",{"version":engine.VERSION,"period":[1890,1919],"verified_years":verified,
        "method":"Sampled aggregate-linked source utterances, 5 link positions per year/label, skip ID-0.6 gated tokens; approximate candidate span match, not population frequency.", "literal_context_checks":literal,"rows":result})

if __name__=="__main__":main()
