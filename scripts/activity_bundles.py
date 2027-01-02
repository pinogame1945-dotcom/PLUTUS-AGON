"""Build fast, revision-bound activity downloads without changing original shards."""
from __future__ import annotations
import gzip
import json
import re
from pathlib import Path


def compact(value):
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"), allow_nan=False).encode("utf-8")


def build(directory: Path) -> None:
    meta = json.loads((directory / "meta.json").read_text(encoding="utf-8"))
    revision = str(meta.get("revision") or meta.get("asOf") or meta["version"])
    for house, label in (("lower", "衆議院"), ("upper", "参議院")):
        files = meta["files"][house]
        if len(files) != len(set(files)):
            raise ValueError(f"Duplicate activity shard: {directory}/{house}")
        members, events = [], {}
        original_bytes = original_gzip = 0
        for name in files:
            if Path(name).name != name or not name.endswith(".json"):
                raise ValueError(f"Invalid activity shard name: {name}")
            raw = (directory / name).read_bytes()
            original_bytes += len(raw)
            original_gzip += len(gzip.compress(raw, mtime=0))
            part = json.loads(raw)
            members.extend(part["members"])
            # Same ordering/merge semantics as the original application.
            events.update(part["events"])
        if len(members) != meta["counts"]["roster"][label] or len({m["id"] for m in members}) != len(members):
            raise ValueError(f"Activity roster mismatch: {directory}/{house}")
        if any(event not in events for member in members for event in member["events"]):
            raise ValueError(f"Missing activity record: {directory}/{house}")
        sizes = {}
        for kind, records in (("members", members), ("events", events)):
            payload = {"revision": revision, "house": house, "kind": kind, kind: records}
            path = directory / f"activity-{house}-{kind}.json"
            if path.exists():
                raise ValueError(f"Bundle would overwrite data: {path}")
            raw = compact(payload)
            path.write_bytes(raw)
            if json.loads(path.read_bytes()) != payload:
                raise ValueError(f"Activity bundle validation failed: {path}")
            sizes[kind] = (len(raw), len(gzip.compress(raw, mtime=0)))
        size, compressed = sizes["members"]
        print(f"Activity bundle session {meta['session']} {house}: {len(files)} -> 1 initial data requests; "
              f"{len(members)} members, {len(events)} events preserved; "
              f"{original_bytes} -> {size} initial bytes; gzip estimate {original_gzip} -> {compressed} bytes")


def mount(data: Path) -> None:
    # Minimal structure-test fixtures do not contain a real activity snapshot.
    if not (data / "meta.json").is_file():
        return
    build(data)
    for meta in sorted((data / "archive").glob("*/meta.json")):
        if not re.fullmatch(r"[0-9]+", meta.parent.name):
            raise ValueError(f"Invalid archived session: {meta.parent}")
        build(meta.parent)
