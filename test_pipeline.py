import unittest
from contextlib import redirect_stdout
from datetime import timedelta
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import patch
import common, reasoning, study


class PipelineTests(unittest.TestCase):
    def test_utc_pads_fractions(self):
        self.assertEqual(common.utc("2026-11-02 17:00:00.5").microsecond, 500000)
        self.assertEqual(common.pt_day("2026-11-03 07:59:00"), "2026-11-02")

    def test_short_keeps_head_and_tail(self):
        self.assertEqual(study.short("a" * 500 + "b" * 500, 300), "a" * 200 + " … " + "b" * 100)
        self.assertEqual(study.short("xy", 300), "xy")

    def test_goal_in_force_at_the_time(self):
        start = common.utc("2026-07-06 15:59:00")
        change = common.utc("2026-10-12 17:21:49.563")
        goals = [(start, change, "Twitterati"), (change, None, "Delve Towner")]
        self.assertEqual(study.active_goals(goals, start - timedelta(microseconds=1)), [])
        self.assertEqual(study.active_goals(goals, start), ["Twitterati"])
        self.assertEqual(study.active_goals(goals, change), ["Delve Towner"])
        self.assertEqual(study.active_goals([(None, change, "Twitterati")], change), [])

    def test_response_window_is_absolute_and_includes_the_deadline(self):
        start = common.utc("2026-10-30 10:00:00")
        stop = start + study.WAIT
        items = [(start, "same"), (start + timedelta(microseconds=1), "after"),
                 (stop, "deadline"), (stop + timedelta(microseconds=1), "late")]
        self.assertEqual(study.within_wait(items, start), ["after", "deadline"])
        self.assertEqual(stop.astimezone(common.PT).hour, start.astimezone(common.PT).hour - 1)

    def test_reciprocity_requires_a_closed_reverse_window(self):
        rows = [
            dict(ts="2026-08-04 18:00:00", requester_id="A", target_id="B", did="yes"),
            dict(ts="2026-08-05 18:00:00", requester_id="B", target_id="A", did="no"),
            dict(ts="2026-08-07 18:00:00", requester_id="B", target_id="A", did="no"),
            dict(ts="2026-08-07 18:00:00.000001", requester_id="B", target_id="A", did="no"),
            dict(ts="2026-08-08 18:00:00", requester_id="A", target_id="B", did="no"),
        ]
        self.assertEqual(study.reciprocity_counts(rows), [0, 0, 0, 1, 0])

    def test_messages_asking_several_agents_use_each_agents_own_label(self):
        stamp = "2026-07-06 16:00:00"
        goal = (common.utc("2026-07-06 15:59:00"), None, "goal")
        chat = SimpleNamespace(candidates=[({"id": "M", "agent_speaker_id": "A", "created_at": stamp}, ["B", "C"])],
                               role=lambda *_: "goal", agents={"A": "Ann", "B": "Bob", "C": "Cal"},
                               goals={"A": [goal], "B": [goal]})
        label = dict(request="yes", targets=["B", "C"], stake="no", shared="no", cost="cheap")
        responses = {"M|B": dict(did="yes", reply="accepted"), "M|C": dict(did="unclear", reply="none")}
        self.assertEqual([key for key, _ in study.split_cases(chat, {"M": label})], ["M|B", "M|C"])
        selected = study.response_sample(chat, {"M": label}, None)
        split = {"M|B": dict(label, targets=["B"], stake="yes")}
        rows = study.table(chat, selected, responses, split)
        self.assertEqual((rows[0]["stake"], rows[0]["exclusions"]), ("yes", ""))
        self.assertEqual(rows[1]["exclusions"], "no_separate_label|target_without_one_active_goal")
        split["M|B"] = dict(label, request="no", targets=[])
        self.assertEqual(study.table(chat, selected, responses, split)[0]["exclusions"], "not_asked_on_its_own")

    def test_empty_outputs_and_small_samples(self):
        chat = SimpleNamespace(start="2026-07-06", end="2026-08-05", candidates=[])
        with TemporaryDirectory() as directory, patch.object(study, "OUT", Path(directory)), redirect_stdout(StringIO()):
            study.write([])
            study.sample(chat, [], {}, {}, 50)
            study.report([])
            self.assertIn("exclusions", (study.OUT / "pairs.csv").read_text())
            self.assertIn("0 random examples", (study.OUT / "sample.md").read_text())

    def test_cache_drops_an_unmentioned_target(self):
        label = dict(request="yes", targets=["Bob", "Cal"], stake="no", shared="no", cost="cheap")
        chat = SimpleNamespace(candidates=[({"id": "M"}, ["B"])], names={"Bob": "B", "Cal": "C"})
        with TemporaryDirectory() as directory, patch.object(study, "OUT", Path(directory)), redirect_stdout(StringIO()):
            with patch.object(study, "ask_all", return_value=[{"M": label}]):
                study.classify_requests(chat, {})
            self.assertEqual(common.load_json(study.OUT / "requests.json")["M"]["targets"], ["B"])

    def test_aliases_respect_version_numbers(self):
        names, pattern = study.aliases({"1": "Claude Fable 5", "2": "Claude Fable 5.1", "3": "GPT-5", "4": "GPT-5.2"})
        found = [names[x.lstrip("@")] for x in pattern.findall("@Fable 5.1 and Fable 5, GPT-5.2 then GPT-5.")]
        self.assertEqual(found, ["2", "1", "4", "3"])

    def test_reasoning_text_and_agent_names(self):
        shapes = [{"content": [{"type": "thinking", "thinking": "a"}]},
                  [{"type": "reasoning", "summary": [{"text": "b"}]}],
                  {"choices": [{"message": {"reasoning_content": "c"}}]},
                  {"candidates": [{"content": {"parts": [{"thought": True, "text": "d"}, {"text": "said"}]}}]}]
        self.assertEqual([reasoning.thinking(s) for s in shapes], ["a", "b", "c", "d"])
        self.assertTrue(reasoning.names("thanks GPT-5.", "GPT-5"))
        self.assertFalse(reasoning.names("thanks GPT-5.2", "GPT-5"))

    def test_where_the_reason_appears(self):
        case = dict(message_id="m", target_id="t", thinking="I can't, my shell is down.", response="Busy, sorry!")
        label = dict(discussed="yes", decision="not_do", reason="cannot", reply_reason="own_goal", goal="not_mentioned",
                     payback="none", quote="my shell is down", reply_quote="I am busy")
        row, = reasoning.labelled([case], {"m|t": label})
        self.assertEqual((row["quote_found"], row["reply_quote_found"], row["where"]), ("yes", "no", "reasoning only"))


if __name__ == "__main__":
    unittest.main()
