from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

import village as v

DAY = "2025-12-08"


def fake(url):
    if url.endswith("overview"):
        return {"village": {"id": v.VILLAGE}, "goals": [
            {"startDate": DAY, "endDate": DAY, "goal": "Example"}]}
    if "sessions" in url:
        return {"windowDate": DAY, "sessions": []}
    older = "page=2" in url
    row = {"id": str(older), "eventIndex": 1 if older else 2,
           "createdAt": "2025-12-08T19:00:00Z", "villageId": v.VILLAGE,
           "data": {"actionType": "USER_TALK" if older else "AGENT_TALK",
                    "speakerId": "example", "content": "Test"}}
    return {"events": [row], "windowDate": DAY, "hasMore": not older}


class Readers(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)

    def test_pages_cache_and_roles(self):
        meta = v.sample(DAY, self.root, fake)
        self.assertEqual(meta["goals"], ["Example"])
        self.assertEqual(meta, v.sample(DAY, self.root, self.fail))
        rows = list(v.messages(DAY, self.root))
        self.assertEqual([m["event_index"] for m in rows], [1, 2])
        self.assertEqual([m["agent_id"] for m in rows], [None, "example"])

    def test_corruption(self):
        v.sample(DAY, self.root, fake)
        (self.root / "public" / DAY / "sessions.json.gz").write_bytes(b"bad")
        with self.assertRaisesRegex(ValueError, "Checksum"):
            list(v.events(DAY, self.root))

    def test_repeated_page(self):
        with self.assertRaisesRegex(ValueError, "duplicate"):
            v.sample(DAY, self.root, lambda url: fake(url.split("&page")[0]))
        self.assertFalse((self.root / "public" / DAY).exists())

    def test_export(self):
        folder = self.root / v.REV / "main-village"
        folder.mkdir(parents=True)
        with v.gzip.open(folder / "events.jsonl.gz", "wt") as f:
            f.write('{"id":1}\n{"id":2}\n')
        self.assertEqual(list(v.records("events", self.root)), [{"id": 1}, {"id": 2}])

    def test_selection(self):
        core = v.selection()
        self.assertIn("main-village/events.jsonl.gz", core)
        self.assertLess(sum(core.values()), 10**9)
        self.assertEqual(set(v.selection(memories=True)) - set(core),
                         {"main-village/agent_memories.jsonl.gz"})
        self.assertEqual(set(v.selection(turns=True)) - set(core),
                         {"main-village/computer_use_turns.jsonl.gz"})

    def test_multiweek_pacific_boundaries(self):
        rows = [{"ts": t} for t in ("2025-12-01T07:59:59Z", "2025-12-01T08:00:00Z",
                                    "2025-12-22T07:59:59Z", "2025-12-22T08:00:00Z")]
        self.assertEqual(list(v.date_range(iter(rows), "ts", "2025-12-01", "2025-12-21")),
                         rows[1:3])
        with self.assertRaisesRegex(ValueError, "Missing time zone"):
            list(v.date_range([{"ts": "2025-12-08T12:00:00"}], "ts", DAY, DAY))
