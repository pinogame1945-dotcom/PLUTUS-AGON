#!/usr/bin/env python3
"""Compare 50 complete same-source years: ID-0.9.0 -> ID-0.10.0.
The katakana/formula pattern is a review metric, not precision or recall.
"""
import json
import re
from collections import defaultdict
from pathlib import Path

FIRST,LAST=1890,1939
NEW="ID-0.10.0"
CONTROL_GROUPS={
    "台湾":["台湾","臺灣"],"鉄道":["鉄道","鐵道","鐡道"],"公債":["公債"],"銀行":["銀行"],"地租":["地租"],
    "抵当":["抵当","抵當"],"抵当権":["抵当権","抵當権"],"鉱業":["鉱業","鑛業"],"鉱山":["鉱山","鑛山"],
    "大蔵省":["大蔵省","大藏省"],"内地":["内地","內地"],"拡張":["拡張","擴張"],"奨励":["奨励","奬勵"],
    "銭":["銭","錢"],"収入":["収入","收入","收入り","収入り"],"タバコ":["タバコ"],"煙草":["煙草"],
    "刑法":["刑法"],"耕地整理":["耕地整理"],"鉄道財団":["鉄道財団"],"財団":["財団"],"会社":["会社"],
    "スト":["スト"],"デモ":["デモ"],"マス":["マス"],"イト":["イト"],"譲":["讓","譲"],"譲渡":["讓渡","譲渡"],"震災":["震災"],"治安維持法":["治安維持法"],"金融恐慌":["金融恐慌"],"復興":["復興"],
    "選挙":["選挙","選舉","選擧"],"普通選挙":["普通選挙","普通選舉","普通選擧"],"選挙法":["選挙法","選舉法","選擧法"],
    "選挙区":["選挙区","選舉区","選擧区"],"研究":["研究","硏究"],"採択":["採択","採擇"],"軽便鉄道":["軽便鉄道","輕便鉄道"],
    "朝鮮":["朝鮮"],"仰":["仰"],"信仰":["信仰"],"進":["進"],"推進":["推進"],"殖":["殖"],"拓殖":["拓殖"],"殖産":["殖産","殖產"],"衞":["衞","衛"],"衛生":["衛生","衞生"],"防衛":["防衛","防衞"],"有":["有"],"洵":["洵"],"為替":["為替","為替え","爲替"],"満洲":["満洲","満州"],"満洲国":["満洲国","満州国"],"統制":["統制"],"国家総動員":["国家総動員"],"国家総動員法":["国家総動員法"],"国際連盟":["国際連盟"],"軍需":["軍需"],"戦時":["戦時"],"組合":["組合"],"農村":["農村"],"請願":["請願"],"物価":["物価"],"米価":["米価"],"労働":["労働"],"労働組合":["労働組合"],"学校":["学校"],
}
def read(p):return json.loads(p.read_text(encoding="utf-8"))
def flagged(word):
    return bool(re.fullmatch(r"[ァ-ヺー・ヽヾ]+",word) or re.search(r"(マス|マシテ|マシタ|デアル|デアリマス|ゴザイマス|リマス)(カラ|ガ|ハ)?$",word))
EXTRA_REVIEW=frozenset("究 舉区 擧区 上ゲ 上ゲテ 名呈出 申上ゲテ 思 拍手起ル 已ムヲ 成ベク 於キマシテモ".split())
def metrics(a):
    return {k:a[k] for k in ("meetings","speech_records","analyzed_speeches","baseline_tokens","retained_words","blocked_morphemes")}|{
        "review_flags_top50":sum(flagged(r["word"]) for r in a["top_frequent"]),
        "extended_review_flags_top50":sum(flagged(r["word"]) or r["word"] in EXTRA_REVIEW for r in a["top_frequent"]),
        "single_han_review_top50":sum(bool(re.fullmatch(r"[一-龯]",r["word"])) for r in a["top_frequent"])}
def lookup(counts,group):
    # Read full retained search index, not the version-specific watch list.
    return {w:counts[w] for w in group if w in counts}
