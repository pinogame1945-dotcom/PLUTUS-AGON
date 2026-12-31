"""ID-0.10.0: 50-year integrated policy.
Context audit 53032203028: 40 labels, 979 selected year-scoped source
utterances, nonrandom diagnostic sampling. Preserve raw and search data;
only new spelling equivalences and one exact lexical alias change analysis.
"""
from pathlib import Path
import imperial_id9_policy as previous
from imperial_runner import replace_once

VERSION="ID-0.10.0"
CONTEXT_AUDIT_RUN=53032203028
BLOCKED=previous.BLOCKED
OBSERVED=previous.OBSERVED
ID3_RANK_ONLY=previous.ID3_RANK_ONLY
ID4_RANK_ONLY=previous.ID4_RANK_ONLY
ID5_RANK_ONLY=previous.ID5_RANK_ONLY
ID6_RANK_ONLY=previous.ID6_RANK_ONLY
ID7_RANK_ONLY=previous.ID7_RANK_ONLY
ID8_RANK_ONLY=previous.ID8_RANK_ONLY
ID9_RANK_ONLY=previous.ID9_RANK_ONLY
# Sampled principally as grammar or split inflections; genuine names,
# standalone nouns and other meanings can coexist. Do not delete search labels.
ID10_RANK_ONLY=frozenset("""
仰 シマシテハ ダト シマシテモ タイト ソコデ 洵 キタイト 進 思
マスト ヒマシテ ルカ リマスル 衞 衛 殖 有 コトニナッテ
""".split())
ORTHOGRAPHY={"衞":"衛","爲":"為"}
# Audit linked the dictionary label 為替え to the original spelling 爲替.
LEXICAL_ALIASES={"為替え":"為替"}
SEARCH_WATCH=previous.SEARCH_WATCH|ID10_RANK_ONLY|{
    "為替","為替え","爲替","為替相場","衛生","衞生","衛生組合","衞生組合","防衛","防衞",
    "信仰","推進","拓殖","殖産","殖產","所有","満洲","満洲国","満洲事変","統制",
    "国家総動員","国家総動員法","軍需","戦時","組合","国際連盟","農村","タバコ"
}
serialize_counter=previous.serialize_counter
write_json=previous.write_json
observe_for_run=previous.observe_for_run

def stage_code(base:Path,target:Path,version:str):
    assert version==VERSION
    previous.stage_code(base,target,previous.VERSION)
    p=target/"trends_normalize.py"
    text=replace_once(p.read_text(encoding="utf-8"),"ANALYSIS_REVISION = 'ID-0.9.0'","ANALYSIS_REVISION = 'ID-0.10.0'")
    text+="\n# ID-0.10.0 attested historical glyph equivalents\nORTHOGRAPHY.update(str.maketrans("+repr(ORTHOGRAPHY)+"))\nALIASES.update("+repr(LEXICAL_ALIASES)+")\nPROTECTED = PROTECTED | frozenset("+repr(sorted(LEXICAL_ALIASES.values()))+")\n"
    p.write_text(text,encoding="utf-8")
    p=target/"trends_core.py"
    text=p.read_text(encoding="utf-8")
    text+="\n# ID-0.10.0 source-attested exact lexical alias\nTERM_ALIASES.update("+repr(LEXICAL_ALIASES)+")\n"
    p.write_text(text,encoding="utf-8")
    p=target/"trends_stopwords.py"
    text=p.read_text(encoding="utf-8")
    text+="\n# ID-0.10.0 exact display exclusions only\nDISPLAY_ONLY_STOP = DISPLAY_ONLY_STOP | frozenset("+repr(sorted(ID10_RANK_ONLY))+")\nDISPLAY_RANKING_STOP = RANKING_STOP | DISPLAY_ONLY_STOP\n"
    p.write_text(text,encoding="utf-8")
    p=target/"benchmark_trends_metrics.py"
    text=p.read_text(encoding="utf-8").replace("帝国議会独立研究 ID-0.9.0","帝国議会独立研究 ID-0.10.0")
    text=replace_once(text,'    detail={"version":1,','    report["method"]+=" ID-0.10.0で1890～1939年を同一規則に統合。原典照合済みの文語断片を表示ランキングから外し、衞・爲の旧字体と為替の表記を統一する。衛生組合・拓殖・殖産・信仰等の複合語は残す。原文を改変しない。"\n    detail={"version":1,')
    p.write_text(text,encoding="utf-8")

def self_test():
    previous.self_test()
    assert len(ID10_RANK_ONLY)==19
    assert not ID10_RANK_ONLY & {"衛生","衛生組合","防衛","信仰","推進","拓殖","殖産","所有","為替","為替相場","タバコ","スト","国家総動員法"}
    assert "衞生組合・防衞・爲替・〓究".translate(str.maketrans(ORTHOGRAPHY))=="衛生組合・防衛・為替・〓究"
    assert LEXICAL_ALIASES["為替え"]=="為替"
    BLOCKED.clear();OBSERVED.clear()
if __name__=="__main__":self_test()
