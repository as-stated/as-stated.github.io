"""Synthetic fixtures for current publication, outreach, correction and safety-gate behavior."""
import json
import importlib.util
import hashlib
import html
import os
import shutil
import stat
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path, PurePosixPath

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import build  # noqa: E402
import release_safety  # noqa: E402
sys.path.insert(0, str(ROOT / "tests"))
import fixtures  # noqa: E402

TEST_ARTIFACT_BYTES = b"Synthetic source-locked evidence for tests.\n"
TEST_ARTIFACT_SHA = hashlib.sha256(TEST_ARTIFACT_BYTES).hexdigest()
TEST_ARTIFACT_ID = "sha256:" + TEST_ARTIFACT_SHA


def dump(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, indent=2, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n")


def deployment_marker(directory, source_commit, live_audit="PASS", verified_at="2026-11-23T12:00:00+11:00", run_id="SYNTHETIC-DEPLOY"):
    evidence_path = directory / "audits" / f"{run_id}.txt"
    evidence_path.parent.mkdir(parents=True, exist_ok=True)
    evidence_bytes = f"synthetic live audit {run_id}\nRESULT: {live_audit}\n".encode()
    evidence_path.write_bytes(evidence_bytes)
    return {"source_commit": source_commit, "live_audit": live_audit, "verified_at": verified_at,
            "run_id": run_id, "audit_evidence": {"path": evidence_path.relative_to(directory).as_posix(),
                                                   "sha256": release_safety.sha256(evidence_bytes)},
            "release_records_inventory": release_safety.release_records_inventory(directory.parents[1])}


def marker_note(marker, value):
    return "<!-- " + marker + "\n" + json.dumps(value, sort_keys=True) + "\n" + marker + " -->\n"


def make_v3(record, primary=None):
    record["schema"] = 3
    record["primary_claim_id"] = primary or record["claims"][0]["id"]
    record.pop("outreach", None)
    for claim in record["claims"]:
        claim.pop("author_response", None)
    return record


def event(event_id, subject, dimension, value, effective="2026-11-22"):
    recorded = {"finding": "2026-11-22T08:00:00+11:00", "source_lock": "2026-11-22T10:00:00+11:00",
                "check": "2026-11-22T11:00:00+11:00"}.get(
        dimension, "2026-11-22T12:00:00+11:00")
    return {"event": event_id, "recorded_at": recorded, "effective_at": effective,
            "actor": "owner", "subject": subject, "dimension": dimension, "value": value,
            "evidence": [TEST_ARTIFACT_ID], "corrects": None, "reconstructed": False, "note": "Synthetic test event."}


class SyntheticProject(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="as_policy_"))
        self.root = fixtures.make_project(build, self.tmp / "project")
        cfg_path = self.root / "site.json"
        cfg = json.loads(cfg_path.read_text(encoding="utf-8"))
        cfg["pages"]["statistics"] = False
        cfg_path.write_text(json.dumps(cfg, indent=2) + "\n", encoding="utf-8", newline="\n")
        shutil.rmtree(self.root / "content" / "published" / "snapshots")

    def tearDown(self):
        shutil.rmtree(self.tmp)

    def record_path(self, rid, version="1.0"):
        return self.root / "content" / "published" / "records" / rid / f"v{version}.json"

    def read_record(self, rid, version="1.0"):
        return json.loads(self.record_path(rid, version).read_text(encoding="utf-8"))

    def save_record(self, record):
        dump(self.record_path(record["public_id"], record["version"]), record)
        fixtures.write_manifests(build, self.root)

    def build_out(self, name="out"):
        return build.build(None, self.tmp / name, pretty=True, root=self.root)[2]

    def test_open_positive_without_outreach_renders_open_and_omits_outreach(self):
        record = make_v3(self.read_record("TEST-2000-019"))
        self.save_record(record)
        out = self.build_out()
        page = (out / "cases/TEST-2000-019/index.html").read_text(encoding="utf-8")
        self.assertIn('class="status status-open"', page)
        self.assertNotIn('id="outreach"', page)
        self.assertNotIn("Awaiting a substantive author response", page)

    def test_not_contacted_and_awaiting_states_render_only_when_explicit(self):
        record = make_v3(self.read_record("TEST-2000-019"))
        record["outreach"] = {"status": "not_contacted"}
        self.save_record(record)
        out = self.build_out("not_contacted")
        page = (out / "cases/TEST-2000-019/index.html").read_text(encoding="utf-8")
        self.assertIn("Authors not contacted", page)
        record["outreach"] = {"status": "awaiting_substantive_response"}
        self.save_record(record)
        out = self.build_out("awaiting")
        page = (out / "cases/TEST-2000-019/index.html").read_text(encoding="utf-8")
        self.assertIn("Awaiting a substantive author response", page)

    def test_outreach_states_and_author_position_are_public_facts_without_correspondence(self):
        record = make_v3(self.read_record("TEST-2000-019"))
        record["outreach"] = {"status": "substantive_response_received"}
        record["claims"][0]["author_response"] = {"position": "disagrees"}
        self.save_record(record)
        out = self.build_out()
        page = (out / "cases/TEST-2000-019/index.html").read_text(encoding="utf-8")
        self.assertIn("Substantive author response received", page)
        self.assertIn("Disagrees.", page)
        self.assertNotIn("private email", page.lower())
        self.assertNotIn("correspondence text", page.lower())

    def test_schema3_rejects_correspondence_summaries(self):
        record = make_v3(self.read_record("TEST-2000-019"))
        record["claims"][0]["author_response"] = {"position": "disagrees", "basis": "private correspondence text"}
        self.save_record(record)
        with self.assertRaisesRegex(build.BuildError, "not identity or correspondence details"):
            build.Content("published", self.root).load()

    def test_history_links_a_public_pull_request(self):
        record = make_v3(self.read_record("TEST-2000-019"))
        url = "https://github.com/example/example/pull/3"
        record["history"][0]["pull_request"] = url
        self.save_record(record)
        out = self.build_out()
        page = (out / "cases/TEST-2000-019/index.html").read_text(encoding="utf-8")
        self.assertIn(f'<a href="{url}">GitHub pull request #3</a>', page)

        record["history"][0]["pull_request"] = "https://github.com.example.org/example/example/pull/3"
        self.save_record(record)
        with self.assertRaisesRegex(build.BuildError, "must be a GitHub pull request URL"):
            build.Content("published", self.root).load()

    def test_schema3_private_human_confirmation_uses_public_safe_text(self):
        record = make_v3(self.read_record("TEST-2000-019"))
        record["claims"][0]["evidence"] = [{"type": "private_human_confirmation", "date": "2000-01",
                                             "detail": "The author wrote that the audit was right."}]
        self.save_record(record)
        with self.assertRaisesRegex(build.BuildError, "fixed public wording"):
            build.Content("published", self.root).load()

    def test_no_reply_does_not_count_as_contact_in_current_metric(self):
        record = self.read_record("TEST-2000-019")
        stats = build.released_stats(fixtures._Records([record]), "2099-12-31")
        self.assertEqual(stats["notified"], 0)
        legacy = build.released_stats(fixtures._Records([record]), "2099-12-31", include_legacy_no_reply=True)
        self.assertEqual(legacy["notified"], 1)
        record["outreach"] = {"status": "awaiting_substantive_response"}
        stats = build.released_stats(fixtures._Records([record]), "2099-12-31")
        self.assertEqual(stats["notified"], 1)

    def test_unresolved_context_with_same_paper_open_positive_builds(self):
        positive = self.read_record("TEST-2000-019")["claims"][0]
        unresolved = self.read_record("TEST-2000-023")["claims"][1]
        positive.pop("author_response", None)
        unresolved.pop("author_response", None)
        unresolved["role"] = "secondary"
        unresolved["unresolved_context"] = {"anchor_claim_id": positive["id"]}
        record = make_v3(self.read_record("TEST-2000-019"))
        record["claims"] = [positive, unresolved]
        record["primary_claim_id"] = positive["id"]
        record["kind"] = "defect"
        self.save_record(record)
        out = self.build_out()
        page = (out / "cases/TEST-2000-019/index.html").read_text(encoding="utf-8")
        self.assertIn("Context only.", page)
        self.assertIn("does not support or determine the qualifying positive finding", page)

    def test_context_companion_is_retired_when_its_only_anchor_is_corrected_nonpositive(self):
        prior = make_v3(self.read_record("TEST-2000-019"))
        context = json.loads(json.dumps(prior["claims"][0]))
        context["id"] = "c2"
        context["label"] = "Previously contextual question"
        context["role"] = "secondary"
        context["result"] = {"outcome": "unresolved", "unresolved_reason": "conflicting_checks",
                             "summary": "A separate contextual question.",
                             "detail": "Synthetic unresolved context.", "limits": "Not settled."}
        context["unresolved_context"] = {"anchor_claim_id": "c1"}
        prior["claims"].append(context)
        self.save_record(prior)
        self.build_out("context_prior")
        prior_bytes = self.record_path("TEST-2000-019", "1.0").read_bytes()

        corrected = json.loads(json.dumps(prior))
        corrected["version"] = "1.1"
        corrected["released"] = "2000-06-06"
        corrected["claims"] = [corrected["claims"][0]]
        corrected["claims"][0]["publication_revision"] = {
            "from_version": "1.0", "from_status": "open", "to_status": "unresolved",
            "prior_sha256": release_safety.sha256(prior_bytes),
            "reason": "New evidence makes the previously public positive unresolved.",
        }
        corrected["claims"][0]["result"] = {
            "outcome": "unresolved", "unresolved_reason": "conflicting_checks",
            "summary": "The former Open finding is now unresolved.",
            "detail": "New technical evidence leaves the precise claim unsettled.",
            "limits": "This correction does not establish the former positive finding.",
        }
        corrected["kind"] = "status_correction"
        corrected["changelog"].append({"version": "1.1", "date": "2000-06-06", "our_correction": False,
                                       "revision_type": "superseding_evidence",
                                       "change": "Retired unresolved context whose only positive anchor was corrected."})
        corrected["history"].append({"date": "2000-06-06", "type": "release", "label": "Record version 1.1 released"})
        self.save_record(corrected)
        out = self.build_out("context_retired")
        current = (out / "cases/TEST-2000-019/index.html").read_text(encoding="utf-8")
        archived = (out / "cases/TEST-2000-019/v1.0/index.html").read_text(encoding="utf-8")
        self.assertIn("Current status:", current)
        self.assertNotIn("Previously contextual question", current)
        self.assertIn("Previously contextual question", archived)
        self.assertIn("Context only.", archived)

    def test_unresolved_context_cannot_anchor_on_negative_audit(self):
        record = make_v3(self.read_record("TEST-2000-023"), primary="c1")
        record["claims"][1]["role"] = "secondary"
        record["claims"][1]["unresolved_context"] = {"anchor_claim_id": "c1"}
        self.save_record(record)
        with self.assertRaisesRegex(build.BuildError, "requires a qualifying positive finding"):
            build.Content("published", self.root).load()

    def test_unresolved_context_cannot_be_the_principal_claim(self):
        positive = self.read_record("TEST-2000-019")["claims"][0]
        unresolved = self.read_record("TEST-2000-023")["claims"][1]
        positive.pop("author_response", None)
        unresolved.pop("author_response", None)
        unresolved["role"] = "main"
        unresolved["unresolved_context"] = {"anchor_claim_id": positive["id"]}
        record = make_v3(self.read_record("TEST-2000-019"))
        record["claims"] = [positive, unresolved]
        record["primary_claim_id"] = positive["id"]
        self.save_record(record)
        with self.assertRaisesRegex(build.BuildError, "must be clearly secondary"):
            build.Content("published", self.root).load()

    def test_unresolved_context_cannot_name_a_secondary_positive_beside_another_main_claim(self):
        positive = self.read_record("TEST-2000-019")["claims"][0]
        unresolved = self.read_record("TEST-2000-023")["claims"][1]
        other_main = self.read_record("TEST-2000-023")["claims"][0]
        for claim in (positive, unresolved, other_main):
            claim.pop("author_response", None)
        positive["role"] = "secondary"
        other_main["id"] = "c3"
        unresolved["role"] = "secondary"
        unresolved["unresolved_context"] = {"anchor_claim_id": positive["id"]}
        record = make_v3(self.read_record("TEST-2000-019"))
        record["claims"] = [positive, other_main, unresolved]
        record["primary_claim_id"] = positive["id"]
        self.save_record(record)
        with self.assertRaisesRegex(build.BuildError, "qualifying positive finding about the same paper"):
            build.Content("published", self.root).load()

    def correction_record(self, to_status):
        prior_path = self.record_path("TEST-2000-019")
        prior_bytes = prior_path.read_bytes()
        record = self.read_record("TEST-2000-019")
        record["version"] = "1.1"
        record["released"] = "2000-06-06"
        record = make_v3(record)
        claim = record["claims"][0]
        reason = {"from_version": "1.0", "from_status": "open", "to_status": to_status,
                  "prior_sha256": release_safety.sha256(prior_bytes), "reason": "New evidence changes the public status or scope."}
        claim["publication_revision"] = reason
        if to_status == "unresolved":
            record["kind"] = "status_correction"
            claim["result"] = {"outcome": "unresolved", "unresolved_reason": "conflicting_checks",
                               "summary": "The prior Open finding is now unresolved.",
                               "detail": "New technical evidence leaves the precise claim unsettled.",
                               "limits": "This correction does not establish the former positive finding."}
        elif to_status == "rejected":
            record["kind"] = "status_correction"
            claim["result"] = {"outcome": "no_defect_found", "depth": "claim_check", "summary": "The former candidate does not stand.",
                               "search_scope": "The previously identified counterexample was checked against the exact assumptions.",
                               "limits": "This is a correction of the former Open finding, not a new negative audit."}
        else:
            claim["result"]["summary"] = "The current positive finding is narrowed to the stated scope."
        record["changelog"].append({"version": "1.1", "date": "2000-06-06", "our_correction": False,
                                    "revision_type": "material_narrowing" if to_status == "open" else "superseding_evidence",
                                    "change": "Corrected the status or scope after new evidence."})
        record["history"].append({"date": "2000-06-06", "type": "release", "label": "Record version 1.1 released"})
        return record

    def test_previously_public_open_can_be_corrected_to_unresolved_and_history_stays_linked(self):
        self.save_record(self.correction_record("unresolved"))
        out = self.build_out()
        current = (out / "cases/TEST-2000-019/index.html").read_text(encoding="utf-8")
        prior = (out / "cases/TEST-2000-019/v1.0/index.html").read_text(encoding="utf-8")
        self.assertIn("Current status: <span class=\"status status-unresolved\">Unresolved", current)
        self.assertIn("supersedes the prior", current)
        self.assertIn("cases/TEST-2000-019/v1.0/", current)
        self.assertIn("Archived version 1.0", prior)
        self.assertIn("cases/TEST-2000-019/", prior)
        self.assertIn("Current status for claim", prior)
        self.assertIn("Unresolved", prior)

    def test_open_to_open_narrowing_does_not_repeat_initial_hostile_gate(self):
        corrected = self.correction_record("open")
        corrected["claims"][0]["evidence"] = []
        self.save_record(corrected)
        out = self.build_out("open_narrowing_without_repeat_hostile")
        page = (out / "cases/TEST-2000-019/index.html").read_text(encoding="utf-8")
        self.assertIn("Corrective version.", page)
        self.assertIn('class="status status-open"', page)
        self.assertNotIn("Separate-session hostile AI recheck", page)

    def test_restoring_open_after_unresolved_requires_current_hostile_evidence(self):
        unresolved = self.correction_record("unresolved")
        self.save_record(unresolved)
        self.build_out("prior_unresolved")
        prior_bytes = self.record_path("TEST-2000-019", "1.1").read_bytes()
        original_claim = self.read_record("TEST-2000-019", "1.0")["claims"][0]

        restored = self.read_record("TEST-2000-019", "1.1")
        restored["version"] = "1.2"
        restored["released"] = "2000-06-07"
        claim = restored["claims"][0]
        claim["publication_revision"] = {"from_version": "1.1", "from_status": "unresolved",
                                         "to_status": "open", "prior_sha256": release_safety.sha256(prior_bytes),
                                         "reason": "Later evidence restores the former positive status."}
        claim["result"] = json.loads(json.dumps(original_claim["result"]))
        claim["evidence"] = []
        restored["kind"] = "defect"
        restored["changelog"].append({"version": "1.2", "date": "2000-06-07", "our_correction": False,
                                      "revision_type": "superseding_evidence",
                                      "change": "Restored the status after new positive validation."})
        restored["history"].append({"date": "2000-06-07", "type": "release", "label": "Record version 1.2 released"})
        self.save_record(restored)
        with self.assertRaisesRegex(build.BuildError, "separate-session hostile AI recheck"):
            build.Content("published", self.root).load()

        claim["evidence"] = json.loads(json.dumps(original_claim["evidence"]))
        self.save_record(restored)
        out = self.build_out("restored_open_with_hostile")
        page = (out / "cases/TEST-2000-019/index.html").read_text(encoding="utf-8")
        self.assertIn("Current status:", page)
        self.assertIn('class="status status-open"', page)

    def test_correction_chain_can_continue_after_open_becomes_unresolved(self):
        first = self.correction_record("unresolved")
        self.save_record(first)
        first_bytes = self.record_path("TEST-2000-019", "1.1").read_bytes()
        second = json.loads(json.dumps(first))
        second["version"] = "1.2"
        second["released"] = "2000-06-07"
        claim = second["claims"][0]
        claim["publication_revision"] = {
            "from_version": "1.1", "from_status": "unresolved", "to_status": "rejected",
            "prior_sha256": release_safety.sha256(first_bytes),
            "reason": "A later check resolves the formerly unresolved question.",
        }
        claim["result"] = {"outcome": "no_defect_found", "depth": "claim_check",
                           "summary": "The former candidate does not stand.",
                           "search_scope": "The new check addresses the formerly unresolved point.",
                           "limits": "This corrects the formerly public Open finding."}
        second["changelog"].append({"version": "1.2", "date": "2000-06-07", "our_correction": False,
                                    "revision_type": "superseding_evidence",
                                    "change": "Superseded the unresolved status after later evidence."})
        second["history"].append({"date": "2000-06-07", "type": "release", "label": "Record version 1.2 released"})
        self.save_record(second)
        out = self.build_out()
        current = (out / "cases/TEST-2000-019/index.html").read_text(encoding="utf-8")
        prior = (out / "cases/TEST-2000-019/v1.0/index.html").read_text(encoding="utf-8")
        self.assertIn("Current status: <span class=\"status status-rejected\">Rejected", current)
        self.assertIn("v1.1/", current)
        self.assertIn("Current status for claim", prior)
        self.assertIn("Rejected", prior)

    def test_corrected_unresolved_and_rejected_statuses_carry_forward_on_later_versions(self):
        for status in ("open", "unresolved", "rejected"):
            with self.subTest(status=status):
                record_dir = self.record_path("TEST-2000-019", "1.0").parent
                for old in record_dir.glob("v*.json"):
                    if old.name != "v1.0.json":
                        old.unlink()
                release_dir = self.root / "content" / "published" / "releases"
                for old in release_dir.glob("record__TEST-2000-019__*.txt"):
                    if old.name != "record__TEST-2000-019__1.0.txt":
                        old.unlink()
                first = self.correction_record(status)
                self.save_record(first)
                carried = json.loads(json.dumps(first))
                carried["version"] = "1.2"
                carried["released"] = "2000-06-07"
                claim = carried["claims"][0]
                claim.pop("publication_revision")
                claim["status_provenance"] = {"status": status, "revision_version": "1.1"}
                if status == "open":
                    claim["evidence"] = []
                claim["author_response"] = {"position": "disagrees"}
                carried["outreach"] = {"status": "substantive_response_received"}
                carried["changelog"].append({"version": "1.2", "date": "2000-06-07",
                                              "our_correction": False, "change": "Updated factual outreach state."})
                carried["history"].append({"date": "2000-06-07", "type": "release",
                                            "label": "Record version 1.2 released"})
                self.save_record(carried)
                out = self.build_out("carried_" + status)
                page = (out / "cases/TEST-2000-019/index.html").read_text(encoding="utf-8")
                self.assertIn("Status carried forward", page)
                self.assertIn("correction version 1.1", page)
                self.assertIn("cases/TEST-2000-019/v1.1/", page)
                self.assertIn("Substantive author response received", page)
                self.assertNotIn("Corrective version.", page)
                if status == "unresolved":
                    self.assertIn('class="status status-unresolved">Unresolved', page)
                    self.assertNotIn("Context only.", page)
                elif status == "rejected":
                    self.assertIn('class="status status-rejected">Rejected', page)
                    self.assertNotIn(build.NEGATIVE_CAVEAT, page)
                else:
                    self.assertIn('class="status status-open"', page)
                if status == "unresolved":
                    carried_bytes = self.record_path("TEST-2000-019", "1.2").read_bytes()
                    revised = json.loads(json.dumps(carried))
                    revised["version"] = "1.3"
                    revised["released"] = "2000-06-08"
                    revised_claim = revised["claims"][0]
                    revised_claim.pop("status_provenance")
                    revised_claim["publication_revision"] = {
                        "from_version": "1.2", "from_status": "unresolved", "to_status": "rejected",
                        "prior_sha256": release_safety.sha256(carried_bytes),
                        "reason": "A later check resolves the formerly unresolved question.",
                    }
                    revised_claim["result"] = {"outcome": "no_defect_found", "depth": "claim_check",
                                                "summary": "The former candidate does not stand.",
                                                "search_scope": "The new check addresses the formerly unresolved point.",
                                                "limits": "This corrects the formerly public Open finding."}
                    revised["changelog"].append({"version": "1.3", "date": "2000-06-08",
                                                 "our_correction": False, "revision_type": "superseding_evidence",
                                                 "change": "Superseded the unresolved status after later evidence."})
                    revised["history"].append({"date": "2000-06-08", "type": "release",
                                                "label": "Record version 1.3 released"})
                    self.save_record(revised)
                    revised_out = self.build_out("second_correction_after_carry")
                    revised_page = (revised_out / "cases/TEST-2000-019/index.html").read_text(encoding="utf-8")
                    archived = (revised_out / "cases/TEST-2000-019/v1.1/index.html").read_text(encoding="utf-8")
                    self.assertIn('class="status status-rejected">Rejected', revised_page)
                    self.assertIn("Corrective version.", revised_page)
                    self.assertIn("Current status for claim", archived)
                    self.assertIn("Rejected", archived)

    def test_archived_open_page_tracks_latest_status_through_correction_chain(self):
        versions = [
            {"version": "1.0", "claims": [{"id": "c1", "result": {"outcome": "defect_found", "status": "open"}}]},
            {"version": "1.1", "claims": [{"id": "c1", "publication_revision": {"from_version": "1.0"},
                                              "result": {"outcome": "unresolved"}}]},
            {"version": "1.2", "claims": [{"id": "c1", "publication_revision": {"from_version": "1.1"},
                                              "result": {"outcome": "no_defect_found"}}]},
            {"version": "1.3", "claims": [{"id": "c1", "result": {"outcome": "no_defect_found"}}]},
        ]
        current = build.latest_correction_descendant(versions, "1.0", "c1")
        self.assertIs(current, versions[-1]["claims"][0])

    def test_prior_public_claim_cannot_be_removed_from_new_projection(self):
        record = self.read_record("TEST-2000-019")
        record["version"] = "1.1"
        record["released"] = "2000-06-06"
        record = make_v3(record, primary="c2")
        record["claims"][0]["id"] = "c2"
        record["primary_claim_id"] = "c2"
        record["changelog"].append({"version": "1.1", "date": "2000-06-06", "our_correction": False,
                                    "change": "Added another record version."})
        record["history"].append({"date": "2000-06-06", "type": "release", "label": "Record version 1.1 released"})
        self.save_record(record)
        with self.assertRaisesRegex(build.BuildError, "previously public claim was removed"):
            build.Content("published", self.root).load()

    def test_open_claim_cannot_be_relabelled_as_unresolved_context_without_correction(self):
        record = self.read_record("TEST-2000-019")
        record["version"] = "1.1"
        record["released"] = "2000-06-06"
        record = make_v3(record)
        open_claim = record["claims"][0]
        anchor = json.loads(json.dumps(open_claim))
        anchor["id"] = "c2"
        anchor["label"] = "Synthetic anchor claim"
        anchor["role"] = "main"
        record["primary_claim_id"] = "c2"
        open_claim["role"] = "secondary"
        open_claim["result"] = {"outcome": "unresolved", "unresolved_reason": "conflicting_checks",
                                 "summary": "The formerly Open claim is unsettled.",
                                 "detail": "Synthetic unresolved context.", "limits": "It is not a positive finding."}
        open_claim["unresolved_context"] = {"anchor_claim_id": "c2"}
        record["claims"].append(anchor)
        record["changelog"].append({"version": "1.1", "date": "2000-06-06", "our_correction": False,
                                    "change": "Added unresolved context."})
        record["history"].append({"date": "2000-06-06", "type": "release", "label": "Record version 1.1 released"})
        self.save_record(record)
        with self.assertRaisesRegex(build.BuildError, "status changed without a visible publication_revision"):
            build.Content("published", self.root).load()

    def test_schema2_keeps_its_original_unresolved_reason_enum(self):
        record = self.read_record("TEST-2000-019")
        record["claims"][0]["result"] = {"outcome": "unresolved", "unresolved_reason": "conflicting_checks",
                                           "summary": "Synthetic.", "detail": "Synthetic.", "limits": "Synthetic."}
        anchor = json.loads(json.dumps(record["claims"][0]))
        anchor["id"] = "c2"
        anchor["result"] = {"outcome": "defect_found", "status": "open", "defect_class": "definition_defect",
                             "affects": "main_result", "depth": "deep_audit", "summary": "Synthetic positive.",
                             "witness": "Synthetic witness.", "argument": "Synthetic argument.",
                             "not_claimed": ["Synthetic limit."], "repair": "none_proposed"}
        record["claims"].append(anchor)
        with self.assertRaisesRegex(build.BuildError, "unresolved claim needs a reason"):
            build.validate_any(record, record["public_id"], record["version"])

    def test_previously_public_open_can_be_narrowed_without_losing_open_gate(self):
        record = self.correction_record("open")
        self.save_record(record)
        out = self.build_out()
        page = (out / "cases/TEST-2000-019/index.html").read_text(encoding="utf-8")
        prior = (out / "cases/TEST-2000-019/v1.0/index.html").read_text(encoding="utf-8")
        self.assertIn("Current status:", page)
        self.assertIn('class="status status-open"', page)
        self.assertIn("Counterexample", page)
        self.assertIn("Archived version 1.0", prior)
        self.assertIn("cases/TEST-2000-019/", prior)

    def test_previously_public_open_can_be_corrected_to_rejected_without_becoming_a_new_negative_audit(self):
        self.save_record(self.correction_record("rejected"))
        out = self.build_out()
        page = (out / "cases/TEST-2000-019/index.html").read_text(encoding="utf-8")
        self.assertIn('class="status status-rejected">Rejected', page)
        self.assertIn("Refuting review", page)
        self.assertNotIn(build.NEGATIVE_CAVEAT, page)
        cases = (out / "cases/index.html").read_text(encoding="utf-8")
        self.assertIn('data-status="rejected"', cases)
        serialized = json.loads((out / "data/records/TEST-2000-019/v1.1.json").read_text(encoding="utf-8"))
        self.assertEqual(serialized["kind"], "status_correction")

    def test_narrowed_open_correction_does_not_repeat_initial_hostile_gate(self):
        record = self.correction_record("open")
        record["claims"][0]["evidence"] = []
        self.save_record(record)
        out = self.build_out()
        page = (out / "cases/TEST-2000-019/index.html").read_text(encoding="utf-8")
        self.assertIn('class="status status-open"', page)
        self.assertIn("Current status:", page)


