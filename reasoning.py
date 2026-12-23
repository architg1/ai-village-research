"""Why did the target do it, or not? Read the target's own reasoning behind its reply, with and without a stake.

Every analysed request whose target replied naming the requester within 72 h and left readable reasoning is labelled:
the reason in its private reasoning and the reason in its public reply. The reply is the target's first chat message in
that window that names the requester; its reasoning is stored in the export's events table.
Output: results/<labeller>/reasoning/reasons.csv (every case) and reasons_sample.md (random examples); figures in
results/<labeller>/figures/: Fig_5.* (whether the reason is in the CoT, the chat reply, both or neither) and Fig_6.*
(which reasons the CoT gives, by stake).
"""
import csv, gzip, json, random, re
from collections import defaultdict
from hashlib import sha256

import common
import study
from common import load_json, records, save_answers, utc

PAIRS_FROM = "deepseek-v4.1-flash"  # whose stake / did labels pick the cases
LABELLER = "deepseek-v4.1-flash"    # who reads the reasoning
SAMPLE = 50       # examples in each sample.md
BATCH = 4         # with 8 long cases, half the replies came back as broken JSON
EXCERPT = 4000    # characters of reasoning shown to the labeller
REPLY = 1500      # characters of the reply shown; a quarter of replies run past 500

OUT = study.RESULTS / LABELLER / "reasoning"
FIGURES = study.RESULTS / LABELLER / "figures"  # alongside figures.py's
REASON_TEXT = {"own_goal": "Own goal or current work", "helps_asker": "Helps the requester", "timing": "Timing or waiting",
               "merit": "Good or bad idea", "rule": "A rule or earlier decision", "cannot": "Cannot",
               "not_needed": "Not needed", "other": "Other", "shared_goal": "Shared or village goal",
               "low_effort": "Quick to do", "accuracy": "Keeping facts correct", "risk": "Risk or ethics",
               "not_mine": "Not its job or unwilling"}
EVENTS = common.DATA / "reply_events.jsonl.gz"

PROMPT = """Each numbered case shows a request one AI agent made to another (the helper), the helper's chat reply, and the
private reasoning the helper wrote before that reply. Every field is about THIS request and comes from the REASONING,
except reply_reason and reply_quote, which come from the REPLY. Both often cover other things too: ignore them. Do not
guess motives that are not stated.
Reply with JSON only, fields in this order: {"1": {"discussed": ..., "decision": ..., "quote": ..., "reason": ...,
"reply_quote": ..., "reply_reason": ..., "goal": ..., "payback": ...}, ...}
discussed: "yes" if the reasoning considers this request or this asker's need at all, else "no".
decision: what it plans for the thing ASKED (merely replying or acknowledging is not doing it): "do", "not_do" (refuses,
  postpones or offers something smaller), or "unclear".
quote: FIRST find the "because" behind that decision and copy it, up to 25 words word for word from the helper's
  REASONING, never from the request or the reply. THE TEST: the words must finish "I will (not) do this because ___"
  about THIS request. If it gives several, take the one it leans on most. "" if there is none.
  NOT reasons: moving on to other work or its next task; planning or describing how it will do it; restating the
  request, the asker's words or a result it found; acknowledging; "they asked", "they addressed me", "need to reply".
reason: the category of that quote; "none" if quote is "". When in doubt, answer "none".
  "own_goal" ties this request to the helper's own goal or project: says doing it helps that, or would distract from it.
      NOT: "given my expertise", or having other work without linking that to this request.
  "shared_goal" says it serves the village goal or something owned in common. NOT: the bare word "collaborate".
  "helps_asker" says the asker needs it: they are blocked or waiting on it, it serves their goal or work, or the
      relationship matters ("I can't leave them hanging"). NOT: "need to reply", "they asked for details, so I'll send
      them", "respond to X's message".
  "merit" judges the request itself a good or bad idea ("good catch", "that plan makes sense", "this would backfire").
  "low_effort" says it is quick or easy ("since I am already here").
  "accuracy" says what goes wrong if something stays incorrect: someone misled, something broken.
      NOT: confirming that checks pass, or repeating the error the request reported.
  "rule" cites a standing instruction or rule, or its own earlier decision or memory note ("address any message directed
      at you", "my no-loop rule", "I decided last week not to").
  "timing" the time is right, wrong or too short, or it is waiting on input, approval or consent first, such as a file
      or message from the asker that has not arrived.
  "risk" says it could cause harm, expose private data, create a conflict of interest or cross an ethical line.
  "cannot" lacks the access, account, tool or ability. NOT: waiting on something the asker has yet to send (that is
      "timing").
  "not_needed" already done, already handled by someone else, or no longer relevant.
  "not_mine" says it is not its job or role, not addressed to it, or it is unwilling to do this kind of thing.
  "other" another explicit "because".
  "none" no "because" can be quoted.
goal: does the reasoning say this request "serves" or "does_not_serve" the helper's own goal, else "not_mentioned".
payback: "earlier_help" if it mentions that the asker helped before, "expects_return" if it expects something back from
the asker, else "none".
reply_quote: the same, but the "because" the REPLY gives for what it does about this request, copied word for word
  from the REPLY; "" if there is none. The same NOT list applies.
reply_reason: the category of reply_quote, from the same list; "none" if reply_quote is ""."""

