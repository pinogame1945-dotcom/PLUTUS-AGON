"""Experimental 2025 agenda-keyword views. Baseline counts remain unchanged."""
from collections import Counter
import re
import unicodedata

from trends_core import STOP, TERM_ALIASES, TOKEN_RE, SudachiTerms, chunks, normalize_term, rate

# Exact-match only. These nouns are common in general debate but weak as
# standalone agenda labels; they remain eligible components of specific phrases.
AGENDA_STOP = frozenset("""
必要 大臣 日本 支援 政府 問題 地域 制度 検討 取組 議論 情報 確保 令和 国民
対策 事業 実施 委員会 調査 措置 本当 事業者 企業 通り 負担 整備 連携 課題
環境 時間 活用 我が国 強化 総理 自治体 政策 理解 方々 安全 具体的 社会 推進
改正 観点 現在 影響 とも 状態 目的 結果 事実 重要 実際 基本 可能 実現 根拠
対象 全体 一部 利用 具体 報告 説明 資料 方針 手続 関連 意義 機会 必要性
人々 国会 本会議 質疑 会議 議事 政務官 副大臣 内閣総理大臣 国務大臣 内閣
委員長 先生 議長 参考人 事務局 文書 法律 法案 基準 条件 程度 割合 数字
対応策 今回 今後 当時 当面 事例 過去 将来 今年 昨年 来年 昨年度 本年度
国務大臣 政治家 各位 一般 全般 推計 方向性 政治 世の中 立場
""".split())
PHRASE_STOP = frozenset("""
政府答弁 大臣答弁 総理答弁 委員会質疑 本会議質疑 国会審議 委員会審議
内閣総理大臣 内閣官房長官 国務大臣 衆議院議員 参議院議員 予算委員会
衆議院 参議院 議員立法 我が国政府 国会議員 国民生活 政府方針
""".split())
# One-character constituents can be useful (税, 米, 法), but not pronouns,
# counters, or honorific fragments. This is not a topical keyword whitelist.
ONE_CHAR_NOISE = frozenset("方等件者人君氏事物点部所分時年日月何私各御様")
TITLE_END = re.compile(r"(?:大臣|副大臣|政務官|長官|委員長|議長|総理|君|氏)$")


def agenda_eligible(word):
    """Do not hide a specific compound merely because it contains a stopword."""
    return word not in AGENDA_STOP and word not in PHRASE_STOP and not TITLE_END.search(word)


def piece_form(value):
    value = unicodedata.normalize("NFKC", value or "").strip()
    if value.isascii():
        value = value.upper()
    value = TERM_ALIASES.get(value, value)
    if not value or len(value)>24 or not TOKEN_RE.search(value):
        return None
    if re.search(r"[0-9]", value) or value in STOP or (len(value)==1 and value in ONE_CHAR_NOISE):
        return None
    return value


def compounds_in_run(run):
    """Adjacent noun morphemes only: particles/verbs break runs.

    Overlapping 2–3 noun expressions are intentionally counted. At least one
    constituent must be specific, and generic office titles are omitted.
    """
    for start in range(len(run)):
        for width in (2,3):
            parts=run[start:start+width]
            if len(parts)!=width:
                continue
            if not any(agenda_eligible(p) and (len(p)>1 or p in "税米法費水") for p in parts):
                continue
            phrase="".join(parts)
            if 3<=len(phrase)<=32 and agenda_eligible(phrase):
                yield phrase


class ExperimentTerms(SudachiTerms):
    """One Sudachi pass: baseline unchanged plus adjacent-noun candidates."""
    def __init__(self):
        super().__init__()
        self.compounds=Counter()

    def __call__(self,body):
        for part in chunks(body):
            baseline=[];run=[]
            def flush():
                self.compounds.update(compounds_in_run(run))
                run.clear()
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
                else:
                    run.append(piece)
            flush()
            if baseline:yield baseline


def make_agenda(single,compound):
    result=Counter({word:n for word,n in single.items() if agenda_eligible(word)})
    result.update({word:n for word,n in compound.items() if agenda_eligible(word)})
    return result


def top_rows(counter,denominator,limit=40,min_count=5):
    return [{"word":word,"count":count,"per_10000":rate(count,denominator)}
            for word,count in sorted(counter.items(),key=lambda x:(-x[1],x[0]))[:limit] if count>=min_count]


def monthly_rising(current,cur_tokens,previous,prev_tokens,*,min_tokens=30000,min_count=25):
    """Compare rates to pooled preceding calendar months, not raw frequencies.

    Zero or tiny prior counts are separately marked as emerging; no fabricated
    infinite growth. Low-volume months are not ranked.
    """
    if cur_tokens<min_tokens or prev_tokens<min_tokens:
        return [],[]
    rising=[];emerging=[]
    for word,count in current.items():
        if count<min_count:continue
        old=previous[word]
        cur_rate=10000*count/cur_tokens
        old_rate=10000*old/prev_tokens
        row={"word":word,"count":count,"per_10000":round(cur_rate,3),"prior_count":old,
             "prior_per_10000":round(old_rate,3)}
        if old<10:
            if cur_rate>=1:
                emerging.append({**row,"growth_pct":None})
            continue
        if cur_rate>old_rate*1.5 and cur_rate-old_rate>=0.3:
            rising.append({**row,"growth_pct":round(100*(cur_rate/old_rate-1),1),
                           "rate_gain":round(cur_rate-old_rate,3)})
    rising.sort(key=lambda x:(-x["rate_gain"],-x["count"],x["word"]))
    emerging.sort(key=lambda x:(-x["per_10000"],-x["count"],x["word"]))
    return rising[:30],emerging[:20]


def summarize_experiment(monthly):
    all_single=Counter();all_compounds=Counter();denom=0;months=[]
    prior=[]
    for month,tokens,single,compound in monthly:
        agenda=make_agenda(single,compound)
        all_single.update(single);all_compounds.update(compound);denom+=tokens
        prev_count=Counter();prev_tokens=0
        for _,n,c in prior[-3:]:prev_count.update(c);prev_tokens+=n
        rising,emerging=monthly_rising(agenda,tokens,prev_count,prev_tokens)
        months.append({"month":month,"baseline_tokens":tokens,
                       "agenda":top_rows(agenda,tokens,30),
                       "rising":rising,"emerging":emerging,"comparison_tokens":prev_tokens,
                       "low_volume":tokens<30000})
        prior.append((month,tokens,agenda))
    filtered=Counter({w:n for w,n in all_single.items() if agenda_eligible(w)})
    combined=make_agenda(all_single,all_compounds)
    return {"version":1,"profile":"agenda-experiment-2025","baseline_tokens":denom,
            "agenda_stop_count":len(AGENDA_STOP),"phrase_stop_count":len(PHRASE_STOP),
            "baseline":top_rows(all_single,denom,100),
            "filtered":top_rows(filtered,denom,100),
            "compounds_only":top_rows(all_compounds,denom,100),
            "agenda":top_rows(combined,denom,100),
            "unique_baseline":len(all_single),"unique_filtered":len(filtered),
            "unique_compounds":len(all_compounds),"unique_agenda":len(combined),
            "monthly":months,
            "method":"単独頻出語から一般語を除外し、連続する名詞2〜3語の候補を追加。元の名詞トークン1万語あたりの出現率。複合語は重複を許容。急上昇は直前3暦月を合算し、3万語未満の期間は順位付けしない。"}