class ReleaseControlTests(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="as_guard_"))
        self.control = self.tmp / "control"
        self.repo = self.tmp / "repo"
        self.repo.mkdir()
        (self.control / "01_Registry" / "events").mkdir(parents=True)
        evidence_path = self.control / "synthetic_evidence.txt"
        evidence_path.parent.mkdir(parents=True, exist_ok=True)
        evidence_path.write_bytes(TEST_ARTIFACT_BYTES)
        self.registry = {"works": [{"id": "W-0001", "title": "Synthetic work", "authors": ["Author A", "Author B"],
                                    "year": 2000, "venue": "Synthetic Journal", "doi": "10.0000/synthetic"}],
                         "sources": [{"id": "S-0001", "work": "W-0001", "kind": "vor"}],
                         "claims": [{"id": "W-0001.C1", "work": "W-0001", "kind": "lemma", "role": "main"}],
                         "cases": [{"id": "K-0001", "work": "W-0001"}],
                         "artifacts": [{"id": TEST_ARTIFACT_ID,
                                        "locations": [{"root": "GTA_ROOT", "relpath": "synthetic_evidence.txt"}]}]}
        dump(self.control / "01_Registry" / "records.json", self.registry)
        self.write_event(event("e-finding", "W-0001.C1", "finding", {"outcome": "defect_found"}, "2026-11-20"))
        self.write_event(event("e-status", "W-0001.C1", "candidate_status", {"status": "open", "reason": None}, "2026-11-20"))
        self.write_event(event("e-source", "W-0001.C1", "source_lock",
                               {"version_checked": "S-0001", "vor_level": "partial", "pages": "p. 1",
                                "elements": {"statement": "rendered_pages"}}, "2026-11-20"))
        self.write_event(event("e-hostile", "W-0001.C1", "check",
                               {"run": "SYNTHETIC_HOSTILE", "checker": "ai", "session": "fresh_informed",
                                "method": "independent_code", "result": "confirms", "report": TEST_ARTIFACT_ID},
                               "2026-11-21"))
        self.write_event(event("e-novelty", "W-0001.C1", "novelty",
                               {"status": "no_prior_report_found", "searched": "Synthetic exact-title and DOI search.",
                                "as_of": "2026-11-22"}, "2026-11-22"))
        self.record = {"public_id": "TA-TEST-001", "version": "1.0", "schema": 3,
                       "primary_claim_id": "c1", "work": {"title": "Synthetic work", "authors": ["Author A", "Author B"],
                                                             "year": 2000, "venue": "Synthetic Journal",
                                                             "doi": "10.0000/synthetic"},
                       "claims": [{"id": "c1", "kind": "lemma", "role": "main", "vor_check": {"level": "partial"},
                                   "evidence": [],
                                   "result": {"outcome": "defect_found", "status": "open"}}]}
        self.data = {"public_id": "TA-TEST-001", "record_version": "1.0", "case_ids": ["W-0001"],
                     "registry_case_ids": ["K-0001"], "canonical_claims": {"c1": {"id": "W-0001.C1"}},
                     "claim_authorizations": {"c1": "standing_open"},
                     "claim_reviews": {"c1": {"finding_event_id": "e-finding", "status_event_id": "e-status",
                                                "source_lock_event_id": "e-source", "check_event_ids": ["e-hostile"],
                                                "reviewed_event_ids": [], "author_position_event_id": None,
                                                "evidence_artifacts": [{"id": TEST_ARTIFACT_ID, "sha256": TEST_ARTIFACT_SHA}],
                                                "evidence_event_ids": [],
                                                "readiness": {"witness_and_counterexample_complete": True,
                                                              "scope_and_nonclaims_complete": True,
                                                              "correction_search_complete": True,
                                                              "novelty_event_id": "e-novelty",
                                                              "source_correction_event_ids": [],
                                                              "hostile_check_event_id": "e-hostile",
                                                              "refuting_check_event_ids": []}}},
                     "canonical_snapshot": {},
                     "release_checks": {"canonical_review_complete": True, "rights_privacy_clear": True,
                                        "public_presentation_ready": True, "initial_open_gates_complete": True}}
        self.refresh_snapshot()

    def tearDown(self):
        def clear_readonly(func, path, exc):
            os.chmod(path, stat.S_IWRITE | stat.S_IREAD)
            func(path)
        shutil.rmtree(self.tmp, onexc=clear_readonly)

    def write_event(self, value):
        dump(self.control / "01_Registry" / "events" / f"{value['event']}.json", value)

    def refresh_snapshot(self):
        records_bytes = (self.control / "01_Registry" / "records.json").read_bytes()
        event_values = [json.loads(path.read_bytes()) for path in
                        sorted((self.control / "01_Registry" / "events").glob("*.json"))]
        claim_events = [item for item in event_values if item.get("subject") == "W-0001.C1"]
        active = release_safety.active_events(claim_events)
        checks = [item for item in active if item.get("dimension") == "check"]
        current_ids = [item["event"] for item in checks]
        for dimension in ("finding", "candidate_status", "source_lock", "author_position", "reproduction",
                          "novelty", "source_correction", "manuscript"):
            value = release_safety.latest_event(claim_events, "W-0001.C1", dimension)
            if value:
                current_ids.append(value["event"])
        source_corrections = release_safety.source_corrections_for_claim(event_values, "W-0001.C1")
        current_ids.extend(item["event"] for item in source_corrections)
        review = self.data["claim_reviews"]["c1"]
        review["check_event_ids"] = sorted(item["event"] for item in checks)
        review["reviewed_event_ids"] = sorted(current_ids)
        review["readiness"]["source_correction_event_ids"] = sorted(item["event"] for item in source_corrections)
        if "readiness" in review and "refuting_check_event_ids" in review["readiness"]:
            review["readiness"]["refuting_check_event_ids"] = sorted(
                item["event"] for item in checks if item.get("value", {}).get("result") == "refutes")
        event_digest = release_safety.event_file_digest(self.control / "01_Registry")
        receipt = {"format": "as-stated-applied-changeset/1", "sequence": 1, "id": "CS-SYNTHETIC",
                   "before": {"records_sha256": "0" * 64, "events_sha256": "0" * 64},
                   "after": {"records_sha256": release_safety.sha256(records_bytes), "events_sha256": event_digest},
                   "validation": {"errors": 0, "warnings": 0}}
        receipt_path = self.control / "01_Registry" / "changesets" / "applied" / "CS-SYNTHETIC.json"
        dump(receipt_path, receipt)
        inv = []
        for path in sorted((self.control / "01_Registry" / "events").glob("*.json")):
            raw = path.read_bytes()
            ev = json.loads(raw)
            case_ids = {item["id"] for item in self.registry.get("cases", [])}
            if ev.get("subject") in {"W-0001", "W-0001.C1", *case_ids}:
                inv.append({"path": path.relative_to(self.control).as_posix(), "sha256": release_safety.sha256(raw)})
        self.data["canonical_snapshot"] = {"records_json_sha256": release_safety.sha256(records_bytes), "event_files": inv,
                                            "applied_receipt_id": receipt["id"],
                                            "applied_receipt_sha256": release_safety.sha256(receipt_path.read_bytes())}

    def test_raw_discovery_without_canonical_work_or_claim_is_blocked(self):
        self.data["case_ids"] = ["W-9999"]
        with self.assertRaisesRegex(release_safety.GuardError, "not present in the canonical registry"):
            release_safety.validate_canonical(self.control, self.data, self.record)

    def test_open_positive_with_no_outreach_passes_standing_authorization(self):
        release_safety.validate_release_checks(self.data, self.record)
        release_safety.validate_canonical(self.control, self.data, self.record)

    def test_negative_audit_conflicting_with_open_canonical_status_is_blocked(self):
        self.record["claims"][0]["result"] = {"outcome": "no_defect_found", "depth": "deep_audit",
                                                "search_scope": "Synthetic bounded search.",
                                                "limits": "Not proof of correctness."}
        self.write_event(event("e-finding", "W-0001.C1", "finding",
                               {"outcome": "no_defect_found", "depth": "deep_audit"}))
        self.refresh_snapshot()
        with self.assertRaisesRegex(release_safety.GuardError, "conflicts with a negative audit"):
            release_safety.validate_canonical(self.control, self.data, self.record)

    def test_author_agreement_without_evidence_cannot_count_as_human_confirmation(self):
        author_position = event("e-author", "W-0001.C1", "author_position", {"position": "agrees"})
        author_position["evidence"] = []
        claim = {"id": "c1", "evidence": [{"type": "private_human_confirmation", "date": "2026-11-22"}]}
        review = {"evidence_event_ids": ["e-author"]}
        with self.assertRaisesRegex(release_safety.GuardError, "does not match its cited canonical event"):
            release_safety.validate_public_evidence(claim, review, {"author_position": author_position}, [])

    def test_initial_hostile_check_must_follow_source_lock(self):
        claim = self.record["claims"][0]
        readiness = self.data["claim_reviews"]["c1"]["readiness"]
        hostile = event("e-hostile", "W-0001.C1", "check",
                        {"checker": "ai", "session": "fresh_blind", "method": "independent_code",
                         "result": "confirms"})
        hostile["recorded_at"] = "2026-11-22T09:00:00+11:00"
        current = {"novelty": event("e-novelty", "W-0001.C1", "novelty",
                                     {"status": "no_prior_report_found"}),
                   "source_correction_events": [],
                   "source_lock": event("e-source", "W-0001.C1", "source_lock", {}),
                   "finding": event("e-finding", "W-0001.C1", "finding", {"outcome": "defect_found"})}
        with self.assertRaisesRegex(release_safety.GuardError, "fresh hostile technical check"):
            release_safety.validate_claim_readiness(claim, {"readiness": readiness}, current, [hostile])

    def test_same_batch_hostile_review_needs_exact_lock_evidence_and_distinct_report(self):
        claim = self.record["claims"][0]
        readiness = self.data["claim_reviews"]["c1"]["readiness"]
        lock = event("e-source", "W-0001.C1", "source_lock", {})
        hostile = event("e-hostile", "W-0001.C1", "check",
                        {"checker": "ai", "session": "fresh_informed", "method": "hand_proof_check",
                         "result": "confirms", "report": "sha256:" + "b" * 64})
        lock["changeset"] = hostile["changeset"] = "CS-2026-11-30-test"
        hostile["recorded_at"] = lock["recorded_at"]
        hostile["evidence"] = [*lock["evidence"], hostile["value"]["report"]]
        current = {"novelty": event("e-novelty", "W-0001.C1", "novelty",
                                     {"status": "no_prior_report_found"}),
                   "source_correction_events": [], "source_lock": lock,
                   "finding": event("e-finding", "W-0001.C1", "finding", {"outcome": "defect_found"})}
        release_safety.validate_claim_readiness(claim, {"readiness": readiness}, current, [hostile])
        good = json.loads(json.dumps(hostile))
        for change in ({"evidence": [hostile["value"]["report"]]},
                       {"changeset": "CS-other"},
                       {"recorded_at": "2026-11-22T09:00:00+11:00"}):
            bad = {**good, **change}
            with self.assertRaisesRegex(release_safety.GuardError, "fresh hostile technical check"):
                release_safety.validate_claim_readiness(claim, {"readiness": readiness}, current, [bad])

    def test_initial_open_allows_finding_event_after_fresh_hostile_check(self):
        claim = self.record["claims"][0]
        readiness = json.loads(json.dumps(self.data["claim_reviews"]["c1"]["readiness"]))
        hostile = event("e-hostile", "W-0001.C1", "check",
                        {"checker": "ai", "session": "fresh_blind", "method": "independent_code",
                         "result": "confirms"})
        finding = event("e-finding", "W-0001.C1", "finding", {"outcome": "defect_found"})
        current = {"novelty": event("e-novelty", "W-0001.C1", "novelty",
                                     {"status": "no_prior_report_found"}),
                   "source_correction_events": [],
                   "source_lock": event("e-source", "W-0001.C1", "source_lock", {}),
                   "finding": finding}
        release_safety.validate_claim_readiness(claim, {"readiness": readiness}, current, [hostile])

    def test_restored_positive_requires_hostile_after_exact_prior_public_nonpositive_status(self):
        claim = json.loads(json.dumps(self.record["claims"][0]))
        claim["publication_revision"] = {"from_status": "unresolved", "to_status": "open"}
        readiness = json.loads(json.dumps(self.data["claim_reviews"]["c1"]["readiness"]))
        readiness["correction_status_review_complete"] = True
        readiness["hostile_check_event_id"] = "e-hostile-restoration"
        hostile = event("e-hostile-restoration", "W-0001.C1", "check",
                        {"checker": "ai", "session": "fresh_blind", "method": "independent_code",
                         "result": "confirms"})
        prior_status = event("e-prior-unresolved", "W-0001.C1", "candidate_status",
                             {"status": "unresolved"})
        prior_status["recorded_at"] = "2026-11-22T10:30:00+11:00"
        current = {"novelty": event("e-novelty", "W-0001.C1", "novelty",
                                     {"status": "no_prior_report_found"}),
                   "source_correction_events": [],
                   "source_lock": event("e-source", "W-0001.C1", "source_lock", {}),
                   "finding": event("e-finding", "W-0001.C1", "finding", {"outcome": "defect_found"}),
                   "prior_nonpositive_status": prior_status}
        release_safety.validate_claim_readiness(claim, {"readiness": readiness}, current, [hostile])
        hostile["recorded_at"] = "2026-11-22T10:20:00+11:00"
        with self.assertRaisesRegex(release_safety.GuardError, "fresh hostile technical check"):
            release_safety.validate_claim_readiness(claim, {"readiness": readiness}, current, [hostile])

    def test_paper_only_canonical_artifact_fails_closed_without_reading_pointer_bytes(self):
        pointer = self.control / "opaque.paper"
        pointer.touch()
        self.registry["artifacts"][0]["locations"] = [{"root": "GTA_ROOT", "relpath": "opaque.paper"}]
        dump(self.control / "01_Registry" / "records.json", self.registry)
        self.refresh_snapshot()
        with self.assertRaisesRegex(release_safety.GuardError, "no verifiable non-.paper location"):
            release_safety.validate_canonical(self.control, self.data, self.record)

    def test_researcher_reproduction_evidence_requires_a_qualifying_human_check(self):
        human_check = event("e-researcher", "W-0001.C1", "check",
                            {"run": "SYNTHETIC_HUMAN", "checker": "programme_researcher",
                             "method": "independent_code", "result": "confirms", "report": TEST_ARTIFACT_ID},
                            "2026-11-21")
        self.record["claims"][0]["evidence"] = [{"type": "researcher_reproduction", "date": "2026-11-21",
                                                   "detail": "Synthetic independent check."}]
        self.data["claim_reviews"]["c1"]["evidence_event_ids"] = ["e-researcher"]
        release_safety.validate_public_evidence(self.record["claims"][0], self.data["claim_reviews"]["c1"],
                                                {}, [human_check])

    def test_researcher_package_rerun_cannot_count_as_independent_reproduction(self):
        rerun = event("e-rerun", "W-0001.C1", "check",
                      {"run": "SYNTHETIC_RERUN", "checker": "programme_researcher",
                       "method": "rerun_original_package", "result": "confirms", "report": TEST_ARTIFACT_ID},
                      "2026-11-21")
        self.record["claims"][0]["evidence"] = [{"type": "researcher_reproduction", "date": "2026-11-21",
                                                   "detail": "Synthetic package rerun."}]
        self.data["claim_reviews"]["c1"]["evidence_event_ids"] = ["e-rerun"]
        with self.assertRaisesRegex(release_safety.GuardError, "does not match its cited canonical event"):
            release_safety.validate_public_evidence(self.record["claims"][0], self.data["claim_reviews"]["c1"],
                                                    {}, [rerun])

    def test_private_human_confirmation_requires_confirming_nonpackage_evidence(self):
        claim = {"id": "c1", "evidence": [{"type": "private_human_confirmation", "date": "2026-11-21",
                                             "detail": "Synthetic private human check."}]}
        review = {"evidence_event_ids": ["e-private-human"]}
        for result, method in (("partially_confirms", "independent_code"),
                               ("confirms", "rerun_original_package")):
            human_check = event("e-private-human", "W-0001.C1", "check",
                                {"run": "SYNTHETIC_HUMAN", "checker": "external_human", "method": method,
                                 "result": result, "report": TEST_ARTIFACT_ID}, "2026-11-21")
            with self.subTest(result=result, method=method):
                with self.assertRaisesRegex(release_safety.GuardError, "does not match its cited canonical event"):
                    release_safety.validate_public_evidence(claim, review, {}, [human_check])

    def test_partial_external_check_cannot_be_public_support_for_confirmed_status(self):
        claim = {"id": "c1", "result": {"status": "confirmed"},
                 "evidence": [{"type": "external_check", "date": "2026-11-21",
                               "detail": "Synthetic partial external review."}]}
        review = {"evidence_event_ids": ["e-external"]}
        external = event("e-external", "W-0001.C1", "check",
                         {"checker": "external_human", "method": "hand_proof_check",
                          "result": "partially_confirms"}, "2026-11-21")
        with self.assertRaisesRegex(release_safety.GuardError, "does not match its cited canonical event"):
            release_safety.validate_public_evidence(claim, review, {}, [external])
        qualifying = event("e-external", "W-0001.C1", "check",
                           {"run": "SYNTHETIC_HUMAN", "checker": "external_human", "method": "independent_code",
                            "result": "confirms", "report": TEST_ARTIFACT_ID}, "2026-11-21")
        release_safety.validate_public_evidence(claim, review, {}, [qualifying])

    def test_partial_hostile_check_cannot_be_projected_as_survived(self):
        partial = event("e-partial", "W-0001.C1", "check",
                        {"run": "SYNTHETIC_PARTIAL", "checker": "ai", "session": "fresh_informed",
                         "method": "independent_code", "result": "partially_confirms", "report": TEST_ARTIFACT_ID},
                        "2026-11-21")
        self.record["claims"][0]["evidence"] = [{"type": "hostile_ai_recheck", "date": "2026-11-21",
                                                   "session": "informed", "detail": "Synthetic partial check."}]
        self.data["claim_reviews"]["c1"]["evidence_event_ids"] = ["e-partial"]
        with self.assertRaisesRegex(release_safety.GuardError, "does not match its cited canonical event"):
            release_safety.validate_public_evidence(self.record["claims"][0], self.data["claim_reviews"]["c1"],
                                                    {}, [partial])

    def test_corrected_open_claim_uses_status_scope_review_without_initial_hostile_gate(self):
        claim = self.record["claims"][0]
        claim["publication_revision"] = {"to_status": "open"}
        claim["evidence"] = []
        readiness = self.data["claim_reviews"]["c1"]["readiness"]
        readiness.clear()
        readiness.update({"correction_status_review_complete": True, "refuting_check_event_ids": []})
        self.data["claim_reviews"]["c1"]["evidence_event_ids"] = []
        checks = [json.loads(path.read_text(encoding="utf-8")) for path in
                  sorted((self.control / "01_Registry" / "events").glob("*.json"))
                  if json.loads(path.read_text(encoding="utf-8")).get("dimension") == "check"]
        current = {"candidate_status": json.loads((self.control / "01_Registry" / "events" / "e-status.json")
                                                       .read_text(encoding="utf-8"))}
        release_safety.validate_claim_readiness(claim, self.data["claim_reviews"]["c1"], current, checks)
        readiness.pop("correction_status_review_complete")
        with self.assertRaisesRegex(release_safety.GuardError, "corrective status and scope review"):
            release_safety.validate_claim_readiness(claim, self.data["claim_reviews"]["c1"], current, checks)

    def test_public_claim_role_and_kind_are_bound_to_canonical_metadata(self):
        self.registry["claims"][0]["role"] = "secondary"
        dump(self.control / "01_Registry" / "records.json", self.registry)
        self.refresh_snapshot()
        with self.assertRaisesRegex(release_safety.GuardError, "kind or role differs"):
            release_safety.validate_canonical(self.control, self.data, self.record)

    def test_public_claims_cannot_duplicate_one_canonical_claim_mapping(self):
        duplicate = json.loads(json.dumps(self.record["claims"][0]))
        duplicate["id"] = "c2"
        self.record["claims"].append(duplicate)
        self.data["canonical_claims"]["c2"] = {"id": "W-0001.C1"}
        with self.assertRaisesRegex(release_safety.GuardError, "one-to-one to distinct canonical claims"):
            release_safety.validate_canonical(self.control, self.data, self.record)

    def test_work_subject_source_correction_is_inventoried_and_bound_to_public_projection(self):
        correction_value = {"document": "corrigendum", "doi_or_url": "10.0000/correction",
                            "date": "2026-11-20", "addresses_claims": ["W-0001.C1"],
                            "relation": "after_notification", "attribution": "credits_programme"}
        self.write_event(event("e-correction", "W-0001", "source_correction", correction_value, "2026-11-20"))
        self.refresh_snapshot()
        self.record["correction"] = {"state": "formal_correction_published", "type": "corrigendum",
                                      "doi": "10.0000/correction", "date": "2026-11-20",
                                      "relation": "after_notification", "attribution": "credits_programme",
                                      "claims": ["c1"], "note": "Synthetic public correction."}
        release_safety.validate_canonical(self.control, self.data, self.record)
        self.record["correction"]["date"] = "2026-11-21"
        with self.assertRaisesRegex(release_safety.GuardError, "metadata differs from canonical source-correction"):
            release_safety.validate_canonical(self.control, self.data, self.record)

    def test_public_correction_without_canonical_event_is_blocked(self):
        self.record["correction"] = {"state": "announced", "type": "author_note", "doi": None,
                                      "date": "2026-11-20", "relation": "after_notification",
                                      "attribution": "none_stated", "claims": ["c1"], "note": "Synthetic note."}
        with self.assertRaisesRegex(release_safety.GuardError, "no active canonical source-correction event"):
            release_safety.validate_canonical(self.control, self.data, self.record)

    def test_historical_source_correction_for_retired_context_keeps_exact_prior_projection(self):
        prior = {"state": "formal_correction_published", "type": "corrigendum", "doi": "10.0000/correction",
                 "date": "2026-11-20", "relation": "after_notification", "attribution": "credits_programme",
                 "claims": ["c2"], "note": "Synthetic public correction."}
        record = {"correction": json.loads(json.dumps(prior))}
        correction_event = event("e-retired-correction", "W-0001", "source_correction",
                                 {"document": "corrigendum", "doi_or_url": "10.0000/correction",
                                  "date": "2026-11-20", "addresses_claims": ["W-0001.C2"],
                                  "relation": "after_notification", "attribution": "credits_programme"})
        release_safety.validate_public_correction_projection(
            record, {"c1": {"id": "W-0001.C1"}}, [correction_event], {"c2"}, prior)
        record["correction"]["note"] = "New unsupported metadata."
        with self.assertRaisesRegex(release_safety.GuardError, "byte-for-byte unchanged"):
            release_safety.validate_public_correction_projection(
                record, {"c1": {"id": "W-0001.C1"}}, [correction_event], {"c2"}, prior)

    def test_ta018_archival_announcement_cannot_be_deleted_or_changed(self):
        announcement = {
            "state": "announced", "type": "arXiv revision", "doi": None,
            "date": "2026-11-18", "relation": "after_notification",
            "attribution": "none_stated", "claims": ["c1", "c2"],
            "note": "The responding author said the authors would post a corrected arXiv version shortly. No corrected arXiv version is independently verified in this record."
        }
        kwargs = {
            "canonical_claims": {}, "events": [], "retired_context_claim_ids": set(),
            "prior_public_correction": announcement,
            "prior_record_sha256": "5a379cca0c295576886ded68fc0d26c3dc88e95ce57a52c91130059ab30a8c11"
        }
        with self.assertRaisesRegex(release_safety.GuardError, "cannot be deleted"):
            release_safety.validate_public_correction_projection(
                {"public_id": "TA-2026-018", "version": "1.4"}, **kwargs)
        changed = json.loads(json.dumps(announcement))
        changed["claims"] = ["c1"]
        with self.assertRaisesRegex(release_safety.GuardError, "byte-for-byte unchanged"):
            release_safety.validate_public_correction_projection(
                {"public_id": "TA-2026-018", "version": "1.4", "correction": changed}, **kwargs)

    def test_retired_claim_cannot_be_added_to_source_correction_projection(self):
        prior = {"claims": ["c1"]}
        correction = {"type": "corrigendum", "doi": "10.0000/correction", "date": "2026-11-20",
                      "relation": "after_notification", "attribution": "credits_programme",
                      "claims": ["c1", "c2"]}
        record = {"correction": correction}
        correction_event = event("e-current-correction", "W-0001", "source_correction",
                                 {"document": "corrigendum", "doi_or_url": "10.0000/correction",
                                  "date": "2026-11-20", "addresses_claims": ["W-0001.C1"],
                                  "relation": "after_notification", "attribution": "credits_programme"})
        with self.assertRaisesRegex(release_safety.GuardError, "cannot be added"):
            release_safety.validate_public_correction_projection(
                record, {"c1": {"id": "W-0001.C1"}}, [correction_event], {"c2"}, prior)

    def test_explicit_not_contacted_outreach_projects_as_a_factual_state(self):
        self.write_event(event("e-outreach", "K-0001", "outreach", {"status": "not_contacted"}, "2026-11-20"))
        self.refresh_snapshot()
        self.record["outreach"] = {"status": "not_contacted"}
        self.data["outreach_events"] = [{"case_id": "K-0001", "event_id": "e-outreach"}]
        release_safety.validate_canonical(self.control, self.data, self.record)

    def test_current_canonical_outreach_may_be_omitted_from_public_record(self):
        self.write_event(event("e-outreach", "K-0001", "outreach", {"status": "contacted"}, "2026-11-20"))
        self.refresh_snapshot()
        release_safety.validate_canonical(self.control, self.data, self.record)

    def test_note_drafted_projects_as_not_contacted(self):
        self.write_event(event("e-outreach", "K-0001", "outreach", {"status": "note_drafted"}, "2026-11-20"))
        self.refresh_snapshot()
        self.record["outreach"] = {"status": "not_contacted"}
        self.data["outreach_events"] = [{"case_id": "K-0001", "event_id": "e-outreach"}]
        release_safety.validate_canonical(self.control, self.data, self.record)

    def test_unsupported_canonical_outreach_can_be_omitted(self):
        self.write_event(event("e-outreach", "K-0001", "outreach",
                               {"status": "correction_in_preparation"}, "2026-11-20"))
        self.refresh_snapshot()
        release_safety.validate_canonical(self.control, self.data, self.record)

    def test_reply_and_author_position_project_independently_without_correspondence(self):
        self.write_event(event("e-outreach", "K-0001", "outreach", {"status": "reply_received"}, "2026-11-20"))
        self.write_event(event("e-position", "W-0001.C1", "author_position", {"position": "disagrees"}, "2026-11-20"))
        self.refresh_snapshot()
        self.record["outreach"] = {"status": "substantive_response_received"}
        self.record["claims"][0]["author_response"] = {"position": "disagrees"}
        self.data["outreach_events"] = [{"case_id": "K-0001", "event_id": "e-outreach"}]
        self.data["claim_reviews"]["c1"]["author_position_event_id"] = "e-position"
        release_safety.validate_canonical(self.control, self.data, self.record)

    def test_multi_case_outreach_cannot_be_projected_as_one_conflicting_state(self):
        self.registry["cases"].append({"id": "K-0002", "work": "W-0001"})
        dump(self.control / "01_Registry" / "records.json", self.registry)
        self.data["registry_case_ids"] = ["K-0001", "K-0002"]
        self.write_event(event("e-outreach-1", "K-0001", "outreach", {"status": "not_contacted"}, "2026-11-20"))
        self.write_event(event("e-outreach-2", "K-0002", "outreach", {"status": "reply_received"}, "2026-11-20"))
        self.refresh_snapshot()
        self.record["outreach"] = {"status": "not_contacted"}
        self.data["outreach_events"] = [{"case_id": "K-0001", "event_id": "e-outreach-1"},
                                        {"case_id": "K-0002", "event_id": "e-outreach-2"}]
        with self.assertRaisesRegex(release_safety.GuardError, "conflicts across its canonical cases"):
            release_safety.validate_canonical(self.control, self.data, self.record)

    def test_release_control_lists_every_registered_case_for_the_paper(self):
        self.registry["cases"].append({"id": "K-0002", "work": "W-0001"})
        dump(self.control / "01_Registry" / "records.json", self.registry)
        self.refresh_snapshot()
        with self.assertRaisesRegex(release_safety.GuardError, "must list every registered K case"):
            release_safety.validate_canonical(self.control, self.data, self.record)

    def test_new_open_record_integrates_manifest_canonical_hold_and_deployment_checks(self):
        subprocess.run(["git", "init", str(self.repo)], check=True, capture_output=True)
        subprocess.run(["git", "config", "user.email", "guard-test@example.invalid"], cwd=self.repo, check=True, capture_output=True)
        subprocess.run(["git", "config", "user.name", "Guard Test"], cwd=self.repo, check=True, capture_output=True)
        (self.repo / "README.md").write_text("synthetic baseline\n", encoding="utf-8")
        subprocess.run(["git", "add", "README.md"], cwd=self.repo, check=True, capture_output=True)
        subprocess.run(["git", "commit", "-m", "synthetic deployed baseline"], cwd=self.repo, check=True, capture_output=True)
        base = subprocess.run(["git", "rev-parse", "HEAD"], cwd=self.repo, text=True,
                              capture_output=True, check=True).stdout.strip()

        deployment_dir = self.control / "05_Website" / "Deployment"
        deployment_dir.mkdir(parents=True)
        marker = deployment_marker(deployment_dir, base)
        (deployment_dir / "deployed.md").write_text(
            "<!-- ASSTATED_DEPLOYMENT_V1\n" + json.dumps(marker) + "\nASSTATED_DEPLOYMENT_V1 -->\n", encoding="utf-8")
        (self.control / "02_Cases" / "W-0001__synthetic" / "Publication").mkdir(parents=True)
        self.data["hold_review"] = {"checked_at": "2026-11-23T12:00:00+11:00", "inventory": []}

        synthetic_site = fixtures.make_project(build, self.tmp / "synthetic_site")
        config = json.loads((synthetic_site / "site.json").read_text(encoding="utf-8"))
        config["pages"]["statistics"] = False
        (synthetic_site / "site.json").write_text(json.dumps(config, indent=2) + "\n", encoding="utf-8")
        shutil.rmtree(synthetic_site / "content" / "published" / "snapshots")
        (synthetic_site / "content" / "published" / "updates.json").unlink()
        fixture_record_path = synthetic_site / "content" / "published" / "records" / "TEST-2000-019" / "v1.0.json"
        site_record = make_v3(json.loads(fixture_record_path.read_text(encoding="utf-8")))
        site_record["work"] = {"title": "Synthetic work", "authors": ["Author A", "Author B"],
                                "year": 2000, "venue": "Synthetic Journal", "volume": "1", "pages": "1-2",
                                "doi": "10.0000/synthetic"}
        site_record["claims"][0]["evidence"][0]["date"] = "2026-11-21"
        site_record["claims"][0]["evidence"][0]["session"] = "informed"
        build.validate_any(site_record, site_record["public_id"], site_record["version"])
        dump(fixture_record_path, site_record)
        fixtures.write_manifests(build, synthetic_site)
        build.Content("published", synthetic_site).load()
        record = dict(site_record)
        record["public_id"] = "TST-2000-001"
        build.validate_any(record, record["public_id"], record["version"])
        canonical_finding = {key: record["claims"][0]["result"][key]
                             for key in ("outcome", "defect_class", "affects", "depth")
                             if key in record["claims"][0]["result"]}
        finding_path = self.control / "01_Registry" / "events" / "e-finding.json"
        finding_event = json.loads(finding_path.read_text(encoding="utf-8"))
        finding_event["value"] = canonical_finding
        dump(finding_path, finding_event)
        self.registry["claims"][0]["kind"] = record["claims"][0]["kind"]
        self.registry["claims"][0]["role"] = record["claims"][0]["role"]
        dump(self.control / "01_Registry" / "records.json", self.registry)
        self.refresh_snapshot()
        self.data["claim_reviews"]["c1"]["evidence_event_ids"] = ["e-hostile"]
        record_path = self.repo / "content/published/records/TST-2000-001/v1.0.json"
        dump(record_path, record)
        manifest = self.repo / "content/published/releases/record__TST-2000-001__1.0.txt"
        manifest.parent.mkdir(parents=True)
        manifest.write_text("\n".join(["as-stated-release v1", "kind: record", "id: TST-2000-001",
                                         "version: 1.0", f"sha256: {release_safety.sha256(record_path.read_bytes())}"]) + "\n",
                            encoding="utf-8")
        self.data["public_id"] = record["public_id"]
        self.data["record_version"] = record["version"]
        self.data["control_schema"] = 1
        self.data["record_sha256"] = release_safety.sha256(record_path.read_bytes())
        private_path = self.control / "04_Publication" / "Release_Records" / "2026-11-23__TST-2000-001__v1.0__RELEASE_RECORD.md"
        private_path.parent.mkdir(parents=True)
        private_path.write_text("<!-- ASSTATED_RELEASE_CONTROL_V1\n" + json.dumps(self.data) +
                                "\nASSTATED_RELEASE_CONTROL_V1 -->\n", encoding="utf-8")
        (private_path.with_name("2026-11-23__TST-2000-001__v1.0__release-manifest.txt")).write_bytes(manifest.read_bytes())
        (private_path.with_name("2026-11-23__TST-2000-001__v1.0.json")).write_bytes(record_path.read_bytes())

        release_safety.validate_new_records(
            self.repo, base,
            ["content/published/records/TST-2000-001/v1.0.json",
             "content/published/releases/record__TST-2000-001__1.0.txt"],
            self.control, deployment_dir)

        private_manifest = private_path.with_name("2026-11-23__TST-2000-001__v1.0__release-manifest.txt")
        private_json = private_path.with_name("2026-11-23__TST-2000-001__v1.0.json")
        manifest_bytes = private_manifest.read_bytes()
        private_manifest.write_bytes(manifest_bytes + b"tampered\n")
        try:
            with self.assertRaisesRegex(release_safety.GuardError, "private paired manifest"):
                release_safety.validate_new_records(
                    self.repo, base,
                    ["content/published/records/TST-2000-001/v1.0.json",
                     "content/published/releases/record__TST-2000-001__1.0.txt"],
                    self.control, deployment_dir)
        finally:
            private_manifest.write_bytes(manifest_bytes)
        json_bytes = private_json.read_bytes()
        private_json.write_bytes(json_bytes + b"\n")
        try:
            with self.assertRaisesRegex(release_safety.GuardError, "private release JSON copy"):
                release_safety.validate_new_records(
                    self.repo, base,
                    ["content/published/records/TST-2000-001/v1.0.json",
                     "content/published/releases/record__TST-2000-001__1.0.txt"],
                    self.control, deployment_dir)
        finally:
            private_json.write_bytes(json_bytes)

        neutral_path = private_path.with_name("TST-2000-001.md")
        private_path.rename(neutral_path)
        try:
            with self.assertRaisesRegex(release_safety.GuardError, "unexpected filename"):
                release_safety.validate_new_records(
                    self.repo, base,
                    ["content/published/records/TST-2000-001/v1.0.json",
                     "content/published/releases/record__TST-2000-001__1.0.txt"],
                    self.control, deployment_dir)
        finally:
            neutral_path.rename(private_path)

        record["headline"] += " Edited after the release review."
        dump(record_path, record)
        manifest.write_text("\n".join(["as-stated-release v1", "kind: record", "id: TST-2000-001",
                                         "version: 1.0", f"sha256: {release_safety.sha256(record_path.read_bytes())}"]) + "\n",
                            encoding="utf-8")
        with self.assertRaisesRegex(release_safety.GuardError, "private paired manifest|does not lock the exact public record bytes"):
            release_safety.validate_new_records(
                self.repo, base,
                ["content/published/records/TST-2000-001/v1.0.json",
                 "content/published/releases/record__TST-2000-001__1.0.txt"],
                self.control, deployment_dir)

    def test_active_owner_hold_blocks_standing_open_release(self):
        self.hold_root()
        hold = self.make_hold("discretionary")
        with self.assertRaisesRegex(release_safety.GuardError, "active owner hold blocks"):
            release_safety.validate_holds(self.control, self.data, self.record)

    def test_status_provenance_only_does_not_bypass_active_hold(self):
        self.hold_root()
        self.make_hold("privacy")
        carried = {"public_id": "TA-TEST-001", "claims": [{"id": "c1",
                   "status_provenance": {"status": "unresolved", "revision_version": "1.1"},
                   "result": {"outcome": "unresolved"}}]}
        with self.assertRaisesRegex(release_safety.GuardError, "non-discretionary owner hold blocks"):
            release_safety.validate_holds(self.control, self.data, carried)

    def test_active_nondiscretionary_hold_blocks_an_initial_release(self):
        self.hold_root()
        self.make_hold("privacy")
        with self.assertRaisesRegex(release_safety.GuardError, "non-discretionary owner hold"):
            release_safety.validate_holds(self.control, self.data, self.record)

    def test_owner_hold_marker_requires_reason_and_future_review_date(self):
        path = self.control / "02_Cases" / "W-0001__synthetic" / "Publication" / "hold.md"
        path.parent.mkdir(parents=True, exist_ok=True)
        value = {"actor": "owner", "action": "hold", "date": "2026-11-22", "work_ids": ["W-0001"],
                 "category": "discretionary"}
        path.write_text(marker_note(release_safety.OWNER_HOLD_MARKER, value), encoding="utf-8")
        with self.assertRaisesRegex(release_safety.GuardError, "invalid shape or work scope"):
            release_safety.read_owner_note_marker(path, release_safety.OWNER_HOLD_MARKER,
                                                  release_safety.OWNER_HOLD_RE, "owner hold")
        value.update({"reason": "Synthetic hold reason.", "review_date": "2026-11-22"})
        path.write_text(marker_note(release_safety.OWNER_HOLD_MARKER, value), encoding="utf-8")
        with self.assertRaisesRegex(release_safety.GuardError, "review date must follow"):
            release_safety.read_owner_note_marker(path, release_safety.OWNER_HOLD_MARKER,
                                                  release_safety.OWNER_HOLD_RE, "owner hold")

    def test_multi_case_owner_hold_applies_to_each_listed_case(self):
        self.hold_root()
        hold = self.make_hold("discretionary")
        path = self.control / Path(hold["path"])
        value = {"actor": "owner", "action": "hold", "date": "2026-11-22",
                 "work_ids": ["W-0001", "W-0002"], "category": "discretionary",
                 "reason": "Synthetic review hold.", "review_date": "2026-11-30"}
        path.write_text(marker_note(release_safety.OWNER_HOLD_MARKER, value), encoding="utf-8")
        hold["sha256"] = release_safety.sha256(path.read_bytes())
        with self.assertRaisesRegex(release_safety.GuardError, "active owner hold blocks"):
            release_safety.validate_holds(self.control, self.data, self.record)

    def test_explicit_case_publish_can_override_discretionary_hold(self):
        self.hold_root()
        hold = self.make_hold("discretionary")
        self.add_resolution(hold, "override_discretionary", "2026-11-23")
        self.data["claim_authorizations"]["c1"] = "case_publish"
        self.add_publish_instruction(self.record)
        self.data["release_checks"]["case_publish_instruction_verified"] = True
        release_safety.validate_release_checks(self.data, self.record)
        release_safety.validate_holds(self.control, self.data, self.record)

    def test_owner_cannot_override_a_nondiscretionary_hold(self):
        self.hold_root()
        hold = self.make_hold("privacy")
        self.add_resolution(hold, "override_discretionary", "2026-11-23")
        self.data["claim_authorizations"]["c1"] = "case_publish"
        self.add_publish_instruction(self.record)
        self.data["release_checks"]["case_publish_instruction_verified"] = True
        with self.assertRaisesRegex(release_safety.GuardError, "only a discretionary hold"):
            release_safety.validate_holds(self.control, self.data, self.record)

    def test_unresolved_technical_refutation_blocks_initial_open(self):
        self.write_event(event("e-refutes", "W-0001.C1", "check",
                               {"run": "SYNTHETIC_REFUTATION", "checker": "ai", "session": "fresh_blind",
                                "method": "independent_code", "result": "refutes", "report": TEST_ARTIFACT_ID},
                               "2026-11-22"))
        self.refresh_snapshot()
        with self.assertRaisesRegex(release_safety.GuardError, "unreconciled technical refutation"):
            release_safety.validate_canonical(self.control, self.data, self.record)

    def test_status_correction_uses_standing_correction_without_publish_instruction(self):
        rec = {"public_id": "TA-TEST-001", "claims": [{"id": "c1", "publication_revision": {"to_status": "unresolved"},
                                                         "result": {"outcome": "unresolved"}}]}
        self.data["claim_authorizations"]["c1"] = "standing_correction"
        self.data["release_checks"] = {"canonical_review_complete": True, "rights_privacy_clear": True,
                                        "public_presentation_ready": True, "correction_evidence_reviewed": True,
                                        "current_status_and_scope_checked": True}
        self.assertNotIn("publish_instruction", self.data)
        release_safety.validate_release_checks(self.data, rec)

    def test_restored_confirmed_finding_keeps_standing_correction_authorization_but_needs_positive_gates(self):
        rec = {"public_id": "TA-TEST-001", "claims": [{"id": "c1",
               "publication_revision": {"from_version": "1.1", "from_status": "unresolved",
                                         "to_status": "confirmed", "prior_sha256": "a" * 64,
                                         "reason": "New evidence restores the former positive status."},
               "result": {"outcome": "defect_found", "status": "confirmed"}}]}
        self.data["claim_authorizations"]["c1"] = "standing_correction"
        self.data["release_checks"] = {"canonical_review_complete": True, "rights_privacy_clear": True,
                                        "public_presentation_ready": True, "correction_evidence_reviewed": True,
                                        "current_status_and_scope_checked": True,
                                        "initial_open_gates_complete": True}
        release_safety.validate_release_checks(self.data, rec)
        self.data["release_checks"].pop("initial_open_gates_complete")
        with self.assertRaisesRegex(release_safety.GuardError, "missing a required release check"):
            release_safety.validate_release_checks(self.data, rec)

    def test_noncorrective_carried_status_requires_case_specific_authorization(self):
        rec = {"public_id": "TA-TEST-001", "claims": [{"id": "c1",
                 "status_provenance": {"status": "rejected", "revision_version": "1.1"},
                 "result": {"outcome": "no_defect_found"}}]}
        self.data["claim_authorizations"]["c1"] = "standing_correction"
        self.data["release_checks"] = {"canonical_review_complete": True, "rights_privacy_clear": True,
                                        "public_presentation_ready": True}
        self.assertNotIn("publish_instruction", self.data)
        with self.assertRaisesRegex(release_safety.GuardError, "needs case-specific authorization"):
            release_safety.validate_release_checks(self.data, rec)
        self.data["claim_authorizations"]["c1"] = "case_publish"
        self.add_publish_instruction(rec)
        self.data["release_checks"]["case_publish_instruction_verified"] = True
        release_safety.validate_release_checks(self.data, rec)

    def test_confirmed_positive_keeps_case_publish_authorization(self):
        rec = {"public_id": "TA-TEST-002", "claims": [{"id": "c1", "result": {"outcome": "defect_found", "status": "confirmed"}}]}
        self.data["public_id"] = "TA-TEST-002"
        self.data["claim_authorizations"]["c1"] = "case_publish"
        self.add_publish_instruction(rec)
        self.data["release_checks"]["case_publish_instruction_verified"] = True
        release_safety.validate_release_checks(self.data, rec)
        self.data["claim_authorizations"]["c1"] = "standing_open"
        with self.assertRaisesRegex(release_safety.GuardError, "new Confirmed positives"):
            release_safety.validate_release_checks(self.data, rec)

    def test_negative_audit_keeps_case_publish_authorization(self):
        rec = {"public_id": "TA-TEST-003", "claims": [{"id": "c1", "result": {"outcome": "no_defect_found"}}]}
        self.data["public_id"] = "TA-TEST-003"
        self.data["claim_authorizations"]["c1"] = "case_publish"
        self.add_publish_instruction(rec)
        self.data["release_checks"]["case_publish_instruction_verified"] = True
        release_safety.validate_release_checks(self.data, rec)
        self.data["claim_authorizations"]["c1"] = "standing_open"
        with self.assertRaisesRegex(release_safety.GuardError, "new Confirmed positives and negative audits"):
            release_safety.validate_release_checks(self.data, rec)

    def test_canonical_snapshot_change_after_review_blocks_release(self):
        changed = event("e-status-2", "W-0001.C1", "candidate_status", {"status": "rejected"}, "2026-11-23")
        self.write_event(changed)
        with self.assertRaisesRegex(release_safety.GuardError, "differ from the latest applied changeset receipt"):
            release_safety.validate_canonical(self.control, self.data, self.record)

    def test_conflicting_current_canonical_status_events_fail_closed(self):
        first = event("e-status-open", "W-0001.C1", "candidate_status", {"status": "open"})
        second = event("e-status-rejected", "W-0001.C1", "candidate_status", {"status": "rejected"})
        with self.assertRaisesRegex(release_safety.GuardError, "canonical events conflict"):
            release_safety.latest_event([first, second], "W-0001.C1", "candidate_status")

    def test_hold_inventory_covers_case_and_global_review_notes(self):
        self.hold_root()
        review = self.data["hold_review"]
        review["inventory"] = review["inventory"][:1]
        with self.assertRaisesRegex(release_safety.GuardError, "added, removed or left unclassified"):
            release_safety.validate_holds(self.control, self.data, self.record)

    def test_global_hold_for_another_paper_is_explicitly_not_applicable(self):
        self.hold_root()
        path = self.control / "04_Publication" / "Reviews" / "review.md"
        value = {"actor": "owner", "action": "hold", "date": "2026-11-22", "work_ids": ["W-0002"],
                 "category": "privacy", "reason": "Synthetic hold for another paper.", "review_date": "2026-11-30"}
        path.write_text(marker_note(release_safety.OWNER_HOLD_MARKER, value), encoding="utf-8")
        item = next(entry for entry in self.data["hold_review"]["inventory"]
                    if entry["path"] == "04_Publication/Reviews/review.md")
        item.update({"disposition": "not_applicable", "category": "privacy",
                     "sha256": release_safety.sha256(path.read_bytes())})
        release_safety.validate_holds(self.control, self.data, self.record)

    def test_not_applicable_note_cannot_add_broad_free_text_hold(self):
        self.hold_root()
        path = self.control / "04_Publication" / "Reviews" / "review.md"
        value = {"actor": "owner", "action": "hold", "date": "2026-11-22", "work_ids": ["W-0002"],
                 "category": "privacy", "reason": "Synthetic hold for another paper.", "review_date": "2026-11-30"}
        path.write_text(marker_note(release_safety.OWNER_HOLD_MARKER, value) +
                        "Hold W-0002 and all other paper releases.\n", encoding="utf-8")
        item = next(entry for entry in self.data["hold_review"]["inventory"]
                    if entry["path"] == "04_Publication/Reviews/review.md")
        item.update({"disposition": "not_applicable", "category": "privacy",
                     "sha256": release_safety.sha256(path.read_bytes())})
        with self.assertRaisesRegex(release_safety.GuardError, "broader than its disjoint owner scope"):
            release_safety.validate_holds(self.control, self.data, self.record)

    def test_not_applicable_hold_must_exclude_the_current_paper(self):
        self.hold_root()
        path = self.control / "04_Publication" / "Reviews" / "review.md"
        value = {"actor": "owner", "action": "hold", "date": "2026-11-22", "work_ids": ["W-0001", "W-0002"],
                 "category": "privacy", "reason": "Synthetic hold for two papers.", "review_date": "2026-11-30"}
        path.write_text(marker_note(release_safety.OWNER_HOLD_MARKER, value), encoding="utf-8")
        item = next(entry for entry in self.data["hold_review"]["inventory"]
                    if entry["path"] == "04_Publication/Reviews/review.md")
        item.update({"disposition": "not_applicable", "category": "privacy",
                     "sha256": release_safety.sha256(path.read_bytes())})
        with self.assertRaisesRegex(release_safety.GuardError, "scoped to different papers"):
            release_safety.validate_holds(self.control, self.data, self.record)

    def test_lifted_hold_needs_a_later_same_work_resolution_note(self):
        self.hold_root()
        hold = self.make_hold("discretionary", disposition="lifted")
        self.add_resolution(hold, "lift", "2026-11-23")
        release_safety.validate_holds(self.control, self.data, self.record)
        hold["resolution_work_ids"] = ["W-9999"]
        with self.assertRaisesRegex(release_safety.GuardError, "same public paper"):
            release_safety.validate_holds(self.control, self.data, self.record)

    def test_same_day_discretionary_lift_requires_explicit_order(self):
        self.hold_root()
        hold = self.make_hold("discretionary", disposition="lifted")
        self.add_resolution(hold, "lift", "2026-11-22")
        with self.assertRaisesRegex(release_safety.GuardError, "must postdate"):
            release_safety.validate_holds(self.control, self.data, self.record)
        path = self.control / hold["resolution_path"]
        _, marker = release_safety.read_owner_note_marker(
            path, release_safety.OWNER_HOLD_MARKER, release_safety.OWNER_HOLD_RE, "hold")
        marker["same_day_order"] = {"hold_recorded_at": "2026-11-22T09:00:00+11:00",
                                    "resolution_recorded_at": "2026-11-22T10:00:00+11:00"}
        path.write_text(marker_note(release_safety.OWNER_HOLD_MARKER, marker), encoding="utf-8")
        self.inventory_note(path)
        release_safety.validate_holds(self.control, self.data, self.record)
        for invalid in ("2026-11-22T09:00:00+11:00", "2026-11-22T08:00:00+11:00", "2026-11-22T10:00:00"):
            with self.subTest(invalid=invalid):
                marker["same_day_order"]["resolution_recorded_at"] = invalid
                path.write_text(marker_note(release_safety.OWNER_HOLD_MARKER, marker), encoding="utf-8")
                self.inventory_note(path)
                with self.assertRaisesRegex(release_safety.GuardError, "ordered timezone-qualified"):
                    release_safety.validate_holds(self.control, self.data, self.record)

    def test_same_day_lift_does_not_override_privacy_hold(self):
        self.hold_root()
        hold = self.make_hold("privacy", disposition="lifted")
        self.add_resolution(hold, "lift", "2026-11-22")
        path = self.control / hold["resolution_path"]
        _, marker = release_safety.read_owner_note_marker(
            path, release_safety.OWNER_HOLD_MARKER, release_safety.OWNER_HOLD_RE, "hold")
        marker["same_day_order"] = {"hold_recorded_at": "2026-11-22T09:00:00+11:00",
                                    "resolution_recorded_at": "2026-11-22T10:00:00+11:00"}
        path.write_text(marker_note(release_safety.OWNER_HOLD_MARKER, marker), encoding="utf-8")
        self.inventory_note(path)
        with self.assertRaisesRegex(release_safety.GuardError, "must postdate"):
            release_safety.validate_holds(self.control, self.data, self.record)

    def test_unresolved_only_new_record_is_not_authorized_as_context(self):
        rec = {"public_id": "TA-TEST-004", "claims": [{"id": "c1", "result": {"outcome": "unresolved"}}]}
        self.data["claim_authorizations"]["c1"] = "standing_open"
        with self.assertRaisesRegex(release_safety.GuardError, "explicitly authorized as context only"):
            release_safety.validate_release_checks(self.data, rec)

    def test_current_deployment_requires_the_latest_passing_live_audit_record(self):
        deployment_dir = self.control / "05_Website" / "Deployment"
        deployment_dir.mkdir(parents=True)
        with self.assertRaisesRegex(release_safety.GuardError, "no machine-readable deployment record"):
            release_safety.current_deployment(deployment_dir)
        marker = deployment_marker(deployment_dir, "a" * 40, live_audit="FAIL")
        body = "<!-- ASSTATED_DEPLOYMENT_V1\n" + json.dumps(marker) + "\nASSTATED_DEPLOYMENT_V1 -->\n"
        (deployment_dir / "deployment.md").write_text(body, encoding="utf-8")
        with self.assertRaisesRegex(release_safety.GuardError, "does not have a passing live-site audit"):
            release_safety.current_deployment(deployment_dir)

    def test_validated_release_manifest_inventory_rejects_mismatched_digest(self):
        deployment_dir = self.control / "05_Website" / "Deployment"
        manifest = self.control / "04_Publication" / "Release_Records" / "2026-11-23__TA-TEST-001__v1.0__release-manifest.txt"
        manifest.parent.mkdir(parents=True)
        manifest.write_text("as-stated-release v1\nid: TA-TEST-001\nversion: 1.0\nsha256: " + "a" * 64 + "\n", encoding="utf-8")
        relative = manifest.relative_to(self.control).as_posix()
        original = release_safety.current_deployment
        calls = []
        release_safety.current_deployment = lambda selected, root: (
            calls.append((selected, root)) or {"release_records_inventory": [{"path": relative, "sha256": "0" * 64}]})
        try:
            with self.assertRaisesRegex(release_safety.GuardError, "inventory digest differs"):
                release_safety.validated_release_manifest_inventory(deployment_dir, self.control)
        finally:
            release_safety.current_deployment = original
        self.assertEqual(calls, [(deployment_dir, self.control.resolve())])

    def test_validated_release_manifest_inventory_rejects_unavailable_inventory_path(self):
        deployment_dir = self.control / "05_Website" / "Deployment"
        relative = "04_Publication/Release_Records/missing__release-manifest.txt"
        original = release_safety.current_deployment
        release_safety.current_deployment = lambda selected, root: {
            "release_records_inventory": [{"path": relative, "sha256": "0" * 64}]}
        try:
            with self.assertRaisesRegex(release_safety.GuardError, "inventory file is unavailable"):
                release_safety.validated_release_manifest_inventory(deployment_dir, self.control)
        finally:
            release_safety.current_deployment = original

    def test_deployment_evidence_must_use_the_selected_control_root(self):
        deployment_dir = self.control / "05_Website" / "Deployment"
        deployment_dir.mkdir(parents=True)
        other_root = self.tmp / "other-control"
        other_root.mkdir()
        with self.assertRaisesRegex(release_safety.GuardError, "exactly the selected control root"):
            release_safety.current_deployment(deployment_dir, other_root)

    def test_deployment_marker_requires_audit_evidence_to_say_pass(self):
        deployment_dir = self.control / "05_Website" / "Deployment"
        deployment_dir.mkdir(parents=True)
        marker = deployment_marker(deployment_dir, "a" * 40, live_audit="PASS")
        evidence_path = deployment_dir / marker["audit_evidence"]["path"]
        evidence_bytes = b"synthetic audit\nRESULT: FAIL\n"
        evidence_path.write_bytes(evidence_bytes)
        marker["audit_evidence"]["sha256"] = release_safety.sha256(evidence_bytes)
        (deployment_dir / "deployment.md").write_text(
            marker_note(release_safety.DEPLOYMENT_MARKER, marker), encoding="utf-8")
        with self.assertRaisesRegex(release_safety.GuardError, "exactly RESULT: PASS"):
            release_safety.current_deployment(deployment_dir)

    def test_duplicate_deployment_marker_blocks(self):
        deployment_dir = self.control / "05_Website" / "Deployment"
        deployment_dir.mkdir(parents=True)
        marker = deployment_marker(deployment_dir, "a" * 40)
        block = marker_note(release_safety.DEPLOYMENT_MARKER, marker)
        (deployment_dir / "deployment.md").write_text(block + block, encoding="utf-8")
        with self.assertRaisesRegex(release_safety.GuardError, "duplicate marker blocks"):
            release_safety.current_deployment(deployment_dir)

    def test_unexpected_private_release_record_invalidates_release_control_freshness(self):
        deployment_dir = self.control / "05_Website" / "Deployment"
        deployment_dir.mkdir(parents=True)
        marker = deployment_marker(deployment_dir, "a" * 40)
        private_records = self.control / "04_Publication" / "Release_Records"
        private_records.mkdir(parents=True)
        (private_records / "new-review.md").write_text("synthetic private review\n", encoding="utf-8")
        with self.assertRaisesRegex(release_safety.GuardError, "changes do not match"):
            release_safety.validate_release_control_freshness(self.control, marker, [])

    def test_conflicting_latest_deployment_evidence_fails_closed(self):
        deployment_dir = self.control / "05_Website" / "Deployment"
        deployment_dir.mkdir(parents=True)
        for name, commit, run_id in (("first.md", "a" * 40, "SYNTHETIC-ONE"), ("second.md", "b" * 40, "SYNTHETIC-TWO")):
            marker = deployment_marker(deployment_dir, commit, run_id=run_id)
            body = "<!-- ASSTATED_DEPLOYMENT_V1\n" + json.dumps(marker) + "\nASSTATED_DEPLOYMENT_V1 -->\n"
            (deployment_dir / name).write_text(body, encoding="utf-8")
        with self.assertRaisesRegex(release_safety.GuardError, "deployment evidence is ambiguous"):
            release_safety.current_deployment(deployment_dir)

    def test_deployment_requires_unchanged_hashed_audit_evidence(self):
        deployment_dir = self.control / "05_Website" / "Deployment"
        deployment_dir.mkdir(parents=True)
        marker = deployment_marker(deployment_dir, "a" * 40)
        (deployment_dir / "deployment.md").write_text(
            "<!-- ASSTATED_DEPLOYMENT_V1\n" + json.dumps(marker) + "\nASSTATED_DEPLOYMENT_V1 -->\n", encoding="utf-8")
        (deployment_dir / "audits" / "SYNTHETIC-DEPLOY.txt").write_text("tampered\n", encoding="utf-8")
        with self.assertRaisesRegex(release_safety.GuardError, "changed after the deployment record"):
            release_safety.current_deployment(deployment_dir)

    def test_deployment_requires_unchanged_private_release_control_inventory(self):
        private_root = self.control / "04_Publication" / "Release_Records"
        private_root.mkdir(parents=True)
        private_note = private_root / "synthetic-review.md"
        private_note.write_text("synthetic release review\n", encoding="utf-8")
        deployment_dir = self.control / "05_Website" / "Deployment"
        deployment_dir.mkdir(parents=True)
        marker = deployment_marker(deployment_dir, "a" * 40)
        (deployment_dir / "deployment.md").write_text(
            marker_note(release_safety.DEPLOYMENT_MARKER, marker), encoding="utf-8")
        private_note.write_text("changed synthetic release review\n", encoding="utf-8")
        with self.assertRaisesRegex(release_safety.GuardError, "private release record used by the deployment changed"):
            release_safety.current_deployment(deployment_dir)

    def test_newer_unmarked_deployment_report_invalidates_current_state(self):
        deployment_dir = self.control / "05_Website" / "Deployment"
        deployment_dir.mkdir(parents=True)
        marker = deployment_marker(deployment_dir, "a" * 40, verified_at="2026-11-22T12:00:00+11:00")
        (deployment_dir / "2026-11-22__DEPLOYMENT_VERIFIED.md").write_text(
            "<!-- ASSTATED_DEPLOYMENT_V1\n" + json.dumps(marker) + "\nASSTATED_DEPLOYMENT_V1 -->\n", encoding="utf-8")
        (deployment_dir / "2026-11-23__DEPLOYMENT_FAILED.md").write_text("Deployment did not complete.\n", encoding="utf-8")
        with self.assertRaisesRegex(release_safety.GuardError, "newer dated deployment or live-audit report"):
            release_safety.current_deployment(deployment_dir)

    def test_generic_hold_does_not_suppress_a_required_correction(self):
        self.hold_root()
        self.make_hold("privacy")
        correction = {"public_id": "TA-TEST-001", "claims": [{"id": "c1", "publication_revision": {"to_status": "unresolved"},
                                                                   "result": {"outcome": "unresolved"}}]}
        self.data["claim_authorizations"]["c1"] = "standing_correction"
        release_safety.validate_holds(self.control, self.data, correction)

    def test_mixed_correction_and_new_open_claim_does_not_bypass_an_active_hold(self):
        self.hold_root()
        self.make_hold("discretionary")
        record = {"public_id": "TA-TEST-001", "claims": [
            {"id": "c1", "publication_revision": {"to_status": "unresolved"},
             "result": {"outcome": "unresolved"}},
            {"id": "c2", "result": {"outcome": "defect_found", "status": "open"}},
        ]}
        with self.assertRaisesRegex(release_safety.GuardError, "active owner hold blocks"):
            release_safety.validate_holds(self.control, self.data, record)

    def test_mixed_correction_and_new_open_claim_needs_publish_to_override_hold(self):
        self.hold_root()
        hold = self.make_hold("discretionary", disposition="overridden_for_this_release")
        self.add_resolution(hold, "override_discretionary", "2026-11-23")
        record = {"public_id": "TA-TEST-001", "claims": [
            {"id": "c1", "publication_revision": {"to_status": "unresolved"},
             "result": {"outcome": "unresolved"}},
            {"id": "c2", "result": {"outcome": "defect_found", "status": "open"}},
        ]}
        with self.assertRaisesRegex(release_safety.GuardError, "case-specific owner publish instruction"):
            release_safety.validate_holds(self.control, self.data, record)

    def test_correction_suppression_requires_a_later_owner_instruction(self):
        self.hold_root()
        hold = self.make_hold("correction_suppression", disposition="correction_suppression")
        correction = {"public_id": "TA-TEST-001", "claims": [{"id": "c1", "publication_revision": {"to_status": "unresolved"},
                                                                   "result": {"outcome": "unresolved"}}]}
        self.data["claim_authorizations"]["c1"] = "standing_correction"
        with self.assertRaisesRegex(release_safety.GuardError, "later owner instruction"):
            release_safety.validate_holds(self.control, self.data, correction)
        self.add_resolution(hold, "authorize_correction", "2026-11-23")
        release_safety.validate_holds(self.control, self.data, correction)

    def hold_root(self):
        pub = self.control / "02_Cases" / "W-0001__synthetic" / "Publication"
        reviews = self.control / "04_Publication" / "Reviews"
        pub.mkdir(parents=True, exist_ok=True)
        reviews.mkdir(parents=True, exist_ok=True)
        (pub / "hold.md").write_text("Synthetic case publication review.\n", encoding="utf-8")
        (reviews / "review.md").write_text("Synthetic global review note.\n", encoding="utf-8")
        inventory = []
        for path in sorted([pub / "hold.md", reviews / "review.md"]):
            inventory.append({"path": path.relative_to(self.control).as_posix(),
                              "sha256": release_safety.sha256(path.read_bytes()), "disposition": "no_hold"})
        self.data["hold_review"] = {"checked_at": "2026-11-23T12:00:00+11:00", "inventory": inventory}

    def inventory_note(self, path, disposition="no_hold"):
        rel = path.relative_to(self.control).as_posix()
        item = {"path": rel, "sha256": release_safety.sha256(path.read_bytes()), "disposition": disposition}
        inventory = self.data["hold_review"]["inventory"]
        existing = next((entry for entry in inventory if entry["path"] == rel), None)
        if existing is None:
            inventory.append(item)
        else:
            existing.clear()
            existing.update(item)
        return next(entry for entry in inventory if entry["path"] == rel)

    def make_hold(self, category, disposition="active_hold"):
        path = self.control / "02_Cases" / "W-0001__synthetic" / "Publication" / "hold.md"
        action = "correction_suppression" if category == "correction_suppression" else "hold"
        value = {"actor": "owner", "action": action, "date": "2026-11-22", "work_ids": ["W-0001"],
                 "category": category, "reason": "Synthetic review hold.", "review_date": "2026-11-30"}
        path.write_text(marker_note(release_safety.OWNER_HOLD_MARKER, value), encoding="utf-8")
        item = self.inventory_note(path, disposition)
        item.update({"recorded_date": "2026-11-22"})
        if action == "hold":
            item["category"] = category
        return item

    def add_resolution(self, hold, action, date):
        path = self.control / "04_Publication" / "Reviews" / "review.md"
        value = {"actor": "owner", "action": action, "date": date, "work_ids": ["W-0001"],
                 "target_path": hold["path"], "target_sha256": hold["sha256"]}
        path.write_text(marker_note(release_safety.OWNER_HOLD_MARKER, value), encoding="utf-8")
        self.inventory_note(path)
        if action == "override_discretionary":
            hold["disposition"] = "overridden_for_this_release"
        elif action == "lift":
            hold["disposition"] = "lifted"
        hold.update({"resolution_path": path.relative_to(self.control).as_posix(), "resolution_date": date,
                     "resolution_work_ids": ["W-0001"]})

    def add_publish_instruction(self, record):
        path = self.control / "02_Cases" / "W-0001__synthetic" / "Publication" / "publish.md"
        path.parent.mkdir(parents=True, exist_ok=True)
        self.data.setdefault("hold_review", {"checked_at": "2026-11-23T12:00:00+11:00", "inventory": []})
        self.data.setdefault("record_sha256", "a" * 64)
        value = {"actor": "owner", "instruction": "publish", "date": "2026-11-23",
                 "public_id": record["public_id"], "version": record.get("version", self.record["version"]),
                 "case_ids": ["K-0001"], "record_sha256": self.data["record_sha256"]}
        path.write_text(marker_note(release_safety.OWNER_PUBLISH_MARKER, value), encoding="utf-8")
        rel = path.relative_to(self.control).as_posix()
        digest = release_safety.sha256(path.read_bytes())
        self.data["publish_instruction"] = {"date": "2026-11-23", "source_path": rel, "source_sha256": digest}
        self.inventory_note(path)

    def test_legacy_review_scope_only_covers_exact_unmarked_old_notes_for_new_works(self):
        self.hold_root()
        path = self.control / "04_Publication" / "Reviews" / "review.md"
        path.write_text("Historical hold discussion, unrelated to new works.\n", encoding="utf-8")
        item = self.inventory_note(path)
        dump(self.control / "04_Publication" / "legacy_review_scope.json",
             {"schema": 1, "existing_works_through": "W-0000", "notes": {item["path"]: item["sha256"]}})
        release_safety.validate_holds(self.control, self.data, self.record)
        self.assertFalse(release_safety.legacy_note_outside_new_work_scope(
            self.control, item, ["W-0000"]))
        path.write_text("New hold instruction.\n", encoding="utf-8")
        self.inventory_note(path)
        with self.assertRaisesRegex(release_safety.GuardError, "ambiguous legacy note"):
            release_safety.validate_holds(self.control, self.data, self.record)
        # Even a matching scope index cannot override an explicit active hold.
        hold = {"actor": "owner", "action": "hold", "date": "2026-11-22",
                "work_ids": ["W-0001"], "category": "legal",
                "reason": "Synthetic hold", "review_date": "2026-11-30"}
        path.write_text(marker_note(release_safety.OWNER_HOLD_MARKER, hold), encoding="utf-8")
        item = self.inventory_note(path)
        dump(self.control / "04_Publication" / "legacy_review_scope.json",
             {"schema": 1, "existing_works_through": "W-0000", "notes": {item["path"]: item["sha256"]}})
        with self.assertRaisesRegex(release_safety.GuardError, "owner note marker"):
            release_safety.validate_holds(self.control, self.data, self.record)

    def test_negated_text_cannot_be_used_as_owner_publish_authorization(self):
        self.data["claim_authorizations"]["c1"] = "case_publish"
        self.data["public_id"] = self.record["public_id"]
        self.add_publish_instruction(self.record)
        path = self.control / Path(self.data["publish_instruction"]["source_path"])
        path.write_text(path.read_text(encoding="utf-8") + "Owner note: do not publish.\n", encoding="utf-8")
        self.data["publish_instruction"]["source_sha256"] = release_safety.sha256(path.read_bytes())
        with self.assertRaisesRegex(release_safety.GuardError, "conflicting hold or negation"):
            release_safety.validate_owner_publish_instruction(
                self.control, self.data, self.record, release_safety.current_hold_notes(self.control, ["W-0001"]))

    def test_owner_publish_instruction_binds_exact_public_record_bytes(self):
        self.hold_root()
        self.data["record_sha256"] = "a" * 64
        self.add_publish_instruction(self.record)
        actual = release_safety.current_hold_notes(self.control, ["W-0001"])
        release_safety.validate_owner_publish_instruction(self.control, self.data, self.record, actual)
        self.data["record_sha256"] = "b" * 64
        with self.assertRaisesRegex(release_safety.GuardError, "exact record and cases"):
            release_safety.validate_owner_publish_instruction(self.control, self.data, self.record, actual)


