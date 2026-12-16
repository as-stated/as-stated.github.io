import hashlib
import json
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest

import build
import catalogue
import fixtures


class CatalogueTests(unittest.TestCase):
    def test_every_exact_release_including_archives_and_claim_links(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "published_fixture"
            fixtures.make_project(build, root)
            public = build.Content("published", root).load()
            site = SimpleNamespace(c=public, cfg={"base_url": "https://example.org/"})
            text = catalogue.catalogue(site, build.claim_view, build.family)
            self.assertEqual(text, catalogue.catalogue(site, build.claim_view, build.family))
            parsed = json.loads(text)
            self.assertEqual(parsed["schema_version"], 1)
            self.assertEqual(parsed["counts"]["case_records"], len(public.records))
            self.assertEqual(sum(len(x) for x in public.records.values()), parsed["counts"]["case_editions"])
            for case in parsed["cases"]:
                records = public.records[case["id"]]
                self.assertEqual(case["current_version"], records[-1]["version"])
                for edition, record in zip(case["editions"], records, strict=True):
                    source = public.croot / "records" / case["id"] / f"v{record['version']}.json"
                    self.assertEqual(edition["record_sha256"], hashlib.sha256(source.read_bytes()).hexdigest())
                    for claim, original in zip(edition["claims"], record["claims"], strict=True):
                        with self.subTest(edition=edition["version"], claim=claim["id"]):
                            view = build.claim_view(record, original)
                            self.assertEqual(claim["status"], view["status"])
                            self.assertEqual(claim["outcome"], view["outcome"])
                            self.assertEqual(claim["statement_kind"], original["kind"])
                            self.assertEqual(claim["source_locator"], original["page"])
                            self.assertEqual(claim["url"], edition["case_url"] + "#" + original["id"])
                            self.assertIsNone(claim["source_research_method"])
                            self.assertNotIn("evidence", claim)
                            self.assertNotIn("response", claim)

    def test_terms_track_literal_public_source_and_reject_near_matches(self):
        title = {"title": "Fixed-point iteration and nonconvexity"}
        claim = {"label": "Proposition 3, conformal prediction"}
        tags = catalogue.topic_terms(title, claim)
        self.assertEqual({x["id"] for x in tags}, {"fixed_point", "convexity", "conformal_prediction"})
        self.assertEqual(next(x for x in tags if x["id"] == "conformal_prediction")["field"], "claim.label")
        title = {"title": "Supermodular conduct or regretful transfers"}
        self.assertEqual(catalogue.topic_terms(title, {"label": "Theorem 5"}), [])
