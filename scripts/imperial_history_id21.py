#!/usr/bin/env python3
"""Build Imperial Diet cross-year views from verified ID-0.21.0 aggregates using the postwar V6 feature formulas.

An absent annual row is UNOBSERVED, not zero; ID-0.21.0 drops low-count and
nested terms independently in each year. No raw speech or API calls.
"""
from __future__ import annotations

import argparse
from collections import defaultdict
import datetime as dt
import hashlib
import json
import math
import os
from pathlib import Path

FIRST, LAST, REVISION, RUN_ID = 1890, 1947, "ID-0.21.0", int(os.environ.get("ID21_SOURCE_RUN",os.environ.get("GITHUB_RUN_ID","0")))
YEARS = tuple(range(FIRST, LAST + 1))
MIN_COUNT, MIN_MEETINGS, MIN_REFERENCE_YEARS = 50, 3, 3
LIMIT = 200
PREFIX = "imperial-diet-id-0.21.0-year-"


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def write(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, ensure_ascii=False, separators=(",", ":"),
                               allow_nan=False) + "\n", encoding="utf-8")


def check(condition, message):
    if not condition:
        raise ValueError(message)


def expected_period(year):
    return {"from": f"{year}-11-01" if year==1890 else f"{year}-01-01","until": f"{year}-12-31"}


def load_year(root, year):
    folder = root / f"{PREFIX}{year}"
    summary = read(folder / "summary.json")
    manifest = read(folder / "public/index.json")
    rows = read(folder / "public/words/index.json")
    period = expected_period(year)
    check(summary["period"] == manifest["period"] == period, f"{year}: period")
    check(summary["normalization"]["version"] == manifest["analysis_revision"] == REVISION,
          f"{year}: revision")
    check(summary["source_mode"] == "archive" and summary["api_requests"] == 0,
          f"{year}: source mode")
    check(summary["source_snapshot"] == manifest["source_snapshot"], f"{year}: provenance")
    audit=read(folder/"year-audit.json")
    check(audit["version"]==REVISION and audit["year"]==year,f"{year}: audit")
    check(audit["provenance"]["rules_blob"]=="ffc4236205a0b40e3345244e937a08b7daa13f02",f"{year}: frozen policy")
    check(audit["provenance"]==summary["research"],f"{year}: research provenance")
    check(summary["normalization"]["literal_rescue"]["source_verified"],f"{year}: literal audit")
    check(summary["normalization"]["history_literal_rescue"]["source_verified"],f"{year}: restored historical terms")
    check(summary["normalization"]["id15_literal_rescue"]["source_verified"],f"{year}: full terms and names")
    check(summary["normalization"]["id16_literal_rescue"]["source_verified"],f"{year}: full terms and contextual Fuji")
    check(summary["normalization"]["id17_literal_rescue"]["source_verified"],f"{year}: extended full terms")
    check(summary["normalization"]["id18_literal_rescue"]["source_verified"],f"{year}: full terms and context span repair")
    check(summary["normalization"]["id19_literal_rescue"]["source_verified"],f"{year}: prior full terms and verified boundary repair")
    check(summary["normalization"]["id20_literal_rescue"]["source_verified"],f"{year}: ID20 literal and boundary audit")
    check(summary["normalization"]["id21_literal_rescue"]["source_verified"],f"{year}: ID21 final literal audit")
    months=audit["monthly"]
    check(sum(x["speech_records"] for x in months)==summary["speech_records"],f"{year}: month counts")
    active=[x for x in months if x["speech_records"]>0]
    peak=max(active,key=lambda x:x["speech_records"])
    coverage={"active_months":len(active),"first_month":active[0]["file"][:7],"last_month":active[-1]["file"][:7],"peak_month":peak["file"][:7],"peak_share":round(peak["speech_records"]/summary["speech_records"],6),"monthly":[{"month":x["file"][:7],"speeches":x["speech_records"],"meetings":x["meetings"]} for x in months]}
    tokens = manifest["tokens"]
    check(type(tokens) is int and tokens > 0 and tokens == summary["baseline_tokens"],
          f"{year}: tokens")
    check(sum(manifest["month_tokens"]) == tokens, f"{year}: monthly denominator")
    check(manifest["speech_records"] == summary["speech_records"] > 0, f"{year}: speeches")
    check(manifest["meetings"] == summary["meetings"] > 0, f"{year}: meetings")
    check(len(rows) == manifest["word_count"] == summary["retained_count"], f"{year}: word count")
    fields = manifest["word_index_fields"]
    for key in ("word", "count", "meeting_count", "speech_count"):
        check(key in fields, f"{year}: missing field {key}")
    parsed = {}
    for index, values in enumerate(rows):
        check(len(values) == len(fields), f"{year}: malformed row")
        row = dict(zip(fields, values))
        word, count = row["word"], row["count"]
        check(isinstance(word, str) and word and word not in parsed, f"{year}: duplicate word")
        check(type(count) is int and count >= summary["terms_min_count"], f"{year}: count")
        check(0 < row["meeting_count"] <= row["speech_count"] <= count,
              f"{year}: inconsistent frequency")
        parsed[word] = (count, row["meeting_count"], index)
    excluded = set(manifest["ranking_excluded_labels"])
    return {
        "year": year, "period": period, "tokens": tokens,
        "speech_records": summary["speech_records"], "meetings": summary["meetings"],
        "word_count": len(parsed), "terms_min_count": summary["terms_min_count"],
        "partial_calendar_year": year in (1890,1947),
        "coverage":coverage,"analyzed_speeches":summary["analyzed_speeches"],
        "source_snapshot":{"source_run":audit["provenance"]["source_run"],"source_artifact":audit["provenance"]["source_artifact"],"source_manifest_sha256":audit["provenance"]["source_manifest_sha256"]},
        "orthography":summary["normalization"]["orthography"],
        "words": parsed, "excluded": excluded,
    }


