"""ID-0.12.0: source-attested historic phrase rescue and exact display exclusions.

Audit 53108064290: same-source full 58-year reconciliation, including literal
大東亞/大東亜. Keep the ID-0.11.0 baseline tokenizer and raw source unchanged.
The four exact historic labels use replacement counts, not additive matches.
Distinct semantic labels may overlap (大東亜 and 大東亜省); each label is
counted at most once per literal occurrence.
"""
from collections import Counter
from itertools import product
from pathlib import Path
import imperial_id11_policy as previous
from imperial_runner import replace_once

VERSION="ID-0.12.0"
CONTEXT_AUDIT_RUN=53108064290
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
ID11_RANK_ONLY=previous.ID11_RANK_ONLY
ID12_RANK_ONLY=frozenset(("宗","太","隨ヒマシテ"))
LITERAL_VARIANTS={
    "大東亜":("大東亜",),
    "大東亜戦争":("大東亜戦争",),
    "大東亜共栄圏":("大東亜共栄圏","大東亜共栄圈"),
    "大東亜省":("大東亜省",),
}
LITERAL_TERMS=frozenset(LITERAL_VARIANTS)
# These are only exact candidate labels involved in the rescue. No global
# 圈->圏 mapping and no normalization of unrelated proper nouns.
OLD_GLYPHS={"亜":"亞","戦":"戰","争":"爭","栄":"榮","圏":"圈"}
REPLACED_LABELS=frozenset("".join(parts) for word in LITERAL_TERMS
    for parts in product(*[(c,OLD_GLYPHS[c]) if c in OLD_GLYPHS else (c,) for c in word]))
SEARCH_WATCH=previous.SEARCH_WATCH|ID12_RANK_ONLY|LITERAL_TERMS|REPLACED_LABELS|{
    "宗教","太皇太后","大東亜省総務局","大東亜省交易局","大東亜省南方事務局","東亜",
    "為替","為替相場","外国為替","タバコ","静","普通選挙"
}
serialize_counter=previous.serialize_counter
write_json=previous.write_json
observe_for_run=previous.observe_for_run

def literal_counts(modern):
    """Exact, non-overlapping occurrence count per label on analysis text."""
    if "大東亜" not in modern:return Counter()
    return Counter({word:n for word,variants in LITERAL_VARIANTS.items()
                    if (n:=sum(modern.count(v) for v in variants))})

def apply_literal_counts(modern,counts,nested,lexical,lexical_nested,phrase_words,person_terms,diagnostics):
    exact=literal_counts(modern)
    prior=REPLACED_LABELS & counts.keys()
    if not exact and not prior:return
    for label in REPLACED_LABELS:
        dropped=counts.pop(label,0)
        if dropped:diagnostics["id12_replaced_candidate_hits"]+=dropped
        lexical.pop(label,None)
        person_terms.pop(label,None)
        phrase_words.discard(label)
    # Former tokenizer spans cannot justify nesting of replacement labels.
    # Clear only incident edges; keep every non-target-to-non-target edge.
    for c in (nested,lexical_nested):
        for pair in list(c):
            if pair[0] in REPLACED_LABELS or pair[1] in REPLACED_LABELS:
                del c[pair]
    for word,n in exact.items():
        counts[word]=n
        lexical[word]=n
        phrase_words.add(word)
        diagnostics["id12_literal:"+word]+=n
        if word!="大東亜":
            # Exact containment. Different semantic labels can overlap, but
            # no label gets an additional hit from the morphological path.
            nested[("大東亜",word)]=n
            lexical_nested[("大東亜",word)]=n

