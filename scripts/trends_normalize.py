"""Deterministic phrase normalization for NDL agenda research.

Input is a contiguous sequence of noun morphemes (normalized piece, baseline
term). Morphological punctuation/particle boundaries are respected upstream.
Do not equate merely related words or globally rewrite a truncated expression.
"""
from collections import Counter, defaultdict

from trends_stopwords import boundary_filler

ANALYSIS_REVISION = 6
MAX_WIDTH = 6
# Conservative one-to-one kyujitai equivalents, applied only to the analysis
# text before morphology. No changes to original transcripts, names/metadata,
# historical organizations, or semantic concepts. Avoid ambiguous reductions
# such as 辨/辯/瓣 or historical kana spelling.
ORTHOGRAPHY = str.maketrans(dict(zip(
    "國會學經濟體豫勞權戰爭舊廳醫圖關稅實對處變條證價圓區縣廣營發觀黨團鐵萬歲藝餘彈狀應續獨總產險廢滿數聲寫",
    "国会学経済体予労権戦争旧庁医図関税実対処変条証価円区県広営発観党団鉄万歳芸余弾状応続独総産険廃満数声写",
    strict=True,
)))


def modern_spelling(text):
    return text.translate(ORTHOGRAPHY)

NOMINAL_SUFFIXES = frozenset({"法","法案","法律","庁","省","局","条約","条例","会","会議","委員会","規則","制度","計画","本部",
                               "国","隊","党","団","所","権","税","制"})
# Exact punctuation variants that Sudachi C otherwise breaks across a noun
# boundary (and, in this example, excludes as a personal name).
SURFACE_VARIANTS = {"リーマン・ショック": "リーマンショック"}
# Confirmed aliases only. The short legal abbreviation and domestic council
# shorthand are contextual: don't rewrite a separately qualified foreign term.
ALIASES = {
    "経済安保": "経済安全保障",
    "学術会議": "日本学術会議",
    "資金規正法": "政治資金規正法",
    "子ども家庭庁": "こども家庭庁",
    "子供家庭庁": "こども家庭庁",
    "人工知能": "AI",
    "リーマン・ショック": "リーマンショック",
}
QUALIFIED_SHORT = {"学術会議": "日本", "資金規正法": "政治"}
PROTECTED = frozenset(ALIASES.values()) | frozenset({
    "学術会議", "安全保障", "政治資金", "生成AI", "価格転嫁",
    "子ども", "経済", "農業", "食料", "年金", "医療", "関税",
})
# 4–6 adjacent nouns otherwise generate many accidental sequences. Permit
# longer spans with conventional entity/legal/policy endings, or a phrase
# explicitly present in the alias table. Frequency pruning happens downstream.
LONG_ENDINGS = (
    "法", "法案", "法律", "条例", "条約", "協定", "規則",
    "委員会", "審議会", "会議", "本部", "機構", "機関", "協会", "庁", "省", "局",
    "計画", "戦略", "制度", "政策", "対策", "改革", "保障", "事業", "支援",
    "問題", "震災", "地震", "災害", "事故", "事件", "戦争", "事変", "紛争", "危機", "大学", "研究所", "発電所", "憲法", "部隊",
)


def canonical(raw, run, start, end):
    target = ALIASES.get(raw, raw)
    if raw in QUALIFIED_SHORT and start:
        # A preceding noun may be a country, organization or other qualifier.
        # Only the known domestic qualifier licenses this abbreviated alias.
        if run[start-1][0] != QUALIFIED_SHORT[raw]:
            return raw
    return target


def candidate(parts, eligible, component_eligible=None):
    if not 2 <= len(parts) <= MAX_WIDTH or any(boundary_filler(p) for p in parts):
        return None
    raw = "".join(parts)
    if raw in ALIASES or raw in PROTECTED:
        return raw
    if not 3 <= len(raw) <= 32 or not eligible(raw):
        return None
    # Display eligibility of the whole label is distinct from the evidence
    # that its components form a meaningful noun span.
    if component_eligible is None:component_eligible=eligible
    specific = sum(component_eligible(p) and (len(p)>1 or p in "税米法費水") for p in parts)
    if not specific:
        return None
    if len(parts)>3 and (specific<2 or not raw.endswith(LONG_ENDINGS)):
        return None
    return raw


