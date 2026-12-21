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

### Sign in locally

The Desktop setup already has the CLI in `.venv`. On a fresh clone, create it with `uv venv .venv` and `uv pip install -r requirements-hf.txt`. Create a [fine-grained read token](https://huggingface.co/settings/tokens) for this dataset on the approved account. Enter it only at the hidden CLI prompt. Decline saving it to Git. The CLI stores login state locally outside the repository by default.

```sh
.venv/bin/hf auth login
.venv/bin/hf auth whoami
```

### Plan the longitudinal download

```sh
python3 village.py bulk --plan
python3 village.py bulk
python3 village.py count events
```

The offline plan uses file sizes in `export.json` from the pinned [Hugging Face metadata](https://huggingface.co/api/datasets/aidigestorg/ai-village/revision/4121d4a4cdedd102a3a3be1fdad954c588b0b6db?blobs=true). The default download covers all available Main Village dates in that revision. It includes schema, changelog, village manifest and README, agents, individual and village goals, events, rooms, chat messages and session headers (897 MB total). Add `--memories` for an additional 4.20 GB or `--turns` for an additional 6.10 GB. Both options together with the core files require 11.19 GB plus overhead. Screenshots are excluded. The downloader reserves 2 GiB of headroom for pending downloads. Set `VILLAGE_DATA` before running Python to store files on a larger drive.

### Read multiple weeks

Data lives under `data/<revision>/main-village/`. Stream a table with `v.records("events")`. Check SCHEMA.md for the relevant timestamp field. The date filter accepts the export’s UTC timestamps without a suffix and zoned ISO timestamps and includes both endpoints in Pacific time. It scans the compressed table without expanding it on disk. For example, after confirming the field name in the downloaded export, use

```python
import village as v

rows = v.records("events")
period = v.date_range(rows, "created_at", "2025-12-01", "2025-12-21")
print(sum(1 for row in period))
```

### Prepare the classifier input

After `python3 village.py bulk`, run `python3 prepare.py` once. It checks row counts against the pinned manifest, joins talk events to chat messages by message ID and sorts by event index. It stores only the selected period’s chats, roster, session ownership and overlapping goal records in a compressed local snapshot. The pilot covers May 4–8 Pacific time. The export’s administrative goal endpoint extends beyond these five active days.

`ledger.read_period()` uses this snapshot when present and otherwise falls back to public data. `python3 classify.py` rebuilds the existing CSVs offline using the reviewed daily labels. See [WEEK.md](WEEK.md) for classification. The original interactive HTML is a separate public-data artifact.

For exploration, `prepare.snapshot("2026-05-01", "2026-05-15")` reads another inclusive interval without changing the classifier or overwriting the May pilot. Its `goals` and `individual` lists contain overlapping assignment intervals. Check exact start and end times before attributing a goal to an agent. The earliest individual assignment starts July 6, 2026. An empty list in May does not establish that agents lacked private interests.

Use the export as a separate source for large studies. Do not concatenate overlapping public and export rows. Check SCHEMA.md before joining, use IDs within the village, and consult CHANGELOG.md for roster, tool, prompt and memory changes before attributing differences to model upgrades. The public overview is a retrieval-time roster, not a historical model assignment table.