def stage_code(base:Path,target:Path,version:str):
    assert version==VERSION
    previous.stage_code(base,target,previous.VERSION)
    p=target/"trends_normalize.py"
    text=replace_once(p.read_text(encoding="utf-8"),"ANALYSIS_REVISION = 'ID-0.11.0'","ANALYSIS_REVISION = 'ID-0.12.0'")
    p.write_text(text,encoding="utf-8")
    p=target/"trends_stopwords.py"
    text=p.read_text(encoding="utf-8")
    text+="\n# ID-0.12.0 exact display exclusions only\nDISPLAY_ONLY_STOP = DISPLAY_ONLY_STOP | frozenset("+repr(sorted(ID12_RANK_ONLY))+")\nDISPLAY_RANKING_STOP = RANKING_STOP | DISPLAY_ONLY_STOP\n"
    p.write_text(text,encoding="utf-8")
    p=target/"trends_metrics.py"
    text=replace_once(p.read_text(encoding="utf-8"),"from collections import Counter, defaultdict","from collections import Counter, defaultdict\nfrom imperial_id12_policy import apply_literal_counts")
    # Do not touch baseline construction or the no-terms decision.
    text=replace_once(text,"        if has_baseline:\n            if not nonperson_baseline:",
        "        if has_baseline:\n            apply_literal_counts(modern,counts,nested,lexical,lexical_nested,phrase_words,person_terms,diagnostics)\n            if not nonperson_baseline:")
    p.write_text(text,encoding="utf-8")
    p=target/"benchmark_trends_metrics.py"
    text=p.read_text(encoding="utf-8").replace("帝国議会独立研究 ID-0.11.0","帝国議会独立研究 ID-0.12.0")
    text=replace_once(text,"from collections import Counter,defaultdict","from collections import Counter,defaultdict\nfrom imperial_id12_policy import LITERAL_TERMS")
    text=replace_once(text,"protected=PROTECTED | AUDIT_PROTECTED | tokenizer.name_protected",
        "protected=PROTECTED | AUDIT_PROTECTED | tokenizer.name_protected | LITERAL_TERMS")
    text=replace_once(text,'    detail={"version":1,','    report["method"]+=" ID-0.12.0は宗・太・隨ヒマシテを完全一致で表示順位から外す。大東亜・大東亜戦争・大東亜共栄圏・大東亜省の4語は分析テキスト中の文字列一致数で既存候補数を置換し、同一語を形態素由来の候補に重ねて加算しない。異なる語の包含は許容。原文、形態素分母、解析対象発言は変更しない。共栄圈はこの名称だけ共栄圏に統一。"\n    detail={"version":1,')
    p.write_text(text,encoding="utf-8")

def self_test():
    previous.self_test()
    assert len(ID12_RANK_ONLY)==3
    assert not ID12_RANK_ONLY & (LITERAL_TERMS|{"宗教","太皇太后","静","東亜","タバコ","為替"})
    body="大東亜戦争、大東亜共栄圈、大東亜共栄圏、大東亜省、大東亜。大東亜戦争"
    expected=Counter({"大東亜":6,"大東亜戦争":2,"大東亜共栄圏":2,"大東亜省":1})
    assert literal_counts(body)==expected
    counts=Counter({"大東亜":9,"大東亞":2,"大東亜共栄圈":1,"東亜":4,"鉄道":3})
    nested=Counter({("東亜","大東亜"):4,("鉄道","鉄道省"):2})
    lexical=Counter(counts);ln=Counter(nested);phrases=set(counts);person=Counter({"大東亜":1,"太田":2});d=Counter()
    apply_literal_counts(body,counts,nested,lexical,ln,phrases,person,d)
    assert counts==expected|Counter({"東亜":4,"鉄道":3})
    assert not (REPLACED_LABELS-LITERAL_TERMS)&counts.keys()
    assert nested[("鉄道","鉄道省")]==2 and ("東亜","大東亜") not in nested
    assert person=={"太田":2}
    assert all(d["id12_literal:"+w]==n for w,n in expected.items())
    empty=Counter({"大東亜":3,"会社":1});dummy=Counter()
    apply_literal_counts("会社",empty,Counter(),Counter(),Counter(),set(),Counter(),dummy)
    assert empty=={"会社":1}
    BLOCKED.clear();OBSERVED.clear()

if __name__=="__main__":self_test()
