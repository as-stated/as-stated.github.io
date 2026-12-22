"""Claim-scoped histories and the one reviewed external correction link."""

import copy
from pathlib import Path
import re
import tempfile
import unittest

import build
import case_developments as history


class CaseDevelopmentTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.content = build.Content("published", build.ROOT).load()
        cls.cfg = build.load_config(build.ROOT, "site.json")
        cls.digests = {(case, version): digest for kind, case, version, digest in cls.content.verified if kind == "record"}

    def changes(self, rid, claim):
        return {
            entry["version"]: {change["kind"]: change for change in entry["changes"]}
            for entry in history.claim_history(self.content.records[rid], claim, build.claim_view)
        }

    def render(self, rid, version, claim, frozen=False, pretty=True):
        record = next(r for r in self.content.records[rid] if r["version"] == version)
        path = f"cases/{rid}/v{version}/index.html" if frozen else f"cases/{rid}/index.html"
        site = build.Site(self.content, self.cfg, pretty)
        return history.render_claim_history(site, path, record, claim, build.claim_view,
                                            build.SUPPORT_KINDS, build.VOR_SHORT, build.fmt_date)

    def test_status_and_source_paper_correction_are_separately_scoped(self):
        c1 = self.changes("TA-2026-018", "c1")
        c2 = self.changes("TA-2026-018", "c2")
        for claim in (c1, c2):
            self.assertEqual(claim["1.1"]["finding_status"]["to_status"], "confirmed")
            self.assertEqual(claim["1.1"]["author_position"]["position"], "agrees")
            self.assertEqual(claim["1.2"]["source_paper_correction"]["state"], "announced")
            self.assertNotIn("source_paper_correction", claim.get("1.3", {}))
            self.assertNotIn("author_position", claim.get("1.3", {}))
        self.assertNotIn("finding_revision", c1.get("1.3", {}))
        self.assertEqual(c2["1.3"]["finding_revision"]["revision_type"], "error_correction")
        self.assertEqual(c2["1.3"]["finding_revision"]["from_status"], "confirmed")
        self.assertEqual(c2["1.3"]["finding_revision"]["to_status"], "confirmed")

    def test_exact_revision_history_keeps_rejected_status_and_archives(self):
        for claim in ("c1", "c2"):
            changes = self.changes("TA-2026-028", claim)
            self.assertEqual(changes["1.1"]["finding_revision"]["to_status"], "rejected")
            self.assertNotIn("author_position", changes["1.1"])
            self.assertIn(f"v1.0/index.html#{claim}", self.render("TA-2026-028", "1.1", claim, pretty=False))
            self.assertEqual(self.render("TA-2026-028", "1.0", claim, frozen=True), "")

    def test_handle_author_scope_and_lean_fidelity_independently(self):
        changes = self.changes("TA-2026-230", "c4")
        self.assertEqual(changes["1.1"]["author_position"]["position"], "partly_agrees")
        self.assertNotIn("finding_status", changes["1.1"])
        self.assertNotIn("finding_revision", changes["1.1"])
        self.assertEqual(self.render("TA-2026-230", "1.1", "c2"), "")
        changes = self.changes("TA-2026-049", "c2")
        self.assertNotIn("1.1", changes)
        self.assertIn("formalization", changes["1.2"])
        self.assertNotIn("finding_status", changes["1.2"])
        self.assertNotIn("finding_revision", changes["1.2"])
        self.assertNotIn("author_position", changes["1.2"])

    def test_unchanged_metadata_and_case_only_history_do_not_create_claim_events(self):
        old, new = copy.deepcopy(self.content.records["TA-2026-182"])
        new["claims"] = copy.deepcopy(old["claims"])
        new["claims"][0]["evidence"].reverse()
        entries = history.claim_history([old, new], "c1", build.claim_view)
        self.assertEqual([entry["version"] for entry in entries], ["1.0"])

    def test_approved_link_requires_exact_record_edition_and_claim(self):
        rid = "TA-2026-177"
        latest = self.content.latest(rid)
        digest = self.digests[(rid, "1.1")]
        href = history.correction_pdf_link(latest, digest)
        self.assertIn('href="https://maxkasy.github.io/home/files/papers/adaptive_welfare_correction.pdf"', href)
        self.assertEqual(history.correction_pdf_link(latest, "0" * 64), "")
        self.assertEqual(history.correction_pdf_link(self.content.records[rid][0], digest), "")
        for field, value in [("claims", ["c1", "c2"]), ("claims", ["c2"]), ("type", "corrigendum"), ("state", "announced")]:
            edited = copy.deepcopy(latest)
            edited["correction"][field] = value
            self.assertEqual(history.correction_pdf_link(edited, digest), "")

    def test_santanna_xu_erratum_and_scoped_author_positions(self):
        rid = "TA-2026-120"
        latest = self.content.latest(rid)
        digest = self.digests[(rid, "1.1")]
        self.assertEqual(latest["claims"][0]["role"], "secondary")
        self.assertEqual(latest["claims"][0]["result"]["status"], "open")
        changes = self.changes(rid, "c1")["1.1"]
        self.assertEqual(changes["finding_revision"]["revision_type"], "error_correction")
        self.assertEqual(changes["author_position"]["position"], "partly_agrees")
        self.assertEqual(changes["source_paper_correction"]["state"], "public_revision_verified")
        anchor = history.correction_pdf_link(latest, digest)
        self.assertIn('href="https://psantanna.com/files/DiD_CC_erratum.pdf"', anchor)
        self.assertIn('data-pdf-sha256="82693626a0ae47e720943090eb85cdf832969a9ed15cf8a3f37a46e8ad9bd2bf"', anchor)
        self.assertEqual(history.correction_pdf_link(latest, "0" * 64), "")
        wrong = copy.deepcopy(latest)
        wrong["correction"]["claims"] = ["c2"]
        self.assertEqual(history.correction_pdf_link(wrong, digest), "")
        chained = self.content.latest("TA-2026-134")
        earlier = next(r for r in self.content.records["TA-2026-134"] if r["version"] == "1.2")
        self.assertEqual(earlier["claims"][0]["result"]["status"], "open")
        self.assertEqual(chained["version"], "1.3")
        claim = chained["claims"][0]
        self.assertEqual(claim["result"]["status"], "confirmed")
        self.assertEqual(claim["publication_revision"]["from_version"], "1.2")
        self.assertEqual(claim["publication_revision"]["from_status"], "open")
        self.assertEqual(claim["result"]["summary"], earlier["claims"][0]["result"]["summary"])
        self.assertEqual(claim["evidence"][-1]["type"], "private_human_confirmation")
        self.assertIsNone(chained["correction"])
        changes = self.changes("TA-2026-134", "c1")["1.2"]
        self.assertEqual(changes["author_position"]["position"], "agrees")
        self.assertNotIn("source_paper_correction", changes)
        self.assertNotIn("finding_revision", changes)

    def test_home_path_exception_is_exact_and_does_not_mask_other_content(self):
        rid = "TA-2026-177"
        anchor = history.correction_pdf_link(self.content.latest(rid), self.digests[(rid, "1.1")])
        current = f"cases/{rid}/index.html"
        archive = f"cases/{rid}/v1.1/index.html"
        private = "/home/release-review"
        local_home = re.compile(r"/home/\w")
        for path in (current, archive):
            self.assertIsNone(local_home.search(history.local_home_scan_text(anchor, path)))
            contaminated = history.local_home_scan_text(anchor + private, path)
            self.assertEqual(local_home.search(contaminated).group(), "/home/r")
            self.assertEqual(history.local_home_scan_text(anchor * 2, path), anchor * 2)
            for other in (anchor.replace("maxkasy.github.io", "maxkasy.github.io.example.net"),
                          anchor.replace("adaptive_welfare_correction.pdf", "adaptive_welfare_correction_copy.pdf"),
                          anchor.replace("data-record-sha256", "data-other-sha256"),
                          "plain: https://maxkasy.github.io/home/files/papers/adaptive_welfare_correction.pdf"):
                self.assertEqual(history.local_home_scan_text(other, path), other)
        for path in (f"cases/{rid}/v1.0/index.html", "cases/TA-2026-179/index.html", "index.html"):
            self.assertEqual(history.local_home_scan_text(anchor, path), anchor)

    def test_scanner_keeps_original_text_for_denylist_email_and_unrelated_path_checks(self):
        rid = "TA-2026-177"
        anchor = history.correction_pdf_link(self.content.latest(rid), self.digests[(rid, "1.1")])
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            page = root / f"cases/{rid}/index.html"
            page.parent.mkdir(parents=True)
            page.write_text(anchor, encoding="utf-8")
            self.assertEqual(build.scan_output(root, []), [])
            self.assertTrue(any("private-denylist term" in item
                                for item in build.scan_output(root, ["adaptive_welfare_correction.pdf"])))
            page.write_text(anchor + " qa@example.invalid /home/private-fixture", encoding="utf-8")
            problems = build.scan_output(root, [])
            self.assertTrue(any("e-mail address" in item for item in problems))
            self.assertTrue(any(r"/home/\w" in item for item in problems))
            page.write_text(anchor * 2, encoding="utf-8")
            self.assertTrue(any(r"/home/\w" in item for item in build.scan_output(root, [])))
