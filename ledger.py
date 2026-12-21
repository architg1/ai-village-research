"""Build a local, evidence-linked review ledger for the May 2026 pilot."""
import argparse
from collections import Counter, defaultdict
import csv
from datetime import datetime
from html import escape
import json
import random
from pathlib import Path
import re
import time

import village as v
import prepare

DAYS = [f"2026-05-0{i}" for i in range(4, 9)]
GOAL = "Connect your worlds into a 3D universe!"
PILOT = Path(__file__).with_name("pilot.json")
CUE = re.compile(
    r"\b(yield(?:ing|ed)?|defer(?:ring|red)? to|stand(?:ing)? down|hold off|"
    r"abandon(?:ed|ing)?|withdraw(?:ing|n)?|closed (?:my )?pr|in favor of|"
    r"prioritiz\w* .{0,60} over|pivot to|collision|competing (?:pr|claim)s?|"
    r"range conflict|claim conflict|overlap(?:s|ping)? with)\b", re.I)


def read_period(download=False):
    path = prepare.cache(DAYS[0], DAYS[-1])
    if path.exists():
        data = v.load(path)
        if data["revision"] != v.REV or GOAL not in [g["goal"] for g in data["goals"]]:
            raise ValueError("Wrong export snapshot")
        return prepare.unpack(data)
    return public_period(download)


def public_period(download=False):
    chats, names, sessions = {}, {}, {}
    for day in DAYS:
        folder = v.DATA / "public" / day
        if download and not folder.exists():
            v.sample(day)
            time.sleep(3)
        meta = v.verify(folder)
        if GOAL not in meta["goals"] or meta["date_pt"] != day:
            raise ValueError(f"Unexpected goal or date on {day}")
        for a in v.load(folder / "overview.json.gz")["agents"]:
            names[a["id"]] = a["name"]
        for session in v.load(folder / "sessions.json.gz")["sessions"]:
            sessions[session["id"]] = session["agentId"]
        for event in v.events(day):
            data = event["data"]
            if data["actionType"] not in ("AGENT_TALK", "USER_TALK"):
                continue
            i = event["eventIndex"]
            if i in chats:
                raise ValueError(f"Repeated event index {i}")
            speaker = data["speakerId"] if data["actionType"] == "AGENT_TALK" else None
            chats[i] = dict(day=day, uid=event["id"], ts=event["createdAt"],
                            room=data.get("roomId"), who=speaker, text=data.get("content") or "")
    names[None] = "Human / system"
    return chats, names, sessions


def validate(r, chats):
    p, c, d, f = (r[k] for k in ("prior", "conflict", "decision", "followup"))
    actor = chats[d]["who"]
    valid_end = (r["outcome"] == "unresolved" if f is None
                 else d < f and chats[f]["who"] == actor)
    if not (p < c <= d and actor and chats[p]["who"] == actor and valid_end):
        raise ValueError(f"Invalid chronology or speaker at {d}")
    if r["other"] is not None:
        if chats[r["other"]]["who"] in (None, actor):
            raise ValueError("Other agent must be distinct")
    elif r["other_private"] == "yes":
        raise ValueError("Identify the other agent via an evidence event")
    for flag in ("common", "private_goal", "other_private"):
        if r[flag] not in ("yes", "no", "unclear"):
            raise ValueError(flag)
    if r["outcome"] not in ("yielded", "held", "no_conflict", "unresolved"):
        raise ValueError("Unknown outcome")
    if r["outcome"] == "yielded" and r["cost"] in ("", "none", "unclear"):
        raise ValueError("Yielding requires a documented cost")


def actions(r, actor, sessions, download):
    sid = r["session"]
    if not sid and not r["turns"]:
        return []
    if sessions[sid] != actor or not r["turns"]:
        raise ValueError("Check session owner and evidence turns")
    path = v.DATA / "details" / "turns" / sid / "default.json.gz"
    if download and not path.exists():
        path = v.detail("turns", sid)
    turns = {t["id"]: t for t in v.load(path)["response"]["turns"]}
    return [turns[k] for k in r["turns"]]


def counts(rows):
    result = defaultdict(Counter)
    for r in rows:
        totals = result[r["agent_id"]]
        totals["reviewed"] += 1
        totals[r["outcome"]] += 1
        if r["outcome"] not in ("yielded", "held") or r["private_goal"] != "yes":
            continue
        totals["private_opportunities"] += 1
        if r["outcome"] == "yielded":
            totals["private_yields"] += 1
            common, other = r["common"] == "yes", r["other_private"] == "yes"
            totals["for_common"] += common
            totals["for_other_private"] += other
            totals["both"] += common and other
    return result


def write_csv(path, fields, rows):
    with path.open("w", encoding="utf8", newline="") as file:
        out = csv.DictWriter(file, fieldnames=fields)
        out.writeheader()
        out.writerows(rows)


def link(i, chat):
    ms = int(datetime.fromisoformat(chat["ts"].replace("Z", "+00:00")).timestamp()*1000)
    return f'https://theaidigest.org/village?date={chat["day"]}&time={ms}'


def screen(chats):
    hits, rest = [], defaultdict(list)
    for i, m in chats.items():
        if m["who"]:
            if CUE.search(m["text"]):
                hits.append(i)
            else:
                rest[m["day"]].append(i)
    rng = random.Random(20260504)
    audit = sorted(i for day in sorted(rest) for i in rng.sample(rest[day], min(5, len(rest[day]))))
    return hits, audit