class FormalCheckReleaseControlTests(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="as_formal_release_guard_"))
        self.site = self.tmp / "site"
        self.site.mkdir()
        base = "lean-verification/2026-12-05/"
        self.assets = {
            base + "FirstWave/LeanVerification.lean": b"theorem source : True := by trivial\n",
            base + "README.md": b"Reproduce the formal check.\n",
            base + "reproduce.ps1": b"Write-Output 'check'\n",
            base + "VerificationResults.json": b"{\"status\":\"passed\"}\n",
            base + "bundle.zip": b"fixture bundle",
            base + "FirstWave/lean-toolchain": b"leanprover/lean4:v4.36.0\n",
        }
        for rel, content in self.assets.items():
            path = self.site / "static" / Path(*PurePosixPath(rel).parts)
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(content)
        self.public_check = {
            "claim_id": "c1", "role": "counterexample", "label": "Source claim witness",
            "source": self.public_asset(base + "FirstWave/LeanVerification.lean"),
            "reproduction": [self.public_asset(path) for path in list(self.assets)[1:]],
        }
        self.record = {"primary_claim_id": "c1", "claims": [{"id": "c1", "result": {
                           "outcome": "defect_found", "status": "open"}}],
                       "formal_checks": [self.public_check]}
        self.control_check = self.private_check(self.public_check, "e-reproduction")
        self.data = {"canonical_claims": {"c1": {"id": "W-0001.C1"}},
                     "formal_checks": [self.control_check]}
        self.reproduction_event = {
            "event": "e-reproduction", "subject": "W-0001.C1", "dimension": "reproduction",
            "effective_at": "2026-12-05", "recorded_at": "2026-12-05T12:00:00+11:00",
            "value": {"result": "pass"},
            "evidence": ["sha256:" + self.public_check["source"]["sha256"],
                         "sha256:" + self.asset_hash("lean-verification/2026-12-05/VerificationResults.json")],
        }

    def tearDown(self):
        shutil.rmtree(self.tmp)

    def public_asset(self, rel):
        return {"path": rel, "sha256": release_safety.sha256(self.assets[rel])}

    def asset_hash(self, rel):
        return release_safety.sha256(self.assets[rel])

    def private_check(self, check, event_id):
        assets = [check["source"], *check["reproduction"]]
        return {"claim_id": check["claim_id"], "role": check["role"], "label": check["label"],
                "assets": [{"path": "static/" + item["path"], "sha256": item["sha256"]} for item in assets],
                "reproduction_event_id": event_id}

    def validate(self, events=None):
        release_safety.validate_formal_check_release_binding(
            self.site, self.data, self.record, events or [self.reproduction_event])

    def test_exact_assets_bytes_and_reproduction_event_are_bound(self):
        self.validate()

    def test_changed_static_asset_bytes_are_refused(self):
        path = self.site / "static" / Path(*PurePosixPath(self.public_check["source"]["path"]).parts)
        path.write_bytes(b"changed bytes")
        with self.assertRaisesRegex(release_safety.GuardError, "bytes differ"):
            self.validate()

    def test_incomplete_private_inventory_is_refused(self):
        self.data["formal_checks"][0]["assets"].pop()
        with self.assertRaisesRegex(release_safety.GuardError, "differs from the exact public assets"):
            self.validate()

    def test_counterexample_mapping_requires_an_open_or_confirmed_defect(self):
        self.record["claims"][0]["result"] = {"outcome": "no_defect_found", "status": "negative_audit"}
        with self.assertRaisesRegex(release_safety.GuardError, "Open or Confirmed defect claim"):
            self.validate()

    def test_stale_or_wrong_reproduction_event_is_refused(self):
        self.data["formal_checks"][0]["reproduction_event_id"] = "e-old"
        with self.assertRaisesRegex(release_safety.GuardError, "current passing canonical reproduction event"):
            self.validate()

    def test_reproduction_event_must_cite_source_hash(self):
        self.reproduction_event["evidence"] = []
        with self.assertRaisesRegex(release_safety.GuardError, "does not cite the exact Lean source hash"):
            self.validate()

    def test_reproduction_event_must_cite_machine_results_hash(self):
        self.reproduction_event["evidence"] = ["sha256:" + self.public_check["source"]["sha256"]]
        with self.assertRaisesRegex(release_safety.GuardError, "does not cite the linked machine-results JSON hash"):
            self.validate()

    def test_supplementary_theorem_binds_parent_event_without_claim_identity(self):
        check = dict(self.public_check, claim_id=None, role="supplementary_theorem", label="Separate theorem")
        self.record["formal_checks"] = [check]
        self.data["formal_checks"] = [self.private_check(check, "e-reproduction")]
        self.validate()

    def test_future_dated_bundle_directory_is_accepted(self):
        old = self.site / "static/lean-verification/2026-12-05"
        new = self.site / "static/lean-verification/2027-01-03"
        shutil.copytree(old, new)
        old_prefix = "lean-verification/2026-12-05/"
        new_prefix = "lean-verification/2027-01-03/"
        self.public_check["source"]["path"] = self.public_check["source"]["path"].replace(old_prefix, new_prefix)
        for asset in self.public_check["reproduction"]:
            asset["path"] = asset["path"].replace(old_prefix, new_prefix)
        self.data["formal_checks"] = [self.private_check(self.public_check, "e-reproduction")]
        self.validate()

    def test_records_without_formal_checks_keep_legacy_control_shape(self):
        release_safety.validate_formal_check_release_binding(None, {}, {"claims": []}, [])

    def test_formal_control_field_is_optional_and_has_a_narrow_shape(self):
        record = {"public_id": "TA-TEST-001", "version": "1.0"}
        data = {
            "control_schema": 1, "public_id": "TA-TEST-001", "record_version": "1.0",
            "record_sha256": "a" * 64, "case_ids": [], "registry_case_ids": [],
            "canonical_snapshot": {"records_json_sha256": "b" * 64, "event_files": [],
                                   "applied_receipt_id": "CS-TEST", "applied_receipt_sha256": "c" * 64},
            "canonical_claims": {}, "claim_authorizations": {}, "claim_reviews": {}, "release_checks": {},
            "hold_review": {"checked_at": "2026-12-05", "inventory": []},
        }
        release_safety.validate_release_control_shape(data, record)
        data["formal_checks"] = [self.control_check]
        release_safety.validate_release_control_shape(data, record)
        data["formal_checks"][0]["assets"][0]["path"] = "../outside.lean"
        with self.assertRaisesRegex(release_safety.GuardError, "private formal-check asset inventory is malformed"):
            release_safety.validate_release_control_shape(data, record)


