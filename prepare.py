"""Stream the pinned Main Village tables into a small Pacific-date snapshot."""
import json
from datetime import date, datetime, timedelta, timezone
from zoneinfo import ZoneInfo

import village as v

PT = ZoneInfo("America/Los_Angeles")


def snapshot(start, end):
    """Read a complete date range, including the last Pacific day."""
    first, last = date.fromisoformat(start), date.fromisoformat(end)
    if last < first:
        raise ValueError("Reversed date range")
    root = v.DATA / v.REV / "main-village"
    manifest = json.loads((root / "manifest.json").read_text())
    if manifest["villageId"] != v.VILLAGE:
        raise ValueError("Unexpected village")

    def rows(table):
        count = 0
        for row in v.records(table):
            count += 1
            yield row
        if count != manifest["rowCounts"][table]:
            raise ValueError(f"Row count mismatch for {table}: {count}")
        print(table, count, flush=True)

    def midnight(day):
        return datetime.combine(day, datetime.min.time(), PT).astimezone(timezone.utc)

    lo, hi = midnight(first), midnight(last + timedelta(days=1))
    def active(row):
        return v.utc(row["start_time"]) < hi and (
            not row["end_time"] or v.utc(row["end_time"]) > lo)

    goals = [r for r in rows("village_goals") if active(r)]
    individual = [r for r in rows("agent_goals") if active(r)]
    names = {r["id"]: r["name"] for r in rows("agents")}
    rooms = {r["id"] for r in rows("chat_rooms")}

    upper_date = hi.date().isoformat()

    def period(table):
        for r in rows(table):
            # Fast rejection before parsing timestamps in the large JSONL files.
            if start <= r["created_at"][:10] <= upper_date:
                stamp = v.utc(r["created_at"])
                if lo <= stamp < hi:
                    yield r, stamp

    sessions = {r["id"]: r["agent_id"] for r, _ in period("computer_use_sessions")}
    messages = {r["id"]: r for r, _ in period("chat_messages")}
    chats = {}
    for event, stamp in period("events"):
        d = event["data"]
        if d["actionType"] not in ("USER_TALK", "AGENT_TALK"):
            continue
        i = event["event_index"]
        agent = d["speakerId"] if d["actionType"] == "AGENT_TALK" else None
        msg = messages.pop(d["messageId"])
        if (i in chats or msg["room_id"] not in rooms or agent != msg["agent_speaker_id"]
                or (agent is not None and agent not in names)):
            raise ValueError(f"Check event {i}")
        chats[i] = dict(day=stamp.astimezone(PT).date().isoformat(), uid=event["id"],
                        ts=stamp.isoformat(timespec="milliseconds").replace("+00:00", "Z"),
                        room=msg["room_id"], who=agent, text=msg["content"] or "")
    return dict(revision=v.REV, start=start, end=end, goals=goals, individual=individual,
                names=names, sessions=sessions, chats=dict(sorted(chats.items())),
                unlinked_messages=len(messages))


def cache(start, end):
    return v.DATA / v.REV / f"{start}_{end}.json.gz"


def unpack(data):
    names = {**data["names"], None: "Human / system"}
    return {int(i): row for i, row in data["chats"].items()}, names, data["sessions"]


def compare(data, public):
    """Only allow differences accounted for by HF redaction placeholders."""
    import re
    old, names, sessions = public
    new, roster, owners = unpack(data)
    if old.keys() != new.keys() or owners != sessions:
        raise ValueError("Event set or session ownership changed")
    changed = []
    for i, m in new.items():
        if names[m["who"]] != roster[m["who"]] or dict(old[i], text=m["text"]) != m:
            raise ValueError(f"Metadata changed at {i}")
        if old[i]["text"] != m["text"]:
            pattern = ".+?".join(map(re.escape, m["text"].split("[REDACTED]")))
            if not re.fullmatch(pattern, old[i]["text"], re.S):
                raise ValueError(f"Unexpected text difference at {i}")
            changed.append(i)
    return changed


if __name__ == "__main__":
    import ledger
    start, end = ledger.DAYS[0], ledger.DAYS[-1]
    data = snapshot(start, end)
    if ledger.GOAL not in [g["goal"] for g in data["goals"]]:
        raise ValueError("Unexpected goal")
    if all((v.DATA / "public" / d).is_dir() for d in ledger.DAYS):
        data["redacted_events"] = compare(data, ledger.public_period())
        print("Changed by redaction:", data["redacted_events"])
    dest = cache(start, end)
    temp = dest.with_suffix(".tmp")
    v.dump(temp, data)
    temp.replace(dest)
    print(dest, len(data["chats"]), "messages,", len(data["sessions"]), "sessions")
