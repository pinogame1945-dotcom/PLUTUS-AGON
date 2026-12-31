#!/usr/bin/env python3
"""Review the complete 1920–1929 ID-0.8.0 holdout without claiming measured accuracy."""
from pathlib import Path
import json
import re
from collections import Counter

VERSION="ID-0.8.0"
EXCLUDE={"マス","デモ"}
def read(p):return json.loads(p.read_text(encoding="utf-8"))
def flagged(w):
    return bool(re.fullmatch(r"[ァ-ヺー・ヽヾ]+",w) or re.search(r"(マス|マシテ|マシタ|デアル|デアリマス|ゴザイマス|リマス)(カラ|ガ|ハ)?$",w) or w in {"究","舉区","擧区","上ゲ","上ゲテ","名呈出","申上ゲテ","思","拍手起ル","已ムヲ","成ベク","於キマシテモ"})
def main():
    years=[];review=Counter();review_years=Counter()
    for year in range(1920,1930):
        p=Path("batch")/f"imperial-diet-id-0.8.0-year-{year}"
        a=read(p/"year-audit.json");idx=read(p/"public/index.json")
        assert a["year"]==year and a["version"]==idx["analysis_revision"]==VERSION
        assert EXCLUDE <= set(idx["ranking_excluded_labels"])
        assert a["provenance"]["previous_rules_blob"]=="d23454994ccc5da851bcc5786f824a0f85b9e4f6"
        for key in ("top_frequent","top_phrases","top_widespread_members","top_widespread_meetings"):
            assert not EXCLUDE & {r[1] for r in idx[key]}
        candidates=[r for r in a["top_frequent"] if flagged(r["word"])]
        for r in candidates:review[r["word"]]+=r["count"];review_years[r["word"]]+=1
        totals={k:a[k] for k in ("meetings","speech_records","analyzed_speeches","baseline_tokens","retained_words","blocked_morphemes","raw_gzip_bytes")}
        years.append({"year":year,**totals,"review_flags_top50":len(candidates),"review_candidates":candidates,
                      "top_frequent":a["top_frequent"],"top_phrases":a["top_phrases"],
                      "search_watch":a["search_watch"],"display_only_excluded_search_counts":a["display_only_excluded_search_counts"],
                      "source_manifest_sha256":a["provenance"]["source_manifest_sha256"],
                      "policy_blob":a["provenance"]["rules_blob"],"source_run":a["provenance"]["source_run"],
                      "source_artifact":a["provenance"]["source_artifact"]})
    assert len(years)==10 and len({a["policy_blob"] for a in years})==1
    total={k:sum(a[k] for a in years) for k in ("meetings","speech_records","analyzed_speeches","baseline_tokens","retained_words","blocked_morphemes","raw_gzip_bytes","review_flags_top50")}
    result={"period":[1920,1929],"version":VERSION,"total":total,"years":years,
            "review_candidates":[{"word":w,"flagged_years":review_years[w],"flagged_counts":n} for w,n in sorted(review.items(),key=lambda kv:(-review_years[kv[0]],-kv[1],kv[0]))],
            "note":"Holdout evaluation; flags are diagnostic heuristics, not errors. Exact display-only exclusions retain lexical/search handling from ID-0.7.0. No publication."}
    out=Path("batch-review");out.mkdir(exist_ok=True)
    (out/"review.json").write_text(json.dumps(result,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
    print("ID8_HOLDOUT_VERIFIED "+json.dumps({**result,"years":[{**a,"top_frequent":a["top_frequent"][:10],"top_phrases":a["top_phrases"][:5]} for a in years]},ensure_ascii=False),flush=True)
if __name__=="__main__":main()