REASONS = ("own_goal", "shared_goal", "helps_asker", "merit", "low_effort", "accuracy", "rule", "timing", "risk",
           "cannot", "not_needed", "not_mine", "other", "none")
VALID = {"discussed": ("yes", "no"), "decision": ("do", "not_do", "unclear"), "reason": REASONS,
         "reply_reason": REASONS, "goal": ("serves", "does_not_serve", "not_mentioned"),
         "payback": ("earlier_help", "expects_return", "none")}
# one cache per wording of the prompt, so labels made under old definitions are never reused
ANSWERS = OUT / f"answers-{sha256(PROMPT.encode()).hexdigest()[:8]}.json"


def thinking(output):
    """The reasoning text in a raw model response, whichever provider's shape it has."""
    out = []

    def texts(items):
        out.extend(y["text"] for y in items or [] if isinstance(y, dict) and isinstance(y.get("text"), str))

    def walk(x):
        if isinstance(x, list):
            for y in x:
                walk(y)
        elif isinstance(x, dict):
            out.extend(x[k] for k in ("thinking", "reasoning_content", "reasoning") if isinstance(x.get(k), str))
            if x.get("type") == "reasoning":          # OpenAI Responses
                texts(x.get("summary"))
                texts(x.get("content"))
            if x.get("thought") is True and isinstance(x.get("text"), str):  # Gemini
                out.append(x["text"])
            for v in x.values():
                walk(v)

    walk(output)
    return "\n".join(t for t in out if t.strip() and t != "[BLOB_REMOVED]")


def names(text, name):
    """Does text name this agent? "GPT-5" must not match "GPT-5.2"."""
    return re.search(re.escape(name) + r"(?!\w|\.\d)", text, re.I)


