"""2025 experimental phrase pruning and evidence-linked aggregate metrics.

Never publish speech text or token sequences. Speaker counts are source-record
identities with recorded caucus affiliation, not a reconstructed historical roster.
"""
from collections import Counter, defaultdict
from pathlib import Path
import gzip
import json
import re
import unicodedata
from urllib.parse import urlsplit

from trends_core import SudachiTerms, chunks, normalize_term, analyze_meeting, archive_bytes, rate, write_atomic, STOP, TOKEN_RE
from trends_experiment import agenda_eligible, piece_form
from trends_stopwords import content_term, rankable, boundary_filler, RESTORED_TOPICS, RANKING_STOP
from trends_normalize import (ALIASES,MAX_WIDTH,PROTECTED,NOMINAL_SUFFIXES,candidate,normalized_spans,canonical,
                              modern_spelling,lexical_topic_phrase,SURFACE_VARIANTS)

EXTRA_STOP = frozenset("""
確認 意味 提供 体制 計画 規定 判断 現場 団体 改善 活動 評価 一方 通り
本法案 異議なし 異議ない 問題意識 情報提供 本委員会 当委員会 本会議
答弁書 質問主意書 御答弁 ご答弁 説明責任 質疑応答 議事進行
""".split())
# Standalone discourse glue and floor-management language observed in the
# 2025 rankings. Exact matches only: 閣議決定, 法案提出, 議会審議 etc.
# may still be informative. Do not alter baseline token denominators.
DEBATE_STOP = frozenset("""
今日 本日 昨日 明日 午前 午後 今朝 先日 最後 最初 冒頭 当初 途中
其々 それぞれ 全て すべて 多く うち 内 以外 なし 無し
現状 在り方 あり方 考え方 基本的 理由 見解 趣旨 思い 期待 可能性
御願い お願い 御礼 お礼 感謝 御挨拶 ご挨拶 挨拶 御発言 御答弁
御質問 御意見 御説明 御指摘 御承知 御異議 御賛同 御協力
散会 開会 閉会 休会 休憩 再開 異議 採決 表決 議題 日程 聴取 出席 欠席
議席 起立 着席 質問者 発言者 助言者 速記 議事録 会議録 付託
審査 審議 質疑 討論 可決 否決 提出 決定 提案 協議 継続 要求
御指名 発言順 本議題 次の日程 本日の会議 本日の議題 異議無し 異議なし
把握 設置 導入 見直し 拡大 向上 機能 分野 維持 発生 運営 促進
作成 構築 効果 役割 努力 時代
昭和 平成 令和 大正 明治 諸君 御審議 御出席 御起立 御報告 御賛成 御反対
積極的 一般的 一時的 最終的 一番 一層 一応 一切 各種
""".split())
MIN_TERM_COUNT=20
NEST_RATIO=0.85
EXTERNAL_ROLES={"参考人","証人","公述人"}
# Permitted proper-name compounds: dictionary POS may classify an organization
# prefix as a surname (森友/加計). Retain meaningful full labels against pruning.
NAMED_ENDINGS=("学園","学院","大学","学校","高校","中学","小学校","病院",
               "事件","問題","裁判","訴訟","判決","財団","株式会社","商事",
               "建設","銀行","研究所","機構","協会","教会","法","条約")

def person_label(value):
    label=unicodedata.normalize("NFKC",value or "").strip()
    if not 1<=len(label)<=40 or label in STOP or not TOKEN_RE.search(label):
        return None
    return label.upper() if label.isascii() else label



def component_eligible(word):
    # Reuse the pre-v4 topical constituent gate, plus restored broad topics.
    # Do not apply new exact-label hard stops to constituents: e.g. 事情
    # and 前年度 are not standalone topics but can form searchable compounds.
    return (not boundary_filler(word) and
            (word in RESTORED_TOPICS or agenda_eligible(word)) and
            word not in EXTRA_STOP and word not in DEBATE_STOP)


def eligible(word):
    return component_eligible(word) and content_term(word)


def compound_candidate(parts):
    return candidate(parts,eligible,component_eligible)


def span_counts(run, **kwargs):
    return normalized_spans(run,eligible,component_eligible=component_eligible,**kwargs)


