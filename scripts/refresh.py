#!/usr/bin/env python3
"""Refresh one complete, validated public snapshot. Failed runs leave data untouched."""
import argparse
import datetime as dt
import hashlib
import json
import math
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
from collections import Counter

from sources import ROOT

HOUSES = {"lower": "衆議院", "upper": "参議院"}
NUMERIC = ("meetings", "turns", "questions", "bills", "cosponsors", "laws", "attendance",
           "governmentMeetings", "governmentAttendance", "chairMeetings", "directorMeetings",
           "amendments", "resolutions", "recordedVotes", "voted", "notVoted", "score")
# A fall in raw source volume requires investigation; legitimate corrections can be
# accepted through an explicitly dispatched override, not by the scheduled run.
GUARDS = (
    ("meetings", "meetings"), ("meetings", "records"), ("questions", "rows"),
    ("bills", "pages"), ("votes", "pages"), ("extended", "attendanceHeaders"),
    ("extended", "governmentBills"), ("extended", "governmentBillsChecked"),
)


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def write(path, value):
    path.write_text(json.dumps(value, ensure_ascii=False, separators=(",", ":")) + "\n", encoding="utf-8")


def require(condition, message):
    if not condition:
        raise ValueError(message)


def validate(directory, previous=None, allow_decrease=False):
    meta = read(directory / "meta.json")
    require(type(meta["session"]) is int and meta["session"] > 0, "Invalid session")
    require(dt.date.fromisoformat(meta["from"]) <= dt.date.fromisoformat(meta["until"])
            <= dt.date.fromisoformat(meta["asOf"]), "Invalid dates")
    counts = meta["counts"]
    require(set(meta["files"]) == set(HOUSES), "Both houses must be present")
    require(counts["roster"]["衆議院"] > 400 and counts["roster"]["参議院"] > 200, "Incomplete member roster")
    require(counts["meetings"]["meetings"] > 0, "No published meeting records yet; keep previous snapshot")
    require(counts["votes"]["pages"] == counts["votes"]["parsed"], "Some vote pages were not parsed")
    for group, val, total in (("questions", "matched", "rows"), ("bills", "withMatchedNamedSponsor", "pages")):
        require(counts[group][val] >= counts[group][total] * .8, f"Low match coverage: {group}")
    all_ids = set()
    all_files = set()
    for code, house in HOUSES.items():
        members, events = [], {}
        for name in meta["files"][code]:
            require(Path(name).name == name and name.startswith(code + "-") and name.endswith(".json"), "Invalid shard name")
            require(name not in all_files, f"Duplicate shard: {name}")
            all_files.add(name)
            part = read(directory / name)
            members.extend(part["members"])
            require(not (set(events) & set(part["events"])), "Duplicate events within house")
            events.update(part["events"])
        require(len(members) == counts["roster"][house], f"Roster count mismatch: {house}")
        for m in members:
            require(m["house"] == house and m["id"] not in all_ids, "Duplicate or wrong-house member")
            all_ids.add(m["id"])
            require(all(type(m[k]) is int and m[k] >= 0 for k in NUMERIC), f"Invalid counters for {m['id']}")
            require(m["voted"] + m["notVoted"] == m["recordedVotes"], "Vote counts disagree")
            require(len(m["events"]) == len(set(m["events"])) and set(m["events"]) <= set(events), f"Broken member event reference: {m['id']}")
            score = (m["meetings"] + 3*m["questions"] + 5*m["bills"] + 10*m["laws"] +
                     sum(m[k] for k in ("attendance", "governmentMeetings", "governmentAttendance", "chairMeetings",
                                        "directorMeetings", "cosponsors", "resolutions")) + 3*m["amendments"])
            require(m["score"] == score, f"Score mismatch: {m['id']}")
            require(math.isfinite(m["roleAverage"]) and math.isfinite(m["roleDelta"]) and m["rolePeers"] > 0, "Invalid role comparison")
        require(all(e["id"] == key and e["url"].startswith("https://") for key, e in events.items()), "Malformed event")
    actual_files = {p.name for p in directory.glob("*.json")}
    require(actual_files == all_files | {"meta.json", "government.json"} or
            actual_files == all_files | {"meta.json", "government.json", "sessions.json"}, "Stale or missing JSON shards")
    gov = read(directory / "government.json")["bills"]
    ext = counts["extended"]
    require(len(gov) == ext["governmentBills"] and sum(bool(b["confirmed"]) for b in gov) == ext["governmentBillsChecked"], "Government bill count mismatch")
    require(len({b["number"] for b in gov}) == len(gov), "Duplicate government bills")
    require(ext["attendanceHeaders"] or counts["meetings"]["meetings"] < 20, "Attendance parser unexpectedly empty")
    if previous is not None:
        require(meta["session"] >= previous["session"], "Refusing to replace latest with an older session")
        if meta["session"] == previous["session"]:
            old = previous["counts"]
            drops = [f"{a}.{b}: {old[a][b]} -> {counts[a][b]}" for a, b in GUARDS if counts[a][b] < old[a][b]]
            for house in HOUSES.values():
                if ext["committeeRosters"].get(house, 0) < old["extended"]["committeeRosters"].get(house, 0):
                    drops.append(f"committeeRosters.{house} declined")
            if drops:
                require(allow_decrease, "Source data declined; previous snapshot kept: " + "; ".join(drops))
                print("Explicitly accepted decrease: " + "; ".join(drops), flush=True)
                meta.setdefault("warnings", []).append("手動承認された集計減少：" + "; ".join(drops))
                write(directory / "meta.json", meta)
    print(f"Validated session {meta['session']}: {len(all_ids)} members, {len(all_files)} shards", flush=True)
    return meta


