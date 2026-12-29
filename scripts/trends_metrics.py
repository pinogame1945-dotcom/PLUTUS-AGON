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

from trends_core import SudachiTerms, chunks, normalize_term, analyze_meeting, archive_bytes, rate, write_atomic
from trends_experiment import agenda_eligible, piece_form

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
""".split())
MIN_TERM_COUNT=20
NEST_RATIO=0.85
EXTERNAL_ROLES={"参考人","証人","公述人"}


def eligible(word):
    return agenda_eligible(word) and word not in EXTRA_STOP and word not in DEBATE_STOP


def compound_candidate(parts):
    if len(parts) not in (2,3):return None
    if not any(eligible(p) and (len(p)>1 or p in "税米法費水") for p in parts):return None
    word="".join(parts)
    return word if 3<=len(word)<=32 and eligible(word) else None


def span_counts(run):
    """Exact morpheme spans; count each shorter hit once per enclosing parent word."""
    occurrences={}
    for start,(piece,single) in enumerate(run):
        if single and eligible(single):occurrences[(start,start+1)]=single
        for width in (2,3):
            if start+width>len(run):continue
            word=compound_candidate([p for p,_ in run[start:start+width]])
            if word:occurrences[(start,start+width)]=word
    counts=Counter(occurrences.values())
    nested=Counter()
    for (start,end),word in occurrences.items():
        parents=set()
        for width in range(end-start+1,4):
            for left in range(max(0,end-width),start+1):
                right=left+width
                p=occurrences.get((left,right))
                if p and p!=word and len(p)>len(word):parents.add(p)
        for p in parents:nested[(word,p)]+=1
    return counts,nested


class MetricsTerms(SudachiTerms):
    """One tokenizer pass with identical baseline and separate candidate spans."""
    def __init__(self):
        super().__init__()
        self.pending=[]
        self.nested=Counter()
        self.base=Counter()

    def __call__(self,body):
        counts=Counter();nested=Counter();base=Counter()
        has_baseline=False
        for part in chunks(body):
            baseline=[];run=[]
            def flush():
                if run:
                    c,n=span_counts(run);counts.update(c);nested.update(n);run.clear()
            for item in self.engine.tokenize(part,self.mode):
                pos=item.part_of_speech()
                noun=pos[0]=="名詞" and pos[1]!="数詞" and not(pos[1]=="固有名詞" and pos[2]=="人名")
                if not noun:
                    flush();continue
                normalized=item.normalized_form()
                term=normalize_term(normalized)
                if term is not None:baseline.append(term)
                piece=piece_form(normalized)
                if piece is None:
                    flush()
                    if term and eligible(term):counts[term]+=1
                else:run.append((piece,term))
            flush()
            if baseline:
                has_baseline=True;base.update(baseline);yield baseline
        if has_baseline:
            self.pending.append(counts)
            self.nested.update(nested)
            self.base.update(base)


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


def prune_nested(counts,nested,base,min_count=MIN_TERM_COUNT,ratio=NEST_RATIO):
    """Only discard near-always-embedded phrase fragments.

    Preserve lexical standalone nouns and substantive short words. Require a
    dominant, sufficiently frequent longer candidate; report the evidence.
    """
    parents={}
    for (child,parent),n in nested.items():
        if counts[child]<min_count or counts[parent]<min_count or len(child)>=len(parent):continue
        if n>counts[child]:raise ValueError("Nesting exceeds candidate occurrence count")
        if base[child] > counts[child]*0.05:continue
        if n/counts[child]<ratio:continue
        old=parents.get(child)
        if not old or (n,len(parent),parent)>(old[1],len(old[0]),old[0]):parents[child]=(parent,n)
    result={}
    for child,(parent,n) in parents.items():
        if parent in parents:continue  # Only prune when the dominant parent survives.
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
        for k,c in sorted(counters.items()):
            n_tokens=denominators[k]
            profile={**label(k),"tokens":n_tokens,
                     "terms":[{"word":w,"count":n,"per_10000":rate(n,n_tokens)} for w,n in c.most_common(30)]}
            if distinctive:
                candidates=[]
                if n_tokens>=1000 and tokens>n_tokens:
                    for w,n in c.items():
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


def summary(result,chosen,pruned,counts,base):
    rows=result["words"]
    def top(key,limit=50,where=lambda w:True):
        selected=sorted((r for w,r in rows.items() if where(w)),key=lambda x:tuple(-x[y] for y in key)+(x["word"],))[:limit]
        return [{k:r[k] for k in ("word","count","per_10000","speech_count","meeting_count","member_count","caucus_count","meeting_type_count")} for r in selected]
    return {"baseline_tokens":result["tokens"],"candidate_count":len(counts),
            "terms_min_count":MIN_TERM_COUNT,"suppressed_count":len(pruned),"retained_count":len(chosen),
            "members":result["member_identities"],"caucuses":result["caucus_labels"],"meeting_types":result["meeting_types"],
            "member_tokens":result["member_tokens"],"caucus_tokens":result["caucus_tokens"],
            "most_frequent":top(["count"]),"most_widespread_members":top(["member_count","meeting_count","count"]),
            "most_widespread_meetings":top(["meeting_count","member_count","count"]),
            "phrase_candidates":top(["count"],where=lambda word:base[word]<counts[word]),
            "suppressed":sorted(({"word":word,**r} for word,r in pruned.items()),key=lambda x:(-x["count"],x["word"]))[:100],
            "method":"会議録の会派記載がある発言者について氏名・読みで同定。会派名は会議録記載の正式ラベルを区別。未記載・参考人等を議員数に算入しない。会議種別は院と会議名。共起による別名統合は行わず、85%以上が頻出する長い語に含まれ、単独の形態素としての出現が5%以下の候補のみ除外。全体20回以上の語の集計。"}
