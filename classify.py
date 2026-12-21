"""Classify a week of cached chats, one day at a time."""
import argparse
import csv
import json
from pathlib import Path
import shutil
import subprocess

import ledger as l
import village as v

ROOT = Path(__file__).parent
OUT = v.DATA / "week"
FLAGS = ["explicit", "revealed", "stated", "common", "other_private"]


def prompt(day, chats, names):
    ids = list(chats)
    focus = [i for i in ids if chats[i]["day"] == day]
    start, stop = ids.index(focus[0]), ids.index(focus[-1]) + 1
    lines = [f"Classify decisions {focus[0]} through {focus[-1]} only. Adjacent messages are context.",
             "Event | UTC | room | speaker | message"]
    for i in ids[max(0, start-20):stop+20]:
        m = chats[i]
        lines.append(f"{i} | {m['ts']} | {m['room'][:5]} | {names[m['who']]} | {m['text']}")
    return (ROOT / "rubric.txt").read_text() + "\n".join(lines)


def validate(row, day, chats):
    p, c, d = row["prior"], row["conflict"], row["decision"]
    f, b = row["followup"], row["other"]
    actor = chats[d]["who"]
    if not (actor and chats[d]["day"] == day and p < d and c <= d and c in chats
            and chats[p]["who"] == actor):
        raise ValueError("Check chronology and actor")
    if f is not None and (f < d or chats[f]["who"] != actor):
        raise ValueError("Check follow-up")
    if b is not None and chats[b]["who"] in (actor, None):
        raise ValueError("Check beneficiary")
    if row["other_private"] == "yes" and b is None:
        raise ValueError("Missing beneficiary")
    if row["outcome"] not in ("yielded", "held", "unresolved", "excluded"):
        raise ValueError("Check outcome")
    if row["outcome"] in ("yielded", "held") and f is None:
        raise ValueError("Missing action")
    if not row["reason"] or any(row[k] not in ("yes", "no", "unclear") for k in FLAGS):
        raise ValueError("Check labels")


def classify(text):
    cli = shutil.which("codex") or "/Applications/ChatGPT.app/Contents/Resources/codex-cli/bin/codex"
    args = [cli, "exec", "--ephemeral", "--no-subagents", "--sandbox", "read-only",
            "--skip-git-repo-check", "--disable", "apps", "--disable", "plugins",
            "--disable", "shell_tool", "--disable", "unified_exec", "-c", 'web_search="disabled"', "-"]
    result = subprocess.run(args, input=text, capture_output=True, text=True)
    if result.returncode:
        raise RuntimeError(result.stderr[-500:])
    return json.loads(result.stdout.strip().removeprefix("```json").removesuffix("```"))


def run(folder, allow_model=False):
    chats, names, _ = l.read_period()
    folder.mkdir(exist_ok=True, parents=True)
    for day in l.DAYS:
        file = folder / f"{day}.json"
        if not file.exists():
            if not allow_model:
                raise SystemExit(f"Missing {file}. Use --classify to spend Codex usage on missing days.")
            print("Classifying", day, flush=True)
            rows = classify(prompt(day, chats, names))
            for row in rows:
                validate(row, day, chats)
            file.write_text(json.dumps(rows, indent=2))
        rows = json.loads(file.read_text())
        print(day, len(rows), "decisions", flush=True)


def save(path, rows):
    with path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=rows[0])
        writer.writeheader()
        writer.writerows(rows)


def summarize(rows, speakers):
    for name in sorted(speakers):
        for label in FLAGS[:3]:
            group = [r for r in rows if r["agent"] == name and r[label] == "yes"]
            yields = [r for r in group if r["outcome"] == "yielded"]
            held = sum(r["outcome"] == "held" for r in group)
            n = len(yields) + held
            yield dict(agent=name, definition=label, yielded=len(yields), held=held,
                       unresolved=sum(r["outcome"] == "unresolved" for r in group),
                       rate=round(len(yields)/n, 4) if n else "NA",
                       common=sum(r["common"] == "yes" for r in yields),
                       other_private=sum(r["other_private"] == "yes" for r in yields),
                       both=sum(r["common"] == r["other_private"] == "yes" for r in yields))


def export(folder):
    chats, names, _ = l.read_period()
    rows = []
    for day in l.DAYS:
        for r in json.loads((folder / f"{day}.json").read_text()):
            validate(r, day, chats)
            msg = chats[r["decision"]]
            other = chats[r["other"]]["who"] if r["other"] else ""
            rows.append(dict(day=day, agent=names[msg["who"]], other_agent=names.get(other, ""),
                             **r, agent_id=msg["who"], other_id=other, event_id=msg["uid"],
                             replay=l.link(r["decision"], msg)))
    rows.sort(key=lambda r: r["decision"])
    if not rows:
        raise ValueError("No episodes found, check the daily responses")
    if len({r["decision"] for r in rows}) != len(rows):
        raise ValueError("Inspect duplicate decision events")
    save(folder / "ledger.csv", rows)
    speakers = {names[m["who"]] for m in chats.values() if m["who"]}
    save(folder / "agents.csv", list(summarize(rows, speakers)))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--classify", action="store_true", help="Use Codex for missing days only")
    args = parser.parse_args()
    run(OUT, args.classify)
    export(OUT)
