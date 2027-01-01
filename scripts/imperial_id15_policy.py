"""ID-0.15.0: source-attested full terms and names; rank-only fragment cleanup.

Do not alter source, token denominator, or person metadata. Count verified raw
spellings per analyzed speech, replacing the count of each canonical label.
Other literal spellings and ambiguous pieces remain available for search.
"""
from collections import Counter
from itertools import product
from pathlib import Path
import re
import imperial_id14_policy as base14
from imperial_id14_policy import *
from imperial_runner import replace_once

VERSION="ID-0.15.0"
BASE14_BLOB="308ecb9b2fada56a3a4e4ccba82bd428c98a5e96"
REVIEW_RUN=53133918759
# This is a narrow literal dictionary, not a global character conversion.
GLYPH_VARIANTS={"国":"國","脳":"腦","専":"專","売":"賣","励":"勵","奨":"奬",
 "斎":"齋","伝":"傳","災":"災","台":"臺","阪":"坂","郎":"郞","清":"淸",
 "弥":"彌","浜":"濱","辺":"邊","帰":"歸","虚":"虛","枢":"樞","券":"劵",
 "蔵":"藏","広":"廣","増":"增","総":"總","内":"內","会":"會","鉄":"鐵",
 "横":"橫","鶴":"鶴"}
def spellings(w):
    return tuple(sorted(set("".join(p) for p in product(*[(c,GLYPH_VARIANTS[c]) if c in GLYPH_VARIANTS else (c,) for c in w]))))
# Full terms confirmed via previous audit and additional archive samples.
TOPIC_TERMS=frozenset("""
樟脳 樟脳油 樟脳専売法 粗製樟脳 露探 露探事件 航海奨励法 造船奨励法
斎館 斎服 震火災 震災手形 台鮮米 阪鶴線 京鶴線 土鶴線 阪鶴鉄道
小名浜 横浜 理蕃 理蕃事業 蕃界 蕃人 商品券 帰化 虚偽 枢要
""".split())
# Exact full names, with no assignment of bare given names to a person.
PERSON_TERMS=frozenset("""
星亨 原敬 高橋是清 元田肇 鈴木富士弥 竹下文隆 永田良吉 安藤正純
加藤友三郎 粕谷義三 川原茂輔 久原房之助 浜田国松 田中祐四郎 富田幸次郎 三宅正一
""".split())
RESTORE_VARIANTS={w:spellings(w) for w in TOPIC_TERMS|PERSON_TERMS}
# Only full, official-title-qualified OCR lacuna, not a bare 高橋是.
RESTORE_VARIANTS["高橋是清"]+=spellings("内閣総理大臣子爵高橋是〓")
# Historical geographic expression and explicitly Czech military context.
# 西伯利 appears in full spellings of Siberia; 西伯 alone could name other places.
RESTORE_VARIANTS["シベリア"]=("シベリア","西伯利")
# Count the old Czecho-Slovak form in its documented context, not English check.
RESTORE_VARIANTS["チェコ"]=("チェコ","チエック軍","チエック」軍","チエック、スロバック","チエック・スロバック")
RESTORE_TERMS=frozenset(RESTORE_VARIANTS)
# No removal from raw/search vocab. Literal alternate labels excluded from display
# only when they are alternate surface forms for same concept, not context strings.
ALIASED_RANK_ONLY=frozenset(
    v for w,vs in RESTORE_VARIANTS.items() for v in vs
    if v!=w and "〓" not in v and v not in ("チエック軍","チエック」軍","チエック、スロバック","チエック・スロバック")
) - RESTORE_TERMS
# The old labels were protected previously; their underlying search counts
# remain intact. Only the default ranking adopts the canonical representation.
CANONICAL_OLD=frozenset(("チエック","西伯利","商品劵","歸化","虛偽","樞要"))
GRAMMAR=frozenset("ミマス 多数ト ンド 選挙区ハ 如ク改め 依リ別冊 存ズルノデアリマス 陳 亘 占い くば もつ 寔 本官 やく".split())
DOCUMENT=frozenset("衆議院送付 別冊 右議案 法中 各号 参考送付 載録 笑声 本会".split())
FRAGMENTS=frozenset("樟 探 奨 齋 宣 傳 震 鮮 修 鶴 濱 曾 西伯".split())
NAME_FRAGMENTS=frozenset("敬 是 肇 巖 昌 武 高橋是 鈴木富士 義一 文隆 良吉 正純 亨 友三 加藤友三 義三 茂輔 房之助 国松 祐四 幸次 富田幸次 正一".split())
# 蕃 may be an independent historical usage. 桂・原・森・張 can be real surnames.
# 買い・借り remain until contextual evidence warrants targeted handling.
HOLD=frozenset("桂 原 森 張 蕃 買い 借り".split())
NEW_RANK_ONLY=GRAMMAR|DOCUMENT|FRAGMENTS|NAME_FRAGMENTS|CANONICAL_OLD|ALIASED_RANK_ONLY
ID15_RANK_ONLY=base14.ID14_RANK_ONLY|NEW_RANK_ONLY
PROTECTED_REVIEW=(base14.PROTECTED_REVIEW-CANONICAL_OLD)|RESTORE_TERMS
SEARCH_WATCH=base14.SEARCH_WATCH|ID15_RANK_ONLY|RESTORE_TERMS|HOLD

