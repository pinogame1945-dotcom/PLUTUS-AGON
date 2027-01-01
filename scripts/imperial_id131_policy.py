"""ID-0.13.1 — source-attested lexical alias repair for the ID-0.13.0 gate.

The 1901 archive uses 麥酒(ビール) in the same sentence and 麥酒稅法 in
legislation. ID-0.13.0's 麥 -> 麦 glyph update changed Sudachi's output
label from ビール to 麦酒. Consolidate exact lexical labels before
candidate counting, not post-threshold aggregate addition. Do not rewrite
source text or arbitrarily replace substrings of organization names.
"""
from pathlib import Path
import imperial_id13_policy as base13
from imperial_id13_policy import *
from imperial_runner import replace_once

VERSION="ID-0.13.1"
BASE13_BLOB="f1b5600aad759b26e4ee4466dffff377d7b3a280"
BEER_ALIASES={
    "麦酒":"ビール","麥酒":"ビール",
    "麦酒税":"ビール税","麥酒税":"ビール税",
    "麦酒税法":"ビール税法","麥酒税法":"ビール税法",
    "麦酒税法案":"ビール税法案","麥酒税法案":"ビール税法案",
}
SEARCH_WATCH=base13.SEARCH_WATCH|frozenset(BEER_ALIASES)|frozenset(BEER_ALIASES.values())

def stage_code(base:Path,target:Path,version:str):
    assert version==VERSION
    base13.stage_code(base,target,base13.VERSION)
    p=target/"trends_normalize.py"
    s=replace_once(p.read_text(encoding="utf-8"),"ANALYSIS_REVISION = 'ID-0.13.0'","ANALYSIS_REVISION = 'ID-0.13.1'")
    s+="\n# ID-0.13.1 exact lexical aliases, no source text rewrite\nALIASES.update("+repr(BEER_ALIASES)+")\nPROTECTED = PROTECTED | frozenset(('ビール',))\n"
    p.write_text(s,encoding="utf-8")
    p=target/"trends_core.py"
    s=p.read_text(encoding="utf-8")
    s+="\n# Shared by normalize_term and piece_form before span extraction\nTERM_ALIASES.update("+repr(BEER_ALIASES)+")\n"
    p.write_text(s,encoding="utf-8")
    p=target/"benchmark_trends_metrics.py"
    s=p.read_text(encoding="utf-8").replace("帝国議会独立研究 ID-0.13.0","帝国議会独立研究 ID-0.13.1")
    s=replace_once(s,'    detail={"version":1,','    report["method"]+=" ID-0.13.1では1901年原典の麥酒(ビール)・麥酒稅法を根拠に麦酒・麥酒および確認した税法関連の完全一致語彙をビール系に統合する。形態素候補の段階で統合し、重複加算や固有名称の部分置換はしない。原典・発言者・旧字体統一・不要語判定は維持する。"\n    detail={"version":1,')
    p.write_text(s,encoding="utf-8")

def self_test():
    base13.self_test()
    assert BEER_ALIASES["麦酒"]==BEER_ALIASES["麥酒"]=="ビール"
    assert BEER_ALIASES["麦酒税法"]=="ビール税法"
    assert "日本麦酒" not in BEER_ALIASES and "大麦" not in BEER_ALIASES
    assert all(not extra_display_stop(w) for w in BEER_ALIASES.values())
    BLOCKED.clear();OBSERVED.clear()

if __name__=="__main__":self_test()