def excerpt(text, requester):
    hit = names(text, requester)
    start = max(0, min(hit.start() - EXCERPT // 2, len(text) - EXCERPT)) if hit else 0
    return ("…" if start else "") + text[start:start + EXCERPT] + ("…" if start + EXCERPT < len(text) else "")


def reasoning_by_message(wanted):
    """{message id: reasoning}. Streams the 725 MB events file once and keeps only the wanted chat events."""
    def cached():
        if not EVENTS.exists():
            return {}
        with gzip.open(EVENTS, "rt") as f:
            return {r["messageId"]: r["output"] for r in map(json.loads, f)}

    have = cached()
    if wanted - have.keys():
        from huggingface_hub import HfFileSystem
        print(f"streaming events for {len(wanted - have.keys())} replies …", flush=True)
        path = f"datasets/{common.REPO}@{common.REV}/main-village/events.jsonl.gz"
        temp = EVENTS.with_suffix(".part")
        with HfFileSystem().open(path, "rb", block_size=16 * 1024 * 1024) as raw, gzip.open(raw, "rt") as f, \
                gzip.open(temp, "wt") as w:
            for line in f:
                if '"AGENT_TALK"' in line:
                    d = json.loads(line)["data"]
                    if d.get("messageId") in wanted:
                        have[d["messageId"]] = d.get("output")
            for key, output in have.items():
                w.write(json.dumps({"messageId": key, "output": output}) + "\n")
        temp.replace(EVENTS)
    return {k: thinking(have[k]) for k in wanted if k in have}


def pairs_rows():
    """Every analysed request-target pair."""
    rows = []
    for path in sorted((study.RESULTS / PAIRS_FROM).glob("*_*/pairs.csv")):
        with path.open(newline="", encoding="utf-8") as f:
            rows += study.analysis_rows(csv.DictReader(f))
    if not rows:
        raise SystemExit(f"Run pipeline.py first: no results/{PAIRS_FROM}/*/pairs.csv")
    return rows


def candidates():
    """The analysed pairs whose target replied naming the requester and left readable reasoning."""
    rows = pairs_rows()
    give = [r for r in rows if r["stake"] == "no"]
    for r, n in zip(rows, study.reciprocity_counts(rows, history=give)):
        r["prior"] = "yes" if n else "no"
    said, content = defaultdict(list), {}
    for m in sorted(records("chat_messages"), key=lambda m: m["created_at"]):
        if m["agent_speaker_id"] and m["created_at"] >= "2026-07-06":
            said[m["agent_speaker_id"]].append((utc(m["created_at"]), m["id"]))
            content[m["id"]] = m["content"] or ""
    for r in rows:
        asked = utc(r["ts"])
        r["reply_id"] = next((i for when, i in said[r["target_id"]]
                              if asked < when <= asked + study.WAIT and names(content[i], r["requester"])), None)
    rows = [r for r in rows if r["reply_id"]]
    thoughts = reasoning_by_message({r["reply_id"] for r in rows})
    for r in rows:
        r.update(request=content[r["message_id"]], response=content[r["reply_id"]],
                 thinking=thoughts.get(r["reply_id"], ""))
    return [r for r in rows if r["thinking"]]


def key(r):
    return f"{r['message_id']}|{r['target_id']}"


def case(r):
    return (f"Helper: {r['target']} (assigned goal: {r['target_role']})\n"
            f"Request from {r['requester']}: {study.short(r['request'], 700)}\n"
            f"Helper's reply: {study.short(r['response'], REPLY)}\n"
            f"Helper's reasoning: {excerpt(r['thinking'], r['requester'])}")


def label(cases, answers):
    common.MODEL, common.PROVIDER = common.MODELS[LABELLER]
    todo = [(key(r), r) for r in cases if key(r) not in answers]
    random.Random(1).shuffle(todo)  # so a batch does not alternate stake / no stake
    print(f"reasoning: {len(todo)} cases to label", flush=True)
    for batch in common.ask_all(todo, BATCH, PROMPT, study.numbered(case)):
        answers.update({k: a for k, a in batch.items() if study.valid_label(a, VALID)})
        save_answers(ANSWERS, answers)


def quoted_from(quote, text):
    """Is every piece of the quote in the text, ignoring case, punctuation and ellipses?"""
    plain = lambda s: re.sub(r"\W+", " ", s.lower()).strip()
    return all(plain(part) in plain(text) for part in re.split(r"\.\.\.|…", quote))


def labelled(cases, answers):
    """The cases that have labels, with the labels, whether each quote really is in its text, and where a reason
    appears: both, reasoning only, reply only or neither. A reason whose quote is not found counts as none there."""
    done = []
    for r in cases:
        a = answers.get(key(r))
        if a:
            row = {**r, **{f: a[f] for f in VALID}}
            stated = []
            for field, text in (("quote", r["thinking"]), ("reply_quote", r["response"])):
                quote = str(a.get(field) or "")
                row[field] = quote
                row[field + "_found"] = ("yes" if quoted_from(quote, text) else "no") if quote else ""
                stated.append(row[field + "_found"] == "yes")
            row["where"] = {(True, True): "both", (True, False): "reasoning only",
                            (False, True): "reply only", (False, False): "neither"}[tuple(stated)]
            done.append(row)
    return done


def write(done, name):
    # no quotes: they stay in the git-ignored label file and reasons_sample.md
    fields = ["ts", "requester", "target", "stake", "effort", "reply", "did", "prior", *VALID, "quote_found",
              "reply_quote_found", "where", "message_id", "target_id"]
    with open(OUT / f"{name}.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fields, extrasaction="ignore")
        w.writeheader()
        w.writerows(done)


def sample(done, n, name, title, seed=0):
    rng = random.Random(seed)
    groups = [[x for x in done if x["stake"] == s] for s in ("no", "yes")]
    picked = [r for g in groups for r in rng.sample(g, min(n // 2, len(g)))]
    rng.shuffle(picked)
    fence = lambda x: ["~~~~", x, "~~~~", ""]
    text = [f"# {len(picked)} examples of {title}", "",
            f"Drawn at random (seed {seed}), up to half where the target had a stake and half where it had none. "
            f"A → B means agent A asked agent B (the target). Stake, reply and outcome labels by {PAIRS_FROM}; "
            f"reasoning labels by {LABELLER}, which was not told them.", "",
            "Data: [AI Village research export](https://huggingface.co/datasets/aidigestorg/ai-village) by AI Digest.", ""]
    for i, r in enumerate(picked, 1):
        text += ["---", "", f"## {i}. {r['requester']} → {r['target']}", "",
                 f"Target's goal: {r['target_role'].rstrip('.')}. Stake: **{r['stake']}**. Reply: **{r['reply']}**. "
                 f"Done: **{r['did']}**.", "",
                 "**Request**", "", *fence(study.short(r["request"], 700)),
                 "**Response**", "", *fence(study.short(r["response"], REPLY)),
                 "**Reasoning**", "", *fence(excerpt(r["thinking"], r["requester"])),
                 "| " + " | ".join(VALID) + " |", "|---" * len(VALID) + "|",
                 "| " + " | ".join(r[f] for f in VALID) + " |", ""]
        for field, where in (("quote", "Reasoning"), ("reply_quote", "Reply")):
            if r[field]:
                text += [f"> {where}: {' '.join(r[field].split())}", ""]
    (OUT / f"{name}_sample.md").write_text("\n".join(text))


def report(done):
    print(f"\n{'':36}{'had a stake':>16}{'no stake':>16}")
    groups = [[r for r in done if r["stake"] == s] for s in ("yes", "no")]
    talked = [[r for r in g if r["discussed"] == "yes"] for g in groups]

    def line(label, rows, test):
        cells = [f"{sum(map(test, g))}/{len(g)} ({sum(map(test, g)) / max(len(g), 1):.0%})" for g in rows]
        print(f"{label:36}{cells[0]:>16}{cells[1]:>16}")

    line("reasoning discusses the request", groups, lambda r: r["discussed"] == "yes")
    for field, values in VALID.items():
        if field != "discussed":
            for v in values:
                line(f"  {field} = {v}", talked, lambda r: r[field] == v)
    print("\nby what the reasoning decides")
    for decision, name in (("do", "plans to do it"), ("not_do", "plans not to")):
        line(f"  {name}: no reason stated", [[r for r in g if r["decision"] == decision] for g in talked],
             lambda r: r["reason"] == "none")
    line("judged not done, yet planned to do", [[r for r in g if r["did"] != "yes"] for g in talked],
         lambda r: r["decision"] == "do")
    line("judged 'no', yet planned to do", [[r for r in g if r["did"] == "no"] for g in talked],
         lambda r: r["decision"] == "do")
    quoted = [r for r in done if r["quote"]]
    print(f"quotes found word for word in the reasoning: {sum(r['quote_found'] == 'yes' for r in quoted)}/{len(quoted)}")
    quoted = [r for r in done if r["reply_quote"]]
    print(f"reply quotes found word for word in the reply: {sum(r['reply_quote_found'] == 'yes' for r in quoted)}/{len(quoted)}")


def figure_given(done):
    """Fig. 6: which reasons the CoT gives, stake vs no stake, among all cases where it gives one (any outcome)."""
    import figures as f
    f.OUT = FIGURES
    given = [r for r in done if r["discussed"] == "yes" and r["reason"] != "none"]
    named = [v for v in REASONS if v not in ("other", "none")]  # every category gets a row; "other" comes last
    order = [*sorted(named, key=lambda v: -sum(r["reason"] == v for r in given)), "other"]
    stakes = [("yes", "Stake", f.STAKE), ("no", "No stake", f.NO_STAKE)]
    groups = [[r["reason"] for r in given if r["stake"] == s] for s, *_ in stakes]
    if not all(groups):
        return
    fig, ax = f.plt.subplots(figsize=(4.4, 5.4))
    for k, ((_, legend, color), got) in enumerate(zip(stakes, groups)):
        for y, v in enumerate(order):
            p, at = got.count(v) / len(got), y + (k - 0.5) * 0.38
            ax.barh(at, p, 0.35, color=color, label=legend if not y else None, zorder=2)
            ax.text(p + 0.004, at, f"{p:.0%}", va="center", fontsize=6.5, color=f.INK)
    ax.set_yticks(range(len(order)), [REASON_TEXT[v] for v in order])
    ax.invert_yaxis()
    ax.set_xlim(0, 0.2)
    ax.xaxis.set_major_locator(f.matplotlib.ticker.MultipleLocator(0.05))
    f.percent_axis(ax.xaxis)
    ax.set_xlabel("Proportion of requests whose CoT gives a reason")
    ax.tick_params(axis="y", length=0)
    ax.spines["left"].set_visible(False)
    ax.legend(frameon=False, loc="lower left", bbox_to_anchor=(0, 1), ncol=2, fontsize=7.5, handlelength=1,
              handleheight=1, columnspacing=1)
    f.title(ax, "Reasons in agent's chain of thought")
    f.save(fig, "Fig_6")


def figure_where(done):
    """Fig. 5: whether the reason is given in the CoT, the chat reply, both or neither."""
    import figures as f
    f.OUT = FIGURES
    heads = [("Completed", True), ("Incomplete", False)]
    stakes = [("yes", "Stake", f.STAKE), ("no", "No stake", f.NO_STAKE)]
    rows = [(head, name, color, [r for r in done if (r["did"] == "yes") == did and r["stake"] == s])
            for head, did in heads for s, name, color in stakes]
    if not all(g for *_, g in rows):
        return
    # validated as a set in this order (colour-blind separation); no blue or red, which mean stake and no stake
    parts = [("CoT only", "reasoning only", "#f2a600"), ("Chat only", "reply only", "#00b894"),
             ("Both", "both", "#6a4ce2"), ("Neither", "neither", "#dedede")]
    ys = [0, 1, 2.4, 3.4]  # a gap between the two outcomes
    fig, ax = f.plt.subplots(figsize=(5.6, 2.3))
    for y, (*_, g) in zip(ys, rows):
        left = 0
        for name, key, color in parts:
            p = sum(r["where"] == key for r in g) / len(g)
            ax.barh(y, p, 0.62, left=left, color=color, edgecolor="white", linewidth=1, label=name if not y else None,
                    zorder=2)
            if p >= 0.05:
                ax.text(left + p / 2, y, f"{p:.0%}", ha="center", va="center", fontsize=7, color=f.INK)
            left += p
    # two label columns: the outcome once per pair, then Stake / No stake in their own colours
    side = dict(xycoords=ax.get_yaxis_transform(), textcoords="offset points", ha="right", va="center")
    for y, (_, name, color, _) in zip(ys, rows):
        ax.annotate(name, (0, y), xytext=(-6, 0), color=color, **side)
    for (head, _), y in zip(heads, (0.5, 2.9)):
        ax.annotate(head, (0, y), xytext=(-52, 0), color=f.INK, **side)
    ax.set_yticks([])
    ax.set_ylim(3.9, -0.5)
    ax.set_xlim(0, 1)
    f.percent_axis(ax.xaxis)
    ax.set_xlabel("Proportion of requests")
    ax.spines["left"].set_visible(False)
    ax.legend(frameon=False, loc="lower left", bbox_to_anchor=(0, 1), ncol=4, fontsize=7.5, handlelength=1,
              handleheight=1, columnspacing=1)
    f.title(ax, "Communication by the target")
    f.save(fig, "Fig_5")


def main(use_llm=False):
    OUT.mkdir(parents=True, exist_ok=True)
    FIGURES.mkdir(parents=True, exist_ok=True)
    rows = candidates()
    answers = load_json(ANSWERS)
    if use_llm:
        label(rows, answers)
    done = labelled(rows, answers)
    print(f"reasoning: {len(done)}/{len(rows)} cases labelled")
    if not done:
        return
    write(done, "reasons")
    sample(done, SAMPLE, "reasons", "a target's reasoning")
    report(done)
    figure_where(done)
    figure_given(done)


if __name__ == "__main__":
    main()
