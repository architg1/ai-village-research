import unittest
import ledger as l


class LedgerTests(unittest.TestCase):
    def test_overlapping_benefits(self):
        base = dict(agent_id="A", private_goal="yes", common="yes", other_private="yes")
        rows = [dict(base, outcome=k) for k in ("yielded", "held", "no_conflict", "unresolved")]
        rows.append(dict(base, outcome="yielded", private_goal="unclear"))
        c = l.counts(rows)["A"]
        self.assertEqual(c["private_opportunities"], 2)
        self.assertEqual(c["private_yields"], 1)
        self.assertEqual((c["both"], c["for_common"], c["for_other_private"]), (1,1,1))

    def test_no_conflict_not_opportunity(self):
        c = l.counts([dict(agent_id="B", outcome="no_conflict")])["B"]
        self.assertEqual(c["private_opportunities"], 0)

    def test_reject_misattribution(self):
        r = dict(prior=1,conflict=2,decision=3,followup=4,other=2)
        chats = {i:{"who":who} for i,who in enumerate("ABAB",1)}
        with self.assertRaisesRegex(ValueError,"speaker"):
            l.validate(r,chats)

    def test_audit(self):
        chats = {i:dict(who="a",day=i//10,text="hello") for i in range(20)}
        chats[0]["text"] = "I yield"
        chats[1].update(who=None, text="I yield")
        hits, audit = l.screen(chats)
        self.assertEqual(hits,[0])
        self.assertEqual(len(audit),10)
        self.assertTrue({0,1}.isdisjoint(audit))
        self.assertEqual(l.screen(chats),(hits,audit))