class MetricsTerms(SudachiTerms):
    """One pass on spelling-normalized analysis text; baseline nouns and candidates."""
    def __init__(self):
        super().__init__()
        self.pending=[]
        self.nested=Counter()
        self.base=Counter()
        self.lexical=Counter()
        self.lexical_nested=Counter()
        self.alias_hits=Counter()
        self.diagnostics=Counter()
        self.phrase_words=set()
        self.person_terms=Counter()
        self.name_protected=set()

    def topic_phrases(self, retained):
        from sudachipy import tokenizer
        return {w for w in retained if w in self.phrase_words or
                lexical_topic_phrase(w,self.engine,tokenizer.Tokenizer.SplitMode.A,eligible)}

    def __call__(self,body):
        counts=Counter();nested=Counter();base=Counter()
        lexical=Counter();lexical_nested=Counter();alias_hits=Counter();diagnostics=Counter()
        has_baseline=False
        nonperson_baseline=0
        person_terms=Counter();name_protected=set()
        modern=modern_spelling(body)
        if modern!=body:
            diagnostics["historical_characters_normalized"]+=sum(a!=b for a,b in zip(body,modern))
        for raw,replacement in SURFACE_VARIANTS.items():
            if raw in modern:
                diagnostics["surface_variants_normalized"]+=modern.count(raw)
                modern=modern.replace(raw,replacement)
        phrase_words=set()
        for part in chunks(modern):
            baseline=[];run=[];person_positions={}
            def flush():
                if run:
                    kwargs=dict(alias_hits=alias_hits,diagnostics=diagnostics,
                                lexical=lexical,lexical_nested=lexical_nested,phrase_words=phrase_words)
                    if person_positions:
                        person_labels={run[i][1] for i in person_positions}
                        is_eligible=lambda w:w in person_labels or eligible(w)
                        is_component=lambda w:w in person_labels or component_eligible(w)
                        c,n=normalized_spans(run,is_eligible,component_eligible=is_component,**kwargs)
                        for i,subtype in person_positions.items():
                            label=run[i][1]
                            person_terms[label]+=1;name_protected.add(label)
                            # Direct adjacent surname + given-name only. Do not
                            # automatically equate surname references to a person.
                            if subtype=="姓" and person_positions.get(i+1)=="名":
                                full=run[i][0]+run[i+1][0]
                                if len(full)<3 and not candidate([run[i][0],run[i+1][0]],is_eligible,is_component):
                                    c[full]+=1
                                    phrase_words.add(full)
                                if full in c:
                                    name_protected.add(full);person_terms[full]+=1
                            # Only protect proper name-shaped spans actually
                            # emitted by the standard compound counter.
                            for start in range(max(0,i-MAX_WIDTH+1),i+1):
                                for end in range(i+1,min(len(run),start+MAX_WIDTH)+1):
                                    if end-start<2:continue
                                    label="".join(p for p,_ in run[start:end])
                                    if label in c and label.endswith(NAMED_ENDINGS):
                                        name_protected.add(label)
                    else:
                        c,n=span_counts(run,**kwargs)
                    counts.update(c);nested.update(n);run.clear();person_positions.clear()
            for item in self.engine.tokenize(part,self.mode):
                pos=item.part_of_speech()
                noun=pos[0]=="名詞" and pos[1]!="数詞"
                is_person=noun and pos[1]=="固有名詞" and pos[2]=="人名"
                if not noun:
                    # A narrow list of nominal suffixes may complete a law or
                    # entity name, without changing the original baseline.
                    if run and tuple(pos[:2])==("接尾辞","名詞的"):
                        suffix=item.normalized_form()
                        if suffix in NOMINAL_SUFFIXES:
                            run.append((suffix,None));continue
                    flush();continue
                normalized=item.normalized_form()
                # Same non-person baseline as v5; accepted person morphemes
                # extend the v6 denominator, including one-character surnames.
                term=person_label(normalized) if is_person else normalize_term(normalized)
                if term is not None:
                    baseline.append(term)
                    if is_person:diagnostics["person_baseline_tokens"]+=1
                    else:nonperson_baseline+=1
                if is_person and term is not None:
                    # Keep surname/given-name at the true token boundary, even
                    # when C-mode tags an organization name prefix as a surname.
                    person_positions[len(run)]=pos[3]
                    run.append((term,term));continue
                piece=piece_form(normalized)
                # Do not join a standalone discourse filler to a neighboring
                # noun (e.g. いま政府). The baseline has already been counted.
                if boundary_filler(normalized,term,piece):
                    flush();continue
                if piece is None:
                    flush()
                    if term and eligible(term):
                        canonical_term=canonical(term,[(term,term)],0,1)
                        counts[canonical_term]+=1;lexical[canonical_term]+=1
                        if term!=canonical_term:alias_hits[(term,canonical_term)]+=1
                else:run.append((piece,term))
            flush()
            if baseline:
                has_baseline=True;base.update(baseline);yield baseline
        if has_baseline:
            if not nonperson_baseline:diagnostics["person_only_speeches"]+=1
            self.person_terms.update(person_terms)
            self.name_protected.update(name_protected)
            self.pending.append(counts)
            self.nested.update(nested)
            self.base.update(base)
            self.lexical.update(lexical);self.lexical_nested.update(lexical_nested)
            self.alias_hits.update(alias_hits);self.diagnostics.update(diagnostics)
            self.phrase_words.update(phrase_words)


