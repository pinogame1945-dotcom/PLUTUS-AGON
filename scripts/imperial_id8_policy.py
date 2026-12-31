"""ID-0.8.0: exact presentation-only exclusions, 1920–1929 holdout.
The ID-0.7.0 tokenization, search index, nesting and source rules remain fixed.
No source text, lexical candidate or search count is deleted by this change.
"""
from pathlib import Path
import imperial_id7_policy as previous
from imperial_runner import replace_once

VERSION="ID-0.8.0"
CONTEXT_AUDIT_RUN=previous.CONTEXT_AUDIT_RUN
BLOCKED=previous.BLOCKED
OBSERVED=previous.OBSERVED
ID3_RANK_ONLY=previous.ID3_RANK_ONLY
ID4_RANK_ONLY=previous.ID4_RANK_ONLY
ID5_RANK_ONLY=previous.ID5_RANK_ONLY
ID6_RANK_ONLY=previous.ID6_RANK_ONLY
ID7_RANK_ONLY=previous.ID7_RANK_ONLY
ID8_RANK_ONLY=frozenset(("マス","デモ"))
SEARCH_WATCH=previous.SEARCH_WATCH|ID8_RANK_ONLY|{"デモ行進","鱒","普通選挙","治安維持法","震災","金融恐慌"}
serialize_counter=previous.serialize_counter
write_json=previous.write_json
observe_for_run=previous.observe_for_run

def stage_code(base:Path,target:Path,version:str):
    assert version==VERSION
    previous.stage_code(base,target,previous.VERSION)
    p=target/"trends_normalize.py"
    text=replace_once(p.read_text(encoding="utf-8"),"ANALYSIS_REVISION = 'ID-0.7.0'","ANALYSIS_REVISION = 'ID-0.8.0'")
    p.write_text(text,encoding="utf-8")
    p=target/"trends_stopwords.py"
    text=p.read_text(encoding="utf-8")
    # Keep rankable() and RANKING_STOP unchanged: both affect nested pruning.
    text+="\n# ID-0.8.0 presentation only; no candidate or search suppression\nDISPLAY_ONLY_STOP = frozenset("+repr(sorted(ID8_RANK_ONLY))+")\nDISPLAY_RANKING_STOP = RANKING_STOP | DISPLAY_ONLY_STOP\ndef display_rankable(word):\n    return rankable(word) and word not in DISPLAY_ONLY_STOP\n"
    p.write_text(text,encoding="utf-8")
    p=target/"trends_metrics.py"
    text=p.read_text(encoding="utf-8")
    text=replace_once(text,"from trends_stopwords import content_term, rankable, boundary_filler, RESTORED_TOPICS, RANKING_STOP","from trends_stopwords import content_term, rankable, boundary_filler, RESTORED_TOPICS, RANKING_STOP, display_rankable")
    for before,after in [
        ("if rankable(w)),key=", "if display_rankable(w)),key="),
        ("if not rankable(w):continue","if not display_rankable(w):continue"),
        ("if rankable(w) and where(w)","if display_rankable(w) and where(w)"),
    ]:
        text=replace_once(text,before,after)
    p.write_text(text,encoding="utf-8")
    p=target/"trends_public.py"
    text=p.read_text(encoding="utf-8")
    text=replace_once(text,"from trends_stopwords import rankable, RANKING_STOP","from trends_stopwords import display_rankable, DISPLAY_RANKING_STOP")
    text=replace_once(text,"if n and rankable(w):","if n and display_rankable(w):")
    text=replace_once(text,"sorted(RANKING_STOP)","sorted(DISPLAY_RANKING_STOP)")
    p.write_text(text,encoding="utf-8")
    p=target/"benchmark_trends_metrics.py"
    text=p.read_text(encoding="utf-8").replace("帝国議会独立研究 ID-0.7.0","帝国議会独立研究 ID-0.8.0")
    text=replace_once(text,"from trends_stopwords import HARD_NOISE, RANKING_STOP,","from trends_stopwords import HARD_NOISE, DISPLAY_RANKING_STOP, RANKING_STOP,")
    text=replace_once(text,'"ranking_only":sorted(RANKING_STOP)','"ranking_only":sorted(DISPLAY_RANKING_STOP)')
    text=replace_once(text,'    detail={"version":1,','    report["method"]+=" ID-0.8.0ではマス・デモの完全一致のみ表示ランキングから外す。形態素解析・検索・複合語処理は前版と同一。1920～1929年を新規評価する。"\n    detail={"version":1,')
    p.write_text(text,encoding="utf-8")

def self_test():
    previous.self_test()
    assert ID8_RANK_ONLY=={"マス","デモ"}
    for s,right in (("マス","ノ漁業"),("デモ","参加"),("デモ行進",""),("鱒",""),("普通選挙","")):
        assert not observe_for_run(s,s,("名詞",),following=right)
    BLOCKED.clear();OBSERVED.clear()

if __name__=="__main__":self_test()
