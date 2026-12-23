"""While each AI Village agent pursued its own goal, how often did it give up effort for what another agent asked?
Edit the settings below, then run: python3 pipeline.py  (tables, reports and figures)

This file is the outline. The details live in:
    reasoning.py  what the target's own reasoning gives as its reason, stake vs no stake
    common.py   raw tables, timestamps, the LLM client and the list of models
    study.py    prompts, the two LLM steps and the report -> results/<model>/<period>/
"""
import common
import study

# --- Settings ----------------------------------------------------------------------------------------------------
MODELS = ["deepseek-v4.1-flash"]  # names in common.MODELS
PERIODS = [("2026-07-06", "2026-08-05"), ("2026-08-06", "2026-09-05"),  # requests sent on these Pacific days
           ("2026-09-06", "2026-10-06"), ("2026-10-07", "2026-11-08")]  # individual goals ran Jul 6 - Nov 9
USE_LLM = False        # True: send uncached study cases to OpenRouter for labelling
RESPONSE_LIMIT = None  # judge responses for at most this many request-target pairs (a fixed random sample); None = all
SAMPLE = 50            # write this many random judged pairs, with LLM inputs and answers, to sample.md; 0 = none


def run(model, start, end):
    print(f"\n===== {model}, {start} to {end} =====")
    study.OUT = study.RESULTS / model / f"{start}_{end}"
    study.OUT.mkdir(parents=True, exist_ok=True)
    chat = study.load_chat(start, end)              # 2. messages, session titles, and candidate requests (regex)
    requests = study.load_answers("requests.json")  #    request labels from earlier runs
    responses = study.load_answers("responses.json")  #  response judgements from earlier runs
    split = study.load_answers("split_requests.json")  # per-agent labels from earlier runs
    if USE_LLM:
        study.classify_requests(chat, requests)     # 3. LLM: request? to whom? target's stake? shared? cost?
        study.split_requests(chat, requests, split)  #   the same, per agent, for messages asking several
        study.judge_responses(chat, requests, responses, RESPONSE_LIMIT)  # 4. LLM: did the target do it within 72 h?
    selected = study.response_sample(chat, requests, RESPONSE_LIMIT)
    study.coverage(chat, requests, responses, selected)
    rows = study.table(chat, selected, responses, split)  # 5. one row per judged request-target pair -> pairs.csv
    study.write(rows)
    study.report(rows)                              # 6. completion rates: fast vs slow, with and without a stake
    if SAMPLE:
        study.sample(chat, selected, responses, split, SAMPLE)
    return rows


if __name__ == "__main__":
    common.download()                               # 1. raw tables from Hugging Face, at a pinned revision
    for model in MODELS:
        common.MODEL, common.PROVIDER = common.MODELS[model]
        pooled = []
        for period in PERIODS:
            pooled.extend(run(model, *period))
        print(f"\n===== {model}, all periods =====")
        study.report(pooled)
    import figures                                  # 7. Figs. 1-4 (imports these settings)
    figures.main()
    import reasoning                                # 8. why they did it, from their own reasoning: Figs. 5-6
    reasoning.main(USE_LLM)