def prepare_meeting(meeting,tokenizer):
    tokenizer.pending=[]
    original=analyze_meeting(meeting,tokenizer)
    if len(original["speeches"])!=len(tokenizer.pending):
        raise ValueError("Speech token/candidate alignment mismatch")
    rows=[]
    for speech,counts in zip(original["speeches"],tokenizer.pending):
        row={k:speech.get(k) for k in ("speechID","speaker","speakerYomi","speakerGroup","speakerRole","speakerPosition","speechURL")}
        row["tokens"]=sum(len(segment) for segment in speech["segments"])
        row["terms"]=dict(counts)
        rows.append(row)
    return {**original,"speeches":rows}


def prune_nested(counts,nested,base,min_count=MIN_TERM_COUNT,ratio=NEST_RATIO,
                 *,lexical_nested=None,protected=PROTECTED):
    """Remove fragments only with direct evidence of a retained longer parent.

    The baseline lexical-count fallback preserves the older test/API shape.
    For the normalized pass, subtract lexical occurrences embedded in this
    particular parent; C-mode tokenization alone does not prove independence.
    Explicitly meaningful names/concepts are protected.
    """
    candidates=defaultdict(list)
    for (child,parent),n in nested.items():
        if child in protected or child in RANKING_STOP or counts[child]<min_count or counts[parent]<min_count or len(child)>=len(parent):continue
        # A generic search-only compound cannot suppress a distinct ranked topic.
        if rankable(child) and not rankable(parent):continue
        if n>counts[child]:raise ValueError("Nesting exceeds candidate occurrence count")
        independent=base[child] if lexical_nested is None else base[child]-lexical_nested[(child,parent)]
        if independent<0:raise ValueError("Lexical nesting exceeds lexical occurrence count")
        if independent>counts[child]*0.05 or n/counts[child]<ratio:continue
        candidates[child].append((parent,n))
    result={}
    # Resolve longest labels first. Only prune with measured direct containment
    # in an actually retained parent, never inferred transitive coverage.
    for child in sorted(candidates,key=lambda w:(-len(w),w)):
        valid=[(parent,n) for parent,n in candidates[child] if parent not in result]
        if not valid:continue
        parent,n=max(valid,key=lambda x:(x[1],len(x[0]),x[0]))
        result[child]={"parent":parent,"count":counts[child],"nested_count":n,
                       "nested_share":round(n/counts[child],4)}
    return result


def norm_name(value):
    return re.sub(r"[\s_]+","",unicodedata.normalize("NFKC",value or "")).removesuffix("君")


def norm_reading(value):
    return "".join(chr(ord(c)-0x60) if "ァ"<=c<="ヶ" else c for c in norm_name(value))


def group_name(speech):
    if speech.get("speakerRole") in EXTERNAL_ROLES:return None
    return " ".join(unicodedata.normalize("NFKC",speech.get("speakerGroup") or "").split()) or None


