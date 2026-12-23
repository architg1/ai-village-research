"""Plumbing: the raw tables, timestamps and the LLM client."""
import json, os, subprocess, time, urllib.error, urllib.request
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from gzip import open as gzopen
from hashlib import sha256
from pathlib import Path
from tempfile import NamedTemporaryFile
from zoneinfo import ZoneInfo

ROOT = Path(__file__).parent
DATA = ROOT / "data"
PT = ZoneInfo("America/Los_Angeles")  # village days are Pacific days; the export's timestamps are naive UTC

# The AI Village research export, pinned to one revision so every run reads the same records.
REPO, REV = "aidigestorg/ai-village", "4121d4a4cdedd102a3a3be1fdad954c588b0b6db"
RAW = DATA / REV / "main-village"
# SHA-256 digests of the compressed files from the pinned Hugging Face download metadata.
TABLES = {
    "agents": "bbfc7d020a9e9b32054e32180e98eac731ba719e1499cd22621574ed97df99f5",
    "agent_goals": "453e329363b9ce565f578a762cf0b4c9bacf475e40ea2ae1f1fb2a92f937d661",
    "chat_messages": "3515328dc9b40ab6472b7a7a3f1e939c004bd2c611be1ad54bafbf8d801d2be0",
    "computer_use_sessions": "70328e8e0f7aef74a5bf790aa38fe51e1f405c17644636ecf0d656f5c0ef713c",
}

# The LLMs that can run the pipeline: name (also its results folder) -> OpenRouter model and provider.
# No fallbacks, so every answer from one name comes from the same weights.
MODELS = {"deepseek-v4.1-flash": ("deepseek/deepseek-v4.1-flash-1214", "deepinfra/fp8"),
          "qwen3.8-flash": ("qwen/qwen3.8-flash", "alibaba/us-east-1")}
MODEL, PROVIDER = MODELS["deepseek-v4.1-flash"]
WORKERS = 4  # requests in parallel


def download():
    """Fetch missing tables from Hugging Face, then verify the compressed files."""
    files = [f"main-village/{t}.jsonl.gz" for t in TABLES]
    if not all((DATA / REV / f).exists() for f in files):
        hf = ROOT / ".venv/bin/hf"
        subprocess.run([str(hf) if hf.exists() else "hf", "download", REPO, *files, "--repo-type", "dataset",
                        "--revision", REV, "--local-dir", str(DATA / REV)], check=True)
    for table, expected in TABLES.items():
        path = RAW / f"{table}.jsonl.gz"
        digest = sha256()
        with path.open("rb") as f:
            for block in iter(lambda: f.read(1024 * 1024), b""):
                digest.update(block)
        if digest.hexdigest() != expected:
            raise SystemExit(f"Checksum mismatch for {path}. Restore the file from revision {REV}.")
    print("download: all four table checksums match")


def records(table):
    with gzopen(RAW / f"{table}.jsonl.gz", "rt", encoding="utf8") as f:
        yield from map(json.loads, f)


def utc(stamp):
    """'2026-11-02 17:00:00.12' (naive UTC, 0–6 fractional digits) -> timezone-aware datetime."""
    seconds, _, fraction = stamp.partition(".")
    return datetime.fromisoformat(f"{seconds}.{fraction.ljust(6, '0')}").replace(tzinfo=timezone.utc)


def pt_day(stamp):
    return utc(stamp).astimezone(PT).date().isoformat()


def load_json(path):
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}


def save_answers(path, answers):
    """Replace the cache only after a complete JSON file has been written."""
    f = NamedTemporaryFile(mode="w", encoding="utf-8", dir=path.parent, delete=False)
    temp = Path(f.name)
    try:
        with f:
            json.dump(answers, f, indent=0)
        temp.replace(path)
    finally:
        temp.unlink(missing_ok=True)


def api_key():
    for line in (ROOT / ".env").read_text().splitlines() if (ROOT / ".env").exists() else []:  # git-ignored
        name, _, value = line.partition("=")
        if name.strip() == "OPENROUTER_API_KEY":
            return value.strip().strip("'\"")
    if "OPENROUTER_API_KEY" not in os.environ:
        raise SystemExit("Put OPENROUTER_API_KEY=... in .env, or set USE_LLM = False in pipeline.py")
    return os.environ["OPENROUTER_API_KEY"]


def llm(system, user):
    """One chat completion in JSON mode at temperature 0. Returns the parsed reply; ValueError means skip it."""
    body = dict(model=MODEL, temperature=0, seed=1, response_format={"type": "json_object"},
                provider={"order": [PROVIDER], "allow_fallbacks": False},
                reasoning={"max_tokens": 6000},  # without a cap, one batch reasoned past 16k tokens
                max_completion_tokens=8000,      # reasoning included: caps the cost of one request
                messages=[{"role": "system", "content": system}, {"role": "user", "content": user}])
    request = urllib.request.Request("https://openrouter.ai/api/v1/chat/completions", json.dumps(body).encode(),
                                     {"Authorization": f"Bearer {api_key()}", "Content-Type": "application/json",
                                      "User-Agent": "village-research"})
    for attempt in range(1, 6):
        try:
            with urllib.request.urlopen(request, timeout=120) as response:
                reply = json.load(response)
            break
        except urllib.error.HTTPError as e:
            if e.code == 400 and b"json" in e.read().lower():  # e.g. output failed a JSON check
                raise ValueError("OpenRouter rejected the JSON request or output") from e
            if e.code not in (408, 429, 500, 502, 503, 504) or attempt == 5:
                raise SystemExit(f"OpenRouter error {e.code}. Rerun to resume.") from e
            delay = e.headers.get("Retry-After", "")
            if delay.isdigit():
                delay = int(delay)
            elif delay:
                try:
                    delay = (parsedate_to_datetime(delay) - datetime.now(timezone.utc)).total_seconds()
                except (TypeError, ValueError):
                    delay = 0
            time.sleep(max(delay or 0, 5 * attempt))
        except OSError as e:  # network blip
            if attempt == 5:
                raise SystemExit("Network kept failing. Rerun to resume.") from e
            time.sleep(5 * attempt)
    content = (reply.get("choices") or [{}])[0].get("message", {}).get("content")
    answer = json.loads(content or "null")
    if not isinstance(answer, dict):
        raise ValueError("No JSON object in reply")
    return answer


def ask_all(items, size, system, render):
    """Send items [(key, case)] in batches of `size`; render(cases) writes the numbered user message.
    Yields {key: answer} per batch. A failed batch is skipped; the next run retries it."""
    def ask(batch):
        try:
            answer = llm(system, render([case for _, case in batch]))
        except ValueError as e:
            print(f"Skipped a batch ({type(e).__name__}); rerun to retry.", flush=True)
            return {}
        return {key: answer[str(i)] for i, (key, _) in enumerate(batch, 1) if str(i) in answer}

    with ThreadPoolExecutor(WORKERS) as pool:
        yield from pool.map(ask, [items[i:i + size] for i in range(0, len(items), size)])
