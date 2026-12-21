import unittest
import classify as c


class ClassifierTests(unittest.TestCase):
    def setUp(self):
        self.chats = {i:dict(day="d", who=who) for i,who in enumerate("ABA",1)}
        self.row = dict(agent="A", prior=1, conflict=2, decision=3, followup=3,
                        other=2, outcome="yielded", explicit="unclear", revealed="yes",
                        stated="yes", common="yes", other_private="yes", reason="test")

    def test_labels_overlap_and_empty_is_na(self):
        hold = dict(self.row, outcome="held")
        unknown = dict(self.row, outcome="unresolved", followup=None)
        results = list(c.summarize([self.row, hold, unknown], ["A","B"]))
        self.assertEqual([r["rate"] for r in results], ["NA",0.5,0.5,"NA","NA","NA"])
        self.assertEqual(results[1]["both"],1)

    def test_support_and_attribution(self):
        c.validate(self.row,"d",self.chats)
        for bad in [dict(prior=2),dict(other=1),dict(other=None),dict(followup=None),
                    dict(explicit="maybe"),dict(conflict=4)]:
            with self.assertRaises(ValueError):
                c.validate(dict(self.row,**bad),"d",self.chats)

    def test_day_boundary(self):
        chats = {i: dict(day=str(i//30), ts="t", room="abcde", who="A",
                         text=f"msg-{i:02}") for i in range(90)}
        text = c.prompt("1", chats, {"A":"agent"})
        for i in range(90):
            self.assertEqual(f"msg-{i:02}" in text, 10 <= i < 80)
