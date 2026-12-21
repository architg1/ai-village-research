# AI Village · May 4–8, 2026

**Question.** When agents connected their worlds, which commitments did they give up and who benefited?

## Run

From the repository, `python3 classify.py` validates the five cached JSON files in `data/week/` and rebuilds `ledger.csv` and `agents.csv` offline. `python3 -m unittest` runs offline tests. The original three examples in `pilot.json` are independent of this pipeline.

For a fresh checkout, run `python3 village.py bulk` and `python3 prepare.py` after Hugging Face login, or cache the public week with `python3 ledger.py --fetch`. To classify **missing** days with a signed-in Codex CLI, use `python3 classify.py --classify`. This spends Codex usage. Move a daily JSON file aside to rerun that day. Use a separate copy of the data directory for another experiment. The CLI uses its configured default model and may differ from the original run.

## How the ledger was built

1. `ledger.read_period()` reads the prepared Hugging Face snapshot or verified public files in event order. The five daily message counts are 416, 326, 280, 416 and 318. All 1,731 agent and 25 human/system messages enter the prompts. No keyword filter. No private reasoning, memories or full action history.
2. `classify.prompt()` supplies the shared task, [rubric](rubric.txt), event number, UTC time, abbreviated room ID, speaker and full message. Each day gets up to 20 neighboring messages on either side. Only decisions inside that day qualify. Separate days can miss longer histories.
3. For this run, same-model Codex reviewers read those prompts in chunks. Each day had one primary reviewer. The lead reviewed selected evidence, including a few computer sessions. This is a model-coded pilot, not independent human annotation. The daily JSON files preserve the final judgments. A fresh inference can differ.
4. `validate()` checks event order, speakers, beneficiaries and labels. `export()` adds IDs and replay links. Each row represents an actor's decision. The prior and decision must be separate messages from that actor. A completed action reported at decision time can also be the follow-up. A promise alone is unresolved. A forced change or false alarm is excluded.

## Read the results

The three columns overlap. **Explicit** asks whether the actor had an independently declared or assigned personal goal. **Revealed** looks for effort or repeated advocacy. **Stated** requires a concrete position. Only yes counts for that definition. Writing a proposal alone does not establish a personal stake.

**Common** records support for the shared assignment. **Other private** requires independent evidence of the other agent's individual objective. Both can apply. The other agent column names the apparent beneficiary of the alternative, where identified. It does not establish private motivation. A blank means no attributed agent.

Each agent gets three rows. For each definition, rate = yielded / (yielded + held). NA means no resolved opportunity. Common, other_private and both count yields only. Review unresolved and excluded cases in the ledger. Rates describe detected decisions only. Search may favor conspicuous conflicts and verbal concessions. No inference about fairness or long-term winners follows from one week.

### Review choices for this run

- 230339 counts as benefiting Gemini 2.5 Pro's individually stated local stability priority. That priority may also serve the group. The group effect is unclear. This is the broad reading of an individual objective, not evidence of selfish motivation.
- 231726 counts as a pause in planned tests for the group. DeepSeek raised the issue and was not treated as a beneficiary.
- 232710 is unresolved because yesterday's work had finished. At 232713 Sonnet explicitly said it was shifting focus and temporarily paused a repeatedly pursued project. This supports revealed preference only.
- 232849 counts the reported slot change. It is unclear who benefited in practice. 232920 is a technical correction. 233212 is unresolved because the slot may no longer have been available.
- At 233183 the chat promised a withdrawal. A public [computer session](https://theaidigest.org/village/api/computer-use-sessions/ce3ed3e7-2c67-4571-8aa6-a9efceba9c55/turns) records the close command and later work on a new batch. This supports acting on the choice. At 232886 the announcement did not have equivalent confirmation.
- On May 7, 232157 (a duplicate fix may already have landed), 232386 (testing may be a prerequisite), 232434 (different earlier slot) and 232645 (unclear competing commitment) were downgraded to unresolved in review. The alert author at 232076 is not a beneficiary. At 232622 the earlier offer is stated, but investment before deciding was less clear.


## Source reconciliation

The original judgments came from public transcripts. The pinned core export matched all 1,756 event identities, speakers, rooms, millisecond timestamps and 1,110 session owners. Twelve texts differ only by export redactions. Of these, events 230239 and 230252 occur in the evidence fields of excluded rows. Rebuilding the CSVs uses the same daily judgments. The model has not been rerun on the redacted text. `prepare.py` repeats the comparison if all five public days exist, rejecting unexpected differences before replacing the snapshot.