def known_member_speech(speech):
    return bool(group_name(speech) and norm_name(speech.get("speaker")))


def observed_reading(speech,readings):
    if known_member_speech(speech):
        name=norm_name(speech.get("speaker"));yomi=norm_reading(speech.get("speakerYomi"))
        if yomi:readings[name].add(yomi)


def member_key(speech,readings):
    if not known_member_speech(speech):return None
    name=norm_name(speech.get("speaker"));yomi=norm_reading(speech.get("speakerYomi"))
    if not yomi:
        options=readings.get(name,set())
        if len(options)>1:return None
        yomi=next(iter(options),"")
    return (name,yomi)


def source_url(url,sid):
    # NDL identifiers were already validated by analyze_meeting.
    try:
        u=urlsplit(url or "")
        if u.scheme=="https" and u.hostname=="kokkai.ndl.go.jp" and not u.username and not u.password:
            return url
    except ValueError:pass
    issue,order=sid.rsplit("_",1)
    return "https://kokkai.ndl.go.jp/txt/"+issue+"/"+str(int(order))


class TermStat:
    __slots__=("count","speeches","meetings","speakers","groups","committees","sources")
    def __init__(self):
        self.count=0;self.speeches=0;self.meetings=set()
        self.speakers=Counter();self.groups=Counter();self.committees=Counter();self.sources=[]

    def add(self,word,n,meeting,speech,member,group,committee):
        self.count+=n;self.speeches+=1;self.meetings.add(meeting["issueID"])
        if member is not None:self.speakers[member]+=n
        if group:self.groups[group]+=n
        self.committees[committee]+=n
        # Top three different meetings, stable tie-break. No transcript excerpt.
        if len(self.sources)<3 or n>min(x["count"] for x in self.sources):
            example={"issueID":meeting["issueID"],"speechID":speech["speechID"],"date":meeting["date"],
                     "speaker":speech["speaker"],"count":n,"url":source_url(speech.get("speechURL"),speech["speechID"])}
            same=next((i for i,x in enumerate(self.sources) if x["issueID"]==example["issueID"]),None)
            if same is None:
                self.sources.append(example)
            elif n>self.sources[same]["count"]:self.sources[same]=example
            self.sources.sort(key=lambda x:(-x["count"],x["date"],x["speechID"]))
            del self.sources[3:]


def top_breakdown(counter,denominators,label,limit=8):
    return [{**label(key),"count":n,"per_10000":rate(n,denominators[key])}
            for key,n in counter.most_common(limit)]


def read_partition(path):
    return json.loads(gzip.decompress(Path(path).read_bytes()))