def rate(count, tokens):
    return 10000 * count / tokens


def comparison(current_count, current_tokens, old_count, old_tokens, ref_years):
    current, previous = rate(current_count, current_tokens), rate(old_count, old_tokens)
    lift, gain = current / previous, current - previous
    # Explicit descriptive composite, not a p-value. Favors real rate gain
    # and avoids pure ratio rankings dominated by tiny reference counts.
    return {
        "reference_count": old_count, "reference_tokens": old_tokens,
        "reference_years": list(ref_years), "reference_per_10000": round(previous, 6),
        "lift": round(lift, 6), "gain_per_10000": round(gain, 6),
        "score": round(max(0, gain) * max(0, math.log2(lift)), 6),
    }


def compare_if_positive(row, base_count, base_tokens, years, current_tokens):
    if not base_count or not base_tokens:
        return None
    ref = comparison(row["count"], current_tokens, base_count, base_tokens, years)
    if ref["lift"] < 1.5 or ref["gain_per_10000"] <= 0:
        return None
    return {**row, **ref}


def build(annual, output):
    check(bool(annual), "No annual datasets")
    years = sorted(annual)
    check(years == list(range(years[0], years[-1] + 1)), "Nonconsecutive year coverage")
    check(not output.exists(), "Refusing to overwrite existing output")
    output.mkdir(parents=True)
    info = [{k:v for k,v in annual[y].items() if k not in ("words","excluded","orthography")} for y in years]
    from imperial_id21_policy import ID21_RANK_ONLY, scoped_rank_only, global_extra_display_stop
    # Annual index exports all scoped labels. Do not accidentally promote
    # them to permanent exclusions via the historic cross-year union.
    scoped={y:scoped_rank_only(y) for y in years}
    excluded=set().union(*(annual[y]["excluded"]-scoped[y] for y in years)) | ID21_RANK_ONLY
    check(all(scoped[y]<=annual[y]["excluded"] for y in years),"Scoped exclusions not exported")
    check(all(annual[y]["orthography"]==annual[years[0]]["orthography"] for y in years),"Orthography policy mismatch")
    check(sum(annual[y]["speech_records"] for y in years)==1747478 and sum(annual[y]["meetings"] for y in years)==26143,"Frozen source corpus totals mismatch")
    # Dynamic patterns are exported for retained words per year; union is the deterministic rank-only policy across the corpus.
    check(all(ID21_RANK_ONLY <= annual[y]["excluded"] for y in years),"Static rank exclusion policy varies")
    check(all(all((not global_extra_display_stop(w)) or w in annual[y]["excluded"] for w in annual[y]["words"]) for y in years),"Dynamic exclusion not exported")
    all_series = defaultdict(dict)
    for y in years:
        for word, row in annual[y]["words"].items():
            all_series[word][y] = row
    # Search-only terms remain in the series, but not default rankings.
    rankings = {y: {"year": y, "distinctive": [], "rising_yoy": [],
                    "rising_5y": [], "newly_retained": [], "concentrated": [],"frequent":[]} for y in years}
    shards = defaultdict(list)
    for word, observations in sorted(all_series.items()):
        # Sparse pairs preserve unobserved as null without inflating storage.
        pairs = [[y, data[0]] for y, data in sorted(observations.items())]
        shard = hashlib.sha256(word.encode()).hexdigest()[:2]
        shards[shard].append([word, pairs])
        if word in excluded:
            continue
        observed = sorted(observations)
        total_count = sum(v[0] for v in observations.values())
        total_tokens = sum(annual[y]["tokens"] for y in observed)
        for y, (count, meetings, word_id) in observations.items():
            if word in scoped[y]:continue
            tokens = annual[y]["tokens"]
            row = {"word": word, "word_id": word_id, "count": count,
                   "meeting_count": meetings, "per_10000": round(rate(count,tokens),6),
                   "observed_years": len(observed)}
            yr = rankings[y]
            yr["frequent"].append(row)
            if count < MIN_COUNT or meetings < MIN_MEETINGS:continue
            other_years = [x for x in observed if x != y]
            if len(other_years) >= MIN_REFERENCE_YEARS:
                candidate = compare_if_positive(row,total_count-count,total_tokens-tokens,
                                                other_years,tokens)
                if candidate:
                    yr["distinctive"].append(candidate)
            # Sparse years are not called zero or declared first mentions.
            # This is concentration among retained counts only.
            if len(other_years) < MIN_REFERENCE_YEARS:
                yr["concentrated"].append({**row,"observed_count_share":round(count/total_count,6)})
            if y-1 in annual:
                if y-1 in observations:
                    candidate = compare_if_positive(row,observations[y-1][0],
                                                     annual[y-1]["tokens"],[y-1],tokens)
                    if candidate:
                        yr["rising_yoy"].append(candidate)
                else:
                    yr["newly_retained"].append({**row,"previous_year":y-1,
                                                   "previous_count":None,
                                                   "first_retained_year":min(observed)})
            prev = list(range(y-5,y))
            if all(p in observations for p in prev):
                candidate = compare_if_positive(row,sum(observations[p][0] for p in prev),
                                                 sum(annual[p]["tokens"] for p in prev),prev,tokens)
                if candidate:
                    yr["rising_5y"].append(candidate)
    for y, rank in rankings.items():
        for kind in ("distinctive","rising_yoy","rising_5y"):
            rank[kind].sort(key=lambda x:(-x["score"],-x["count"],x["word"]))
        for kind in ("newly_retained","concentrated"):
            rank[kind].sort(key=lambda x:(-x["per_10000"],-x["count"],x["word"]))
        rank["frequent"].sort(key=lambda x:(-x["count"],x["word"]))
        rank["candidate_counts"]={k:len(v) for k,v in rank.items() if isinstance(v,list)}
        for k in rank["candidate_counts"]:
            rank[k]=rank[k][:LIMIT]
        write(output/"years"/f"{y}.json",rank)
    for key, rows in sorted(shards.items()):
        write(output/"series"/f"{key}.json",rows)
    index = {
        "schema":1,"orthography":annual[years[0]]["orthography"],"analysis_revision":REVISION,"source_run":RUN_ID,"first_year":years[0],
        "last_year":years[-1],"annual":info,"total_speech_records":sum(x["speech_records"] for x in info),
        "total_word_year_rows":sum(x["word_count"] for x in info),"unique_retained_words":len(all_series),
        "ranking_excluded_labels":sorted(excluded),"ranking_excluded_by_year":{str(y):sorted(scoped[y]) for y in years if scoped[y]},"series_fields":["word","observed_year_count_pairs"],
        "series_shard":"first two hex characters of SHA-256 of exact UTF-8 word",
        "series_shards":sorted(shards),
        "missing":"No retained row. Count unknown: below annual cutoff or suppressed; not zero.",
        "source_word_id":"zero-based index into the same year's ID-0.21.0 public/words/index.json",
        "method":{
            "rate":"count per 10000 baseline noun tokens; overlapping compound occurrences allowed",
            "distinctive":"current vs pooled other years in which the word is retained; at least three reference years",
            "rising_yoy":"current vs previous calendar year; both retained",
            "rising_5y":"current vs pooled five immediately preceding calendar years; all retained",
            "newly_retained":"current retained, previous year not retained; not first occurrence",
            "concentrated":"retained in at most three years; observed count share, not true historical share",
            "score":"positive rate gain × log2(rate ratio), descriptive only; lift >= 1.5",
            "min_count":MIN_COUNT,"min_meetings":MIN_MEETINGS,"limit":LIMIT,
            "partial_year":"1890 opens in November; 1947 ends with the Imperial Diet. Annual coverage and concentration shown; rates do not remove session/agenda bias.","frequent":"descending occurrence count among retained rankable words; >=20 occurrences annual cutoff", "series":"Imperial Diet only, compared within 1890–1947; not pooled with postwar V6",
        },
    }
    write(output/"index.json",index)
    return index


def main():
    p=argparse.ArgumentParser()
    p.add_argument("--input",required=True,type=Path)
    p.add_argument("--output",required=True,type=Path)
    args=p.parse_args()
    expected={f"{PREFIX}{y}" for y in YEARS}
    present={f.name for f in args.input.iterdir() if f.is_dir()}
    check(present==expected, f"Annual artifacts mismatch: missing={sorted(expected-present)}, extra={sorted(present-expected)}")
    index=build({year:load_year(args.input,year) for year in YEARS},args.output)
    print(json.dumps({k:index[k] for k in ("first_year","last_year","total_speech_records","total_word_year_rows","unique_retained_words")}, ensure_ascii=False))


if __name__=="__main__":
    main()