def session_entry(directory, archived):
    m = read(directory / "meta.json")
    return {k: m[k] for k in ("session", "from", "until", "asOf")} | {"archived": archived}


def combine(current, fresh, target, previous, meta):
    """Archives are the last validated snapshot for each completed session."""
    target.mkdir()
    archive = target / "archive"
    if (current / "archive").is_dir():
        shutil.copytree(current / "archive", archive)
    if previous and previous["session"] != meta["session"]:
        destination = archive / str(previous["session"])
        require(not destination.exists(), f"Archive already exists: {destination.name}")
        destination.mkdir(parents=True)
        for p in current.glob("*.json"):
            if p.name != "sessions.json":
                shutil.copy2(p, destination / p.name)
        validate(destination)
    for p in fresh.glob("*.json"):
        shutil.copy2(p, target / p.name)
    entries = [session_entry(target, False)]
    if archive.exists():
        for p in archive.iterdir():
            if p.is_dir():
                require(p.name.isdigit(), "Invalid session archive directory")
                entry = session_entry(p, True)
                require(entry["session"] == int(p.name), "Archive directory/session mismatch")
                entries.append(entry)
    entries.sort(key=lambda m: m["session"], reverse=True)
    require(len({e["session"] for e in entries}) == len(entries), "Duplicate archived session")
    write(target / "sessions.json", {"latest": meta["session"], "sessions": entries})


def refresh(output, allow_decrease=False, offline_scope=None, offline_cache=None):
    output = output.resolve()
    output.parent.mkdir(parents=True, exist_ok=True)
    previous = read(output / "meta.json") if (output / "meta.json").is_file() else None
    with tempfile.TemporaryDirectory(prefix="agon-refresh-", dir=output.parent) as work:
        work = Path(work)
        env = dict(os.environ, AGON_CACHE_DIR=str(offline_cache.resolve() if offline_cache else work / "cache"),
                   AGON_DATA_DIR=str(work / "fresh"), AGON_SCOPE_FILE=str(work / "scope.json"),
                   AGON_OFFLINE="1" if offline_scope else "0", PYTHONDONTWRITEBYTECODE="1")
        def run(name, *args):
            subprocess.run([sys.executable, str(ROOT / "scripts" / name), *args], env=env, check=True)
        if offline_scope:
            scope = read(offline_scope)
            write(work / "scope.json", scope)
        else:
            # Run discovery with the exact same fresh cache used by the collectors.
            subprocess.run([sys.executable, "-c",
                            "from sources import discover; import json, os; from pathlib import Path; "
                            "Path(os.environ['AGON_SCOPE_FILE']).write_text(json.dumps(discover(),ensure_ascii=False), encoding='utf-8')"],
                           cwd=ROOT / "scripts", env=env, check=True)
            scope = read(work / "scope.json")
            run("fetch_meetings.py", "--session", str(scope["session"]), "--from-date", scope["from"], "--until-date", scope["until"])
        print("Session scope:", json.dumps(scope, ensure_ascii=False), flush=True)
        run("build_data.py")
        run("enrich_activity.py")
        fresh = work / "fresh"
        meta = validate(fresh, previous, allow_decrease)
        # Cache-busting revision reflects the actual snapshot, not the schema version.
        digest = hashlib.sha256()
        for p in sorted(fresh.glob("*.json")):
            digest.update(p.name.encode())
            digest.update(p.read_bytes())
        meta["revision"] = digest.hexdigest()[:16]
        write(fresh / "meta.json", meta)
        target = work / "publish"
        combine(output, fresh, target, previous, meta)
        validate(target)
        backup = work / "previous"
        if output.exists():
            output.rename(backup)
        try:
            target.rename(output)
        except BaseException:
            if backup.exists():
                backup.rename(output)
            raise
        print(f"Snapshot ready: {output / 'meta.json'}", flush=True)


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--data-dir", type=Path, default=ROOT / "data")
    p.add_argument("--validate-only", action="store_true")
    p.add_argument("--allow-decrease", action="store_true", help="Explicitly accept a verified source correction")
    p.add_argument("--offline-scope", type=Path, help="Replay an existing fixture (never fetch live sources)")
    p.add_argument("--offline-cache", type=Path)
    args = p.parse_args()
    if bool(args.offline_scope) != bool(args.offline_cache):
        p.error("Both offline fixture options are required together")
    if args.offline_scope and args.data_dir.resolve() == ROOT / "data":
        p.error("Offline replay must use a separate --data-dir")
    if args.validate_only:
        validate(args.data_dir)
    else:
        refresh(args.data_dir, args.allow_decrease, args.offline_scope, args.offline_cache)


if __name__ == "__main__":
    main()
