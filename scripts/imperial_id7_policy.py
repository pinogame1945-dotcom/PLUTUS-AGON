"""ID-0.7.0: 1890–1919 integrated historical-text refinement.
Evidence: source audit 53020074217, 74 labels, 3940 selected utterances.
The sample is diagnostic, not a statistically representative accuracy test.
No source text or metadata is rewritten.
"""
from pathlib import Path
import imperial_id6_policy as previous
import imperial_id5_policy as id5
from imperial_runner import WATCH as BASE_WATCH, replace_once

VERSION="ID-0.7.0"
CONTEXT_AUDIT_RUN=53020074217
BLOCKED=previous.BLOCKED
OBSERVED=previous.OBSERVED
ID3_RANK_ONLY=previous.ID3_RANK_ONLY
ID4_RANK_ONLY=previous.ID4_RANK_ONLY
ID5_RANK_ONLY=previous.ID5_RANK_ONLY
ID6_RANK_ONLY=previous.ID6_RANK_ONLY
serialize_counter=previous.serialize_counter
write_json=previous.write_json

# Exact grammatical fragments verified against original utterances.
FORMS=frozenset("""
ルノデアリマス デアリマスガ デアリマスカラ デアリマシテ
キマシテモ シタイト シテハ シマスガ ソレニ マシテ
""".split())
PRECEDING={
    ("上ゲ","上ゲ"):("申",),
    ("上ゲテ","上ゲテ"):("申",),
    ("シナガラ","シナガラ"):("併",),
    ("テノ","テノ"):("於","付","就"),
    ("ラヌ","ラヌ"):("居","減","知"),
    ("ルベク","ルベク"):("成",),
}
BOTH={
    ("ムヲ","ムヲ"):(("已",),("得",)),
    ("カラウト","カラウト"):(("宜",),("思","云")),
}
# Exact agenda ranking exclusions only, leaving search labels available.
# A lone 究 often follows an illegible glyph; never guess the missing glyph.
# Preserve short ambiguous labels, names, fish, strikes, demonstrations.
ID7_RANK_ONLY=frozenset("""
究 名呈出 呈出 拍手起ル 居ルノデアリマス サレテ居 居リマ
已ムヲ 於キマシテモ 成ベク 申上ゲテ ル次第 希望イタシマス
座イマスガ 座イマスカラ 座イマシテ
""".split())
ORTHOGRAPHY={"舉":"挙","擧":"挙","擇":"択","輕":"軽"}
WATCH=FORMS|frozenset(k[0] for k in PRECEDING)|frozenset(k[0] for k in BOTH)|{"アル","思"}
SEARCH_WATCH=previous.SEARCH_WATCH|WATCH|ID7_RANK_ONLY|{
    "選挙","選舉","選擧","普通選挙","普通選舉","普通選擧",
    "選挙法","選舉法","選擧法","選挙区","選舉区","選擧区","舉区","擧区","挙区",
    "研究","研究所","採択","採擇","軽便鉄道","輕便鉄道",
    "労働","労働組合","労働者","朝鮮","請願","学校","米価","物価","開墾","タル"
}
def observe_for_run(surface,label,pos,following="",preceding=""):
    if previous.observe_for_run(surface,label,pos,following,preceding):return True
    key=(label,surface)
    if label in WATCH and label not in previous.WATCH and label not in id5.WATCH and label not in BASE_WATCH:
        OBSERVED[(label,surface,"/".join(pos))]+=1
    hit=label==surface and label in FORMS
    hit|=any(preceding.endswith(x) for x in PRECEDING.get(key,()))
    if key in BOTH:
        left,right=BOTH[key]
        hit|=preceding.endswith(left) and following.startswith(right)
    if key==("アル","アル"):
        hit|=following.startswith(("以上","者ハ","場合ニ"))
    if key==("思","思"):
        hit|=following.startswith(("ッテ","ヒマス","フノデ","フ、"))
    if hit:BLOCKED[(label,surface,"/".join(pos))]+=1
    return bool(hit)

def stage_code(base:Path,target:Path,version:str):
    assert version==VERSION
    previous.stage_code(base,target,previous.VERSION)
    p=target/"trends_metrics.py"
    p.write_text(replace_once(p.read_text(encoding="utf-8"),
        "from imperial_id6_policy import observe_for_run","from imperial_id7_policy import observe_for_run"),encoding="utf-8")
    p=target/"trends_normalize.py"
    text=replace_once(p.read_text(encoding="utf-8"),"ANALYSIS_REVISION = 'ID-0.6.0'","ANALYSIS_REVISION = 'ID-0.7.0'")
    text+="\n# ID-0.7.0 attested old/new glyph equivalences\nORTHOGRAPHY.update(str.maketrans("+repr(ORTHOGRAPHY)+"))\n"
    p.write_text(text,encoding="utf-8")
    p=target/"trends_stopwords.py"
    text=p.read_text(encoding="utf-8")
    text+="\n# ID-0.7.0 search-retained agenda exclusions\nRANKING_STOP = RANKING_STOP | frozenset("+repr(sorted(ID7_RANK_ONLY))+")\n"
    p.write_text(text,encoding="utf-8")
    p=target/"benchmark_trends_metrics.py"
    text=p.read_text(encoding="utf-8").replace("帝国議会独立研究 ID-0.6.0","帝国議会独立研究 ID-0.7.0")
    text=replace_once(text,'    detail={"version":1,',
        '    report["method"]+=" 1890～1919年の原典監査を統合。文語断片を抑制し、旧字体を追加統一、欠字は推測復元せず、議事語をランキング限定除外。30年同一版・同一原文で再集計する。"\n    detail={"version":1,')
    p.write_text(text,encoding="utf-8")

def self_test():
    previous.self_test()
    pos=("名詞",)
    for s in FORMS:assert observe_for_run(s,s,pos)
    for s,left,right in (("上ゲ","申","マス"),("上ゲテ","申","置ク"),("シナガラ","併","一方"),("テノ","付","質問"),("ラヌ","居","、"),("ルベク","成",""),("ムヲ","已","得ズ"),("カラウト","宜","思フ"),("アル","一日","以上"),("思","","ッテ居")):
        assert observe_for_run(s,s,pos,following=right,preceding=left)
    for s,right in (("マス","ノ漁業"),("デモ","参加"),("スト","ライキ"),("ホ","井善四郎"),("思","ヲ持ツ者"),("上ゲ","駅"),("アル","バイト")):
        assert not observe_for_run(s,s,pos,following=right)
    for s in ("究","朗","選挙区","普通選挙","研究所","抵当権","軽便鉄道","タバコ","労働組合"):
        assert not observe_for_run(s,s,pos)
    assert "究" in ID7_RANK_ONLY and "思" not in ID7_RANK_ONLY and "デモ" not in ID7_RANK_ONLY
    assert "普通選舉・普通選擧・採擇・輕便鉄道・〓究".translate(str.maketrans(ORTHOGRAPHY))=="普通選挙・普通選挙・採択・軽便鉄道・〓究"
    BLOCKED.clear();OBSERVED.clear()

if __name__=="__main__":self_test()
