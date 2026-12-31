"""ID-0.9.0: 40-year integrated policy.
Source-linked evidence: 53026592106 (1919–1929), 35 retained labels,
771 unique year-scoped selected source utterances. Samples are nonrandom.
Exact isolated labels only; keep lexical/search processing unchanged except
the attested old/new glyph equivalence 讓 -> 譲 in analysis text.
"""
from pathlib import Path
import imperial_id8_policy as previous
from imperial_runner import replace_once

VERSION="ID-0.9.0"
CONTEXT_AUDIT_RUN=53026592106
BLOCKED=previous.BLOCKED
OBSERVED=previous.OBSERVED
ID3_RANK_ONLY=previous.ID3_RANK_ONLY
ID4_RANK_ONLY=previous.ID4_RANK_ONLY
ID5_RANK_ONLY=previous.ID5_RANK_ONLY
ID6_RANK_ONLY=previous.ID6_RANK_ONLY
ID7_RANK_ONLY=previous.ID7_RANK_ONLY
ID8_RANK_ONLY=previous.ID8_RANK_ONLY
# Observed as discourse fragments or typographic line-break remnants.
# Ambiguous short labels may occasionally be real names, places or nouns;
# preserve their search data and all longer compounds. Exact display only.
ID9_RANK_ONLY=frozenset("""
フノデアリマス アリマス デア サレテ レテ タル アル リマ ガアル
ノデアリマス デアリ デアリマ シマ イト シテモ ヒタイト ソレガ
トシテハ キハ 讓 譲
""".split())
ORTHOGRAPHY={"讓":"譲"}
SEARCH_WATCH=previous.SEARCH_WATCH|ID9_RANK_ONLY|{
    "委譲","委讓","地租委譲","地租委讓","両税委譲","兩税委讓","譲渡","讓渡","譲与","讓與",
    "譲歩","讓步","譲歩主義","讓步主義","選挙権","普通選挙","選挙法","選挙区","治安維持法","震災","労働組合","鉄道","公債"
}
serialize_counter=previous.serialize_counter
write_json=previous.write_json
observe_for_run=previous.observe_for_run

def stage_code(base:Path,target:Path,version:str):
    assert version==VERSION
    previous.stage_code(base,target,previous.VERSION)
    p=target/"trends_normalize.py"
    text=replace_once(p.read_text(encoding="utf-8"),"ANALYSIS_REVISION = 'ID-0.8.0'","ANALYSIS_REVISION = 'ID-0.9.0'")
    text+="\n# ID-0.9.0 historical glyph equivalence in analysis text\nORTHOGRAPHY.update(str.maketrans("+repr(ORTHOGRAPHY)+"))\n"
    p.write_text(text,encoding="utf-8")
    p=target/"trends_stopwords.py"
    text=p.read_text(encoding="utf-8")
    text+="\n# ID-0.9.0 exact display exclusions; untouched search and nesting gates\nDISPLAY_ONLY_STOP = DISPLAY_ONLY_STOP | frozenset("+repr(sorted(ID9_RANK_ONLY))+")\nDISPLAY_RANKING_STOP = RANKING_STOP | DISPLAY_ONLY_STOP\n"
    p.write_text(text,encoding="utf-8")
    p=target/"benchmark_trends_metrics.py"
    text=p.read_text(encoding="utf-8").replace("帝国議会独立研究 ID-0.8.0","帝国議会独立研究 ID-0.9.0")
    text=text.replace("1920～1929年を新規評価する。","1920～1929年で新規評価した。")
    text=replace_once(text,'    detail={"version":1,','    report["method"]+=" ID-0.9.0で1890～1929年を同じ規則に統合。原典で確認した文語断片と単字を完全一致で表示ランキングから外す。讓は譲に統一するが、地租委譲・譲渡等の複合語は保持する。原文・検索データを削除しない。"\n    detail={"version":1,')
    p.write_text(text,encoding="utf-8")

def self_test():
    previous.self_test()
    assert len(ID9_RANK_ONLY)==21
    assert not ID9_RANK_ONLY & {"地租委譲","委譲","譲渡","譲与","譲歩","スト","タバコ","デモ行進","鱒","普通選挙"}
    assert "地租委讓・讓渡・讓歩・〓究".translate(str.maketrans(ORTHOGRAPHY))=="地租委譲・譲渡・譲歩・〓究"
    BLOCKED.clear();OBSERVED.clear()
if __name__=="__main__":self_test()