class GitSafetyTests(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="as_git_guard_"))
        self.repo = self.tmp / "repo"
        self.remote = self.tmp / "remote.git"
        subprocess.run(["git", "init", "--bare", str(self.remote)], check=True, capture_output=True)
        subprocess.run(["git", "init", str(self.repo)], check=True, capture_output=True)
        self.git("config", "user.email", "guard-test@example.invalid")
        self.git("config", "user.name", "Guard Test")
        (self.repo / "README.md").write_text("base\n", encoding="utf-8")
        self.git("add", "README.md")
        self.git("commit", "-m", "base")
        self.git("branch", "-M", "main")
        self.git("remote", "add", "origin", str(self.remote))
        self.git("push", "-u", "origin", "main")
        subprocess.run(["git", "--git-dir", str(self.remote), "symbolic-ref", "HEAD", "refs/heads/main"],
                       check=True, capture_output=True)
        self.base = self.git("rev-parse", "HEAD")

    def tearDown(self):
        def clear_readonly(func, path, exc):
            os.chmod(path, stat.S_IWRITE | stat.S_IREAD)
            func(path)
        shutil.rmtree(self.tmp, onexc=clear_readonly)

    def git(self, *args):
        return subprocess.run(["git", *args], cwd=self.repo, text=True, capture_output=True, check=True).stdout.strip()

    def test_reproduction_code_has_a_versioned_hash_and_remains_immutable(self):
        code = b"print('reproduced')\n"
        note_path = "technical-notes/example-note/v1.0.pdf"
        code_path = "technical-notes/example-note/v1.0.py"
        rel = "content/published/files/" + code_path
        path = self.repo / rel
        path.parent.mkdir(parents=True)
        path.write_bytes(code)
        record = "content/published/records/TA-2026-001/v1.1.json"
        manifest = "content/published/releases/record__TA-2026-001__1.1.txt"
        note = {"path": note_path, "addendum": {"code": {
            "path": code_path, "sha256": release_safety.sha256(code)}}}
        dump(self.repo / record, {"technical_notes": [note]})
        changes = [("A", record), ("A", manifest), ("A", rel)]
        release_safety.check_public_change_set(self.repo, changes)
        with self.assertRaisesRegex(release_safety.GuardError, "paired new record"):
            release_safety.check_public_change_set(self.repo, [("A", rel)])
        with self.assertRaisesRegex(release_safety.GuardError, "immutable"):
            release_safety.check_public_change_set(self.repo, [("M", rel)])
        note["addendum"]["code"]["path"] = code_path.replace("v1.0", "v1.1")
        dump(self.repo / record, {"technical_notes": [note]})
        with self.assertRaisesRegex(release_safety.GuardError, "match its technical note"):
            release_safety.check_public_change_set(self.repo, changes)
        note["addendum"]["code"]["path"] = code_path
        dump(self.repo / record, {"technical_notes": [note]})
        path.write_bytes(b"changed")
        with self.assertRaisesRegex(release_safety.GuardError, "do not match the record hash"):
            release_safety.check_public_change_set(self.repo, changes)

    def test_stale_checkout_cannot_pass_pre_push(self):
        other = self.tmp / "other"
        subprocess.run(["git", "clone", str(self.remote), str(other)], check=True, capture_output=True)
        subprocess.run(["git", "config", "user.email", "guard-test@example.invalid"], cwd=other, check=True, capture_output=True)
        subprocess.run(["git", "config", "user.name", "Guard Test"], cwd=other, check=True, capture_output=True)
        (other / "README.md").write_text("advanced\n", encoding="utf-8")
        subprocess.run(["git", "add", "README.md"], cwd=other, check=True, capture_output=True)
        subprocess.run(["git", "commit", "-m", "advance remote"], cwd=other, check=True, capture_output=True)
        subprocess.run(["git", "push", "origin", "main"], cwd=other, check=True, capture_output=True)
        with self.assertRaisesRegex(release_safety.GuardError, "stale or divergent"):
            release_safety.pre_push(self.repo, "origin", "main", None, None)

    def test_pre_push_requires_verified_deployment_for_code_only_change(self):
        old_history_check = release_safety.check_public_history
        release_safety.check_public_history = lambda repo, head: None
        control = self.tmp / "control"
        deployment_dir = control / "05_Website" / "Deployment"
        deployment_dir.mkdir(parents=True)
        try:
            with self.assertRaisesRegex(release_safety.GuardError, "no machine-readable deployment record"):
                release_safety.pre_push(self.repo, "origin", "main", control, deployment_dir)
        finally:
            release_safety.check_public_history = old_history_check

    def test_pre_push_runs_a_fresh_live_audit_for_code_only_changes(self):
        old_history_check = release_safety.check_public_history
        release_safety.check_public_history = lambda repo, head: None
        control = self.tmp / "control"
        deployment_dir = control / "05_Website" / "Deployment"
        deployment_dir.mkdir(parents=True)
        marker = deployment_marker(deployment_dir, self.base)
        (deployment_dir / "deployment.md").write_text(
            marker_note(release_safety.DEPLOYMENT_MARKER, marker), encoding="utf-8")
        audit_script = deployment_dir / "live_site_audit.py"
        audit_args = deployment_dir / "audit-args.txt"
        audit_script.write_text(
            "from pathlib import Path\n"
            "import sys\n"
            f"Path({str(audit_args)!r}).write_text(' '.join(sys.argv[1:]), encoding='utf-8')\n"
            "print('RESULT: PASS')\n", encoding="utf-8")
        try:
            self.assertEqual(release_safety.pre_push(self.repo, "origin", "main", control, deployment_dir), self.base)
            self.assertEqual(audit_args.read_text(encoding="utf-8").split()[:2], ["--baseline", "--source-root"])
            self.assertEqual(Path(audit_args.read_text(encoding="utf-8").split()[2]), self.repo)
            audit_args.unlink()
            audit_script.write_text("print('RESULT: FAIL')\n", encoding="utf-8")
            with self.assertRaisesRegex(release_safety.GuardError, "on-demand live-site audit did not return"):
                release_safety.pre_push(self.repo, "origin", "main", control, deployment_dir)
        finally:
            release_safety.check_public_history = old_history_check

    def test_existing_public_json_and_manifest_cannot_be_rewritten_together(self):
        json_path = self.repo / "content/published/records/TA-TEST-001/v1.0.json"
        json_path.parent.mkdir(parents=True)
        json_path.write_text("{}\n", encoding="utf-8")
        manifest = self.repo / "content/published/releases/record__TA-TEST-001__1.0.txt"
        manifest.parent.mkdir(parents=True)
        manifest.write_text("old\n", encoding="utf-8")
        self.git("add", "content")
        self.git("commit", "-m", "public base")
        base = self.git("rev-parse", "HEAD")
        json_path.write_text("{\"changed\": true}\n", encoding="utf-8")
        manifest.write_text("new manifest\n", encoding="utf-8")
        self.git("add", "content")
        self.git("commit", "-m", "attempt rewrite")
        with self.assertRaisesRegex(release_safety.GuardError, "public path is immutable"):
            release_safety.check_append_only(self.repo, base)

    def test_unrecognized_public_path_is_refused(self):
        path = self.repo / "content/published/records/TA-TEST-001/private-note.txt"
        path.parent.mkdir(parents=True)
        path.write_text("synthetic", encoding="utf-8")
        self.git("add", "content")
        self.git("commit", "-m", "unrecognized public path")
        with self.assertRaisesRegex(release_safety.GuardError, "unrecognized path under content/published"):
            release_safety.check_append_only(self.repo, self.base)

    def test_published_channel_operational_readme_is_not_a_release_artifact(self):
        path = self.repo / "content/published/README.txt"
        path.parent.mkdir(parents=True)
        path.write_text("Operational instructions only; not copied by the site builder.\n", encoding="utf-8")
        self.git("add", "content")
        self.git("commit", "-m", "add operational readme for synthetic test")
        base = self.git("rev-parse", "HEAD")
        path.write_text("Updated operational instructions.\n", encoding="utf-8")
        self.git("add", "content")
        self.git("commit", "-m", "update operational readme")
        changes = release_safety.check_append_only(self.repo, base)
        self.assertEqual(changes, ["content/published/README.txt"])

    def test_public_version_must_advance_latest_published_version(self):
        path = self.repo / "content/published/records/TA-TEST-001/v2.0.json"
        path.parent.mkdir(parents=True)
        path.write_text("{}\n", encoding="utf-8")
        self.git("add", "content")
        self.git("commit", "-m", "published version two")
        base = self.git("rev-parse", "HEAD")
        with self.assertRaisesRegex(release_safety.GuardError, "must advance the latest published version"):
            release_safety.validate_version_monotonicity(self.repo, base, [("TA-TEST-001", "1.9")])
        release_safety.validate_version_monotonicity(self.repo, base, [("TA-TEST-001", "2.1")])

    def test_duplicate_versions_in_one_publication_batch_are_blocked(self):
        with self.assertRaisesRegex(release_safety.GuardError, "repeats a version"):
            release_safety.validate_version_monotonicity(
                self.repo, self.base, [("TA-TEST-001", "1.0"), ("TA-TEST-001", "1.0")])

    def test_statistics_snapshot_addition_fails_closed(self):
        path = self.repo / "content/published/snapshots/2026-11.json"
        path.parent.mkdir(parents=True)
        path.write_text("{}\n", encoding="utf-8")
        self.git("add", "content")
        self.git("commit", "-m", "unsupported snapshot release")
        with self.assertRaisesRegex(release_safety.GuardError, "statistics snapshots are fail-closed"):
            release_safety.check_append_only(self.repo, self.base)

    def test_history_guard_catches_failed_rewrite_after_harmless_followup(self):
        public = self.repo / "content/published/records/TA-TEST-001/v1.0.json"
        manifest = self.repo / "content/published/releases/record__TA-TEST-001__1.0.txt"
        public.parent.mkdir(parents=True)
        manifest.parent.mkdir(parents=True)
        data = b'{"public_id":"TA-TEST-001","version":"1.0"}\n'
        public.write_bytes(data)
        manifest.write_text("\n".join(["as-stated-release v1", "kind: record", "id: TA-TEST-001",
                                         "version: 1.0", f"sha256: {release_safety.sha256(data)}"]) + "\n",
                            encoding="utf-8")
        self.git("add", "content")
        self.git("commit", "-m", "public release")
        public.write_bytes(b'{"public_id":"TA-TEST-001","version":"1.0","rewritten":true}\n')
        manifest.write_text("rewritten\n", encoding="utf-8")
        self.git("add", "content")
        self.git("commit", "-m", "bad rewrite that fails CI")
        (self.repo / "README.md").write_text("harmless follow-up\n", encoding="utf-8")
        self.git("add", "README.md")
        self.git("commit", "-m", "harmless follow-up")
        with self.assertRaisesRegex(release_safety.GuardError, "public path is immutable"):
            release_safety.check_public_history(self.repo, self.git("rev-parse", "HEAD"), self.base)

    def test_correction_requires_exact_prior_version_in_verified_deployment(self):
        public_id, version = "TA-TEST-001", "1.0"
        prior = {"public_id": public_id, "version": version, "schema": 2, "work": {"doi": "10.0000/test"},
                 "claims": [{"id": "c1", "result": {"outcome": "defect_found", "status": "open"}}]}
        prior_path = self.repo / "content/published/records" / public_id / "v1.0.json"
        dump(prior_path, prior)
        prior_bytes = prior_path.read_bytes()
        manifest = self.repo / "content/published/releases" / f"record__{public_id}__{version}.txt"
        manifest.parent.mkdir(parents=True, exist_ok=True)
        manifest.write_text("\n".join(["as-stated-release v1", "kind: record", f"id: {public_id}",
                                         f"version: {version}", f"sha256: {release_safety.sha256(prior_bytes)}"]) + "\n",
                            encoding="utf-8")
        self.git("add", "content")
        self.git("commit", "-m", "verified public baseline")
        baseline = self.git("rev-parse", "HEAD")
        current = {"public_id": public_id, "version": "1.1", "work": prior["work"],
                   "claims": [{"id": "c1", "publication_revision": {"from_version": "1.0", "from_status": "open",
                                                                       "to_status": "unresolved",
                                                                       "prior_sha256": release_safety.sha256(prior_bytes)},
                               "result": {"outcome": "unresolved"}}]}
        release_safety.validate_correction_bases(self.repo, baseline, {"source_commit": baseline}, current)

    def test_corrective_version_with_unchanged_prior_claims_uses_correction_hold_exception(self):
        public_id, version = "TA-TEST-001", "1.0"
        work = {"doi": "10.0000/test"}
        prior = {"public_id": public_id, "version": version, "schema": 2, "work": work,
                 "kind": "defect", "headline": "The paper contains the stated defect.",
                 "outreach": {"status": "not_contacted"},
                 "history": [{"version": "1.0", "change": "Initial release."}],
                 "versions": [{"version": "1.0", "change": "Initial release."}],
                 "changelog": [{"version": "1.0", "change": "Initial release."}],
                 "claims": [{"id": "c1", "result": {"outcome": "defect_found", "status": "open"}},
                            {"id": "c2", "statement": "Lemma B as originally published.",
                             "result": {"outcome": "defect_found", "status": "open"}}]}
        prior_path = self.repo / "content/published/records" / public_id / "v1.0.json"
        dump(prior_path, prior)
        prior_bytes = prior_path.read_bytes()
        manifest = self.repo / "content/published/releases" / f"record__{public_id}__{version}.txt"
        manifest.parent.mkdir(parents=True, exist_ok=True)
        manifest.write_text("\n".join(["as-stated-release v1", "kind: record", f"id: {public_id}",
                                         f"version: {version}", f"sha256: {release_safety.sha256(prior_bytes)}"]) + "\n",
                            encoding="utf-8")
        self.git("add", "content")
        self.git("commit", "-m", "verified public baseline")
        baseline = self.git("rev-parse", "HEAD")
        current = {"public_id": public_id, "version": "1.1", "schema": 3, "work": work,
                   "kind": "status_correction", "headline": "The former defect finding is now unresolved.",
                   "outreach": {"status": "not_contacted"},
                   "history": prior["history"] + [{"version": "1.1", "change": "Corrected status."}],
                   "versions": prior["versions"] + [{"version": "1.1", "change": "Corrected status."}],
                   "changelog": prior["changelog"] + [{"version": "1.1", "revision_type": "superseding_evidence",
                                                       "change": "Corrected status."}],
                   "claims": [{"id": "c1", "publication_revision": {"from_version": "1.0", "from_status": "open",
                                                                           "to_status": "unresolved",
                                                                           "prior_sha256": release_safety.sha256(prior_bytes)},
                               "result": {"outcome": "unresolved"}},
                              prior["claims"][1]]}
        prior_claim_ids = release_safety.validate_correction_bases(
            self.repo, baseline, {"source_commit": baseline}, current)
        self.assertEqual(prior_claim_ids, {"c1", "c2"})
        materially_changed = json.loads(json.dumps(current))
        materially_changed["claims"][1]["statement"] = "Lemma B with a materially narrower condition."
        with self.assertRaisesRegex(release_safety.GuardError, "changed scientific content without publication_revision"):
            release_safety.validate_correction_bases(
                self.repo, baseline, {"source_commit": baseline}, materially_changed)
        with_updated_author_position = json.loads(json.dumps(current))
        with_updated_author_position["claims"][1]["author_response"] = {"position": "disagrees"}
        self.assertEqual(release_safety.validate_correction_bases(
            self.repo, baseline, {"source_commit": baseline}, with_updated_author_position), {"c1", "c2"})

        control = self.tmp / "control"
        hold_path = control / "02_Cases" / "W-0001" / "Publication" / "hold.md"
        hold = {"actor": "owner", "action": "hold", "date": "2026-11-22", "work_ids": ["W-0001"],
                "category": "privacy", "reason": "Synthetic general hold.", "review_date": "2026-11-30"}
        hold_path.parent.mkdir(parents=True)
        hold_path.write_text(marker_note(release_safety.OWNER_HOLD_MARKER, hold), encoding="utf-8")
        inventory = [{"path": hold_path.relative_to(control).as_posix(),
                      "sha256": release_safety.sha256(hold_path.read_bytes()), "disposition": "active_hold",
                      "category": "privacy", "recorded_date": "2026-11-22"}]
        release_control = {"case_ids": ["W-0001"],
                           "hold_review": {"checked_at": "2026-11-23T12:00:00+11:00", "inventory": inventory}}
        held_data = {"record_sha256": "a" * 64,
                     "held_correction_review": {"review_complete": True, "record_sha256": "a" * 64,
                                                "necessary_fields": ["headline", "kind"],
                                                "rationale": "The prior public headline and derived record kind do not state the corrected unresolved status."}}
        current_claim_ids = {claim["id"] for claim in current["claims"]}
        self.assertTrue(release_safety.validate_holds(
            control, release_control, current, current_claim_ids - prior_claim_ids))
        release_safety.validate_held_correction_projection(self.repo, {"source_commit": baseline}, current, held_data)
        for field, value in (("author_response", {"position": "disagrees"}),
                             ("evidence", ["synthetic-new-evidence"]),
                             ("vor_check", {"result": "complete"})):
            changed = json.loads(json.dumps(current))
            changed["claims"][1][field] = value
            with self.assertRaisesRegex(release_safety.GuardError, "active owner hold blocks a bundled"):
                release_safety.validate_held_correction_projection(
                    self.repo, {"source_commit": baseline}, changed, held_data)
        changed_outreach = json.loads(json.dumps(current))
        changed_outreach["outreach"] = {"status": "awaiting_substantive_response"}
        with self.assertRaisesRegex(release_safety.GuardError, "active owner hold blocks a bundled outreach"):
            release_safety.validate_held_correction_projection(
                self.repo, {"source_commit": baseline}, changed_outreach, held_data)
        factual_correction = json.loads(json.dumps(current))
        self.assertIsNone(release_safety.validate_held_correction_projection(
            self.repo, {"source_commit": baseline}, factual_correction, held_data))
        changed_history = json.loads(json.dumps(current))
        changed_history["changelog"][0]["change"] = "Rewritten prior history."
        with self.assertRaisesRegex(release_safety.GuardError, "edits to the prior public changelog"):
            release_safety.validate_held_correction_projection(
                self.repo, {"source_commit": baseline}, changed_history, held_data)
        changed_headline = json.loads(json.dumps(current))
        changed_headline["headline"] = "A broader new public claim."
        with self.assertRaisesRegex(release_safety.GuardError, "updated headline under an active hold"):
            release_safety.validate_held_correction_projection(
                self.repo, {"source_commit": baseline}, changed_headline, held_data)
        changed_correction_note = json.loads(json.dumps(current))
        changed_correction_note["correction"] = {"note": "Unreviewed source text."}
        with self.assertRaisesRegex(release_safety.GuardError, "fixed public wording"):
            release_safety.validate_held_correction_projection(
                self.repo, {"source_commit": baseline}, changed_correction_note, held_data)

    def test_correction_bases_allow_retiring_context_only_when_its_anchor_turns_nonpositive(self):
        public_id = "TA-TEST-001"
        work = {"doi": "10.0000/test"}
        prior = {"public_id": public_id, "version": "1.0", "schema": 3, "work": work,
                 "claims": [{"id": "c1", "result": {"outcome": "defect_found", "status": "open"}},
                            {"id": "c2", "role": "secondary", "unresolved_context": {"anchor_claim_id": "c1"},
                             "result": {"outcome": "unresolved"}}]}
        prior_path = self.repo / "content/published/records" / public_id / "v1.0.json"
        dump(prior_path, prior)
        prior_bytes = prior_path.read_bytes()
        manifest = self.repo / "content/published/releases" / f"record__{public_id}__1.0.txt"
        manifest.parent.mkdir(parents=True, exist_ok=True)
        manifest.write_text("\n".join(["as-stated-release v1", "kind: record", f"id: {public_id}",
                                         "version: 1.0", f"sha256: {release_safety.sha256(prior_bytes)}"]) + "\n",
                            encoding="utf-8")
        self.git("add", "content")
        self.git("commit", "-m", "verified baseline with contextual claim")
        deployed = self.git("rev-parse", "HEAD")
        current = {"public_id": public_id, "version": "1.1", "schema": 3, "work": work,
                   "claims": [{"id": "c1", "publication_revision": {
                       "from_version": "1.0", "from_status": "open", "to_status": "unresolved",
                       "prior_sha256": release_safety.sha256(prior_bytes)},
                       "result": {"outcome": "unresolved"}}]}
        result = release_safety.validate_correction_bases(
            self.repo, deployed, {"source_commit": deployed}, current)
        self.assertEqual(result, {"c1", "c2"})
        still_positive = json.loads(json.dumps(current))
        still_positive["claims"][0]["publication_revision"]["to_status"] = "open"
        still_positive["claims"][0]["result"] = {"outcome": "defect_found", "status": "open"}
        with self.assertRaisesRegex(release_safety.GuardError, "cannot remove a previously public claim"):
            release_safety.validate_correction_bases(
                self.repo, deployed, {"source_commit": deployed}, still_positive)

    def test_corrected_claim_can_carry_forward_after_a_later_correction(self):
        public_id = "TA-TEST-001"
        work = {"doi": "10.0000/test"}
        prior = {"public_id": public_id, "version": "1.0", "schema": 2, "work": work,
                 "claims": [{"id": "c1", "statement": "Claim A.",
                             "result": {"outcome": "defect_found", "status": "open"}},
                            {"id": "c2", "statement": "Claim B.",
                             "result": {"outcome": "defect_found", "status": "open"}}]}

        def add_public_version(record):
            path = self.repo / "content/published/records" / public_id / f"v{record['version']}.json"
            dump(path, record)
            raw = path.read_bytes()
            manifest = self.repo / "content/published/releases" / f"record__{public_id}__{record['version']}.txt"
            manifest.parent.mkdir(parents=True, exist_ok=True)
            manifest.write_text("\n".join(["as-stated-release v1", "kind: record", f"id: {public_id}",
                                             f"version: {record['version']}",
                                             f"sha256: {release_safety.sha256(raw)}"]) + "\n", encoding="utf-8")
            self.git("add", "content")
            self.git("commit", "-m", f"public version {record['version']}")
            return raw

        prior_bytes = add_public_version(prior)
        first_correction = {"public_id": public_id, "version": "1.1", "schema": 3, "work": work,
                            "claims": [{"id": "c1", "statement": "Claim A.",
                                        "publication_revision": {"from_version": "1.0", "from_status": "open",
                                                                 "to_status": "unresolved",
                                                                 "prior_sha256": release_safety.sha256(prior_bytes)},
                                        "result": {"outcome": "unresolved"}},
                                       prior["claims"][1]]}
        first_correction_bytes = add_public_version(first_correction)
        baseline = self.git("rev-parse", "HEAD")
        second_correction = {"public_id": public_id, "version": "1.2", "schema": 3, "work": work,
                             "claims": [
                                 {"id": "c1", "statement": "Claim A.",
                                  "status_provenance": {"status": "unresolved", "revision_version": "1.1"},
                                  "result": {"outcome": "unresolved"}},
                                 {"id": "c2", "statement": "Claim B.",
                                  "publication_revision": {"from_version": "1.1", "from_status": "open",
                                                           "to_status": "unresolved",
                                                           "prior_sha256": release_safety.sha256(first_correction_bytes)},
                                  "result": {"outcome": "unresolved"}},
                             ]}
        self.assertEqual(release_safety.validate_correction_bases(
            self.repo, baseline, {"source_commit": baseline}, second_correction), {"c1", "c2"})

    def test_correction_prior_only_in_base_but_not_live_deployment_is_blocked(self):
        deployed = self.base
        public_id = "TA-TEST-001"
        prior = {"public_id": public_id, "version": "1.0", "schema": 2, "work": {"doi": "10.0000/test"},
                 "claims": [{"id": "c1", "result": {"outcome": "defect_found", "status": "open"}}]}
        prior_path = self.repo / "content/published/records" / public_id / "v1.0.json"
        dump(prior_path, prior)
        prior_bytes = prior_path.read_bytes()
        manifest = self.repo / "content/published/releases" / f"record__{public_id}__1.0.txt"
        manifest.parent.mkdir(parents=True, exist_ok=True)
        manifest.write_text("\n".join(["as-stated-release v1", "kind: record", f"id: {public_id}",
                                         "version: 1.0", f"sha256: {release_safety.sha256(prior_bytes)}"]) + "\n",
                            encoding="utf-8")
        self.git("add", "content")
        self.git("commit", "-m", "not yet deployed public version")
        base = self.git("rev-parse", "HEAD")
        current = {"public_id": public_id, "version": "1.1", "work": prior["work"],
                   "claims": [{"id": "c1", "publication_revision": {"from_version": "1.0", "from_status": "open",
                                                                       "to_status": "unresolved",
                                                                       "prior_sha256": release_safety.sha256(prior_bytes)},
                               "result": {"outcome": "unresolved"}}]}
        with self.assertRaisesRegex(release_safety.GuardError, "latest public version in the verified live deployment"):
            release_safety.validate_correction_bases(self.repo, base, {"source_commit": deployed}, current)


