#!/usr/bin/env python3
"""Source-linked audit across 1919–1929, using frozen ID-0.8.0 tokenizer.
Selected contexts and form/neighbor counts are diagnostic samples, not random
population estimates. Retain source-linked evidence separately from rankings.
"""
import json,sys,tempfile
from pathlib import Path
from collections import Counter,defaultdict
import imperial_id8_policy as engine

TARGETS=set("""
フノデアリマス アリマス デア サレテ レテ タル アル リマ ガアル ノデアリマス デアリ デアリマ シマ
イト シテモ ヒタイト ソレガ トシテハ 讓 譲 マス デモ 朗 究 キハ スト タバコ
選挙 選挙区 選挙法 普通選挙 選挙権 選舉 選擧 選舉区 選擧区 治安維持法 震災 銀行 労働組合
""".split())

def read(p):return json.loads(p.read_text(encoding="utf-8"))

def main():
    repo=Path(__file__).resolve().parents[1]
    with tempfile.TemporaryDirectory(prefix="id9-audit-code-") as d:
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
    report=read(Path("comparison/review.json"))
    assert report["version"]==engine.VERSION
    TARGETS.update(r["word"] for r in report["review_candidates"])
    tok=SudachiTerms()
    rows=defaultdict(lambda:{"forms":Counter(),"left":Counter(),"right":Counter(),"samples":[],
                              "selected_sources":0,"matched_sources":0,"years":set(),"matched_years":set()})
    verified=[]
    literal={};coverage={}
    literal_targets={y:("選舉","選擧","選挙","普通選舉","普通選擧","普通選挙","選舉區","選擧區","選挙区","選舉法","選擧法","選挙法","讓","譲","〓究") for y in (1919,1920,1925,1929)}
    for year in range(1919,1930):
        raw=Path("raw")/({1925:"1925"}.get(year,f"imperial-diet-raw-{year}-full"))
        m=verify_existing(raw,year)
        norm=Path("norm")/f"imperial-diet-id-0.{7 if year==1919 else 8}.0-year-{year}"
        a=read(norm/"year-audit.json")
        assert a["year"]==year and a["version"]==("ID-0.7.0" if year==1919 else engine.VERSION) and a["speech_records"]==m["speech_records"]
        assert a["provenance"]["rules_blob"]==("d23454994ccc5da851bcc5786f824a0f85b9e4f6" if year==1919 else "8997538a57fe20ecc550c25ef691e2887d5261bb")
        coverage[str(year)]={"meetings":m["meetings"],"speech_records":m["speech_records"],"months":m["months"]}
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
                        # Only examine surviving ID-0.8 single-token candidates.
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
            print("ID9_LITERAL "+json.dumps({"year":year,"counts":literal[str(year)]},ensure_ascii=False),flush=True)
        verified.append(year)
        print("ID9_CONTEXT_YEAR",year,"source_utterances",len(found),flush=True)
    result={}
    for label,ag in sorted(rows.items()):
        row={"word":label,"retained_years":sorted(ag["years"]),"matched_years":sorted(ag["matched_years"]),
             "selected_sources":ag["selected_sources"],"matched_sources":ag["matched_sources"],
             "sample_token_forms":[{"original":x,"analyzed":y,"pos":z,"sample_occurrences":n} for (x,y,z),n in ag["forms"].most_common(10)],
             "left_sample":ag["left"].most_common(24),"right_sample":ag["right"].most_common(24),"examples":ag["samples"]}
        result[label]=row
        # Keep full evidence in the artifact; logs show a distributed subset.
        ex=ag["samples"];sample=[]
        for lo,hi in ((1919,1920),(1920,1925),(1925,1930)):
            group=[x for x in ex if lo<=x["year"]<hi]
            sample+=group[:1]+(group[-1:] if len(group)>1 else [])
        print("ID9_CONTEXT "+json.dumps({**row,"examples":sample,"sample_token_forms":row["sample_token_forms"][:4],
                                         "left_sample":row["left_sample"][:12],"right_sample":row["right_sample"][:12]},ensure_ascii=False),flush=True)
    print("ID9_COVERAGE "+json.dumps(coverage,ensure_ascii=False),flush=True)
    out=Path("context-id9");out.mkdir()
    engine.write_json(out/"context-audit.json",{"version":engine.VERSION,"period":[1919,1929],"verified_years":verified,
        "method":"Sampled aggregate-linked source utterances, 5 link positions per year/label, skip ID-0.8 gated tokens; approximate candidate span match, not population frequency.", "literal_context_checks":literal,"coverage":coverage,"rows":result})

if __name__=="__main__":main()
