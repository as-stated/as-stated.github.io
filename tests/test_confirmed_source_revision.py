import copy
import hashlib
import json
import unittest
from pathlib import Path

import build
from source_revision import confirmed_source_update

ROOT = Path(__file__).resolve().parents[1] / "content/published/records/TA-2026-008"


class SourceUpdateTests(unittest.TestCase):
    def setUp(self):
        paths = [ROOT / f"v1.{n}.json" for n in range(4)]
        self.records = [json.loads(p.read_bytes()) for p in paths]
        self.hashes = [("record", "TA-2026-008", p.stem[1:], hashlib.sha256(p.read_bytes()).hexdigest())
                       for p in paths]

    def test_actual_history(self):
        build.validate_record_history(self.records, self.hashes)

    def test_changes_to_science_are_blocked(self):
        for key, value in (("status", "open"), ("argument", "different proof"),
                           ("not_claimed", []), ("witness", "different example")):
            with self.subTest(key=key):
                versions = copy.deepcopy(self.records)
                versions[-1]["claims"][0]["result"][key] = value
                with self.assertRaises(build.BuildError):
                    build.validate_record_history(versions, self.hashes)

    def test_bound_to_predecessor_and_verified_correction(self):
        before, after = self.records[-2:]
        digest = self.hashes[-2][-1]
        self.assertFalse(confirmed_source_update(before, after, "c1", "0"*64))
        self.assertFalse(confirmed_source_update(before, after, "c2", digest))
        after["correction"]["state"] = "announced"
        self.assertFalse(confirmed_source_update(before, after, "c1", digest))
