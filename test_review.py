import json
from pathlib import Path
import unittest
from field_mapper import find_matching_option
from review import review

DEMO = Path(__file__).parent / "examples"
PROFILE = json.loads((DEMO / "sample-profile.json").read_text("utf-8"))


def one(**data):
    return review([data], PROFILE)[0]


class ReviewTest(unittest.TestCase):
    def test_bilingual(self):
        self.assertEqual(one(label="姓名")["key"], "personal.full_name")
        self.assertEqual(one(aria_label="Email")["action"], "suggest")
        self.assertEqual(one(label="毕业院校")["key"], "education.school")

    def test_conflicts(self):
        self.assertEqual(one(label="Email", name="phone")["reason"], "conflicting_signals")

    def test_third_parties(self):
        for label in ["紧急联系人手机", "Emergency contact email", "Referrer full name"]:
            self.assertEqual(one(label=label)["reason"], "third_party")

    def test_protected(self):
        for row in [{"tag": "button"}, {"input_type": "file"}, {"input_type": "password"},
                    {"role": "button"}, {"hidden": True}, {"readonly": True}, {"name": "otp"},
                    {"disabled": True}, {"input_type": "submit"}, {"name": "身份证号"}]:
            self.assertEqual(one(label="Email", **row)["action"], "skip")

    def test_existing(self):
        self.assertEqual(one(label="姓名", value="Prior")["reason"], "existing_value")

    def test_nearby(self):
        self.assertEqual(one(nearby_text="姓名")["key"], None)

    def test_threshold(self):
        self.assertEqual(one(name="github")["reason"], "missing_profile_value")
        self.assertEqual(one(element_id="email")["action"], "review")
        with self.assertRaises(ValueError):
            review([], PROFILE, 1.1)

    def test_choices(self):
        options = [{"label": "New York", "value": "NY"}]
        self.assertIsNone(find_matching_option(options, "York"))
        self.assertIsNone(find_matching_option(options * 2, "NY"))
        self.assertEqual(find_matching_option(options, "new york")["value"], "NY")
        self.assertEqual(one(tag="select", options=options, label="当前城市")["action"], "review")

    def test_redaction(self):
        entries = review([{"label": "Email"}, {"label": "姓名", "value": "private"}], PROFILE)
        report = json.dumps(entries)
        for s in ["private", "example.invalid", "Example Applicant"]:
            self.assertNotIn(s, report)

    def test_sample(self):
        rows = json.loads((DEMO / "fields.json").read_text("utf-8"))
        self.assertEqual([r["action"] for r in review(rows, PROFILE)],
                         ["suggest","suggest","suggest","review","skip","review","skip","suggest","skip"])


if __name__ == "__main__":
    unittest.main()
