"""ID-0.11.0: final 58-year integrated research policy.
Source-linked audit: 53097175874 (44 labels, 10 sampled years).
User approved the exact display exclusions and glyph equivalents; no
suppression of longer terms or modification of original archives.
"""
from pathlib import Path
import imperial_id10_policy as previous
from imperial_runner import replace_once

VERSION="ID-0.11.0"
CONTEXT_AUDIT_RUN=53097175874
BLOCKED=previous.BLOCKED
OBSERVED=previous.OBSERVED
ID3_RANK_ONLY=previous.ID3_RANK_ONLY
ID4_RANK_ONLY=previous.ID4_RANK_ONLY
ID5_RANK_ONLY=previous.ID5_RANK_ONLY
ID6_RANK_ONLY=previous.ID6_RANK_ONLY
ID7_RANK_ONLY=previous.ID7_RANK_ONLY
ID8_RANK_ONLY=previous.ID8_RANK_ONLY
ID9_RANK_ONLY=previous.ID9_RANK_ONLY
ID10_RANK_ONLY=previous.ID10_RANK_ONLY
ID11_RANK_ONLY=frozenset("""
キナ キマ スガ マスガ シマスト ソレ ヤウニ ノヤウニ 対シマシテハ 寧
""".split())
# 譽->誉 is required by the approved 榮譽->栄誉 mapping.
ORTHOGRAPHY={"亞":"亜","增":"増","榮":"栄","靜":"静","譽":"誉"}
SEARCH_WATCH=previous.SEARCH_WATCH|ID11_RANK_ONLY|{
    "亞","亜","增","増","榮","栄","靜","静","譽","誉","太","宗",
    "東亞","東亜","大東亞","大東亜","增産","増産","增產","増產",
    "榮譽","栄誉","榮養","栄養","營養","栄典","榮典","大東亜共栄圏",
    "タバコ","太皇太后","宗教","静粛","為替","為替相場","外国為替",
    "軍需","疎開","食糧","配給","憲法","憲法改正","日本国憲法",
    "農地改革","労働基準法","地方自治法","教育基本法","終戦","復員","引揚者","復興","大政翼賛会"
}
serialize_counter=previous.serialize_counter
write_json=previous.write_json
observe_for_run=previous.observe_for_run

def stage_code(base:Path,target:Path,version:str):
    assert version==VERSION
    previous.stage_code(base,target,previous.VERSION)
    p=target/"trends_normalize.py"
    text=replace_once(p.read_text(encoding="utf-8"),"ANALYSIS_REVISION = 'ID-0.10.0'","ANALYSIS_REVISION = 'ID-0.11.0'")
    text+="\n# ID-0.11.0 attested historical glyph equivalents\nORTHOGRAPHY.update(str.maketrans("+repr(ORTHOGRAPHY)+"))\n"
    p.write_text(text,encoding="utf-8")
    p=target/"trends_stopwords.py"
    text=p.read_text(encoding="utf-8")
    text+="\n# ID-0.11.0 exact display exclusions only\nDISPLAY_ONLY_STOP = DISPLAY_ONLY_STOP | frozenset("+repr(sorted(ID11_RANK_ONLY))+")\nDISPLAY_RANKING_STOP = RANKING_STOP | DISPLAY_ONLY_STOP\n"
    p.write_text(text,encoding="utf-8")
    p=target/"benchmark_trends_metrics.py"
    text=p.read_text(encoding="utf-8").replace("帝国議会独立研究 ID-0.10.0","帝国議会独立研究 ID-0.11.0")
    text=replace_once(text,'    detail={"version":1,','    report["method"]+=" ID-0.11.0で1890～1947年の58年を同一規則に統合。原典照合済みの10語を完全一致で表示ランキングから除外し、亞・增・榮・靜・譽を亜・増・栄・静・誉に統一する。太・宗・静の単字の追加除外は保留。旧字体の原文・検索参照・複合語を削除しない。為替の既存正規化は維持する。"\n    detail={"version":1,')
    p.write_text(text,encoding="utf-8")

def self_test():
    previous.self_test()
    assert len(ID11_RANK_ONLY)==10
    assert not ID11_RANK_ONLY & {"太","宗","静","栄","タバコ","東亜","大東亜","増産","栄誉","為替","為替相場","外国為替","宗教","太皇太后","静粛","キナ粉"}
    assert "東亞・增産・榮譽・靜粛・大東亞共榮圏・〓究".translate(str.maketrans(ORTHOGRAPHY))=="東亜・増産・栄誉・静粛・大東亜共栄圏・〓究"
    BLOCKED.clear();OBSERVED.clear()

if __name__=="__main__":self_test()
