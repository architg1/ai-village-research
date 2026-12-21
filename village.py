"""Small public AI Village snapshots and streaming readers for the research export."""
import argparse
from datetime import date, datetime, timezone
import gzip
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
from uuid import UUID
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parent
DATA = Path(os.environ.get("VILLAGE_DATA", ROOT / "data"))
API = "https://theaidigest.org/village/api/"
VILLAGE = "00ebc425-074c-466f-ab2d-5aa2efa445aa"
REPO = "aidigestorg/ai-village"
EXPORT = json.loads((ROOT / "export.json").read_text())
REV = EXPORT["revision"]
TABLES = "agents agent_goals village_goals events chat_rooms chat_messages computer_use_sessions agent_memories".split()


def fetch(url):
    response = subprocess.check_output([
        "curl", "-fsS", "--retry", "2", "--max-time", "120", url
    ])
    return json.loads(response)


def digest(path):
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def dump(path, obj):
    with gzip.open(path, "wt", encoding="utf8") as f:
        json.dump(obj, f, ensure_ascii=False)


def load(path):
    with gzip.open(path, "rt", encoding="utf8") as f:
        return json.load(f)


def verify(folder):
    manifest = json.loads((folder / "manifest.json").read_text())
    for name, meta in manifest["files"].items():
        if digest(folder / name) != meta["sha256"]:
            raise ValueError(f"Checksum mismatch for {name}")
    return manifest


def sample(day, root=DATA, get=fetch):
    day = date.fromisoformat(day).isoformat()
    dest = root / "public" / day
    if dest.exists():
        return verify(dest)
    dest.parent.mkdir(parents=True, exist_ok=True)
    query = f"?villageId={VILLAGE}&date={day}"
    meta = {"date_pt": day, "village": VILLAGE, "files": {}}
    with tempfile.TemporaryDirectory(dir=dest.parent) as tmp:
        stage = Path(tmp) / "snapshot"
        stage.mkdir()

        def save(name, endpoint):
            url = API + endpoint
            obj = get(url)
            path = stage / (name + ".json.gz")
            dump(path, obj)
            meta["files"][path.name] = {
                "url": url, "sha256": digest(path),
                "retrieved": datetime.now(timezone.utc).isoformat()
            }
            return obj

        overview = save("overview", "overview")
        if overview["village"]["id"] != VILLAGE:
            raise ValueError("Unexpected village")
        meta["goals"] = [g["goal"] for g in overview["goals"]
                         if g["startDate"] <= day <= (g.get("endDate") or day)]
        seen = set()
        page = 1
        while True:
            batch = save(f"events-{page:04}", "events" + query +
                         (f"&page={page}" if page > 1 else ""))
            if batch["windowDate"] != day:
                raise ValueError("Unexpected events date")
            before = len(seen)
            for row in batch["events"]:
                if row["villageId"] != VILLAGE or row["id"] in seen:
                    raise ValueError("Wrong village or duplicate event. Try a completed day.")
                seen.add(row["id"])
            if not batch["hasMore"]:
                break
            if before == len(seen):
                raise ValueError("Pagination stalled")
            page += 1
        sessions = save("sessions", "computer-use-sessions" + query + "&detail=none")
        if sessions["windowDate"] != day:
            raise ValueError("Unexpected sessions date")
        meta.update(events=len(seen), sessions=len(sessions["sessions"]))
        (stage / "manifest.json").write_text(json.dumps(meta, indent=2))
        stage.rename(dest)
    return verify(dest)


def events(day, root=DATA):
    """Iterate one cached Pacific day in ascending event index order."""
    folder = root / "public" / date.fromisoformat(day).isoformat()
    manifest = verify(folder)
    rows = [e for name in manifest["files"] if name.startswith("events-")
            for e in load(folder / name)["events"]]
    yield from sorted(rows, key=lambda e: e["eventIndex"])


def messages(day, root=DATA):
    for event in events(day, root):
        data = event["data"]
        if data["actionType"] in ("AGENT_TALK", "USER_TALK"):
            yield {"event_id": event["id"], "event_index": event["eventIndex"],
                   "timestamp": event["createdAt"], "kind": data["actionType"],
                   "agent_id": data.get("speakerId") if data["actionType"] == "AGENT_TALK" else None,
                   "content": data.get("content")}