def extra_display_stop(w):
    if w in RESTORE_TERMS or w in HOLD:return False
    if w in ID15_RANK_ONLY:return True
    return base14.extra_display_stop(w)

# One count per occurrence of each label. Different historical concepts may
# overlap (樟脳 / 樟脳油); no duplicate on top of the tokenizer count.
# A first-character prefilter prevents needless scans.
GROUPED={}
for w,vs in RESTORE_VARIANTS.items():
    for v in set(vs):
        GROUPED.setdefault(v[0],[]).append((w,v))
def restore_counts(body):
    result=Counter()
    for ch,entries in GROUPED.items():
        if ch not in body:continue
        for w,v in entries:
            n=body.count(v)
            if n:result[w]+=n
    return result

# Independent oracle uses alternation grouped per canonical term, not the
# production first-character indexed substring counter.
ORACLE={w:re.compile("|".join(re.escape(v) for v in sorted(set(vs),key=lambda v:(-len(v),v)))) for w,vs in RESTORE_VARIANTS.items()}
def oracle_counts(body):
    return Counter({w:n for w,p in ORACLE.items() if (n:=sum(1 for _ in p.finditer(body)))})

def apply_restore(body,counts,nested,lexical,lexical_nested,phrase_words,person_terms,name_protected,diagnostics):
    exact=restore_counts(body)
    affected=RESTORE_TERMS & counts.keys() | exact.keys()
    if not affected:return
    # On a canonical target, trust actual source spelling, not a morpheme guess.
    # Alternate spellings remain indexed; the rank policy avoids double display.
    for w in affected:
        dropped=counts.pop(w,0)
        if dropped:diagnostics["id15_replaced_candidate_hits"]+=dropped
        lexical.pop(w,None);person_terms.pop(w,None)
        phrase_words.discard(w)
        name_protected.discard(w)
    for c in (nested,lexical_nested):
        for pair in list(c):
            if pair[0] in affected or pair[1] in affected:del c[pair]
    for w,n in exact.items():
        counts[w]=n;lexical[w]=n;phrase_words.add(w)
        if w in PERSON_TERMS:
            person_terms[w]=n;name_protected.add(w)
        diagnostics["id15_literal:"+w]+=n

