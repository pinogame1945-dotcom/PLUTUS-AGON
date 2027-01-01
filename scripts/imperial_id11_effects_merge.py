#!/usr/bin/env python3
"""Merge complete same-source effect audit; no policy changes."""
import json
from pathlib import Path
from collections import Counter

def read(p):return json.loads(p.read_text(encoding="utf-8"))
def combine(rows,key):
    c=Counter()
    for row in rows:c.update(row[key])
    return dict(c.most_common())
def main():
    paths=[p for p in Path("audit-shards").rglob("*.json") if p.stem.isdigit()]
    rows=sorted((read(p) for p in paths),key=lambda r:r["year"])
    assert [r["year"] for r in rows]==list(range(1890,1948))
    keys=("meetings","speech_records","before_analyzed","after_analyzed","changed_analysis_speeches","lost_count","gained_count","speech_delta","token_delta","baseline_checks_against_engine")
    total={k:sum(r[k] for r in rows) for k in keys}
    assert total["meetings"]==26143 and total["speech_records"]==1747478
    assert total["before_analyzed"]==1664824 and total["after_analyzed"]==1662740
    assert total["gained_count"]-total["lost_count"]==total["speech_delta"]==-2084
    assert total["token_delta"]==-22880
    def target_summary(r):
        t=r["target"];return {"year":r["year"],**{k:t[k] for k in ("literal_occurrences","matched_transition_pairs","unmatched_token_span_sides","retained_before","retained_after","suppression_before","suppression_after","literal_speech_candidate_counts")},"transitions":t["transitions"][:15]}
    result={"scope":"1890–1947","complete_years":58,"total":total,
            "excluded_before":combine(rows,"before_excluded"),"excluded_after":combine(rows,"after_excluded"),
            "lost_labels":combine(rows,"lost_labels"),"gained_labels":combine(rows,"gained_labels"),
            "lost_glyphs":combine(rows,"lost_glyphs"),"gained_glyphs":combine(rows,"gained_glyphs"),
            "targets":[target_summary(r) for r in rows if r["target"]["literal_occurrences"] or r["target"]["retained_before"] or r["target"]["retained_after"]],
            "largest_losses":sorted([{"year":r["year"],"lost":r["lost_count"],"gained":r["gained_count"],"net":r["speech_delta"],"top_lost_labels":sorted(r["lost_labels"].items(),key=lambda x:-x[1])[:8],"examples":r["lost_examples"][:3]} for r in rows],key=lambda r:r["net"])[:12],
            "review_samples":[s for r in rows for s in r["review_samples"]],
            "note":"Exact source-manifest and published count reconciliation; positive/negative membership events refer to retained baseline terms, not deleted original records. Literal-speech candidate counts are limited to bodies containing the target spelling; compound label counts may overlap. No rule change."}
    out=Path("effect-report");out.mkdir(exist_ok=True)
    (out/"summary.json").write_text(json.dumps(result,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
    print("ID11_EFFECT_VERIFIED "+json.dumps({**{k:v for k,v in result.items() if k not in {"targets","largest_losses","review_samples","lost_labels","gained_labels"}},"lost_labels":list(result["lost_labels"].items())[:25],"gained_labels":list(result["gained_labels"].items())[:25],"largest_losses":[{k:v for k,v in x.items() if k!="examples"} for x in result["largest_losses"]]},ensure_ascii=False),flush=True)
    for x in result["targets"]:
        if x["year"]>=1937: print("ID11_EFFECT_TARGET "+json.dumps(x,ensure_ascii=False),flush=True)
    for r in result["largest_losses"][:5]:
        print("ID11_EFFECT_EXAMPLES "+json.dumps({"year":r["year"],"examples":r["examples"]},ensure_ascii=False),flush=True)
    for r in result["review_samples"]:print("ID11_EFFECT_REVIEW "+json.dumps(r,ensure_ascii=False),flush=True)
if __name__=="__main__":main()