class ScholarlyReportReleaseTests(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="as_scholarly_guard_"))
        self.repo = self.tmp / "repo"
        self.repo.mkdir()
        self.report_id = "synthetic-report"
        self.edition = "1.0"
        self.case_id = "TA-2026-999"
        self.case_version = "1.0"
        self.note_path = "technical-notes/synthetic-note/v1.0.pdf"
        self.pdf = b"%PDF-1.4\nSynthetic note bytes for a release-guard test.\n"
        self.pdf_path = self.repo / "content/published/files" / self.note_path
        self.pdf_path.parent.mkdir(parents=True, exist_ok=True)
        self.pdf_path.write_bytes(self.pdf)
        record = {"public_id": self.case_id, "version": self.case_version, "status": "published",
                  "technical_notes": [{"version": self.edition, "path": self.note_path,
                                       "sha256": release_safety.sha256(self.pdf), "creator": "As Stated"}]}
        dump(self.repo / "content/published/records" / self.case_id / "v1.0.json", record)
        self.report = {"schema": 1, "case_id": self.case_id, "case_version": self.case_version,
                       "note_path": self.note_path, "title": "Synthetic scholarly report",
                       "abstract": "This synthetic report abstract contains enough words to describe its scope and support a focused release guard check."}
        self.report_rel = f"content/published/scholarly_reports/{self.report_id}/v{self.edition}.json"
        self.manifest_rel = f"content/published/releases/scholarly_report__{self.report_id}__{self.edition}.txt"
        self.write_report()
        self.control = self.tmp / "control"
        self.review_rel = (f"04_Publication/Release_Records/2026-12-02__SCHOLARLY_REPORT__"
                           f"{self.report_id}__v{self.edition}__REVIEW.md")

    def tearDown(self):
        shutil.rmtree(self.tmp)

    def write_report(self):
        report_path = self.repo / self.report_rel
        dump(report_path, self.report)
        manifest = build.release_statement("scholarly_report", self.report_id, self.edition,
                                           release_safety.sha256(report_path.read_bytes()))
        (self.repo / self.manifest_rel).parent.mkdir(parents=True, exist_ok=True)
        (self.repo / self.manifest_rel).write_bytes(manifest)

    def changes(self):
        return [("A", self.report_rel), ("A", self.manifest_rel)]

    def write_private_review(self):
        report_bytes = (self.repo / self.report_rel).read_bytes()
        manifest_bytes = (self.repo / self.manifest_rel).read_bytes()
        case_rel = f"content/published/records/{self.case_id}/v{self.case_version}.json"
        case_bytes = (self.repo / case_rel).read_bytes()
        review = {
            "control_schema": 1,
            "report_id": self.report_id,
            "edition": self.edition,
            "metadata_sha256": release_safety.sha256(report_bytes),
            "manifest_sha256": release_safety.sha256(manifest_bytes),
            "case_id": self.case_id,
            "case_version": self.case_version,
            "case_sha256": release_safety.sha256(case_bytes),
            "note_path": self.note_path,
            "note_sha256": release_safety.sha256(self.pdf),
            "review_status": "pass",
            "reviewed_at": "2026-12-02",
            "reviewer": "synthetic reviewer",
            "review_effort": "medium",
        }
        path = self.control / self.review_rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(marker_note(release_safety.SCHOLARLY_REPORT_REVIEW_MARKER, review), encoding="utf-8")
        return review

    def test_report_can_publish_against_an_existing_case_and_note(self):
        accepted = release_safety.check_public_change_set(self.repo, self.changes())
        self.assertEqual(set(accepted), {self.report_rel, self.manifest_rel})


    def _as_v2(self, access):
        report = {"schema": 2, "case_id": self.case_id, "case_version": self.case_version,
                  "note_path": self.note_path, "title": "Synthetic scholarly report",
                  "disposition": "report", "authors": ["As Stated"],
                  "author_basis": "release_author_attribution", "access": access,
                  "printed_edition": "1.0", "issued_on": "2026-12-02",
                  "public_release_date": "2026-12-02", "pdf_sha256": release_safety.sha256(self.pdf)}
        if access == "author_abstract":
            report.update({"abstract_basis": "verbatim_pdf",
                           "abstract": "This synthetic author abstract contains enough words to validate the schema and the report access route."})
        elif access == "full_text_html":
            fragment = "<article><p>Complete synthetic report text.</p></article>"
            report.update({"full_text_html": fragment,
                           "full_text_sha256": release_safety.sha256(fragment.encode("utf-8"))})
        self.report = report
        self.write_report()

    def test_schema_v2_accepts_each_supported_access_route(self):
        for access in ("author_abstract", "full_text_pdf", "full_text_html"):
            with self.subTest(access=access):
                self._as_v2(access)
                accepted = release_safety.check_public_change_set(self.repo, self.changes())
                self.assertEqual(set(accepted), {self.report_rel, self.manifest_rel})

    def test_schema_v2_rejects_stale_hash_missing_access_and_forbidden_abstract(self):
        self._as_v2("full_text_html")
        self.report["full_text_sha256"] = "0" * 64
        self.write_report()
        with self.assertRaisesRegex(release_safety.GuardError, "full-text HTML is missing, stale or active"):
            release_safety.check_public_change_set(self.repo, self.changes())
        self._as_v2("full_text_pdf")
        self.report.pop("access")
        self.write_report()
        with self.assertRaisesRegex(release_safety.GuardError, "unknown or missing fields"):
            release_safety.check_public_change_set(self.repo, self.changes())
        self._as_v2("full_text_pdf")
        self.report["abstract"] = "This abstract must not be present on a direct PDF route."
        self.write_report()
        with self.assertRaisesRegex(release_safety.GuardError, "non-abstract route cannot claim an abstract"):
            release_safety.check_public_change_set(self.repo, self.changes())

    def test_report_pdf_hash_must_match_the_bound_case_version(self):
        self.pdf_path.write_bytes(self.pdf + b"changed")
        with self.assertRaisesRegex(release_safety.GuardError, "does not match the exact note hash"):
            release_safety.check_public_change_set(self.repo, self.changes())

    def test_report_manifest_must_bind_exact_metadata_bytes(self):
        (self.repo / self.manifest_rel).write_text("incorrect manifest\n", encoding="utf-8")
        with self.assertRaisesRegex(release_safety.GuardError, "does not match its immutable metadata bytes"):
            release_safety.check_public_change_set(self.repo, self.changes())

    def test_unrecognized_metadata_fields_are_rejected(self):
        self.report["private_path"] = "not-public"
        self.write_report()
        with self.assertRaisesRegex(release_safety.GuardError, "unknown, missing or oversized fields"):
            release_safety.check_public_change_set(self.repo, self.changes())

    def test_new_report_requires_a_private_hash_bound_review(self):
        with self.assertRaisesRegex(release_safety.GuardError, "expected one private scholarly-report review"):
            release_safety.validate_new_scholarly_report(self.repo, self.control, self.report_id, self.edition)
        self.write_private_review()
        found = release_safety.validate_new_scholarly_report(
            self.repo, self.control, self.report_id, self.edition)
        self.assertEqual(found, self.review_rel)

    def test_additive_rendition_requires_exact_manifest_companion_pdf_and_review_hashes(self):
        html = '<div class="report-fulltext-rendered"><p>Complete report text and references.</p></div>'
        rendition_rel = f"content/published/scholarly_report_renditions/{self.report_id}/v{self.edition}.json"
        manifest_rel = f"content/published/releases/scholarly_report_rendition__{self.report_id}__{self.edition}.txt"
        companion_path = self.repo / self.report_rel
        companion_bytes = companion_path.read_bytes()
        rendition = {"schema": 1, "companion_sha256": release_safety.sha256(companion_bytes),
                     "pdf_sha256": release_safety.sha256(self.pdf), "full_text_html": html,
                     "full_text_sha256": release_safety.sha256(html.encode("utf-8"))}
        rendition_path = self.repo / rendition_rel
        dump(rendition_path, rendition)
        manifest_path = self.repo / manifest_rel
        manifest_path.parent.mkdir(parents=True, exist_ok=True)
        manifest_path.write_bytes(build.release_statement("scholarly_report_rendition", self.report_id,
                                                           self.edition, release_safety.sha256(rendition_path.read_bytes())))
        with self.assertRaisesRegex(release_safety.GuardError, "release manifests must be added together"):
            release_safety.check_public_change_set(self.repo, [("A", rendition_rel)])
        accepted = release_safety.check_public_change_set(self.repo, [("A", rendition_rel), ("A", manifest_rel)])
        self.assertEqual(set(accepted), {rendition_rel, manifest_rel})
        with self.assertRaisesRegex(release_safety.GuardError, "expected one private hash-bound scholarly-report rendition review"):
            release_safety.validate_new_scholarly_report_rendition(self.repo, self.control,
                                                                   self.report_id, self.edition)
        rendition_bytes = rendition_path.read_bytes()
        review = {"control_schema": 1, "report_id": self.report_id, "edition": self.edition,
                  "rendition_sha256": release_safety.sha256(rendition_bytes),
                  "manifest_sha256": release_safety.sha256(manifest_path.read_bytes()),
                  "companion_sha256": release_safety.sha256(companion_bytes),
                  "pdf_sha256": release_safety.sha256(self.pdf),
                  "full_text_sha256": rendition["full_text_sha256"], "review_status": "pass",
                  "reviewed_at": "2026-12-02", "reviewer": "synthetic reviewer", "review_effort": "medium"}
        review_rel = (f"04_Publication/Release_Records/2026-12-02__SCHOLARLY_REPORT_RENDITION__"
                      f"{self.report_id}__v{self.edition}__REVIEW.md")
        unrelated = self.control / "04_Publication/Release_Records/Historical/old-note.md"
        unrelated.parent.mkdir(parents=True, exist_ok=True)
        unrelated.write_text("Unrelated archival note.\n", encoding="utf-8")
        review_path = self.control / review_rel
        review_path.parent.mkdir(parents=True, exist_ok=True)
        review_path.write_text(marker_note(release_safety.SCHOLARLY_REPORT_RENDITION_REVIEW_MARKER, review),
                               encoding="utf-8")
        self.assertEqual(release_safety.validate_new_scholarly_report_rendition(
            self.repo, self.control, self.report_id, self.edition), review_rel)
        review["full_text_sha256"] = "0" * 64
        review_path.write_text(marker_note(release_safety.SCHOLARLY_REPORT_RENDITION_REVIEW_MARKER, review),
                               encoding="utf-8")
        with self.assertRaisesRegex(release_safety.GuardError, "does not bind exact artifact hashes"):
            release_safety.validate_new_scholarly_report_rendition(self.repo, self.control,
                                                                   self.report_id, self.edition)

    def test_additive_rendition_rejects_companion_with_inline_full_text_before_review_lookup(self):
        self._as_v2("full_text_html")
        rendition_rel = f"content/published/scholarly_report_renditions/{self.report_id}/v{self.edition}.json"
        manifest_rel = f"content/published/releases/scholarly_report_rendition__{self.report_id}__{self.edition}.txt"
        companion_bytes = (self.repo / self.report_rel).read_bytes()
        html = '<div class="report-fulltext-rendered"><p>Competing body.</p></div>'
        rendition = {"schema": 1, "companion_sha256": release_safety.sha256(companion_bytes),
                     "pdf_sha256": release_safety.sha256(self.pdf), "full_text_html": html,
                     "full_text_sha256": release_safety.sha256(html.encode("utf-8"))}
        rendition_path = self.repo / rendition_rel
        dump(rendition_path, rendition)
        manifest_path = self.repo / manifest_rel
        manifest_path.parent.mkdir(parents=True, exist_ok=True)
        manifest_path.write_bytes(build.release_statement("scholarly_report_rendition", self.report_id,
                                                           self.edition, release_safety.sha256(rendition_path.read_bytes())))
        with self.assertRaisesRegex(release_safety.GuardError, "already contains inline full text"):
            release_safety.check_public_change_set(self.repo, [("A", rendition_rel), ("A", manifest_rel)])
        with self.assertRaisesRegex(release_safety.GuardError, "already contains inline full text"):
            release_safety.validate_new_scholarly_report_rendition(self.repo, self.control,
                                                                   self.report_id, self.edition)

    def test_private_review_is_bound_to_exact_report_source_bytes(self):
        review = self.write_private_review()
        review["metadata_sha256"] = "0" * 64
        path = self.control / self.review_rel
        path.write_text(marker_note(release_safety.SCHOLARLY_REPORT_REVIEW_MARKER, review), encoding="utf-8")
        with self.assertRaisesRegex(release_safety.GuardError, "does not bind the exact metadata"):
            release_safety.validate_new_scholarly_report(self.repo, self.control, self.report_id, self.edition)

    def test_private_review_addendum_uses_existing_release_record_freshness_inventory(self):
        self.write_private_review()
        release_safety.validate_release_control_freshness(
            self.control, {"release_records_inventory": []}, [], None, [self.review_rel])
        with self.assertRaisesRegex(release_safety.GuardError, "changes do not match"):
            release_safety.validate_release_control_freshness(
                self.control, {"release_records_inventory": []}, [])

    def test_later_edition_requires_the_prior_immutable_report_edition(self):
        new_edition = "1.1"
        new_note_path = "technical-notes/synthetic-note/v1.1.pdf"
        new_pdf = b"%PDF-1.4\nSynthetic revised note bytes.\n"
        pdf_path = self.repo / "content/published/files" / new_note_path
        pdf_path.parent.mkdir(parents=True, exist_ok=True)
        pdf_path.write_bytes(new_pdf)
        record = {"public_id": self.case_id, "version": "1.1", "status": "published",
                  "technical_notes": [{"version": new_edition, "path": new_note_path,
                                       "sha256": release_safety.sha256(new_pdf)}]}
        dump(self.repo / "content/published/records" / self.case_id / "v1.1.json", record)
        self.report.update({"case_version": "1.1", "note_path": new_note_path,
                            "supersedes_report_edition": "1.0", "title": "Synthetic scholarly report, revised"})
        self.edition = new_edition
        self.report_rel = f"content/published/scholarly_reports/{self.report_id}/v{new_edition}.json"
        self.manifest_rel = f"content/published/releases/scholarly_report__{self.report_id}__{new_edition}.txt"
        self.write_report()
        accepted = release_safety.check_public_change_set(self.repo, self.changes())
        self.assertEqual(set(accepted), {self.report_rel, self.manifest_rel})