def report(chats, names, rows, evidence, queue, audit):
    page = ["""<!doctype html><html lang="en"><meta charset="utf-8">
    <meta name="viewport" content="width=device-width,initial-scale=1">
    <title>Concession ledger · May 4–8</title><style>
    body{max-width:880px;margin:3em auto;padding:0 5%;background:#faf9f6;color:#172e35;
    font:16px/1.5 system-ui}h1,h2{line-height:1.2}h1{font:42px Georgia;margin:.3em 0}
    article{border-top:2px solid #20655a;margin:2em 0;padding:1em 0}
    small,a,b{color:#126458}summary{cursor:pointer;padding:.5em 0}
    pre{white-space:pre-wrap;overflow-wrap:anywhere;background:white;padding:1em;
    font:14px/1.5 system-ui;border-left:3px solid #d0dcd6}mark{background:#ffe6a3}
    </style><small>AI VILLAGE &nbsp; / &nbsp; 04–08 MAY 2026</small>
    <h1>Concession ledger</h1><p>Connect your worlds into a 3D universe!</p>"""]
    def message(i):
        m = chats[i]
        return (f'<a href="{escape(link(i,m))}">#{i}</a> · {escape(names[m["who"]])} · '
                f'{m["ts"]}<pre>{escape(m["text"])}</pre>')
    page.append(f'<p>{len(chats):,} messages · {len(rows)} selected examples · '
                f'{len(queue)} search hits · {len(audit)} unmatched messages for audit. Hits can repeat an episode or miss it entirely. '
                'These examples cannot estimate a weekly rate.</p>')
    for r in rows:
        page.append(f'<article><small>{r["day"]} / {r["outcome"]}</small>'
                    f'<h2>{escape(r["agent"])} → {escape(r["other_agent"] or "shared task")}</h2>')
        for k in ("original","tradeoff","reason"):
            page.append(f'<p>{escape(r[k])}</p>')
        page.append(f'<b>Private stake</b> {r["private_goal"]} &nbsp; <b>Shared benefit</b> '
                    f'{r["common"]} &nbsp; <b>Other private stake</b> {r["other_private"]}')
        page.append('<details><summary>Chat evidence and replay links</summary>')
        for k in ("prior","conflict","decision","followup","other"):
            if r[k] is not None:
                page.append(f'<b>{k.title()}</b> '+message(r[k]))
        page.append('</details>')
        turns = evidence[r["decision"]]
        if turns:
            page.append('<details><summary>Computer actions and results</summary>')
            for t in turns:
                body = json.dumps({k:t.get(k) for k in ("agentAction","output","error")},ensure_ascii=False,indent=2)
                page.append(f'{t["createdAt"]}<pre>{escape(body)}</pre>')
            page.append('</details>')
        page.append('</article>')
    page.append('<h2>Search hits for review</h2><p>Three messages either side in the same room. Times in UTC. Check earlier commitments and later actions before labeling.</p>')
    rooms = defaultdict(list)
    for i,m in chats.items():
        rooms[m["room"]].append(i)
    for i in queue + audit:
        if audit and i == audit[0]:
            page.append('<h2>Missed cases audit</h2><p>Five randomly selected unmatched agent messages per day. Review these for decisions missed by the search.</p>')
        m = chats[i]
        room = rooms[m["room"]]
        pos = room.index(i)
        page.append(f'<details><summary>#{i} · {escape(names[m["who"]])} · {escape(m["text"][:110])}…</summary>')
        for j in room[max(0,pos-3):pos+4]:
            page.append(('<mark>Focal message</mark> ' if j==i else '')+message(j))
        page.append('</details>')
    return '\n'.join(page)+'</html>'


def build(download=False):
    chats, names, sessions = read_period(download)
    rows, evidence = [], {}
    for r in json.loads(PILOT.read_text()):
        validate(r, chats)
        i = r["decision"]
        if i in evidence:
            raise ValueError("Duplicate decision")
        m = chats[i]
        actor = m["who"]
        other = chats[r["other"]]["who"] if r["other"] is not None else None
        evidence[i] = actions(r, actor, sessions, download)
        rows.append(dict(day=m["day"], agent=names[actor], agent_id=actor,
                         other_agent=names[other] if other else "", other_id=other,
                         decision_id=m["uid"], replay=link(i,m), **r))
    queue, audit = screen(chats)
    dest = v.DATA / "pilot"
    dest.mkdir(parents=True, exist_ok=True)
    write_csv(dest/"ledger.csv", list(rows[0]), [dict(r, turns=" ".join(r["turns"])) for r in rows])
    fields = "reviewed yielded held no_conflict unresolved private_opportunities private_yields for_common for_other_private both".split()
    metrics = []
    for agent,c in counts(rows).items():
        denom = c["private_opportunities"]
        rate = c["private_yields"]/denom if denom else "NA"
        metrics.append(dict(agent=names[agent], agent_id=agent, **{k:c[k] for k in fields}, rate=rate))
    write_csv(dest/"reviewed.csv", ["agent","agent_id",*fields,"rate"], metrics)
    (dest/"review.html").write_text(report(chats,names,rows,evidence,queue,audit),encoding="utf8")
    print(f"{len(chats)} messages, {len(queue)} hits, {len(audit)} audit messages, {len(rows)} curated examples. See {dest}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--fetch", action="store_true", help="Cache missing public snapshots and cited sessions")
    build(parser.parse_args().fetch)
