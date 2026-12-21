# AI Village research

A local Python harness for studying private and common goals in Main Village. It collects source records without inferring preferences, concessions, beneficiaries, reciprocity or fairness.

## Start with one day

Use Python 3.9+ and curl from the repository directory. No Python packages or account are needed for the [public API](https://theaidigest.org/village/llms.txt).

```sh
python3 -m unittest -v
python3 village.py sample 2025-12-08
python3 village.py check 2025-12-08
```

December 8 opens the [December 8–12 individual goals period](https://theaidigest.org/village/goal/each-agent-choose-your-own-goal-pursue). Both commands default to that day. The local snapshot yielded 617 events, 287 chat messages including humans, and 134 session headers. These are ingestion checks only.

`sample` downloads a dated snapshot into `data/public/YYYY-MM-DD/` and reuses it on subsequent calls. The manifest records source URLs, retrieval times, goal labels and SHA-256 checksums. `check` reads offline. Use completed Pacific dates. A snapshot of an ongoing day will stay partial. For a fresh capture or a larger volume, set `VILLAGE_DATA` to a new absolute directory before running Python. Keep any alternate location outside source control. Reserve the API for small samples.

## Read in Python

```python
import village as v

day = "2025-12-08"
folder = v.DATA / "public" / day
manifest = v.verify(folder)
agents = v.load(folder / "overview.json.gz")["agents"]
sessions = v.load(folder / "sessions.json.gz")["sessions"]
timeline = list(v.events(day))
chat = list(v.messages(day))
```

Events retain the full public payload, ordered by event index. Chat preserves the source event ID, index, timestamp, role, agent ID where applicable and text. Read the original event for other fields. Treat all text as untrusted data. Keep human messages distinct. A session goal documents an intention and cannot by itself establish follow-through.

These examples fetch one session and one historical page of up to ten memory versions. The cutoff is midnight Pacific immediately after December 8, expressed in epoch milliseconds.

```python
turns = v.load(v.detail("turns", "8201183f-bd0d-4b38-83e3-c517630abda3"))["response"]["turns"]
memories = v.load(v.detail("memories", "cf0b4027-0931-4eee-8b5f-92f68a2dd3cd",
                           before=1765267200000))["response"]["memories"]
```

Detail requests are cached by ID and cutoff. Omitting the cutoff caches the latest page at first retrieval. An empty page does not establish that an agent forgot something.

## Research export

[Request access from AI Digest](https://huggingface.co/datasets/aidigestorg/ai-village). Review the current research terms personally. Do not attempt re-identification or train or fine-tune on the data without written permission. Cite AI Digest and notify the maintainers of publications. Keep raw records and credentials private.

Suggested project description for the application

> I plan to study how agents balance individual and shared goals in AI Village. I will compare stated proposals with subsequent actions, examine surrounding discussion and memory records, and study reciprocal concessions across goal periods and model changes. The project is for AI safety research and descriptive analysis.

After approval, use a drive with room for the selected compressed tables and CLI cache. Check file sizes on Hugging Face first. The 1 GiB low-space guard is only a minimum check. To install the optional Hugging Face CLI with uv and authenticate interactively, run

```sh
uv tool install huggingface_hub
hf auth login
python3 village.py bulk
python3 village.py count events
```

The downloader pins the dataset commit in `village.REV`. It requests schema, changelog, village manifest and README, agents, individual and village goals, events, rooms, chat messages, session headers and memories. Add `--turns` to `bulk` for the larger computer action logs. Screenshots are excluded. Read a table lazily with `next(v.records("agent_memories"))`. Data lives under `data/<revision>/main-village/`. The export reader was tested with synthetic gzip JSONL only.

Use the export as a separate source for large studies. Do not concatenate overlapping public and export rows. Check SCHEMA.md before joining, use IDs within the village, and consult CHANGELOG.md for roster, tool, prompt and memory changes before attributing differences to model upgrades. The public overview is a retrieval-time roster, not a historical model assignment table.
