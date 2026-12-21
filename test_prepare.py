import unittest
import prepare as p
import village as v


class ExportTests(unittest.TestCase):
    def test_naive_utc_precision(self):
        for digits in ("1", "12", "123", "1234", "12345", "123456"):
            stamp = v.utc("2026-05-04 07:00:00." + digits)
            self.assertEqual(stamp.microsecond, int(digits.ljust(6, "0")))
            self.assertEqual(stamp.tzinfo, v.timezone.utc)

    def test_pacific_day(self):
        rows = [{"t": "2026-05-04 06:59:59.99999"}, {"t": "2026-05-04 07:00:00"},
                {"t": "2026-05-05 06:59:59.9"}, {"t": "2026-05-05 07:00:00"}]
        self.assertEqual(list(v.date_range(rows,"t","2026-05-04","2026-05-04")), rows[1:3])

    def test_only_permit_redactions(self):
        public = ({1:dict(who="a", text="abc xyz")}, {"a":"A"}, {})
        row = dict(who="a", text="abc [REDACTED]")
        data = dict(chats={"1":row}, names={"a":"A"}, sessions={})
        self.assertEqual(p.compare(data,public), [1])
        row["text"] = "different"
        with self.assertRaises(ValueError):
            p.compare(data,public)