def collect_metrics(paths,retained,readings,month_keys=()):
    stats={word:TermStat() for word in retained}
    members=Counter();groups=Counter();committees=Counter();tokens=0
    member_terms=defaultdict(Counter)
    group_terms=defaultdict(Counter)
    committee_terms=defaultdict(Counter)
    months=defaultdict(Counter);month_tokens=Counter({m:0 for m in month_keys})
    for path in paths:
        m=read_partition(path)
        committee=(m["nameOfHouse"],m["nameOfMeeting"]);month=m["date"][:7]
        for speech in m["speeches"]:
            n_tokens=speech["tokens"];tokens+=n_tokens;month_tokens[month]+=n_tokens
            member=member_key(speech,readings);group=group_name(speech)
            if member is not None:members[member]+=n_tokens
            if group:groups[group]+=n_tokens
            committees[committee]+=n_tokens
            for word,count in speech["terms"].items():
                if word not in stats:continue
                stats[word].add(word,count,m,speech,member,group,committee)
                months[month][word]+=count
                if member is not None:member_terms[member][word]+=count
                if group:group_terms[group][word]+=count
                committee_terms[committee][word]+=count
    rows={}
    for word,s in stats.items():
        rows[word]={"word":word,"count":s.count,"per_10000":rate(s.count,tokens),
                    "speech_count":s.speeches,"meeting_count":len(s.meetings),
                    "member_count":len(s.speakers),"caucus_count":len(s.groups),"meeting_type_count":len(s.committees),
                    "member_mentions":sum(s.speakers.values()),
                    "top_members":top_breakdown(s.speakers,members,lambda k:{"name":k[0],"reading":k[1]}),
                    "top_caucuses":top_breakdown(s.groups,groups,lambda k:{"caucus":k}),
                    "top_meetings":top_breakdown(s.committees,committees,lambda k:{"house":k[0],"meeting":k[1]}),
                    "sources":s.sources,
                    "monthly":[{"month":month,"count":months[month][word],"per_10000":rate(months[month][word],month_tokens[month])}
                               for month in sorted(month_tokens)]}
    def profiles(counters,denominators,label,distinctive=False):
        profiles=[]
        # Every observed identity is exported even if no retained word meets
        # the annual threshold (or all words are search-only).
        for k,n_tokens in sorted(denominators.items()):
            c=counters.get(k,{})
            ranked=sorted(((w,n) for w,n in c.items() if rankable(w)),key=lambda x:(-x[1],x[0]))[:30]
            profile={**label(k),"tokens":n_tokens,
                     "terms":[{"word":w,"count":n,"per_10000":rate(n,n_tokens)} for w,n in ranked]}
            if distinctive:
                candidates=[]
                if n_tokens>=1000 and tokens>n_tokens:
                    for w,n in c.items():
                        if not rankable(w):continue
                        other=rows[w]["count"]-n
                        if n<5 or other<20:continue
                        lift=(n/n_tokens)/(other/(tokens-n_tokens))
                        if lift>=1.5:
                            candidates.append({"word":w,"count":n,"per_10000":rate(n,n_tokens),
                                               "other_per_10000":rate(other,tokens-n_tokens),"relative_index":round(lift,2)})
                candidates.sort(key=lambda r:(-r["relative_index"],-r["count"],r["word"]))
                profile["distinctive"]=candidates[:20]
            profiles.append(profile)
        return profiles
    return {"tokens":tokens,"month_tokens":dict(sorted(month_tokens.items())),"words":rows,"members":profiles(member_terms,members,lambda k:{"name":k[0],"reading":k[1]},distinctive=True),
            "caucuses":profiles(group_terms,groups,lambda k:{"caucus":k}),
            "committees":profiles(committee_terms,committees,lambda k:{"house":k[0],"meeting":k[1]}),
            "member_identities":len(members),"caucus_labels":len(groups),"meeting_types":len(committees),
            "member_tokens":sum(members.values()),"caucus_tokens":sum(groups.values())}


def summary(result,chosen,pruned,counts,*,phrase_words):
    rows=result["words"]
    def top(key,limit=50,where=lambda w:True):
        selected=sorted((r for w,r in rows.items() if rankable(w) and where(w)),key=lambda x:tuple(-x[y] for y in key)+(x["word"],))[:limit]
        return [{k:r[k] for k in ("word","count","per_10000","speech_count","meeting_count","member_count","caucus_count","meeting_type_count")} for r in selected]
    return {"baseline_tokens":result["tokens"],"candidate_count":len(counts),
            "terms_min_count":MIN_TERM_COUNT,"suppressed_count":len(pruned),"retained_count":len(chosen),
            "members":result["member_identities"],"caucuses":result["caucus_labels"],"meeting_types":result["meeting_types"],
            "member_tokens":result["member_tokens"],"caucus_tokens":result["caucus_tokens"],
            "most_frequent":top(["count"]),"most_widespread_members":top(["member_count","meeting_count","count"]),
            "most_widespread_meetings":top(["meeting_count","member_count","count"]),
            "phrase_candidates":top(["count"],where=lambda word:word in phrase_words),
            "suppressed":sorted(({"word":word,**r} for word,r in pruned.items()),key=lambda x:(-x["count"],x["word"]))[:100],
            "method":"会議録の会派記載がある発言者について氏名・読みで同定。会派名は会議録記載の正式ラベルを区別。未記載・参考人等を議員数に算入しない。会議種別は院と会議名。明示的な略称辞書を用い、同一正規語の重複する形態素範囲は一件に統合。連続名詞2〜6語（4語以上は名称・法令等の語尾で制限）。85%以上が保持される長い語に含まれ、当該長い語の外での単独形態素の出現が5%以下で、保護語でない候補のみ除外。全体20回以上の語の集計。"}