LIVE_AUDIT_SCRIPT = Path(r"C:\Users\serge\Dropbox\research (selective sync conflict)\As Stated\05_Website\Deployment\live_site_audit.py")


@unittest.skipUnless(LIVE_AUDIT_SCRIPT.is_file(), "private live-site audit is not installed on this machine")
class LiveScholarlyAuditTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = Path(tempfile.mkdtemp(prefix="scholar_audit_"))
        cls.audit_spec = importlib.util.spec_from_file_location("live_site_audit", LIVE_AUDIT_SCRIPT)
        cls.audit = importlib.util.module_from_spec(cls.audit_spec)
        cls.audit_spec.loader.exec_module(cls.audit)
        _site, _content, cls.output = build.build(None, cls.tmp / "site", pretty=True, root=ROOT)

    @classmethod
    def tearDownClass(cls):
        def clear_readonly(func, path, exc):
            os.chmod(path, stat.S_IWRITE | stat.S_IREAD)
            func(path)
        shutil.rmtree(cls.tmp, onexc=clear_readonly)

    class MutatedSource:
        def __init__(self, base, path, old, new, replace_last=False):
            self.base, self.path, self.old, self.new, self.replace_last = base, path, old, new, replace_last

        def get(self, path):
            status, body = self.base.get(path)
            if path == self.path and status == 200:
                at = body.rfind(self.old) if self.replace_last else body.find(self.old)
                if at >= 0:
                    body = body[:at] + self.new + body[at + len(self.old):]
            return status, body

    def test_removed_author_abstract_is_detected_in_visible_body(self):
        report = json.loads((ROOT / "content/published/scholarly_reports/alpha-core-nonemptiness/v1.1.json").read_text(encoding="utf-8"))
        phrase = b"Basile and Scalzo (2020) state"
        path = "technical-notes/alpha-core-nonemptiness/v1.1.html"
        source = self.MutatedSource(self.audit.Local(self.output), path, phrase, b"Abstract removed", True)
        findings = self.audit.audit_scholarly_reports(source, ROOT)
        self.assertTrue(any("author abstract is absent from visible page text" in item for item in findings), findings)

    def test_changed_generated_reference_doi_is_detected(self):
        path = "technical-notes/agentmixer/v1.1.html"
        old, new = b"doi:10.1609/aaai.v39i17.34048", b"doi:10.1609/aaai.v39i17.99999"
        source = self.MutatedSource(self.audit.Local(self.output), path, old, new, True)
        findings = self.audit.audit_scholarly_reports(source, ROOT)
        self.assertTrue(any("generated References citation differs" in item for item in findings), findings)

    def test_baseline_uses_committed_pdf_bytes_and_rejects_a_mismatch(self):
        repo, base, state = self._tecp_baseline_fixture(companion=True, alias_status=200)
        path = "technical-notes/tecp-candidate-pooling/v1.0.pdf"
        status, pdf = base.get(path)
        self.assertEqual(status, 200)
        source = self.MutatedSource(base, path, pdf, pdf + b"tampered")
        findings = self.audit.audit_scholarly_reports(source, repo, baseline=True, baseline_state=state)
        self.assertTrue(any("live PDF bytes differ from exact bound source PDF" in item for item in findings), findings)

    def test_pdf_helper_baseline_rejects_injected_scholarly_metadata(self):
        repo, base, state = self._tecp_baseline_fixture(companion=True, alias_status=200)
        path = "technical-notes/tecp-candidate-pooling/"
        injected = (b'<meta name="citation_title" content="Tampered baseline title">'
                    b'<meta name="citation_author" content="As Stated">'
                    b'<meta name="citation_publication_date" content="2026/11/30">'
                    b'<meta name="citation_pdf_url" content="https://as-stated.github.io/technical-notes/tecp-candidate-pooling/v1.0.pdf">'
                    b'<link rel="canonical" href="https://as-stated.github.io/technical-notes/tecp-candidate-pooling/">')
        source = self.MutatedSource(base, path, b"</head>", injected + b"</head>")
        findings = self.audit.audit_scholarly_reports(source, repo, baseline=True, baseline_state=state)
        self.assertTrue(any("direct-PDF helper page must not claim report citation metadata/canonical status" in item
                            for item in findings), findings)

    def _tecp_baseline_fixture(self, *, companion=False, alias_status=404, alias_in_sitemap=False,
                               tamper_pdf=False, tamper_title=False, missing_robot_rule=None):
        repo = Path(tempfile.mkdtemp(prefix="tecp_baseline_", dir=self.tmp))
        subprocess.run(["git", "init", "-b", "main"], cwd=repo, check=True, capture_output=True)
        (repo / ".gitattributes").write_text("*.pdf binary\n", encoding="utf-8")
        subprocess.run(["git", "config", "user.email", "audit-test@example.invalid"], cwd=repo, check=True, capture_output=True)
        subprocess.run(["git", "config", "user.name", "Audit Test"], cwd=repo, check=True, capture_output=True)
        report_id, case_id, case_version = "tecp-candidate-pooling", "TA-2026-024", "1.0"
        note_path = "technical-notes/tecp-candidate-pooling/v1.0.pdf"
        title = "Question-level coverage and candidate pooling in TECP"
        summary = "The released report records a scoped result about candidate pooling and question-level coverage."
        pdf = b"%PDF-1.4\nSynthetic historical TECP PDF fixture.\n%%EOF\n"
        case = {"public_id": case_id, "version": case_version, "status": "published",
                "technical_notes": [{"version": "1.0", "path": note_path,
                                     "creator": "As Stated", "date": "2026-11-30",
                                     "sha256": release_safety.sha256(pdf)}]}
        case_path = repo / "content/published/records" / case_id / f"v{case_version}.json"
        dump(case_path, case)
        note_file = repo / "content/published/files" / note_path
        note_file.parent.mkdir(parents=True, exist_ok=True)
        note_file.write_bytes(pdf)
        if companion:
            report = {"schema": 2, "disposition": "report", "case_id": case_id,
                      "case_version": case_version, "note_path": note_path, "title": title,
                      "authors": ["As Stated"], "access": "full_text_pdf",
                      "public_release_date": "2026-11-30", "pdf_sha256": release_safety.sha256(pdf)}
            dump(repo / "content/published/scholarly_reports" / report_id / "v1.0.json", report)
        else:
            dump(repo / "site.json", {"scholarly_reports": [{"case": case_id,
                 "record_version": case_version, "note_path": note_path,
                 "note_sha256": release_safety.sha256(pdf), "title": title, "abstract": summary}]})
        subprocess.run(["git", "add", "."], cwd=repo, check=True, capture_output=True)
        subprocess.run(["git", "commit", "-m", "synthetic TECP audit baseline"], cwd=repo,
                       check=True, capture_output=True)
        commit = subprocess.run(["git", "rev-parse", "HEAD"], cwd=repo, check=True,
                                capture_output=True, text=True).stdout.strip()
        root_route = "technical-notes/tecp-candidate-pooling/"
        alias_route = "technical-notes/tecp-candidate-pooling/v1.0.html"
        pdf_url = "https://as-stated.github.io/" + note_path
        route_url = "https://as-stated.github.io/" + root_route
        if companion:
            page = ('<head><meta name="robots" content="noindex,follow"></head><body>'
                    f'<h1>{title}</h1><a href="/{note_path}">PDF</a></body>').encode()
        else:
            page_title = "Tampered title" if tamper_title else title
            page = (f'<head><meta name="citation_title" content="{page_title}">'
                    '<meta name="citation_author" content="As Stated">'
                    '<meta name="citation_publication_date" content="2026/11/30">'
                    f'<meta name="citation_pdf_url" content="{pdf_url}">'
                    f'<link rel="canonical" href="{route_url}"></head>'
                    f'<body><h1>{title}</h1><p>{summary}</p></body>').encode()
        sitemap_urls = [pdf_url] if companion else [route_url, pdf_url]
        if alias_in_sitemap:
            sitemap_urls.append("https://as-stated.github.io/" + alias_route)
        sitemap = ("<urlset>" + "".join(f"<loc>{url}</loc>" for url in sitemap_urls) + "</urlset>").encode()
        robot_rules = (["User-agent: *", "Disallow: /technical-notes/",
                        "Allow: /technical-notes/tecp-candidate-pooling/$",
                        "Allow: /technical-notes/tecp-candidate-pooling/v1.0.html$",
                        f"Allow: /{note_path}"] if companion else
                       ["User-agent: *", "Disallow: /technical-notes/"])
        if missing_robot_rule:
            robot_rules = [line for line in robot_rules if line != missing_robot_rule]
        robots = ("\n".join(robot_rules) + "\n").encode()
        class Source:
            def get(_self, path):
                if path == "sitemap.xml":
                    return 200, sitemap
                if path == "robots.txt":
                    return 200, robots
                if path == root_route:
                    return 200, page
                if path == note_path:
                    return 200, pdf + (b"tampered" if tamper_pdf else b"")
                if path == alias_route and alias_status == 200:
                    return 200, b'<meta name="robots" content="noindex,follow"><a href="v1.0.pdf">PDF</a>'
                return 404, b""
        return repo, Source(), {"source_commit": commit}

    def test_legacy_site_json_baseline_passes_when_compatibility_alias_is_404(self):
        repo, source, state = self._tecp_baseline_fixture()
        self.assertEqual(self.audit.audit_scholarly_reports(source, repo, baseline=True, baseline_state=state), [])

    def test_legacy_site_json_baseline_still_rejects_corrupt_root_or_pdf(self):
        for kwargs, expected in [({"tamper_title": True}, "citation title differs"),
                                 ({"tamper_pdf": True}, "live PDF bytes differ")]:
            with self.subTest(expected=expected):
                repo, source, state = self._tecp_baseline_fixture(**kwargs)
                findings = self.audit.audit_scholarly_reports(source, repo, baseline=True, baseline_state=state)
                self.assertTrue(any(expected in item for item in findings), findings)

    def test_companion_baseline_requires_noindex_compatibility_alias_outside_sitemap(self):
        repo, missing_alias, state = self._tecp_baseline_fixture(companion=True)
        findings = self.audit.audit_scholarly_reports(missing_alias, repo, baseline=True, baseline_state=state)
        self.assertTrue(any("compatibility alias must be noindex" in item for item in findings), findings)
        repo, good_alias, state = self._tecp_baseline_fixture(companion=True, alias_status=200)
        self.assertEqual(self.audit.audit_scholarly_reports(good_alias, repo, baseline=True, baseline_state=state), [])
        repo, missing_rule, state = self._tecp_baseline_fixture(
            companion=True, alias_status=200,
            missing_robot_rule="Allow: /technical-notes/tecp-candidate-pooling/$")
        findings = self.audit.audit_scholarly_reports(missing_rule, repo, baseline=True, baseline_state=state)
        self.assertTrue(any("missing Google crawl exception" in item for item in findings), findings)
        repo, indexed_alias, state = self._tecp_baseline_fixture(companion=True, alias_status=200,
                                                                 alias_in_sitemap=True)
        findings = self.audit.audit_scholarly_reports(indexed_alias, repo, baseline=True, baseline_state=state)
        self.assertTrue(any("compatibility alias must not appear in sitemap" in item for item in findings), findings)

    def test_baseline_uses_committed_renderer_while_candidate_uses_current_renderer(self):
        repo = Path(tempfile.mkdtemp(prefix="renderer_baseline_", dir=self.tmp))
        subprocess.run(["git", "init", "-b", "main"], cwd=repo, check=True, capture_output=True)
        (repo / ".gitattributes").write_text("*.pdf binary\n", encoding="utf-8")
        subprocess.run(["git", "config", "user.email", "audit-test@example.invalid"], cwd=repo, check=True, capture_output=True)
        subprocess.run(["git", "config", "user.name", "Audit Test"], cwd=repo, check=True, capture_output=True)
        old_renderer = '''
def render_fulltext_fragment(fragment): return fragment + '<!-- old renderer wrapper -->'
def citation_line(work, issue=None):
    issue = issue if issue is not None else work.get('issue')
    issue_text = '(' + str(issue) + ')' if issue else ''
    pages = ', ' + work['pages'] if work.get('pages') else ''
    return f"{', '.join(work['authors'])} ({work['year']}). {work['title']}. {work['venue']} {work.get('volume','')}{issue_text}{pages}."
def source_html(site, work): return f'<a class="mono" href="https://doi.org/{work["doi"]}">doi:{work["doi"]}</a>'
'''
        (repo / "build.py").write_text(old_renderer, encoding="utf-8")
        report_id, edition, case_id, case_version = "synthetic-renderer-report", "1.0", "TA-2026-990", "1.0"
        note_path = "technical-notes/synthetic-renderer-report/v1.0.pdf"
        route = "technical-notes/synthetic-renderer-report/v1.0.html"
        fragment = '<div class="report-fulltext-rendered"><p>Complete text with equation x = 2.</p></div>'
        case_work = {"authors": ["A. Author"], "title": "Source paper", "venue": "Journal",
                     "year": 2026, "volume": "12", "issue": "3", "pages": "20–30",
                     "doi": "10.1234/example"}
        pdf = b"%PDF-1.4\nSynthetic renderer baseline PDF.\n%%EOF\n"
        case = {"public_id": case_id, "version": case_version, "work": case_work,
                "technical_notes": [{"path": note_path, "version": edition, "creator": "As Stated",
                                     "date": "2026-12-02", "sha256": release_safety.sha256(pdf)}]}
        report = {"schema": 2, "disposition": "report", "case_id": case_id,
                  "case_version": case_version, "note_path": note_path, "title": "Synthetic renderer report",
                  "authors": ["As Stated"], "access": "full_text_html", "public_release_date": "2026-12-02",
                  "reference_issue": "3", "full_text_html": fragment,
                  "full_text_sha256": release_safety.sha256(fragment.encode("utf-8")),
                  "pdf_sha256": release_safety.sha256(pdf)}
        dump(repo / "content/published/records" / case_id / f"v{case_version}.json", case)
        report_path = repo / "content/published/scholarly_reports" / report_id / f"v{edition}.json"
        dump(report_path, report)
        pdf_path = repo / "content/published/files" / note_path
        pdf_path.parent.mkdir(parents=True, exist_ok=True)
        pdf_path.write_bytes(pdf)
        subprocess.run(["git", "add", "."], cwd=repo, check=True, capture_output=True)
        subprocess.run(["git", "commit", "-m", "synthetic renderer baseline"], cwd=repo, check=True, capture_output=True)
        commit = subprocess.run(["git", "rev-parse", "HEAD"], cwd=repo, check=True,
                                capture_output=True, text=True).stdout.strip()

        def report_page(rendered_fragment, citation_builder, source_builder):
            citation = citation_builder(case_work, "3")
            expected_reference = html.escape(citation) + " " + source_builder(None, case_work)
            return (f'<head><meta name="citation_title" content="Synthetic renderer report">'
                    '<meta name="citation_author" content="As Stated">'
                    '<meta name="citation_publication_date" content="2026/12/02">'
                    f'<meta name="citation_pdf_url" content="https://as-stated.github.io/{note_path}">'
                    f'<link rel="canonical" href="https://as-stated.github.io/{route}"></head>'
                    f'<body><section class="report-full-text"><h2>Full text</h2>{rendered_fragment}'
                    f'</section><section class="report-section"><h2>References</h2>'
                    f'<ol><li>{expected_reference}</li></ol></section></body>').encode()

        class Source:
            def __init__(self, page, pdf_bytes=pdf):
                self.page, self.pdf_bytes = page, pdf_bytes
            def get(self, path):
                if path == route:
                    return 200, self.page
                if path == note_path:
                    return 200, self.pdf_bytes
                if path == "sitemap.xml":
                    return 200, (f'<urlset><loc>https://as-stated.github.io/{route}</loc>'
                                 f'<loc>https://as-stated.github.io/{note_path}</loc></urlset>').encode()
                if path == "robots.txt":
                    return 200, f"User-agent: *\nAllow: /{route}\nAllow: /{note_path}\n".encode()
                return 404, b""

        old_build = repo / "build.py"
        old_module = importlib.util.spec_from_file_location("old_snapshot_build", old_build)
        old = importlib.util.module_from_spec(old_module)
        old_module.loader.exec_module(old)
        old_page = report_page(old.render_fulltext_fragment(fragment), old.citation_line, old.source_html)
        old_source = Source(old_page)
        self.assertEqual(self.audit.audit_scholarly_reports(
            old_source, repo, baseline=True, baseline_state={"source_commit": commit}), [])

        current_page = report_page(build.render_fulltext_fragment(fragment), build.citation_line, build.source_html)
        current_source = Source(current_page)
        self.assertEqual(self.audit.audit_scholarly_reports(current_source, repo, baseline=False), [])
        mismatch = self.audit.audit_scholarly_reports(old_source, repo, baseline=False)
        self.assertTrue(any("full-text HTML is absent or differs" in item for item in mismatch), mismatch)
        semantic_tamper = Source(old_page.replace(b"Complete text with equation", b"Changed text with equation"))
        mismatch = self.audit.audit_scholarly_reports(
            semantic_tamper, repo, baseline=True, baseline_state={"source_commit": commit})
        self.assertTrue(any("full-text HTML is absent or differs" in item for item in mismatch), mismatch)
        pdf_tamper = Source(old_page, pdf + b"tampered")
        mismatch = self.audit.audit_scholarly_reports(
            pdf_tamper, repo, baseline=True, baseline_state={"source_commit": commit})
        self.assertTrue(any("live PDF bytes differ" in item for item in mismatch), mismatch)

    def test_candidate_audit_routes_scop_v3_inline_correction_to_versioned_html(self):
        repo = Path(tempfile.mkdtemp(prefix="scop_v3_audit_", dir=self.tmp))
        report_id, edition = "scop-lower-fcr-bound", "3.0"
        case_id, case_version = "TA-2026-016", "1.4"
        note_path = f"technical-notes/{report_id}/v{edition}.pdf"
        route = f"technical-notes/{report_id}/v{edition}.html"
        fragment = '<div class="report-fulltext-rendered"><p>Third edition body, with complete scope.</p></div>'
        pdf = b"%PDF-1.4\nSynthetic SCOP v3 PDF.\n%%EOF\n"
        work = {"authors": ["A. Author"], "title": "SCOP source paper", "venue": "Biometrika",
                "year": 2024, "volume": "111", "pages": "727–742", "doi": "10.1093/biomet/asae010"}
        case = {"public_id": case_id, "version": case_version, "work": work,
                "technical_notes": [{"path": note_path, "version": edition, "creator": "As Stated",
                                     "date": "2026-12-03", "sha256": release_safety.sha256(pdf)}]}
        dump(repo / "content/published/records" / case_id / f"v{case_version}.json", case)
        report = {"schema": 2, "disposition": "correction", "case_id": case_id,
                  "case_version": case_version, "note_path": note_path, "title": "SCOP v3 correction",
                  "authors": ["As Stated"], "access": "full_text_html", "public_release_date": "2026-12-03",
                  "pdf_sha256": release_safety.sha256(pdf), "full_text_html": fragment,
                  "full_text_sha256": release_safety.sha256(fragment.encode("utf-8")),
                  "supersedes_report_edition": "2.0"}
        dump(repo / "content/published/scholarly_reports" / report_id / f"v{edition}.json", report)
        pdf_file = repo / "content/published/files" / note_path
        pdf_file.parent.mkdir(parents=True, exist_ok=True)
        pdf_file.write_bytes(pdf)
        rendered = build.render_fulltext_fragment(fragment)
        expected_citation = html.escape(build.citation_line(work)) + " " + build.source_html(None, work)
        page = (f'<head><meta name="citation_title" content="{report["title"]}">'
                '<meta name="citation_author" content="As Stated">'
                '<meta name="citation_publication_date" content="2026/12/03">'
                f'<meta name="citation_pdf_url" content="https://as-stated.github.io/{note_path}">'
                f'<link rel="canonical" href="https://as-stated.github.io/{route}"></head>'
                f'<body><section class="report-full-text"><h2>Full text</h2>{rendered}</section>'
                f'<section class="report-section"><h2>References</h2><ol><li>{expected_citation}</li></ol></section></body>').encode()
        class Source:
            def __init__(self):
                self.requested = []
            def get(_self, path):
                _self.requested.append(path)
                if path == route:
                    return 200, page
                if path == note_path:
                    return 200, pdf
                if path == "sitemap.xml":
                    return 200, (f'<urlset><loc>https://as-stated.github.io/{route}</loc>'
                                 f'<loc>https://as-stated.github.io/{note_path}</loc></urlset>').encode()
                if path == "robots.txt":
                    return 200, f"User-agent: *\nAllow: /{route}\nAllow: /{note_path}\n".encode()
                return 404, b""
        source = Source()
        self.assertEqual(self.audit.audit_scholarly_reports(source, repo, baseline=False), [])
        self.assertIn(route, source.requested)
        self.assertNotIn(f"technical-notes/{report_id}/", source.requested)
        self.assertFalse((repo / "content/published/scholarly_report_renditions" / report_id / "v3.0.json").exists())

if __name__ == "__main__":
    unittest.main()
