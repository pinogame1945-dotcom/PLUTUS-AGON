#!/usr/bin/env python3
"""Review the complete 1930–1939 ID-0.9.0 holdout without claiming measured accuracy."""
from pathlib import Path
import json
import re
from collections import Counter

VERSION="ID-0.9.0"
EXCLUDE={"マス","デモ"}
def read(p):return json.loads(p.read_text(encoding="utf-8"))
def flagged(w):
    return bool(re.fullmatch(r"[ァ-ヺー・ヽヾ]+",w) or re.search(r"(マス|マシテ|マシタ|デアル|デアリマス|ゴザイマス|リマス)(カラ|ガ|ハ)?$",w) or w in {"究","舉区","擧区","上ゲ","上ゲテ","名呈出","申上ゲテ","思","拍手起ル","已ムヲ","成ベク","於キマシテモ"})
def main():
    years=[];review=Counter();review_years=Counter();single_review=Counter()
    for year in range(1930,1940):
        p=Path("batch")/f"imperial-diet-id-0.9.0-year-{year}"
        a=read(p/"year-audit.json");idx=read(p/"public/index.json")
        assert a["year"]==year and a["version"]==idx["analysis_revision"]==VERSION
        assert EXCLUDE <= set(idx["ranking_excluded_labels"])
        assert a["provenance"]["rules_blob"]=="6032002d41b54cb4459860c506ed4bcb119f8fa4"
        assert a["provenance"]["previous_rules_blob"]=="8997538a57fe20ecc550c25ef691e2887d5261bb"
        for key in ("top_frequent","top_phrases","top_widespread_members","top_widespread_meetings"):
            assert not EXCLUDE & {r[1] for r in idx[key]}
        candidates=[r for r in a["top_frequent"] if flagged(r["word"])]
        single=[r for r in a["top_frequent"] if re.fullmatch(r"[一-龯]",r["word"])]
        for r in single:single_review[r["word"]]+=1
        words={r[0]:r[1] for r in read(p/"public/words/index.json")}
        topics=("満州","満洲","満州国","満洲国","満蒙","満州事変","満洲事変","支那","支那事変","日中","国際連盟","陸軍","海軍","軍事費","軍需","軍部","国防","国家総動員法","国家総動員","統制","物価","失業","恐慌","金輸出","金解禁","農村","米価","選挙","普通選挙","治安維持法","労働組合","軍縮","ロンドン","外交","防空","戦時","経済","満鉄","国債","予算")
        focus={w:words[w] for w in topics if w in words}
        peak=max(a["monthly"],key=lambda m:m["speech_records"])
        for r in candidates:review[r["word"]]+=r["count"];review_years[r["word"]]+=1
        totals={k:a[k] for k in ("meetings","speech_records","analyzed_speeches","baseline_tokens","retained_words","blocked_morphemes","raw_gzip_bytes")}
        years.append({"year":year,**totals,"review_flags_top50":len(candidates),"review_candidates":candidates,
                      "top_frequent":a["top_frequent"],"top_phrases":a["top_phrases"],"single_han_review":single,
                      "historical_topic_search_counts":focus,"coverage":{"months_with_records":sum(m["speech_records"]>0 for m in a["monthly"]),"peak_month":peak["file"],"peak_month_speech_share":round(peak["speech_records"]/max(1,a["speech_records"]),4)},
                      "search_watch":a["search_watch"],"display_only_excluded_search_counts":a["display_only_excluded_search_counts"],
                      "source_manifest_sha256":a["provenance"]["source_manifest_sha256"],
                      "policy_blob":a["provenance"]["rules_blob"],"source_run":a["provenance"]["source_run"],
                      "source_artifact":a["provenance"]["source_artifact"]})
    assert len(years)==10 and len({a["policy_blob"] for a in years})==1
    total={k:sum(a[k] for a in years) for k in ("meetings","speech_records","analyzed_speeches","baseline_tokens","retained_words","blocked_morphemes","raw_gzip_bytes","review_flags_top50")}
    result={"period":[1930,1939],"version":VERSION,"total":total,"years":years,
            "review_candidates":[{"word":w,"flagged_years":review_years[w],"flagged_counts":n} for w,n in sorted(review.items(),key=lambda kv:(-review_years[kv[0]],-kv[1],kv[0]))],
            "single_han_review_years":dict(single_review),"note":"Frozen ID-0.9.0 holdout. Flags and separate single-Han labels are diagnostic heuristics, not errors; genuine topics can occur in either. Raw source coverage is not necessarily representative. No publication."}
    out=Path("batch-review");out.mkdir(exist_ok=True)
    (out/"review.json").write_text(json.dumps(result,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
    print("ID9_HOLDOUT_VERIFIED "+json.dumps({**result,"years":[{**a,"top_frequent":a["top_frequent"][:10],"top_phrases":a["top_phrases"][:5]} for a in years]},ensure_ascii=False),flush=True)
if __name__=="__main__":main()
