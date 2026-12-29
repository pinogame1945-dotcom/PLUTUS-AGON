#!/usr/bin/env python3
"""Benchmark a complete calendar year. Artifact contains metrics only."""
import argparse
import datetime as dt
import hashlib
import importlib.metadata
import json
import pathlib
import tempfile
import time
from collections import Counter

from trends_core import NDLClient, SudachiTerms, analyze_meeting, archive_bytes, compact, iter_meetings, month_ranges, write_atomic


def benchmark(start, end, work, output, experiment_output=None):
    begin = time.monotonic()
    client = NDLClient()
    if experiment_output:
        from trends_experiment import ExperimentTerms, summarize_experiment
        tokenizer = ExperimentTerms()
    else:
        tokenizer = SudachiTerms()
    init_seconds = time.monotonic() - begin
    aggregate = Counter()
    excluded = Counter()
    totals = Counter()
    timings = Counter()
    monthly = []
    experiment_months = []
    seen = set()
    for first, last in month_ranges(start, end):
        month = Counter()
        month_terms = Counter()
        if experiment_output:
            tokenizer.compounds = Counter()
        before = time.monotonic()
        for meeting in iter_meetings(client, first, last):
            issue = meeting["issueID"]
            if issue in seen:
                raise ValueError(f"Duplicate issue across partitions: {issue}")
            seen.add(issue)
            month["meetings"] += 1
            month["speech_records"] += len(meeting.get("speechRecord") or [])
            month["speech_chars"] += sum(len(s.get("speech") or "") for s in meeting.get("speechRecord") or [])
            mark = time.monotonic()
            raw, compressed = archive_bytes(meeting)
            month["raw_compact_bytes"] += len(raw)
            month["raw_gzip_bytes"] += len(compressed)
            write_atomic(work / "raw" / first.strftime("%Y-%m") / (issue + ".json.gz"), compressed)
            timings["raw_compress_write_seconds"] += time.monotonic() - mark
            mark = time.monotonic()
            derived = analyze_meeting(meeting, tokenizer)
            timings["analysis_seconds"] += time.monotonic() - mark
            mark = time.monotonic()
            d_raw, d_gzip = archive_bytes(derived)
            month["derived_bytes"] += len(d_raw)
            month["derived_gzip_bytes"] += len(d_gzip)
            write_atomic(work / "derived" / first.strftime("%Y-%m") / (issue + ".json.gz"), d_gzip)
            timings["derived_compress_write_seconds"] += time.monotonic() - mark
            mark = time.monotonic()
            excluded.update(derived["excluded"])
            month["analyzed_speeches"] += len(derived["speeches"])
            for speech in derived["speeches"]:
                for segment in speech["segments"]:
                    aggregate.update(segment)
                    if experiment_output:month_terms.update(segment)
                    month["tokens"] += len(segment)
            timings["aggregate_seconds"] += time.monotonic() - mark
        if experiment_output:
            experiment_months.append((first.strftime("%Y-%m"),month["tokens"],month_terms,tokenizer.compounds))
        totals.update(month)
        monthly.append({"month": first.strftime("%Y-%m"), **month, "elapsed_seconds": round(time.monotonic()-before,3)})
        print("MONTH_BENCHMARK " + json.dumps(monthly[-1], ensure_ascii=False), flush=True)
    result = {"complete": True, "period": {"from": start.isoformat(), "until": end.isoformat()},
              "versions": {"SudachiPy": importlib.metadata.version("SudachiPy"), "SudachiDict-core": importlib.metadata.version("SudachiDict-core")},
              "totals": dict(totals), "excluded": dict(excluded),
              "unique_terms": len(aggregate), "top_terms": aggregate.most_common(50),
              "requests": client.requests, "wire_bytes": client.wire_bytes,
              "decoded_api_bytes": client.decoded_bytes,
              "timings": {**{k:round(v,3) for k,v in timings.items()},
                          "tokenizer_init_seconds": round(init_seconds,3),
                          "api_request_parse_seconds": round(client.transfer_seconds,3),
                          "api_wait_seconds": round(client.wait_seconds,3),
                          "elapsed_seconds": round(time.monotonic()-begin,3)},
              "monthly": monthly}
    write_atomic(output, compact(result) + b"\n")
    if experiment_output:
        experiment = summarize_experiment(experiment_months)
        if experiment["baseline_tokens"] != totals["tokens"]:
            raise ValueError("Experiment and original baseline totals differ")
        write_atomic(experiment_output, compact(experiment) + b"\n")
        print("EXPERIMENT_RESULT " + json.dumps({k:experiment[k] for k in ("baseline","filtered","compounds_only","agenda","unique_baseline","unique_filtered","unique_compounds","unique_agenda")},ensure_ascii=False),flush=True)
    print("BENCHMARK_RESULT " + json.dumps(result,ensure_ascii=False), flush=True)


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--from-date", default="2025-01-01")
    p.add_argument("--until-date", default="2025-12-31")
    p.add_argument("--output", type=pathlib.Path, required=True)
    p.add_argument("--experiment-output", type=pathlib.Path)
    args = p.parse_args()
    with tempfile.TemporaryDirectory(prefix="agon-trends-") as directory:
        benchmark(dt.date.fromisoformat(args.from_date), dt.date.fromisoformat(args.until_date), pathlib.Path(directory), args.output, args.experiment_output)


if __name__ == "__main__":
    main()