def stage_code(base:Path,target:Path,version:str):
    assert version==VERSION
    base14.stage_code(base,target,base14.VERSION)
    p=target/"trends_normalize.py"
    s=replace_once(p.read_text(encoding="utf-8"),"ANALYSIS_REVISION = 'ID-0.14.0'","ANALYSIS_REVISION = 'ID-0.15.0'")
    s+="\n# ID-0.15.0: protect source-attested full terms from nested pruning\nPROTECTED = PROTECTED | frozenset("+repr(sorted(RESTORE_TERMS))+")\n"
    p.write_text(s,encoding="utf-8")
    p=target/"trends_stopwords.py"
    s=p.read_text(encoding="utf-8")
    s+="\nfrom imperial_id15_policy import ID15_RANK_ONLY, extra_display_stop\nDISPLAY_ONLY_STOP = DISPLAY_ONLY_STOP | ID15_RANK_ONLY\nDISPLAY_RANKING_STOP = RANKING_STOP | DISPLAY_ONLY_STOP\ndef display_rankable(word):\n    return rankable(word) and word not in DISPLAY_ONLY_STOP and not extra_display_stop(word)\n"
    p.write_text(s,encoding="utf-8")
    p=target/"trends_public.py"
    s=replace_once(p.read_text(encoding="utf-8"),"from imperial_id14_policy import extra_display_stop","from imperial_id15_policy import extra_display_stop")
    s=s.replace("辞書の人名判定形態素または連続する姓・名の出現回数。","辞書の人名判定形態素・連続する姓と名・原文確認済の完全な人名表記の出現回数。")
    p.write_text(s,encoding="utf-8")
    p=target/"trends_metrics.py"
    s=replace_once(p.read_text(encoding="utf-8"),"from imperial_id14_policy import apply_history_literals","from imperial_id14_policy import apply_history_literals\nfrom imperial_id15_policy import apply_restore")
    anchor="            apply_history_literals(modern,counts,nested,lexical,lexical_nested,phrase_words,person_terms,diagnostics)"
    s=replace_once(s,anchor,anchor+"\n            apply_restore(body,counts,nested,lexical,lexical_nested,phrase_words,person_terms,name_protected,diagnostics)")
    p.write_text(s,encoding="utf-8")
    p=target/"benchmark_trends_metrics.py"
    s=p.read_text(encoding="utf-8").replace("帝国議会独立研究 ID-0.14.0","帝国議会独立研究 ID-0.15.0")
    s=replace_once(s,'    detail={"version":1,','    report["method"]+=" ID-0.15.0は原文で確認した完全な歴史語・人名の出現数を、候補の重複を加算せず置換する。文法・書式断片、確認済の人名断片・表記揺れはランキングだけから除外する。本文・原典・分母・検索用の旧表記は維持する。"\n    detail={"version":1,')
    p.write_text(s,encoding="utf-8")

def self_test():
    base14.self_test()
    assert not ID15_RANK_ONLY & PROTECTED_REVIEW
    assert all(extra_display_stop(w) for w in GRAMMAR|DOCUMENT|FRAGMENTS|NAME_FRAGMENTS|CANONICAL_OLD)
    assert all(not extra_display_stop(w) for w in HOLD|RESTORE_TERMS|PROTECTED_REVIEW)
    text="粗製樟腦樟腦油專賣法。露探事件。航海奬勵法。元田肇、星亨、鈴木富士彌。加藤友三郞。內閣總理大臣子爵高橋是〓殿。高橋是清。高橋是。西伯利亞。チエック、スロバック。チエック。商品劵。歸化。虛偽。樞要。"
    expected=restore_counts(text)
    assert expected==oracle_counts(text),expected
    assert expected["樟脳"]==2 and expected["樟脳油"]==1 and expected["高橋是清"]==2
    assert expected["チェコ"]==1 and expected["シベリア"]==1
    assert all(expected[w]==1 for w in ("露探","露探事件","航海奨励法","元田肇","星亨","鈴木富士弥","加藤友三郎","商品券","帰化","虚偽","枢要"))
    c=Counter({"樟脳":9,"探":4,"元田肇":5,"元田":3,"敬":1,"銀行":7})
    n=Counter({("樟脳","樟脳油"):2,("銀行","銀行法"):1})
    l=Counter(c);ln=Counter(n);ph=set(c);pe=Counter({"元田肇":5});np=set(pe);d=Counter()
    apply_restore(text,c,n,l,ln,ph,pe,np,d)
    assert all(c[w]==v for w,v in expected.items())
    assert c["探"]==4 and c["元田"]==3 and c["敬"]==1 and c["銀行"]==7
    assert pe["元田肇"]==1 and "高橋是清" in np and n=={("銀行","銀行法"):1}
    BLOCKED.clear();OBSERVED.clear()

if __name__=="__main__":self_test()