def analyze():
    years=[];review=defaultdict(dict);old_review=defaultdict(dict)
    for year in range(FIRST,LAST+1):
        OLD="ID-0.9.0"
        before_dir=Path("baseline")/("first" if year<1930 else "second")/f"imperial-diet-{OLD.lower()}-year-{year}"
        after_dir=Path("batch")/f"imperial-diet-id-0.10.0-year-{year}"
        old=read(before_dir/"year-audit.json");new=read(after_dir/"year-audit.json")
        before_words={r[0]:r[1] for r in read(before_dir/"public/words/index.json")}
        after_words={r[0]:r[1] for r in read(after_dir/"public/words/index.json")}
        assert old["version"]==OLD and new["version"]==NEW and old["year"]==new["year"]==year
        assert old["provenance"]["rules_blob"]=="6032002d41b54cb4459860c506ed4bcb119f8fa4"
        assert new["provenance"]["previous_rules_blob"]=="6032002d41b54cb4459860c506ed4bcb119f8fa4"
        idx=read(after_dir/"public/index.json")
        assert {"マス","デモ"} <= set(idx["ranking_excluded_labels"])
        for key in ("top_frequent","top_phrases","top_widespread_members","top_widespread_meetings"):
            assert not {"マス","デモ"} & {r[1] for r in idx[key]}
        # Exactly the same immutable input manifest, not just the same year.
        for k in ("source_run","source_artifact","source_manifest_sha256"):
            assert old["provenance"][k]==new["provenance"][k],(year,k)
        assert (old["meetings"],old["speech_records"])==(new["meetings"],new["speech_records"])
        for a,r in ((old,old_review),(new,review)):
            for row in a["top_frequent"][:40]+a["top_phrases"][:30]:
                if flagged(row["word"]) or row["word"] in EXTRA_REVIEW:
                    r[row["word"]][year]=max(r[row["word"]].get(year,0),row["count"])
        bm,am=metrics(old),metrics(new)
        controls={}
        for label,variants in CONTROL_GROUPS.items():
            before=lookup(before_words,variants);after=lookup(after_words,variants)
            if before or after:controls[label]={"before_search_counts":before,"after_search_counts":after}
        old_top=old["top_frequent"][:20];new_top=new["top_frequent"][:20]
        years.append({"year":year,"baseline_version":OLD,"before":bm,"after":am,"delta":{k:am[k]-bm[k] for k in bm},
                      "old_top":old_top,"new_top":new_top,"single_han_before":[r for r in old["top_frequent"] if re.fullmatch(r"[一-龯]",r["word"])],"single_han_after":[r for r in new["top_frequent"] if re.fullmatch(r"[一-龯]",r["word"])],"new_phrases":new["top_phrases"][:15],
                      "controls":controls,"source_manifest_sha256":new["provenance"]["source_manifest_sha256"],
                      "new_policy_blob":new["provenance"]["rules_blob"]})
    assert len(years)==50
    assert len({a["new_policy_blob"] for a in years})==1
    def candidates(r):
        return [{"word":w,"years":sorted(c),"total_occurrences_in_flagged_years":sum(c.values())}
                    for w,c in sorted(r.items(),key=lambda kv:(-len(kv[1]),-sum(kv[1].values()),kv[0]))[:80]]
    def combine(items):
        return {side:{k:sum(y[side][k] for y in items) for k in items[0][side]} for side in ("before","after")}
    total=combine(years)
    result={"period":[FIRST,LAST],"versions":[OLD,NEW],"completed_years":[y["year"] for y in years],
            "total":total,"decades":{"1890s":combine(years[:10]),"1900s":combine(years[10:20]),"1910s":combine(years[20:30]),"1920s":combine(years[30:40]),"1930s":combine(years[40:])},"years":years,
            "old_review_candidates":candidates(old_review),"new_review_candidates":candidates(review),
            "note":"Same source manifests; sampled control groups are diagnostic. Searches may differ because tokenization changes. Top 50 flags and single-Han labels are diagnostic flags, not measured errors. No publication."}
    out=Path("batch-review");out.mkdir(exist_ok=True)
    (out/"comparison.json").write_text(json.dumps(result,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
    # Full source-linked audits are artifacts. Compact summaries remain in logs.
    print("ID10_INTEGRATION_VERIFIED "+json.dumps({**result,"years":[{"year":y["year"],"before":y["before"],"after":y["after"],
        "old_top":y["old_top"][:10],"new_top":y["new_top"][:10],"new_phrases":y["new_phrases"][:5],
        "controls":y["controls"]} for y in years]},ensure_ascii=False),flush=True)

if __name__=="__main__":analyze()