def detail(kind, uid, before=None, root=DATA):
    uid = str(UUID(uid))
    if kind == "memories":
        endpoint = f"agent/{uid}/memories"
        if before is not None:
            endpoint += f"?createdAt={int(before)}"
    else:
        endpoint = f"computer-use-sessions/{uid}/turns"
    folder = root / "details" / kind / uid
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / f"{before if before is not None else 'default'}.json.gz"
    if not path.exists():
        url = API + endpoint
        obj = fetch(url)
        with tempfile.TemporaryDirectory(dir=folder) as tmp:
            temp = Path(tmp) / path.name
            dump(temp, {"url": url, "retrieved": datetime.now(timezone.utc).isoformat(),
                        "response": obj})
            temp.replace(path)
    return path


def selection(turns=False, memories=False):
    skip = set()
    if not turns:
        skip.add("main-village/computer_use_turns.jsonl.gz")
    if not memories:
        skip.add("main-village/agent_memories.jsonl.gz")
    return {k: n for k, n in EXPORT["bytes"].items() if k not in skip}


def bulk(turns=False, memories=False, plan=False):
    files = selection(turns, memories)
    dest = DATA / REV
    pending = {k: n for k, n in files.items()
               if not (dest / k).is_file() or (dest / k).stat().st_size != n}
    needed = sum(pending.values())
    print(f"Selected {sum(files.values()):,} bytes, estimated remaining {needed:,} bytes",
          flush=True)
    if plan:
        for k, n in files.items():
            print(f"{n:>14,}  {k}")
        return
    local = ROOT / ".venv" / "bin" / "hf"
    cli = str(local) if local.is_file() else shutil.which("hf")
    if not cli:
        raise RuntimeError("Install the Hugging Face CLI and authenticate. See README.md.")
    DATA.mkdir(parents=True, exist_ok=True)
    if needed and shutil.disk_usage(DATA).free < needed + 2 * 1024**3:
        raise RuntimeError("Insufficient space for this selection plus 2 GiB reserve.")
    subprocess.run([cli, "download", REPO, *files, "--repo-type", "dataset",
                    "--revision", REV, "--local-dir", str(dest)], check=True)
    for name, size in files.items():
        if (dest / name).stat().st_size != size:
            raise ValueError(f"Unexpected file size for {name}")


def records(table, root=DATA):
    """Stream one compressed export table, retaining source field names."""
    if table not in TABLES + ["computer_use_turns"]:
        raise ValueError(table)
    path = root / REV / "main-village" / (table + ".jsonl.gz")
    with gzip.open(path, "rt", encoding="utf8") as f:
        for line in f:
            yield json.loads(line)


def utc(value):
    """The HF export uses a space and UTC without an offset, with 0–6 fractional digits."""
    if value[10:11] == " " and not any(x in value[11:] for x in "+-Z"):
        seconds, _, fraction = value.partition(".")
        stamp = datetime.fromisoformat(seconds + "." + fraction.ljust(6, "0"))
        return stamp.replace(tzinfo=timezone.utc)
    stamp = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if stamp.tzinfo is None:
        raise ValueError("Missing time zone in ISO timestamp")
    return stamp.astimezone(timezone.utc)


def date_range(rows, field, start, end):
    """Filter an iterable by inclusive Pacific dates using HF UTC or zoned ISO timestamps."""
    first, last = date.fromisoformat(start), date.fromisoformat(end)
    if first > last:
        raise ValueError("Start date must precede or equal end date")
    pacific = ZoneInfo("America/Los_Angeles")
    for row in rows:
        stamp = utc(row[field])
        if first <= stamp.astimezone(pacific).date() <= last:
            yield row


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    for cmd in ("sample", "check"):
        commands.add_parser(cmd).add_argument("day", nargs="?", default="2025-12-08")
    commands.add_parser("turns").add_argument("session_id")
    mem = commands.add_parser("memories")
    mem.add_argument("agent_id")
    mem.add_argument("--before", type=int, help="UTC epoch milliseconds")
    download = commands.add_parser("bulk")
    download.add_argument("--turns", action="store_true")
    download.add_argument("--memories", action="store_true")
    download.add_argument("--plan", action="store_true", help="Preview file sizes offline")
    commands.add_parser("count").add_argument("table", choices=TABLES + ["computer_use_turns"])
    args = parser.parse_args()
    if args.command == "sample":
        print(json.dumps(sample(args.day), indent=2))
    elif args.command == "check":
        print(sum(1 for _ in events(args.day)), "events,",
              sum(1 for _ in messages(args.day)), "chat messages")
    elif args.command == "bulk":
        bulk(args.turns, args.memories, args.plan)
    elif args.command == "count":
        print(sum(1 for _ in records(args.table)))
    elif args.command == "turns":
        print(detail("turns", args.session_id))
    else:
        print(detail("memories", args.agent_id, args.before))


if __name__ == "__main__":
    try:
        main()
    except (OSError, RuntimeError, ValueError, subprocess.CalledProcessError) as exc:
        raise SystemExit(str(exc))