def lexical_topic_phrase(word, engine, fine_mode, eligible):
    """Classify a dictionary-level compound without changing its occurrence count.

    C mode can return an entire established expression as one morpheme.
    Re-tokenize just the retained label in A mode, not the full speech.
    Nominal affixes are allowed, but a particle or verb cannot join a phrase.
    An explicit conventional name ending also admits one-piece dictionary names.
    """
    if len(word) < 3 or not eligible(word):
        return False
    if len(word) >= 4 and any(word.endswith(suffix) and len(word)-len(suffix)>=2
                              for suffix in LONG_ENDINGS):
        # This fallback is limited to a conventional name-shaped label.
        # Morphology below still rejects particle/verb-separated labels.
        named_ending=True
    else:
        named_ending=False
    # A canonical punctuation variant may be represented by a middle dot.
    # Remove only the separator *within this label*, never across speech tokens.
    label = word.replace("・", "")
    parts = list(engine.tokenize(label, fine_mode))
    nouns = 0
    people = 0
    for item in parts:
        pos = item.part_of_speech()
        if pos[0] == "名詞" and pos[1] != "数詞":
            nouns += 1
            if tuple(pos[1:3]) == ("固有名詞","人名"): people += 1
        elif pos[0] == "接頭辞" or (pos[0]=="接尾辞" and pos[1] in {"名詞的","形状詞的"}):
            continue
        else:
            return False
    if not parts or parts[-1].part_of_speech()[:2] == ("接尾辞","形状詞的"):
        return False
    return bool(nouns > people and (len(parts)>=2 or named_ending))


def normalized_spans(run, eligible, *, component_eligible=None, alias_hits=None, diagnostics=None,
                     lexical=None, lexical_nested=None, phrase_words=None):
    """Count distinct canonical occurrences; keep semantic nested terms.

    A same-term longer alias supersedes a shorter overlapping span. Different
    canonical terms may legitimately overlap (e.g. 政治資金 and 政治資金規正法).
    """
    if len(run)==1:
        _,single=run[0]
        if not single or not (eligible(single) or single in ALIASES or single in PROTECTED):
            return Counter(),Counter()
        word=canonical(single,run,0,1)
        if word!=single and alias_hits is not None:alias_hits[(single,word)]+=1
        if lexical is not None:lexical[word]+=1
        return Counter({word:1}),Counter()
    by_word=defaultdict(list)
    for start,(piece,single) in enumerate(run):
        candidates=[]
        # piece may be raw normalized form even when it is a one-character
        # token not accepted by the baseline, but single hits retain old rules.
        if single and (eligible(single) or single in ALIASES or single in PROTECTED):
            candidates.append((start+1,single,True))
        for width in range(2,min(MAX_WIDTH,len(run)-start)+1):
            raw=candidate([p for p,_ in run[start:start+width]],eligible,component_eligible)
            if raw:
                candidates.append((start+width,raw,False))
                if width>=4 and diagnostics is not None:
                    diagnostics["long_span_matches"]+=1
        for end,raw,is_lexical in candidates:
            word=canonical(raw,run,start,end)
            if raw!=word and alias_hits is not None:
                alias_hits[(raw,word)]+=1
            elif raw in QUALIFIED_SHORT and raw==word and diagnostics is not None:
                diagnostics["qualified_short_not_merged"]+=1
            by_word[word].append((start,end,is_lexical))
    occurrences={}
    counts=Counter();nested=Counter()
    for word,spans in by_word.items():
        # Most words occur only once in a noun run; the set of occupied token
        # positions keeps dedup linear even for unusually long repetitive runs.
        occupied=set()
        for start,end,is_lexical in sorted(spans,key=lambda s:(-(s[1]-s[0]),s[0])):
            slots=range(start,end)
            if any(i in occupied for i in slots):
                if diagnostics is not None:
                    diagnostics["overlapping_same_term_removed"]+=1
                continue
            occupied.update(slots)
            occurrences[(start,end)]=(word,is_lexical)
            counts[word]+=1
            if not is_lexical and phrase_words is not None:
                phrase_words.add(word)
            if is_lexical and lexical is not None:
                lexical[word]+=1
    for (start,end),(word,is_lexical) in occurrences.items():
        parents=set()
        for width in range(end-start+1,MAX_WIDTH+1):
            for left in range(max(0,end-width),start+1):
                parent=occurrences.get((left,left+width))
                if parent and parent[0]!=word and len(parent[0])>len(word):
                    parents.add(parent[0])
        for parent in parents:
            nested[(word,parent)]+=1
            if is_lexical and lexical_nested is not None:
                lexical_nested[(word,parent)]+=1
    return counts,nested



