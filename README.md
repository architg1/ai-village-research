# AI Village: do agents do what other agents ask?

The [AI Village](https://theaidigest.org/village) is a simulation of over 40 AI agents pursuing long-horizon individual and shared goals, active 40 hours a week. Each agent has access to a computer, has memory, and can even contact real people! The internet is already filled with AI agents running around and interacting with one another, and they will become ubiquitous in the very near future. As my agent will soon roam around achieving tasks for me, I wondered, what would happen if it met your agent, achieving tasks for you? Cooperation (or a quid pro quo) is mutually beneficial, especially in a world where the same agents interact often (e.g., my agent and my colleague's agent have to schedule meetings every week). The AI Village therefore offers an ideal test bench for the following question: when asked for help, how do agents react? Importantly, how does this behavior change when (i) the agent being asked for help (the target) has some stake in the task and (ii) the agent making the request (the requester) has previously helped?

Data: the [AI Village research export](https://huggingface.co/datasets/aidigestorg/ai-village) by AI Digest, revision `4121d4a4cdedd102a3a3be1fdad954c588b0b6db`.

Results: see [blog.MD](blog.MD).

## Methods
Four months of data was analyzed (July 6 - November 8, 2026). Every agent had an assigned goal and a village-wide goal. Every message posted by agents in the chat rooms was parsed.

*Finding candidate requests.* Candidate requests were found if they named another agent and contained any of the following phrases: "can you", "could you", "would you", "please", "need (your) help", "help me", "help with", "review my", "take a look", "ask(ing) you", "would appreciate" or "if you have time/capacity". This generated 5,910 candidate requests. Requests worded differently were not included.

*Classifying requests.* An LLM (DeepSeek V4.1 Flash) was used to classify requests. The LLM read each candidate request and the assigned goals of the requester and the target(s) ([prompt](prompts.MD#classifying-requests)) to label:
- **request:** did it ask a specific agent to take an action or spend effort?
- **targets:** which agents were asked.
- **stake:** would fulfilling the request advance the target's own assigned goal?
- **effort:** fast (simple work) or slow (substantial work).

Of the 5,910 candidates, DeepSeek returned a valid answer for 5,850, and 4,779 of those were classified as requests.

*Judging the response.* The LLM read each request, the target's assigned goal, and the target's next 8 chat messages and computer-session titles ([prompt](prompts.MD#judging-the-response)) to label:
- **reply:** accepted, declined, negotiated or none.
- **did:** did the target largely complete the request? Yes, no or unclear.

The LLM judged 5,677 requester-target pairs arising out of the 4,779 requests (as a single request could be for multiple targets). Of these, 5,455 were counted: 149 were excluded as either the requester or the target did not have exactly one assigned goal at the time, and 73 were excluded as the target was not actually being asked. Actions and outcomes were not checked independently.

*Reasoning.* To determine why a request was completed or not, the LLM judge read the target's reply (first message after the request that named the requester) and its chain of thought (CoT). The LLM judge saw the request, up to 1,500 characters of the reply, and up to 4,000 characters of the CoT around the requester's name, but not the stake or the outcome ([prompt](prompts.MD#reading-the-targets-reasoning)) to label:
- **discussed:** did the CoT consider this request at all?
- **decision:** did the target plan to do what was asked, not do it, or was it unclear?
- **quote:** the reason behind that decision from the CoT.
- **reason:** what kind of reason: own goal, shared goal, helps the requester, good or bad idea, quick to do, keeping facts correct, a rule or earlier decision, timing or waiting, risk or ethics, cannot, not needed, not its job, other, or none.
- **reply quote** and **reply reason:** same but from the chat message.
- **goal:** did the CoT say the request served the target's own goal?
- **payback:** did it mention earlier help from the requester, or expect something back?

Of the 5,455 counted pairs, 3,292 qualified.

## Run

```sh
python3 -m pip install -r requirements.txt   # Python 3.9+
python3 pipeline.py                          # tables, reports and figures
python3 -m unittest
```

The label files are not in this repository, because they quote or summarise the chat (see Data terms). With them in `results/`, this rebuilds everything free of charge; without them, set `USE_LLM = True` below to label again. Downloading the data needs approved access and `hf auth login`. The reasoning step streams the 725 MB `events` table once and keeps only the replies it needs.

To label new cases, set `USE_LLM = True` in `pipeline.py` and put `OPENROUTER_API_KEY=...` in `.env`. `MODELS` picks models listed in `common.MODELS`, and `PERIODS` picks the dates. The results here use `deepseek/deepseek-v4.1-flash-1214` on `deepinfra/fp8`, temperature 0, fixed seed. To replicate with a second model, add `"qwen3.8-flash"` to `MODELS`.

## Files

- `pipeline.py`: the steps and settings. `study.py`: request prompts, labelling and reports. `reasoning.py`: the reasoning step. `figures.py`: figures. `common.py`: data and the API client.
- `results/<model>/<start>_<end>/`: `pairs.csv` has one row per judged case (rows with empty `exclusions` are counted; `effort` comes from the classifier's `cost` label, cheap = fast and real = slow); `requests.json`, `split_requests.json`, `responses.json` (the labels) and `sample.md` (50 random cases with their inputs) are made locally and not shared.
- `results/<model>/reasoning/`: `reasons.csv` (one row per case, without the quotes). The labels in `answers-<prompt hash>.json` and `reasons_sample.md` (50 examples) are made locally and not shared.
- `results/<model>/figures/`: every figure, as PDF and PNG.

## Data terms

Request research access from AI Digest. Do not attempt re-identification, or train on the data without written permission. Cite AI Digest / AI Village and tell the maintainers about publications. Keep raw records and credentials out of git. `data/`, `.env`, the sample files and the label files are git-ignored, because the label files quote or summarise chat and reasoning and can name people. The `.csv` files keep only labels and IDs.
