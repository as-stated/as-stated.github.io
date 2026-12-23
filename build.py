#!/usr/bin/env python3
"""As Stated: static site builder and release checker (Python standard library plus pinned build dependencies).

Commands
  python build.py build [--channel published] [--pretty-urls] [--out DIR]
                        [--private-denylist FILE] [--expect-trust none]
  python build.py check                            verify releases and statistics only

Publication rule enforced here: every released data file needs a release statement naming its exact
SHA-256, and any file flagged as not real is refused. Real releases use no separate signing key, so
--expect-trust accepts only 'none'. Tests generate their own data at run time (tests/fixtures.py).

Three record schemas. Schema 1 (no "schema" key) and schema 2 are frozen formats of records already released; their
data is never reinterpreted. Schema 2 adds Open/Confirmed status, per-claim evidence and mathematics written as
\\( ... \\) (inline) or \\[ ... \\] (display), converted at build time by mathml.py using the pinned latex2mathml.
Schema 3 adds same-paper unresolved context, public correction history and factual outreach state.
What this module checks is schema, truthful labels, manifests, privacy and math safety. Whether a finding meets the
research standard is decided upstream, and checked against the private ledger by the projection checker.
PDF privacy scanning uses pinned pypdf and fontTools to inspect searchable text, metadata, annotations, form fields, and embedded files.
"""
import argparse
import copy
import hashlib
import html
import io
import json
import re
import shutil
import stat
import struct
import sys
import base64
import zipfile
from html.parser import HTMLParser
from datetime import date
from pathlib import Path, PurePosixPath
from urllib.parse import unquote, urlsplit

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))
from case_developments import correction_pdf_link, local_home_scan_text, render_claim_history
from catalogue import CATALOGUE_PATH, TOPIC_PHRASES, catalogue, topic_terms
from source_relationships import related_preprint, same_paper_records
import report_math
import mathml  # noqa: E402  (build-time math for schema 2 and 3; needs the pinned latex2mathml)
NAMESPACE = "as-stated-release"
CHANNEL = "published"


TRACKS = {
    "game_theory": "Game theory",
    "mechanism_design": "Mechanism design",
    "matching_social_choice": "Matching and social choice",
    "statistics": "Statistics",
    "econometrics": "Econometrics",
    "operations_research": "Operations research",
    "mathematical_analysis": "Mathematical analysis",
    "theoretical_computer_science": "Theoretical computer science",
}
KINDS = {"defect", "negative"}
# Evidence types (schema 2). Author agreement is not evidence on a case page: it is the author response, and it counts
# toward the optional Confirmed label only when the response says so.
SUPPORT_KINDS = {
    "hostile_ai_recheck": "Separate-session hostile AI recheck",
    "researcher_reproduction": "Reproduced by the researcher",
    "external_check": "External check",
    "author_agreement": "Written author agreement",
    "private_human_confirmation": "Human confirmation recorded privately",
}
EVIDENCE_SHORT = {
    "hostile_ai_recheck": "AI recheck", "researcher_reproduction": "researcher reproduction",
    "external_check": "external check", "author_agreement": "author agreement",
    "private_human_confirmation": "private human confirmation",
}
# Schema-1 check kinds, mapped to the names above.
V1_EVIDENCE = {"ai_recheck": "hostile_ai_recheck", "independent_reproduction": "researcher_reproduction",
               "external_human": "external_check", "author_agreement": "author_agreement",
               "private_human_confirmation": "private_human_confirmation"}
HUMAN_KINDS = {"researcher_reproduction", "external_check", "author_agreement", "private_human_confirmation"}
EVIDENCE_TYPES_V2 = {"hostile_ai_recheck", "researcher_reproduction", "external_check", "private_human_confirmation"}
DEFECT_CLASSES = {
    "statement_false": "Statement false as printed",
    "proof_invalid_statement_open": "Proof invalid; statement unresolved",
    "proof_gap_repairable": "Repairable proof gap",
    "definition_defect": "Definition defect",
    "missing_or_hidden_assumption": "Missing or hidden assumption",
    "construction_or_algorithm_fails": "Construction or algorithm fails",
    "citation_or_dependency_gap": "Citation or dependency gap",
}
AFFECTS = {
    "main_result": "Main result",
    "secondary_result": "Secondary result",
    "application_or_example": "Application or example",
    "lemma_or_proof_step": "Lemma or proof step",
    "exposition": "Exposition",
}
VOR_LEVELS = {
    "full": "Full: every decisive element checked on rendered pages of the published version",
    "partial": "Partial: some decisive element checked only in extracted text, or not checked",
    "none": "None: checked against a preprint or working paper only",
}
POSITIONS = {
    "agrees": "Authors agreed",
    "partly_agrees": "Authors partly agreed",
    "disagrees": "Authors disagree",
    "none_yet": "No position yet",
    "not_disclosed": "Not disclosed",
    "not_contacted": "Not contacted",
    "previously_corrected": "Not contacted: already corrected before the audit",
}
# Author positions (schema 2). Position and whether it counts as verification support are separate fields.
POSITIONS_V2 = {"agrees": "Agrees", "partly_agrees": "Partly agrees", "disagrees": "Disagrees",
                "reviewing": "Reviewing; no substantive position yet", "no_reply": "No reply recorded",
                "not_contacted": "Not contacted"}
RESPONDERS = {"all": "The authors", "one": "One author", "one_of_two": "One of the two authors", "some": "Some of the authors"}
# (plural, singular) verb forms for an active response
RESPONSE_VERB = {"agrees": ("agree", "agrees"), "partly_agrees": ("partly agree", "partly agrees"),
                 "disagrees": ("disagree", "disagrees")}
RESPONSE_BASES = {"original": "from the authors' own written reply", "secondary_record": "from a secondary record of the reply",
                  "none": "no reply recorded"}
CORRECTION_STATES = {
    "announced": "Announced",
    "author_supplied": "Author-supplied correction",
    "public_revision_verified": "Public revision verified",
    "formal_correction_published": "Formal correction published",
}
UNRESOLVED_REASONS_V2 = {"source_limited", "disputed_reading"}
UNRESOLVED_REASONS_V3 = {"source_limited", "conflicting_checks", "mathematically_open"}
UNRESOLVED_REASON_LABELS = {"source_limited": "source not available", "disputed_reading": "reading of the source disputed",
                            "conflicting_checks": "technical checks conflict",
                            "mathematically_open": "the mathematical question remains open"}
UNRESOLVED_REASONS_V1 = {"source_limited", "disputed_reading"}
REPAIRS = {
    "none_proposed": "No repair proposed",
    "local_repair_proposed": "Local repair proposed",
    "repair_checked": "Repair checked on all cases examined",
    "repair_proved": "Repair proved",
}
NEGATIVE_CAVEAT = ("This record reports an unsuccessful attempt to find a defect within the stated scope. "
                   "It is not a proof that the result is correct.")
NEGATIVE_CAVEAT_GENERAL = ("A negative audit reports an unsuccessful attempt to find a defect within a stated scope. "
                           "It is not a proof that the result is correct.")
SELECTION_STATEMENT = ("Papers are chosen deliberately, not sampled at random. These counts describe this "
                       "programme's work and cannot be read as error rates in published research.")
RECORD_KEYS = {"public_id", "version", "released", "status", "sample", "kind", "track", "title", "headline", "work",
               "claims", "author_position", "correction", "evidence", "history", "challenges", "changelog",
               "statements"}
SNAPSHOT_KEYS = {"snapshot", "as_of", "released", "metrics_version", "sample", "programme", "totals",
                 "unresolved_reasons", "examined_by_track", "activity"}
SCHOLARLY_REPORT_KEYS = {"schema", "report_number", "case_id", "case_version",
                         "note_path", "title", "abstract", "reference_issue", "supersedes_note_version",
                         "supersedes_report_edition", "disposition", "authors", "author_basis",
                         "edition_date", "public_release_date", "abstract_basis", "supersedes_report_id",
                         "pdf_sha256", "full_text_html", "full_text_sha256", "presentation_alias_of"}
SCHOLARLY_REPORT_KEYS |= {"access", "printed_edition", "issued_on", "author_basis"}
SCHOLARLY_REPORT_OPTIONAL_KEYS = {"report_number", "reference_issue", "supersedes_note_version",
                                  "supersedes_report_edition", "disposition", "authors", "author_basis",
                                  "edition_date", "public_release_date", "abstract_basis", "supersedes_report_id",
                                  "abstract", "pdf_sha256", "full_text_html", "full_text_sha256", "presentation_alias_of",
                                  "access", "printed_edition", "issued_on"}
SCHOLARLY_REPORT_ID_RE = re.compile(r"[a-z0-9]+(?:-[a-z0-9]+)*\Z")
SCHOLARLY_REPORT_NUMBER_RE = re.compile(r"[A-Z]{2,4}-\d{4}-\d{3}(?:-[A-Z0-9]+)*\Z")
# Generic patterns only. Project-specific private terms go in a denylist file kept outside this repository.
LEAK_PATTERNS = [r"Dropbox|OneDrive|Google Drive|iCloud Drive", r"[A-Za-z]:\\\\?Users", r"/Users/", r"/home/\w",
                 r"\.env\b", r"BEGIN [A-Z ]*PRIVATE KEY", r"\bgh[pousr]_[A-Za-z0-9]{20,}", r"github_pat_\w{20,}",
                 r"\b[WK]-\d{4}\b", r"TA-PRIVATE"]
MONTH_NAMES = ["January", "February", "March", "April", "May", "June", "July", "August", "September",
               "October", "November", "December"]


class BuildError(Exception):
    pass


if sys.version_info < (3, 12):
    sys.exit("Python 3.12 or newer is required.")

E = html.escape
OUTPUT_MARKER = ".as-stated-build-output"


# ------------------------------------------------------------------ helpers
def sha256_bytes(b):
    return hashlib.sha256(b).hexdigest()


def fmt_date(s):
    if not s:
        return ""
    parts = s.split("-")
    if len(parts) == 1:
        return s
    if len(parts) == 2:
        return f"{MONTH_NAMES[int(parts[1]) - 1]} {parts[0]}"
    return f"{int(parts[2])} {MONTH_NAMES[int(parts[1]) - 1]} {parts[0]}"


def vkey(v):
    return tuple(int(x) for x in v.split("."))


def release_statement(kind, rid, version, digest):
    return (f"{NAMESPACE} v1\nkind: {kind}\nid: {rid}\nversion: {version}\nsha256: {digest}\n").encode()


def statement_path(croot, kind, rid, version):
    return croot / "releases" / f"{kind}__{rid}__{version}.txt"


# ------------------------------------------------------------------ loading and release verification
class Content:
    def __init__(self, channel=CHANNEL, root=ROOT):
        if channel != CHANNEL:
            raise BuildError(f"unknown channel {channel!r}")
        self.channel = channel
        self.root = root
        self.croot = root / "content" / channel
        self.records = {}   # id -> list of record dicts sorted by version
        self.scholarly_reports = {}  # report id -> immutable report editions
        self.scholarly_report_renditions = {}
        self.snapshots = []
        self.updates = {"items": []}
        self.verified = []  # (kind, id, version, sha256)
        self.empty = False

    def released(self, kind, rid, version, path):
        data = path.read_bytes()
        digest = sha256_bytes(data)
        st = statement_path(self.croot, kind, rid, version)
        if not st.exists():
            raise BuildError(f"not released: no release statement for {kind} {rid} {version}")
        if st.read_bytes() != release_statement(kind, rid, version, digest):
            raise BuildError(f"release statement does not match the file for {kind} {rid} {version} "
                             "(content changed after approval?)")
        self.verified.append((kind, rid, version, digest))
        return json.loads(data.decode("utf-8"))

    def content_files(self):
        files = [f for sub in ("records", "snapshots", "scholarly_reports", "scholarly_report_renditions", "releases")
                 if (self.croot / sub).exists()
                 for f in (self.croot / sub).rglob("*") if f.is_file()]
        updates = self.croot / "updates.json"
        if updates.exists():
            files.append(updates)
        return files

    def load(self):
        # The channel may be empty when nothing has been released. Any content needs its exact manifest.
        self.empty = not self.content_files()
        if self.empty:
            return self
        rdir = self.croot / "records"
        for f in sorted(rdir.glob("*/v*.json")) if rdir.exists() else []:
            rid, version = f.parent.name, f.stem[1:]
            rec = self.released("record", rid, version, f)
            validate_any(rec, rid, version, self.root / "static")
            self.records.setdefault(rid, []).append(rec)
        for rid in self.records:
            self.records[rid].sort(key=lambda r: vkey(r["version"]))
            validate_record_history(self.records[rid], self.verified, self.croot)
        report_dir = self.croot / "scholarly_reports"
        for f in sorted(report_dir.glob("*/v*.json")) if report_dir.exists() else []:
            report_id, edition = f.parent.name, f.stem[1:]
            report = self.released("scholarly_report", report_id, edition, f)
            validate_scholarly_report(report, report_id, edition, self.records)
            report["report_id"] = report_id
            report["edition"] = edition
            report["report_number"] = report.get("report_number", report["case_id"])
            self.scholarly_reports.setdefault(report_id, []).append(report)
        validate_scholarly_report_history(self.scholarly_reports, self.records)
        for manifest in sorted((self.croot / "releases").glob("scholarly_report__*.txt")):
            match = re.fullmatch(r"scholarly_report__([a-z0-9-]+)__([0-9]+(?:\.[0-9]+)*)\.txt", manifest.name)
            _require(match is not None and (report_dir / match.group(1) / f"v{match.group(2)}.json").is_file(),
                     f"orphan scholarly-report release statement: {manifest.name}")
        rendition_dir = self.croot / "scholarly_report_renditions"
        seen_renditions = set()
        for f in sorted(rendition_dir.glob("*/v*.json")) if rendition_dir.exists() else []:
            report_id, edition = f.parent.name, f.stem[1:]
            data = self.released("scholarly_report_rendition", report_id, edition, f)
            key = (report_id, edition)
            _require(key not in seen_renditions and any(item["edition"] == edition
                     for item in self.scholarly_reports.get(report_id, [])),
                     f"orphan or duplicate full-text rendition {report_id} v{edition}")
            seen_renditions.add(key)
            expected = {"schema", "companion_sha256", "pdf_sha256", "full_text_html", "full_text_sha256"}
            _require(isinstance(data, dict) and set(data) == expected and data.get("schema") == 1 and
                     re.fullmatch(r"[0-9a-f]{64}", data.get("companion_sha256", "")) is not None and
                     re.fullmatch(r"[0-9a-f]{64}", data.get("pdf_sha256", "")) is not None and
                     isinstance(data.get("full_text_html"), str) and data["full_text_html"].strip() and
                     data.get("full_text_sha256") == sha256_bytes(data["full_text_html"].encode("utf-8")),
                     f"scholarly-report rendition {report_id} v{edition}: invalid body or hash binding")
            companion_path = report_dir / report_id / f"v{edition}.json"
            companion_bytes = companion_path.read_bytes()
            report = next(item for item in self.scholarly_reports[report_id] if item["edition"] == edition)
            _require(not report.get("full_text_html"),
                     f"scholarly-report rendition {report_id} v{edition} conflicts with inline full text")
            case_version = next(item for item in self.records[report["case_id"]]
                                if item["version"] == report["case_version"])
            note = next(item for item in case_version["technical_notes"] if item["path"] == report["note_path"])
            pdf_path = self.croot / "files" / Path(*report["note_path"].split("/"))
            _require(data["companion_sha256"] == sha256_bytes(companion_bytes) and
                     data["pdf_sha256"] == sha256_bytes(pdf_path.read_bytes()) == note["sha256"],
                     f"scholarly-report rendition {report_id} v{edition}: companion or PDF hash mismatch")
            validate_fulltext_fragment(data["full_text_html"], f"scholarly report rendition {report_id} v{edition}")
            report["full_text_html"] = data["full_text_html"]
            report["full_text_sha256"] = data["full_text_sha256"]
            report["_full_text_from_additive_rendition"] = True
            report["rendition_sha256"] = sha256_bytes(f.read_bytes())
            self.scholarly_report_renditions[key] = data
        for manifest in sorted((self.croot / "releases").glob("scholarly_report_rendition__*.txt")):
            match = re.fullmatch(r"scholarly_report_rendition__([a-z0-9-]+)__([0-9]+(?:\.[0-9]+)*)\.txt", manifest.name)
            _require(match is not None and (rendition_dir / match.group(1) / f"v{match.group(2)}.json").is_file(),
                     f"orphan scholarly-report rendition release statement: {manifest.name}")
        sdir = self.croot / "snapshots"
        for f in sorted(sdir.glob("*.json")) if sdir.exists() else []:
            snap = self.released("snapshot", f.stem, "1", f)
            validate_snapshot_shape(snap, f.stem)
            self.snapshots.append(snap)
        uf = self.croot / "updates.json"
        if uf.exists():
            self.updates = self.released("updates", "updates", "1", uf)
            if self.updates.get("sample"):
                raise BuildError("updates.json sample flag: only real content may be released")
        check_statistics(self)
        return self

    def latest(self, rid, as_of=None):
        versions = [r for r in self.records[rid] if as_of is None or r["released"] <= as_of]
        return versions[-1] if versions else None

    def latest_all(self, as_of=None):
        out = [self.latest(rid, as_of) for rid in sorted(self.records)]
        return [r for r in out if r]


# ------------------------------------------------------------------ validation
def _require(cond, msg):
    if not cond:
        raise BuildError(msg)


def support_kinds(claim):
    """Schema 1: the evidence kinds that confirm a claim, under the schema-2 names."""
    return {V1_EVIDENCE[c["kind"]] for c in claim.get("checks", []) if c.get("result") == "confirms"}


def validate_record(rec, rid, version):
    where = f"record {rid} v{version}"
    unknown = set(rec) - RECORD_KEYS
    _require(not unknown, f"{where}: unknown fields {sorted(unknown)}")
    missing = RECORD_KEYS - set(rec)
    _require(not missing, f"{where}: missing fields {sorted(missing)}")
    _require(rec["public_id"] == rid and rec["version"] == version, f"{where}: id or version does not match its path")
    _require(re.fullmatch(r"[A-Z]{2,4}-\d{4}-\d{3}", rid) is not None, f"{where}: malformed public id")
    _require(rec["sample"] is False, f"{where}: sample flag is {rec['sample']}: only real content may be released")
    _require(rec["kind"] in KINDS, f"{where}: bad kind")
    _require(rec["track"] in TRACKS, f"{where}: bad track")
    _require(rec["status"] in {"published", "withdrawn"}, f"{where}: bad status")
    _require(re.fullmatch(r"\d{4}-\d{2}-\d{2}", rec["released"]) is not None, f"{where}: bad release date")
    _require(rec["claims"], f"{where}: no claims")
    defect_claims = 0
    ids = [c.get("id") for c in rec["claims"]]
    _require(all(ids) and len(set(ids)) == len(ids), f"{where}: every claim needs a unique id")
    settled = [c for c in rec["claims"] if c["result"]["outcome"] in {"defect_found", "no_defect_found"}]
    for c in rec["claims"]:
        res = c["result"]
        _require(c.get("vor_check", {}).get("level") in VOR_LEVELS, f"{where}: {c['label']}: bad VOR level")
        if res["outcome"] == "unresolved":
            # Rule approved by the owner on 31 October 2026: an unresolved question may be shown only inside a record
            # that is released for its settled claims, never as the reason for naming a paper, and never as a defect.
            _require(settled, f"{where}: {c['label']}: an unresolved claim cannot be the only claim in a record")
            _require(res.get("unresolved_reason") in UNRESOLVED_REASONS_V1 and res.get("detail") and res.get("limits"),
                     f"{where}: {c['label']}: an unresolved claim needs a reason, a description and its limits")
            continue
        _require(c["vor_check"]["level"] in {"full", "partial"},
                 f"{where}: {c['label']}: named records need a full or partial version-of-record check")
        for k in c.get("checks", []):
            _require(k["kind"] in V1_EVIDENCE, f"{where}: {c['label']}: unknown check kind {k['kind']}")
        if res["outcome"] == "defect_found":
            defect_claims += 1
            _require(res.get("candidate_status") == "confirmed",
                     f"{where}: {c['label']}: only confirmed defects may appear in a public record")
            kinds = support_kinds(c)
            _require(len(kinds) >= 2 and kinds & HUMAN_KINDS,
                     f"{where}: {c['label']}: confirmation standard not met (two kinds of check, one by a human)")
            _require(res.get("defect_class") in DEFECT_CLASSES, f"{where}: {c['label']}: bad defect class")
            _require(res.get("affects") in AFFECTS, f"{where}: {c['label']}: bad 'affects'")
            _require(res.get("not_claimed"), f"{where}: {c['label']}: a defect needs a 'not claimed' list")
        elif res["outcome"] == "no_defect_found":
            _require(res.get("depth") == "deep_audit", f"{where}: {c['label']}: named negative audits must be deep audits")
            _require(res.get("search_scope") and res.get("limits"),
                     f"{where}: {c['label']}: a negative audit needs a search scope and limits")
        else:
            raise BuildError(f"{where}: {c['label']}: outcome {res['outcome']} cannot be published as a named record")
    _require((rec["kind"] == "defect") == (defect_claims > 0), f"{where}: kind does not match its claims")
    corr = rec.get("correction")
    if corr:
        _require(corr["relation"] in {"after_notification", "before_audit", "during_audit_before_notification"},
                 f"{where}: bad correction relation")
        _require(corr["attribution"] in {"credits_programme", "none_stated"}, f"{where}: bad correction attribution")
    _require(rec["author_position"]["position"] in POSITIONS, f"{where}: bad author position")


RECORD_KEYS_V2 = (RECORD_KEYS - {"author_position"}) | {"schema", "related", "technical_notes"}
CHANGELOG_KEYS_V2 = {"version", "date", "change", "our_correction"}
WORK_KEYS_V2 = {"authors", "title", "venue", "year", "volume", "pages", "doi", "source_url"}
RESULT_KEYS_V2 = {
    "defect_found": {"outcome", "status", "defect_class", "affects", "depth", "summary", "witness", "argument",
                     "not_claimed", "repair", "repair_note", "previously_reported"},
    "no_defect_found": {"outcome", "depth", "summary", "search_scope", "limits"},
    "unresolved": {"outcome", "unresolved_reason", "summary", "detail", "limits"},
}


def _keys(obj, allowed, where):
    """Refuse keys the renderer does not know about: nothing unrecognised reaches the published JSON or the page."""
    unknown = set(obj) - allowed
    _require(not unknown, f"{where}: unknown fields {sorted(unknown)}")
CLAIM_KEYS_V2 = {"id", "label", "kind", "role", "page", "gist", "statement", "conditions", "quantifiers",
                 "result", "vor_check", "evidence", "author_response", "novelty"}
RECORD_KEYS_V3 = RECORD_KEYS_V2 | {"primary_claim_id", "outreach", "formal_checks"}
FORMAL_CHECK_KEYS = {"claim_id", "role", "label", "statement", "fidelity", "source",
                     "reproduction", "toolchain", "mathlib", "result", "checked_on"}
FORMAL_ASSET_KEYS = {"path", "sha256"}
FORMAL_ASSET_PATH_RE = re.compile(r"lean-verification/(\d{4}-\d{2}-\d{2})/[A-Za-z0-9][A-Za-z0-9._/-]*\Z")
FORMAL_ASSET_SUFFIXES = {".lean", ".md", ".ps1", ".json", ".zip"}
FORMAL_BUNDLE_TEXT_SUFFIXES = {".lean", ".md", ".ps1", ".json"}
FORMAL_MATHLIB_REVISION = "fc4f59e577feb1a4956671bc04ac18aaaf8cd842"
CLAIM_KEYS_V3 = (CLAIM_KEYS_V2 - {"author_response"}) | {
    "author_response", "unresolved_context", "publication_revision", "status_provenance"}
OUTREACH_STATES = {
    "not_contacted": "Authors not contacted",
    "awaiting_substantive_response": "Awaiting a substantive author response",
    "substantive_response_received": "Substantive author response received",
}
PUBLICATION_REVISION_STATUSES = {"open", "confirmed", "unresolved", "rejected"}
REVISION_TYPES = {"error_correction", "superseding_evidence", "material_narrowing"}
RECORD_KINDS_V3 = KINDS | {"status_correction"}
EVIDENCE_KEYS_V2 = {"type", "date", "detail", "session", "identity"}
RESPONSE_KEYS_V2 = {"position", "responder", "basis", "counts", "covers", "assessment"}
PRIVATE_CONFIRMATION_PUBLIC_DETAIL = "The confirmation was recorded privately; correspondence and identifying details are not published."
DATE_RE = r"\d{4}-\d{2}(-\d{2})?"
DOI_RE = re.compile(r"10\.\d{4,9}/\S+")
TECH_NOTE_PATH_RE = re.compile(r"technical-notes/[a-z0-9]+(?:-[a-z0-9]+)*/v\d+(?:\.\d+)*\.pdf")
SHA256_RE = re.compile(r"[0-9a-f]{64}")

# One-time bridge for the two records whose schema-2 public lifecycle predates the
# schema-3 lineage fields.  This is deliberately an exact byte allow-list: it is
# not release authorization and it cannot recognize a changed or new schema-2
# record.  The remaining five historical B-class records are inventory-only and
# are checked by the same immutable tuple marker in release_safety.py.
HISTORICAL_SCHEMA2_BRIDGE = {
    "TA-2026-016": {
        "1.0": ("ff0993d467cda6d1eff0b7bea14033efc4ae952805a9565c47077ee42a090a7a",
                "3b2d52b6708a19336f38a9909cfcfc94ccfdbf4047850f0f7250ce7dd3cfccfa"),
        "1.1": ("a0dee1c27e859d56497053992e3befbfa5b46bc3b6b6988a37deab24d8a6fccd",
                "88662da9605d309d9080db162f6b4afecfa344bfef7b4855d5c4fef82b8d102c"),
        "1.2": ("3b4f9981142aa02321efb9809269913d7b8d63ba620150f0a6a66fe70ff2d8ac",
                "78eaba7c739c3b51bb20735935e05a8bcf6d11bdbff23ef8032b31f43d4212a6"),
    },
    "TA-2026-018": {
        "1.0": ("f34c837e96d388ba4f3740894ecb275529c77ac7d878598ee2e0e33ef7d626fb",
                "24e909b3b8400c2af749d5fe49d6bb14fb1169ea4f305790ddd0c937c9c0f677"),
        "1.1": ("203fb4bc2c6c75c05a76fd747e407aa5ce35fed658a21100c86e0145b50b84a1",
                "2259f40479dfc56fa83ed8eb3a029190778c01b26e27cb1ac6d6d9f421aa83e0"),
        "1.2": ("5a379cca0c295576886ded68fc0d26c3dc88e95ce57a52c91130059ab30a8c11",
                "b099e080cbcb403b432874aed84ab3baad29fe01e66117014b005ad88a4b0b44"),
    },
}

HISTORICAL_SCHEMA3_ORIGINS = {
    "TA-2026-016": {
        "c1": {"1.3": ("006c5d029974a7c528e7da0b79d98a09401bd3c33e13a545ac776cf62ab8e9dd", "open")},
    },
    "TA-2026-018": {
        "c1": {"1.3": ("4b55265755d93692a8090c02e0bdf75b5d951743bdfe1c1be527ecaa8ba7e6f9", "confirmed")},
        "c2": {"1.3": ("4b55265755d93692a8090c02e0bdf75b5d951743bdfe1c1be527ecaa8ba7e6f9", "confirmed")},
    },
}


def validate_historical_schema2_bridge(records, verified, croot=None):
    """Validate the narrowly scoped schema-2 -> schema-3 historical migration.

    The bridge recognizes only the exact released v1.0/v1.1/v1.2 bytes for
    TA-2026-016 and TA-2026-018.  It also checks the manifests when a channel root is supplied
    and validates the required v1.3 carry/correction shape.  All other versions
    continue through the ordinary immutable-history validator.
    """
    if not records:
        return False
    rid = records[0].get("public_id")
    spec = HISTORICAL_SCHEMA2_BRIDGE.get(rid)
    current = next((item for item in records if item.get("schema") == 3 and item.get("version") == "1.3"), None)
    if not spec or current is None:
        return False
    by_version = {item.get("version"): item for item in records}
    verified_map = {(kind, public_id, version): digest for kind, public_id, version, digest in verified}
    for version, (record_hash, manifest_hash) in spec.items():
        _require(by_version.get(version) is not None and by_version[version].get("schema") == 2,
                 f"historical bridge {rid} v{version} is missing its frozen schema-2 record")
        _require(verified_map.get(("record", rid, version)) == record_hash,
                 f"historical bridge {rid} v{version} record bytes are not the recognized public bytes")
        if croot is not None:
            manifest = croot / "releases" / f"record__{rid}__{version}.txt"
            _require(manifest.is_file() and sha256_bytes(manifest.read_bytes()) == manifest_hash,
                     f"historical bridge {rid} v{version} manifest is not the recognized public bytes")
    anchor = by_version.get("1.0")
    _require(anchor is not None and all(c.get("result", {}).get("status") == "open" for c in anchor.get("claims", [])),
             f"historical bridge {rid} lacks its original Open v1.0 lifecycle anchor")
    prior = by_version["1.2"]
    current_claims = {item.get("id"): item for item in current.get("claims", [])}
    prior_claims = {item.get("id"): item for item in prior.get("claims", [])}
    _require(set(current_claims) == set(prior_claims), f"historical bridge {rid} v1.3 changed claim identity")
    _require(current.get("work") == prior.get("work") and current.get("track") == prior.get("track") and
             current.get("kind") == prior.get("kind"),
             f"historical bridge {rid} v1.3 changed non-scoped record identity")
    if rid == "TA-2026-016":
        claim = current_claims.get("c1")
        _require(claim and claim.get("status_provenance") == {"status": "open", "revision_version": "1.1"} and
                 not claim.get("publication_revision"),
                 "historical bridge TA-2026-016 v1.3 needs the exact carried Open status provenance")
        lifecycle = {"author_response", "evidence", "vor_check", "publication_revision", "status_provenance"}
        _require({k: v for k, v in claim.items() if k not in lifecycle} ==
                 {k: v for k, v in prior_claims["c1"].items() if k not in lifecycle},
                 "historical bridge TA-2026-016 v1.3 changed scientific claim content")
    else:
        c1, c2 = current_claims.get("c1"), current_claims.get("c2")
        _require(c1 and c1.get("status_provenance") == {"status": "confirmed", "revision_version": "1.1"} and
                 not c1.get("publication_revision"),
                 "historical bridge TA-2026-018 c1 lacks the exact carried Confirmed provenance")
        revision = (c2 or {}).get("publication_revision")
        _require(c2 and c2.get("role") == "secondary" and c2.get("result", {}).get("affects") == "secondary_result" and
                 revision == {"from_version": "1.2", "from_status": "confirmed", "to_status": "confirmed",
                              "prior_sha256": spec["1.2"][0],
                              "reason": "Corrected As Stated's classification of the Algorithm 6 finding from a main result to the paper's secondary byproduct result; the defect and Confirmed status are unchanged."},
                 "historical bridge TA-2026-018 c2 is not the exact scoped role correction")
        lifecycle = {"author_response", "evidence", "vor_check", "publication_revision", "status_provenance"}
        _require({k: v for k, v in c1.items() if k not in lifecycle} ==
                 {k: v for k, v in prior_claims["c1"].items() if k not in lifecycle},
                 "historical bridge TA-2026-018 v1.3 changed scientific c1 content")
        old_c2 = copy.deepcopy(prior_claims["c2"])
        new_c2 = copy.deepcopy(c2)
        for item in (old_c2, new_c2):
            for key in lifecycle | {"role"}:
                item.pop(key, None)
            item.get("result", {}).pop("affects", None)
        _require(new_c2 == old_c2,
                 "historical bridge TA-2026-018 v1.3 changed non-scoped c2 content")
    return True


def validate_formal_asset(asset, where, static_root, source=False):
    _keys(asset, FORMAL_ASSET_KEYS, f"{where}: formal-check asset")
    path = asset.get("path")
    _require(isinstance(path, str) and formal_asset_relative(path) is not None,
             f"{where}: formal-check asset path must be inside the dated Lean static bundle")
    relative = PurePosixPath(path)
    _require(path == relative.as_posix() and not relative.is_absolute() and ".." not in relative.parts,
             f"{where}: formal-check asset path is not canonical")
    suffix = relative.suffix.lower()
    _require(suffix == ".lean" if source else
             suffix in FORMAL_ASSET_SUFFIXES or relative.name == "lean-toolchain",
             f"{where}: unsupported formal-check asset type")
    _require(isinstance(asset.get("sha256"), str) and SHA256_RE.fullmatch(asset["sha256"]) is not None,
             f"{where}: formal-check asset needs a lowercase SHA-256")
    root = Path(static_root or ROOT / "static").resolve(strict=True)
    target = root
    for part in relative.parts:
        target = target / part
    try:
        resolved_target = target.resolve(strict=True)
    except OSError:
        raise BuildError(f"{where}: formal-check asset is missing: {path}") from None
    try:
        resolved_target.relative_to(root)
    except ValueError:
        raise BuildError(f"{where}: formal-check asset resolves outside the static root: {path}") from None
    _require(not any((root.joinpath(*relative.parts[:index])).is_symlink()
                     for index in range(1, len(relative.parts) + 1)),
             f"{where}: formal-check assets cannot use symlinks")
    _require(resolved_target.is_file(), f"{where}: formal-check asset is missing: {path}")
    _require(sha256_bytes(resolved_target.read_bytes()) == asset["sha256"],
             f"{where}: formal-check asset hash does not match: {path}")
    return path


def formal_asset_relative(path):
    """Return the path below a valid dated Lean bundle directory, or None."""
    if not isinstance(path, str):
        return None
    match = FORMAL_ASSET_PATH_RE.fullmatch(path)
    if match is None:
        return None
    try:
        date.fromisoformat(match.group(1))
    except ValueError:
        return None
    prefix = f"lean-verification/{match.group(1)}/"
    return path[len(prefix):]


def safe_formal_bundle_relative_path(name):
    """Return one portable Windows-safe bundle path, or None if it is ambiguous or unsafe."""
    if (not isinstance(name, str) or not name or
            re.search(r"[\x00-\x1f\x7f-\x9f]", name) or "\\" in name or ":" in name or
            any(char in name for char in '<>"|?*')):
        return None
    if name.startswith("/"):
        return None
    path = PurePosixPath(name)
    if path.is_absolute() or path.as_posix() != name:
        return None
    parts = name.split("/")
    if any(part in {"", ".", ".."} or part.endswith((".", " ")) for part in parts):
        return None
    reserved = {"CON", "PRN", "AUX", "NUL", "CONIN$", "CONOUT$"}
    reserved.update(f"COM{i}" for i in range(1, 10))
    reserved.update(f"LPT{i}" for i in range(1, 10))
    reserved.update(f"COM{i}" for i in ("¹", "²", "³"))
    reserved.update(f"LPT{i}" for i in ("¹", "²", "³"))
    for part in parts:
        stem = part.split(".", 1)[0].rstrip(" .").upper()
        if stem in reserved:
            return None
    return name


def safe_formal_zip_member_name(name):
    """Return a canonical file-member path, or None for unsafe names."""
    return safe_formal_bundle_relative_path(name)


def validate_formal_path_inventory(entries, allow_directories):
    """Validate normalized (name, kind) pairs and return their safe spellings."""
    seen = {}
    component_spellings = {}
    file_paths = set()
    normalized_entries = []
    for name, kind in entries:
        normalized = safe_formal_bundle_relative_path(name)
        _require(normalized is not None, "dated Lean bundle contains an unsafe or aliased path")
        _require(kind in {"file", "directory"}, "dated Lean bundle contains a special filesystem entry")
        _require(allow_directories or kind != "directory",
                 "source bundle ZIP contains an explicit directory entry")
        folded = normalized.casefold()
        _require(folded not in seen, "dated Lean bundle contains duplicate or case-aliased paths")
        parts = normalized.split("/")
        for index in range(1, len(parts) + 1):
            prefix = "/".join(parts[:index])
            prefix_folded = prefix.casefold()
            prior = component_spellings.get(prefix_folded)
            _require(prior is None or prior == prefix,
                     "dated Lean bundle contains case-aliased path components")
            component_spellings[prefix_folded] = prefix
            if index < len(parts):
                _require(prefix_folded not in file_paths,
                         "dated Lean bundle contains a file/ancestor path conflict")
        if kind == "file":
            _require(not any(existing.startswith(folded + "/") for existing in file_paths),
                     "dated Lean bundle contains a file/ancestor path conflict")
            file_paths.add(folded)
        seen[folded] = kind
        normalized_entries.append((normalized, kind))
    return normalized_entries


def formal_zip_member_kind(info):
    """Return member kind, rejecting Unix symlink and special-file modes."""
    if info.create_system == 3:
        mode = (info.external_attr >> 16) & 0xFFFF
        file_type = stat.S_IFMT(mode)
        if file_type not in {0, stat.S_IFREG, stat.S_IFDIR}:
            return None
        if info.is_dir() != (file_type == stat.S_IFDIR):
            return None
    return "directory" if info.is_dir() else "file"


def formal_zip_local_extra_length(archive, info):
    """Read the local-header extra length, which ZipInfo exposes only for the central entry."""
    fileobj = archive.fp
    if fileobj is None:
        return None
    position = fileobj.tell()
    try:
        fileobj.seek(info.header_offset)
        header = fileobj.read(30)
        if len(header) != 30 or header[:4] != b"PK\x03\x04":
            return None
        filename_length, extra_length = struct.unpack_from("<HH", header, 26)
        fileobj.seek(filename_length, 1)
        extra = fileobj.read(extra_length)
        if len(extra) != extra_length:
            return None
        return extra_length
    finally:
        fileobj.seek(position)


def read_formal_zip_inventory(archive):
    """Check the deterministic text-only ZIP envelope and return decompressed file contents."""
    _require(not archive.comment, "source bundle ZIP has unsupported archive metadata")
    entries = []
    infos = archive.infolist()
    for info in infos:
        _require(not info.comment and not info.extra and formal_zip_local_extra_length(archive, info) == 0,
                 "source bundle ZIP has unsupported member metadata")
        _require(not info.is_dir(), "source bundle ZIP contains an explicit directory entry")
        member_path = safe_formal_zip_member_name(info.orig_filename)
        _require(member_path is not None, "source bundle ZIP contains an unsafe or aliased member path")
        kind = formal_zip_member_kind(info)
        _require(kind == "file", "source bundle ZIP contains a symlink or special member")
        entries.append((member_path, kind))
    normalized = validate_formal_path_inventory(entries, allow_directories=False)
    inventory = {}
    for (member_path, _kind), info in zip(normalized, infos):
        suffix = PurePosixPath(member_path).suffix.lower()
        _require(suffix in FORMAL_BUNDLE_TEXT_SUFFIXES or
                 PurePosixPath(member_path).name == "lean-toolchain",
                 "source bundle ZIP contains an unsupported file type")
        try:
            inventory[member_path] = archive.read(info)
        except (OSError, RuntimeError, zipfile.BadZipFile, NotImplementedError):
            raise BuildError("source bundle ZIP member could not be read") from None
    return inventory


def validate_formal_checks(rec, rid, version, static_root=None):
    """Validate the narrow optional Lean lane without changing claim evidence or support."""
    checks = rec.get("formal_checks")
    if checks is None:
        return
    where = f"record {rid} v{version}"
    _require(isinstance(checks, list) and checks,
             f"{where}: formal_checks must be a non-empty list when present")
    claim_ids = {claim.get("id") for claim in rec.get("claims", [])}
    seen = set()
    for index, check in enumerate(checks, start=1):
        label = f"{where}: formal check {index}"
        _keys(check, FORMAL_CHECK_KEYS, label)
        _require(check.get("role") in {"counterexample", "supplementary_theorem"},
                 f"{label}: unsupported role")
        claim_id = check.get("claim_id")
        if check["role"] == "counterexample":
            _require(isinstance(claim_id, str) and claim_id in claim_ids,
                     f"{label}: a counterexample check must name an existing claim")
            claim = next(item for item in rec["claims"] if item["id"] == claim_id)
            _require(claim.get("result", {}).get("outcome") == "defect_found" and
                     claim.get("result", {}).get("status") in {"open", "confirmed"},
                     f"{label}: a counterexample check can only describe an Open or Confirmed defect claim")
        else:
            _require(claim_id is None,
                     f"{label}: supplementary theorems must remain separate from case claims")
        _require(isinstance(check.get("label"), str) and check["label"].strip() and
                 isinstance(check.get("statement"), str) and check["statement"].strip() and
                 isinstance(check.get("fidelity"), str) and check["fidelity"].strip(),
                 f"{label}: label, encoded statement and fidelity note are required")
        core_only = check.get("mathlib") == "none"
        _require(check.get("toolchain") == "leanprover/lean4:v4.36.0" and
                 check.get("mathlib") in {"v4.36.0", "none"},
                 f"{label}: toolchain and dependency pin must match a checked Lean format")
        _require(check.get("result") == "passed" and
                 re.fullmatch(r"\d{4}-\d{2}-\d{2}", check.get("checked_on", "")) is not None,
                 f"{label}: a successful check date is required")
        for field in ("label", "statement", "fidelity"):
            mathml.check(check[field], f"{label}: {field}", math=False)
        source_path = validate_formal_asset(check.get("source"), label, static_root, source=True)
        reproduction = check.get("reproduction")
        _require(isinstance(reproduction, list) and reproduction,
                 f"{label}: hashed reproduction assets are required")
        paths = {source_path}
        source_relative = formal_asset_relative(source_path)
        source_prefix = source_path[:-len(source_relative)]
        asset_hashes = {source_relative: check["source"]["sha256"]}
        for asset in reproduction:
            asset_path = validate_formal_asset(asset, label, static_root)
            _require(asset_path.startswith(source_prefix), f"{label}: all assets must use the same dated bundle directory")
            _require(asset_path not in paths, f"{label}: duplicate formal-check asset path")
            paths.add(asset_path)
            asset_hashes[formal_asset_relative(asset_path)] = asset["sha256"]
        _require(any(path.endswith("/README.md") for path in paths) and
                 any(path.endswith("/reproduce.ps1") for path in paths) and
                 any(path.endswith("/VerificationResults.json") for path in paths) and
                 any(path.endswith(".zip") for path in paths),
                 f"{label}: reproduction needs instructions, script, checked output and pinned source bundle")
        results_rel = next(path for path in paths if path.endswith("/VerificationResults.json"))
        results_path = Path(static_root or ROOT / "static").joinpath(*PurePosixPath(results_rel).parts)
        try:
            run = json.loads(results_path.read_text(encoding="utf-8"))
        except (OSError, UnicodeDecodeError, json.JSONDecodeError):
            raise BuildError(f"{label}: linked machine results are not valid UTF-8 JSON") from None
        _require(isinstance(run, dict), f"{label}: linked machine results must be an object")
        if core_only:
            lean_version = run.get("toolchain")
            axiom_report = run.get("axiom_dependencies")
            _require(isinstance(lean_version, str) and
                     (lean_version == "Lean 4.36.0" or
                      lean_version.startswith("Lean (version 4.36.0,")) and
                     type(run.get("build_exit_code")) is int and run["build_exit_code"] == 0 and
                     type(run.get("strict_exit_code")) is int and run["strict_exit_code"] == 0 and
                     isinstance(axiom_report, str) and
                     re.fullmatch(r"none_for_all_(?:five_lemmas|four_theorems)", axiom_report) is not None and
                     run.get("dependencies") == [] and
                     isinstance(run.get("file_hashes"), dict),
                     f"{label}: linked Lean-core results must record pinned successful checks and no dependencies")
            declared_sources = {"Campaign.lean"}
        else:
            _require(run.get("status") == "passed" and
                     run.get("toolchain") == "leanprover/lean4:v4.36.0" and
                     run.get("mathlib_tag") == "v4.36.0" and
                     run.get("mathlib_revision") == FORMAL_MATHLIB_REVISION and
                     isinstance(run.get("lean_version"), str) and
                     run["lean_version"].startswith("Lean (version 4.36.0,") and
                     isinstance(run.get("lake_version"), str) and
                     run["lake_version"].startswith("Lake version 5.0.0"),
                     f"{label}: linked machine results do not record the pinned successful Lean and Mathlib run")
            run_checks = run.get("checks")
            _require(isinstance(run_checks, list) and run_checks and
                     all(isinstance(item, dict) and type(item.get("exit_code")) is int and item["exit_code"] == 0
                         for item in run_checks),
                     f"{label}: every linked machine check must have exit code 0")
            source_items = run.get("source_hashes")
            pin_items = run.get("pin_hashes")
            _require(isinstance(source_items, list) and source_items and isinstance(pin_items, list) and pin_items,
                     f"{label}: linked machine results need source and pin hashes")
            declared_sources = {item.get("path") for item in source_items
                                if isinstance(item, dict) and isinstance(item.get("path"), str)}

        # Published collections can keep independent bundles under one date.
        # Original nested bundles recorded date-relative paths. New runners
        # record paths relative to their own bundle directory.
        results_relative = formal_asset_relative(results_rel)
        results_dir, _, _ = results_relative.rpartition("/")
        bundle_prefix = results_dir + "/" if results_dir else ""
        _require(all(path.startswith(bundle_prefix) for path in asset_hashes),
                 f"{label}: all assets must stay inside the result file's bundle directory")
        relative_offset = len(bundle_prefix) if source_relative not in declared_sources else 0
        source_relative = source_relative[relative_offset:]
        asset_hashes = {path[relative_offset:]: digest for path, digest in asset_hashes.items()}

        def verify_inventory(items, kind):
            inventory = {}
            for item in items:
                _require(isinstance(item, dict) and isinstance(item.get("path"), str) and
                         isinstance(item.get("sha256"), str) and SHA256_RE.fullmatch(item["sha256"]) is not None,
                         f"{label}: malformed {kind} hash in machine results")
                relative = PurePosixPath(item["path"])
                _require(item["path"] == relative.as_posix() and not relative.is_absolute() and
                         ".." not in relative.parts,
                         f"{label}: non-relative {kind} path in machine results")
                _require(item["path"] not in inventory, f"{label}: duplicate {kind} hash in machine results")
                _require(asset_hashes.get(item["path"]) == item["sha256"],
                         f"{label}: machine-result {kind} hash is missing or differs from the linked bundle")
                inventory[item["path"]] = item["sha256"]
            return inventory

        if core_only:
            expected = {"Campaign.lean", "lakefile.lean", "lake-manifest.json", "lean-toolchain"}
            file_hashes = run["file_hashes"]
            _require(set(file_hashes) == expected and
                     all(isinstance(digest, str) and SHA256_RE.fullmatch(digest)
                         for digest in file_hashes.values()),
                     f"{label}: Lean-core input hash inventory is incomplete")
            source_inventory = {"Campaign.lean": file_hashes["Campaign.lean"]}
            pin_inventory = {name: file_hashes[name] for name in expected - {"Campaign.lean"}}
            manifest_rel = results_rel.rpartition("/")[0] + "/lake-manifest.json"
            manifest_path = Path(static_root or ROOT / "static").joinpath(*PurePosixPath(manifest_rel).parts)
            try:
                manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
            except (OSError, UnicodeDecodeError, json.JSONDecodeError):
                raise BuildError(f"{label}: Lean-core dependency manifest is unreadable") from None
            _require(isinstance(manifest, dict) and manifest.get("packages") == [],
                     f"{label}: Lean-core bundle must have an empty dependency manifest")
        else:
            source_inventory = verify_inventory(source_items, "source")
            pin_inventory = verify_inventory(pin_items, "pin")
        source_assets = {path: digest for path, digest in asset_hashes.items()
                         if path.lower().endswith(".lean") and not path.lower().endswith("lakefile.lean")}
        pin_assets = {path: digest for path, digest in asset_hashes.items()
                      if path.lower().endswith(("lean-toolchain", "lakefile.lean", "lake-manifest.json"))}
        _require(source_inventory == source_assets and pin_inventory == pin_assets,
                 f"{label}: public bundle inventory must exactly match every checked source and pin")
        source_rel = source_relative
        _require(source_inventory.get(source_rel) == check["source"]["sha256"],
                 f"{label}: this formal check's source hash is absent from the successful machine run")
        zip_assets = [path for path in paths if path.lower().endswith(".zip")]
        _require(len(zip_assets) == 1,
                 f"{label}: exactly one pinned source bundle ZIP is required")
        zip_relative = formal_asset_relative(zip_assets[0])[relative_offset:]
        declared_loose_inventory = {path: digest for path, digest in asset_hashes.items()
                                    if path != zip_relative}
        static_path = Path(static_root or ROOT / "static").resolve(strict=True)
        zip_path = static_path.joinpath(*PurePosixPath(zip_assets[0]).parts).resolve(strict=True)
        try:
            zip_path.relative_to(static_path)
            with zipfile.ZipFile(zip_path) as archive:
                zip_contents = read_formal_zip_inventory(archive)
                zip_inventory = {path: sha256_bytes(content) for path, content in zip_contents.items()}
            _require(zip_inventory == declared_loose_inventory,
                     f"{label}: source bundle ZIP files and hashes must exactly match declared loose assets")
        except BuildError:
            raise
        except (OSError, ValueError, zipfile.BadZipFile, RuntimeError):
            raise BuildError(f"{label}: source bundle ZIP could not be validated") from None
        if not core_only:
            package_revisions = run.get("package_revisions_before")
            package_revisions_after = run.get("package_revisions_after")
            _require(isinstance(package_revisions, list) and all(isinstance(item, dict) for item in package_revisions) and
                     isinstance(package_revisions_after, list) and all(isinstance(item, dict) for item in package_revisions_after) and
                     package_revisions_after == package_revisions,
                     f"{label}: linked machine results have a malformed dependency revision inventory")
            package_mathlib = [item for item in package_revisions if item.get("name") == "mathlib"]
            _require(len(package_mathlib) == 1 and package_mathlib[0].get("revision") == FORMAL_MATHLIB_REVISION,
                     f"{label}: linked machine results do not bind the Mathlib package commit")
        key = (claim_id, check["role"], check["label"])
        _require(key not in seen, f"{where}: duplicate formal check")
        seen.add(key)


def validate_any(rec, rid, version, static_root=None):
    """Schemas 1 and 2 are frozen; schema 3 adds public lifecycle facts without changing prior bytes."""
    if "schema" not in rec:
        return validate_record(rec, rid, version)
    try:
        if rec["schema"] == 2:
            return validate_record_v2(rec, rid, version)
        if rec["schema"] == 3:
            return validate_record_v3(rec, rid, version, static_root)
        raise BuildError(f"record {rid} v{version}: unknown schema {rec['schema']!r}")
    except mathml.MathError as exc:  # malformed or unsafe mathematics refuses the build like any other error
        raise BuildError(str(exc)) from None
    except (KeyError, TypeError, AttributeError, IndexError) as exc:
        raise BuildError(f"record {rid} v{version}: malformed record ({type(exc).__name__}: {exc})") from None


def validate_record_v2(rec, rid, version, allow_unresolved_only_ids=None, allow_corrective_rejected_ids=None,
                       public_position_only=False, unresolved_reasons=None, skip_hostile_claim_ids=None):
    where = f"record {rid} v{version}"
    unknown = set(rec) - RECORD_KEYS_V2
    _require(not unknown, f"{where}: unknown fields {sorted(unknown)}")
    missing = (RECORD_KEYS_V2 - {"technical_notes"}) - set(rec)
    _require(not missing, f"{where}: missing fields {sorted(missing)}")
    _require(rec["public_id"] == rid and rec["version"] == version, f"{where}: id or version does not match its path")
    _require(re.fullmatch(r"[A-Z]{2,4}-\d{4}-\d{3}", rid) is not None, f"{where}: malformed public id")
    _require(rec["sample"] is False, f"{where}: sample flag is {rec['sample']}: only real content may be released")
    _require(rec["kind"] in KINDS, f"{where}: bad kind")
    _require(rec["track"] in TRACKS, f"{where}: bad track")
    _require(rec["status"] in {"published", "withdrawn"}, f"{where}: bad status")
    _require(re.fullmatch(r"\d{4}-\d{2}-\d{2}", rec["released"]) is not None, f"{where}: bad release date")
    _keys(rec["work"], WORK_KEYS_V2, f"{where}: work")
    source_url = rec["work"].get("source_url")
    if source_url is not None:
        parsed_source_url = urlsplit(source_url)
        _require(parsed_source_url.scheme == "https" and parsed_source_url.netloc and
                 not parsed_source_url.username and not parsed_source_url.password,
                 f"{where}: work.source_url must be an absolute HTTPS publisher URL")
    _keys(rec["statements"], {"ai_use"}, f"{where}: statements")
    for h in rec["history"]:
        _keys(h, {"date", "type", "label"}, f"{where}: history item")
    for ch in rec["changelog"]:
        _keys(ch, {"version", "date", "change", "our_correction"}, f"{where}: changelog item")
    for ch in rec["challenges"]:
        _keys(ch, {"type", "date", "by", "outcome"}, f"{where}: challenge")
    mathml.check(rec["title"], f"{where}: title", math=False)
    mathml.check(rec["headline"], f"{where}: headline", math=False)
    for key, value in rec["work"].items():
        if isinstance(value, str):
            mathml.check(value, f"{where}: work.{key}", math=False)
    _require(rec["claims"], f"{where}: no claims")
    ids = [c.get("id") for c in rec["claims"]]
    _require(all(ids) and len(set(ids)) == len(ids), f"{where}: every claim needs a unique id")
    settled = [c for c in rec["claims"] if c["result"]["outcome"] in {"defect_found", "no_defect_found"}]
    allow_unresolved_only_ids = allow_unresolved_only_ids or set()
    allow_corrective_rejected_ids = allow_corrective_rejected_ids or set()
    unresolved_reasons = unresolved_reasons or UNRESOLVED_REASONS_V2
    skip_hostile_claim_ids = skip_hostile_claim_ids or set()
    defect_claims = 0
    for c in rec["claims"]:
        validate_claim_v2(c, where, settled,
                          allow_unresolved_only=c["id"] in allow_unresolved_only_ids,
                          corrective_rejected=c["id"] in allow_corrective_rejected_ids,
                          public_position_only=public_position_only,
                          unresolved_reasons=unresolved_reasons,
                          require_hostile=c["id"] not in skip_hostile_claim_ids)
        defect_claims += c["result"]["outcome"] == "defect_found"
    corrective_nonpositive = bool(allow_unresolved_only_ids or allow_corrective_rejected_ids)
    _require((rec["kind"] == "defect") == (defect_claims > 0) or (corrective_nonpositive and rec["kind"] == "defect"),
             f"{where}: kind does not match its claims")
    corr = rec.get("correction")
    if corr:
        state = corr.get("state", "formal_correction_published")
        _require(state in CORRECTION_STATES, f"{where}: bad correction state")
        _require(corr["relation"] in {"after_notification", "before_audit", "during_audit_before_notification"},
                 f"{where}: bad correction relation")
        _require(corr["attribution"] in {"credits_programme", "none_stated"}, f"{where}: bad correction attribution")
        mathml.check(corr["note"], f"{where}: correction note", math=False)
        _require(re.fullmatch(DATE_RE, corr["date"]) is not None, f"{where}: correction date must be YYYY-MM or YYYY-MM-DD")
        if state in {"announced", "author_supplied"}:
            _require(corr.get("doi") is None, f"{where}: non-public correction states must not carry a DOI")
        elif corr.get("doi") is not None:
            _require(DOI_RE.fullmatch(corr["doi"]), f"{where}: correction DOI is malformed")
    _keys(rec["evidence"], {"package_doi", "package_sha256", "licence", "files"}, f"{where}: evidence")
    for f in rec["evidence"]["files"]:
        _keys(f, {"name", "sha256"}, f"{where}: evidence file")
    if rec.get("correction"):
        _keys(rec["correction"], {"state", "type", "doi", "date", "relation", "attribution", "claims", "note"}, f"{where}: correction")
    for item in rec["related"]:
        _require(set(item) == {"type", "citation", "doi", "note"}, f"{where}: related item fields")
        _require(item["type"] == "related_work", f"{where}: bad related type")
        mathml.check(item["citation"], f"{where}: related citation", math=False)
        mathml.check(item["note"], f"{where}: related note", math=False)
        _require(item["doi"] is None or DOI_RE.fullmatch(item["doi"]), f"{where}: related DOI is missing or malformed")
    note_paths = set()
    technical_notes = rec.get("technical_notes", [])
    _require(isinstance(technical_notes, list), f"{where}: technical_notes must be a list")
    for note in technical_notes:
        required_note_keys = {"creator", "date", "version", "sha256", "rights", "path"}
        _require(required_note_keys <= set(note) and set(note) <= required_note_keys | {"pages", "addendum"},
                 f"{where}: technical note needs creator, date, version, sha256, rights and path")
        for key in ("creator", "rights"):
            _require(isinstance(note[key], str) and note[key].strip(), f"{where}: technical note {key} is required")
            mathml.check(note[key], f"{where}: technical note {key}", math=False)
        _require(re.fullmatch(r"\d{4}-\d{2}-\d{2}", note["date"]) is not None,
                 f"{where}: technical note date must be YYYY-MM-DD")
        _require(re.fullmatch(r"\d+(?:\.\d+)*", note["version"]) is not None,
                 f"{where}: technical note version must be numeric, such as 1.0")
        _require(SHA256_RE.fullmatch(note["sha256"]) is not None,
                 f"{where}: technical note SHA-256 must be 64 lowercase hexadecimal characters")
        _require(TECH_NOTE_PATH_RE.fullmatch(note["path"]) is not None and not re.search(r"\b[WK]-\d{4}\b", note["path"]),
                 f"{where}: technical note path must be a stable public technical-notes path")
        _require(note["path"].endswith(f"/v{note['version']}.pdf"),
                 f"{where}: technical note path must include its matching immutable version")
        if "pages" in note:
            _require(type(note["pages"]) is int and note["pages"] > 0,
                     f"{where}: technical note pages must be a positive integer")
        if "addendum" in note:
            addendum = note["addendum"]
            _require(isinstance(addendum, dict) and set(addendum) in ({"title", "summary"}, {"title", "summary", "code"}),
                     f"{where}: addendum needs a title and summary, with optional reproduction code")
            for key in ("title", "summary"):
                value = addendum[key]
                _require(isinstance(value, str) and value.strip(), f"{where}: addendum {key} is required")
                mathml.check(value, f"{where}: addendum {key}", math=False)
            if "code" in addendum:
                code = addendum["code"]
                _require(isinstance(code, dict) and set(code) == {"path", "sha256"}
                         and code["path"] == note["path"][:-4] + ".py"
                         and isinstance(code["sha256"], str) and SHA256_RE.fullmatch(code["sha256"]),
                         f"{where}: reproduction code needs a matching versioned Python path and SHA-256")
        _require(note["path"] not in note_paths, f"{where}: duplicate technical note path")
        note_paths.add(note["path"])
    mathml.check(rec["statements"]["ai_use"], f"{where}: ai_use", math=False)
    for author in rec["work"]["authors"]:
        mathml.check(author, f"{where}: author", math=False)
    for h in rec["history"]:
        mathml.check(h["label"], f"{where}: history label", math=False)
    for ch in rec["changelog"]:
        mathml.check(ch["change"], f"{where}: changelog entry", math=False)
    for ch in rec["challenges"]:
        mathml.check(ch["by"], f"{where}: challenge author", math=False)
        mathml.check(ch["outcome"], f"{where}: challenge outcome", math=False)


def validate_record_v3(rec, rid, version, static_root=None):
    """Validate public lifecycle facts. Authorization and readiness live in the private release record."""
    where = f"record {rid} v{version}"
    unknown = set(rec) - RECORD_KEYS_V3
    _require(not unknown, f"{where}: unknown fields {sorted(unknown)}")
    missing = (RECORD_KEYS_V3 - {"technical_notes", "outreach", "formal_checks"}) - set(rec)
    _require(not missing, f"{where}: missing fields {sorted(missing)}")
    _require(rec["kind"] in RECORD_KINDS_V3, f"{where}: bad kind")
    for change in rec["changelog"]:
        _keys(change, set(CHANGELOG_KEYS_V2) | {"revision_type"}, f"{where}: changelog item")
        if "revision_type" in change:
            _require(change["revision_type"] in REVISION_TYPES,
                     f"{where}: changelog revision_type is not recognized")
    outreach = rec.get("outreach")
    if outreach is not None:
        _require(set(outreach) == {"status"} and outreach["status"] in OUTREACH_STATES,
                 f"{where}: outreach needs one supported status and no correspondence fields")
    claims = rec["claims"]
    claim_ids = {c.get("id") for c in claims}
    _require(rec["primary_claim_id"] in claim_ids, f"{where}: primary_claim_id must name a claim in this record")
    allow_unresolved = set()
    allow_rejected = set()
    corrective_positive = set()
    restored_positive = set()
    for c in claims:
        _keys(c, CLAIM_KEYS_V3, f"{where}: {c.get('label', '?')}")
        for evidence in c.get("evidence", []):
            if evidence.get("type") == "private_human_confirmation":
                _require(evidence.get("detail") == PRIVATE_CONFIRMATION_PUBLIC_DETAIL,
                         f"{where}: private human confirmation must use the fixed public wording")
        ar = c.get("author_response")
        if ar is not None:
            _require(set(ar) == {"position"},
                 f"{where}: schema 3 author responses may publish only a factual position, not identity or correspondence details")
            _require(ar.get("position") in {"agrees", "partly_agrees", "disagrees"},
                     f"{where}: schema 3 author_response is only for a substantive factual position; use outreach for contact lifecycle")
        revision = c.get("publication_revision")
        provenance = c.get("status_provenance")
        if revision is not None:
            _require(provenance is None,
                     f"{where}: {c['label']}: publication_revision and status_provenance cannot be combined")
            _require(isinstance(revision, dict) and bool(revision),
                     f"{where}: {c['label']}: publication_revision must be a non-empty object")
            _require(set(revision) == {"from_version", "from_status", "to_status", "prior_sha256", "reason"},
                     f"{where}: {c['label']}: publication_revision has unsupported or missing fields")
            _require(re.fullmatch(r"\d+(?:\.\d+)*", revision["from_version"]) is not None,
                     f"{where}: {c['label']}: malformed prior version")
            _require(revision["from_status"] in PUBLICATION_REVISION_STATUSES and
                     revision["to_status"] in PUBLICATION_REVISION_STATUSES,
                     f"{where}: {c['label']}: status correction has an unsupported prior or current status")
            _require(SHA256_RE.fullmatch(revision["prior_sha256"]) is not None,
                     f"{where}: {c['label']}: prior JSON SHA-256 must be 64 lowercase hexadecimal characters")
            _require(isinstance(revision["reason"], str) and revision["reason"].strip(),
                     f"{where}: {c['label']}: status correction needs a reason")
            mathml.check(revision["reason"], f"{where}: publication revision reason", math=False)
            if c["result"]["outcome"] == "unresolved":
                _require(revision["to_status"] == "unresolved", f"{where}: unresolved correction status does not match its finding")
                allow_unresolved.add(c["id"])
            elif c["result"]["outcome"] == "no_defect_found":
                _require(revision["to_status"] == "rejected", f"{where}: rejected correction status does not match its finding")
                allow_rejected.add(c["id"])
            elif c["result"]["outcome"] == "defect_found":
                _require(revision["to_status"] in {"open", "confirmed"} and
                         revision["to_status"] == c["result"].get("status"),
                         f"{where}: positive correction status does not match its finding")
                corrective_positive.add(c["id"])
                if revision["from_status"] in {"unresolved", "rejected"}:
                    restored_positive.add(c["id"])
            else:
                raise BuildError(f"{where}: {c['label']}: unsupported status correction outcome")
            _require(c.get("unresolved_context") is None,
                     f"{where}: a corrective unresolved finding is the former primary finding, not unresolved context")
        elif provenance is not None:
            _require(isinstance(provenance, dict) and set(provenance) == {"status", "revision_version"} and
                     provenance.get("status") in PUBLICATION_REVISION_STATUSES and
                     re.fullmatch(r"\d+(?:\.\d+)*", provenance.get("revision_version", "")) is not None,
                     f"{where}: {c['label']}: status_provenance needs a supported status and prior correction version")
            outcome = c["result"]["outcome"]
            matches = ((provenance["status"] in {"open", "confirmed"} and outcome == "defect_found" and
                        c["result"].get("status") == provenance["status"]) or
                       (provenance["status"] == "unresolved" and outcome == "unresolved") or
                       (provenance["status"] == "rejected" and outcome == "no_defect_found"))
            _require(matches and c.get("unresolved_context") is None,
                     f"{where}: {c['label']}: carried status does not match the finding or cannot be unresolved context")
            if provenance["status"] in {"open", "confirmed"}:
                corrective_positive.add(c["id"])
            elif provenance["status"] == "unresolved":
                allow_unresolved.add(c["id"])
            elif provenance["status"] == "rejected":
                allow_rejected.add(c["id"])
        elif c["result"]["outcome"] == "unresolved":
            context = c.get("unresolved_context")
            _require(isinstance(context, dict) and set(context) == {"anchor_claim_id"},
                     f"{where}: {c['label']}: unresolved material must be explicitly linked as context")
            _require(context["anchor_claim_id"] == rec["primary_claim_id"] and c["id"] != rec["primary_claim_id"],
                     f"{where}: {c['label']}: unresolved material cannot be the principal claim or support another claim")
            _require(c["role"] == "secondary", f"{where}: {c['label']}: unresolved context must be clearly secondary")
        else:
            _require(c.get("unresolved_context") is None,
                     f"{where}: only an unresolved claim can be labelled as context")

    # Reuse the strict v2 scientific/public-data validator without changing the old schemas.
    legacy = copy.deepcopy(rec)
    legacy["schema"] = 2
    legacy.pop("primary_claim_id", None)
    legacy.pop("outreach", None)
    legacy.pop("formal_checks", None)
    for item in legacy["history"]:
        if "pull_request" in item:
            url = item.pop("pull_request")
            _require(isinstance(url, str) and re.fullmatch(
                r"https://github\.com/[A-Za-z0-9-]+/[A-Za-z0-9_.-]+/pull/[1-9][0-9]*", url
            ) is not None, f"{where}: history pull_request must be a GitHub pull request URL")
    for c in legacy["claims"]:
        c.pop("unresolved_context", None)
        c.pop("publication_revision", None)
        c.pop("status_provenance", None)
    for c in legacy["claims"]:
        if "author_response" not in c:
            c["author_response"] = {"position": "no_reply", "basis": "none", "counts": False}
        else:
            # Schema 3 deliberately publishes position only. Supply non-public compatibility fields
            # solely to the frozen schema-2 scientific validator.
            position = c["author_response"]["position"]
            c["author_response"] = {"position": position, "basis": "none", "counts": False}
            if position in {"agrees", "partly_agrees", "disagrees"}:
                c["author_response"]["responder"] = "some"
    for change in legacy["changelog"]:
        change.pop("revision_type", None)
    legacy["kind"] = "defect" if rec["kind"] == "status_correction" else rec["kind"]
    validate_record_v2(legacy, rid, version, allow_unresolved, allow_rejected,
                       public_position_only=True, unresolved_reasons=UNRESOLVED_REASONS_V3,
                       skip_hostile_claim_ids=corrective_positive - restored_positive)

    current_defect = any(c["result"]["outcome"] == "defect_found" for c in claims)
    current_negative = any(c["result"]["outcome"] == "no_defect_found" and
                           not c.get("publication_revision") and not c.get("status_provenance") for c in claims)
    expected_kind = "defect" if current_defect else ("negative" if current_negative else "status_correction")
    _require(rec["kind"] == expected_kind,
             f"{where}: kind must describe the current projection as {expected_kind!r}, not its former finding")

    primary = next(c for c in claims if c["id"] == rec["primary_claim_id"])
    if any(c["result"]["outcome"] == "unresolved" and not c.get("publication_revision") and
           not c.get("status_provenance") for c in claims):
        _require(primary["result"]["outcome"] == "defect_found" and
                 primary["result"].get("status") in {"open", "confirmed"} and primary["role"] == "main" and
                 sum(c["role"] == "main" for c in claims) == 1,
                 f"{where}: unresolved context requires a qualifying positive finding about the same paper")
    validate_formal_checks(rec, rid, version, static_root)


def context_claims_retired_by_correction(prior, current):
    corrected_nonpositive = {claim["id"] for claim in current.get("claims", [])
                             if (claim.get("publication_revision") or {}).get("to_status") in {"unresolved", "rejected"}}
    return {claim["id"] for claim in prior.get("claims", [])
            if (claim.get("unresolved_context") or {}).get("anchor_claim_id") in corrected_nonpositive}


from source_revision import confirmed_source_update


def validate_record_history(records, verified, croot=None):
    """New versions preserve every prior claim and corrections retain an Open-origin lineage."""
    hashes = {(kind, rid, version): digest for kind, rid, version, digest in verified}
    verified_map = hashes
    by_version = {rec["version"]: rec for rec in records}
    historical_bridge = validate_historical_schema2_bridge(records, verified, croot)
    for rec in records:
        if rec.get("schema") != 3:
            continue
        preceding = [item for item in records if vkey(item["version"]) < vkey(rec["version"])]
        if preceding:
            nearest = max(preceding, key=lambda item: vkey(item["version"]))
            prior_claim_ids = {item["id"] for item in nearest["claims"]}
            current_claim_ids = {item["id"] for item in rec["claims"]}
            retired_context = context_claims_retired_by_correction(nearest, rec)
            _require(prior_claim_ids - retired_context <= current_claim_ids,
                     f"record {rec['public_id']} v{rec['version']}: a previously public claim was removed from the current projection")
            versions = {item["version"] for item in preceding}
            changelog_versions = [item["version"] for item in rec["changelog"]]
            _require(len(changelog_versions) == len(set(changelog_versions)) and versions <= set(changelog_versions),
                     f"record {rec['public_id']} v{rec['version']}: changelog must retain a link for every prior public version")
            previous_by_id = {item["id"]: item for item in nearest["claims"]}
            current_by_id = {item["id"]: item for item in rec["claims"]}
            for claim_id in prior_claim_ids & current_claim_ids:
                old_claim, current_claim = previous_by_id[claim_id], current_by_id[claim_id]
                if public_claim_status(old_claim) != public_claim_status(current_claim):
                    _require(current_claim.get("publication_revision"),
                             f"record {rec['public_id']} v{rec['version']}: a public claim status changed without a visible publication_revision")
                old_correction = old_claim.get("publication_revision") or old_claim.get("status_provenance")
                if old_correction and not current_claim.get("publication_revision"):
                    origin_version = (old_correction.get("revision_version") if old_claim.get("status_provenance")
                                      else nearest["version"])
                    _require(current_claim.get("status_provenance") ==
                             {"status": public_claim_status(old_claim), "revision_version": origin_version},
                             f"record {rec['public_id']} v{rec['version']}: corrected status needs explicit carry-forward provenance")
                elif not old_correction:
                    carried_bridge = (historical_bridge and rec["version"] == "1.3" and
                                      rec["public_id"] in HISTORICAL_SCHEMA2_BRIDGE and
                                      current_claim.get("status_provenance") in (
                                          {"status": "open", "revision_version": "1.1"},
                                          {"status": "confirmed", "revision_version": "1.1"}))
                    _require(carried_bridge or current_claim.get("status_provenance") is None,
                             f"record {rec['public_id']} v{rec['version']}: status provenance has no prior public correction")
                if not current_claim.get("publication_revision"):
                    lifecycle_fields = {"author_response", "evidence", "vor_check", "publication_revision", "status_provenance"}
                    old_content = {key: value for key, value in old_claim.items() if key not in lifecycle_fields}
                    current_content = {key: value for key, value in current_claim.items() if key not in lifecycle_fields}
                    _require(current_content == old_content,
                             f"record {rec['public_id']} v{rec['version']}: a previously public claim changed without publication_revision")
                change = next((item for item in rec["changelog"] if item["version"] == rec["version"]), None)
                if current_claim.get("publication_revision"):
                    _require(change and change.get("revision_type") in REVISION_TYPES,
                             f"record {rec['public_id']} v{rec['version']}: publication_revision needs a dated revision_type changelog entry")
                    _require(bool(change.get("our_correction")) == (change["revision_type"] == "error_correction"),
                             f"record {rec['public_id']} v{rec['version']}: our_correction must distinguish an error from a status update")
        for claim in rec["claims"]:
            revision = claim.get("publication_revision")
            provenance = claim.get("status_provenance")
            if provenance:
                origins = []
                for candidate in preceding:
                    origin_claim = next((item for item in candidate["claims"] if item["id"] == claim["id"]), None)
                    if origin_claim and origin_claim.get("publication_revision"):
                        origins.append((candidate, origin_claim))
                latest_origin = max(origins, key=lambda item: vkey(item[0]["version"])) if origins else None
                carried_bridge = (historical_bridge and rec["version"] == "1.3" and
                                  rec["public_id"] in HISTORICAL_SCHEMA2_BRIDGE and
                                  provenance in ({"status": "open", "revision_version": "1.1"},
                                                 {"status": "confirmed", "revision_version": "1.1"}))
                legacy_origin = (rec["version"] not in {"1.3"} and
                                 rec["public_id"] in HISTORICAL_SCHEMA3_ORIGINS and
                                 claim["id"] in HISTORICAL_SCHEMA3_ORIGINS[rec["public_id"]] and
                                 provenance in ({"status": "open", "revision_version": "1.1"},
                                                {"status": "confirmed", "revision_version": "1.1"}) and
                                 verified_map.get(("record", rec["public_id"], "1.3")) ==
                                 HISTORICAL_SCHEMA3_ORIGINS[rec["public_id"]][claim["id"]]["1.3"][0])
                _require(carried_bridge or legacy_origin or (latest_origin is not None and
                                            provenance["revision_version"] == latest_origin[0]["version"] and
                                            provenance["status"] == public_claim_status(latest_origin[1])),
                         f"record {rec['public_id']} v{rec['version']}: carried status must point to its latest public correction")
            if not revision:
                continue
            rid, version = rec["public_id"], rec["version"]
            prior = by_version.get(revision["from_version"])
            preceding = [item for item in records if vkey(item["version"]) < vkey(version)]
            nearest = max(preceding, key=lambda item: vkey(item["version"])) if preceding else None
            _require(prior is not None and nearest is prior,
                     f"record {rid} v{version}: correction must refer to the immediately preceding public version")
            _require(prior.get("schema") in {2, 3},
                     f"record {rid} v{version}: correction prior version has no supported Open status")
            _require(prior["work"] == rec["work"],
                     f"record {rid} v{version}: correction must retain the same paper/work identity")
            prior_claim = next((item for item in prior["claims"] if item["id"] == claim["id"]), None)
            _require(prior_claim is not None and public_claim_status(prior_claim) == revision["from_status"],
                     f"record {rid} v{version}: correction prior status does not match its immediately preceding public version")
            prior_hash = hashes.get(("record", rid, revision["from_version"]))
            _require(prior_hash == revision["prior_sha256"],
                     f"record {rid} v{version}: correction does not match the exact prior public JSON hash")
            _require(rec["released"] > prior["released"],
                     f"record {rid} v{version}: correction release date must follow the prior version")
            correction_entry = next((ch for ch in rec["changelog"] if ch["version"] == version), None)
            _require(correction_entry and correction_entry.get("revision_type") in REVISION_TYPES,
                     f"record {rid} v{version}: correction needs a dated revision_type changelog entry")
            successor = rec
            lineage = prior
            seen = set()
            while True:
                _require(lineage["version"] not in seen, f"record {rid} v{version}: correction lineage has a cycle")
                seen.add(lineage["version"])
                lineage_claim = next((item for item in lineage["claims"] if item["id"] == claim["id"]), None)
                _require(lineage_claim is not None and lineage.get("work") == rec.get("work"),
                         f"record {rid} v{version}: correction lineage changed paper or claim identity")
                provenance = lineage_claim.get("status_provenance")
                if provenance:
                    origin = by_version.get(provenance["revision_version"])
                    origin_claim = next((item for item in origin["claims"] if item["id"] == claim["id"]), None) if origin else None
                    legacy_origin = HISTORICAL_SCHEMA3_ORIGINS.get(rid, {}).get(claim["id"], {}).get(provenance["revision_version"])
                    if legacy_origin is None and provenance["revision_version"] in HISTORICAL_SCHEMA2_BRIDGE.get(rid, {}):
                        legacy_hash = HISTORICAL_SCHEMA2_BRIDGE[rid][provenance["revision_version"]][0]
                        legacy_status = ("open" if rid == "TA-2026-016" or provenance["revision_version"] == "1.0"
                                         else "confirmed")
                        legacy_origin = (legacy_hash, legacy_status)
                    if legacy_origin and origin_claim is not None and not origin_claim.get("publication_revision"):
                        _require(hashes.get(("record", rid, provenance["revision_version"])) == legacy_origin[0] and
                                 public_claim_status(origin_claim) == provenance["status"] == public_claim_status(lineage_claim) == legacy_origin[1],
                                 f"record {rid} v{version}: carried status does not match its pinned schema-3 historical origin")
                        if legacy_origin[1] == "confirmed":
                            anchor = by_version.get("1.0")
                            anchor_claim = next((item for item in anchor["claims"] if item["id"] == claim["id"]), None) if anchor else None
                            _require(hashes.get(("record", rid, "1.0")) == HISTORICAL_SCHEMA2_BRIDGE[rid]["1.0"][0] and
                                     anchor_claim is not None and public_claim_status(anchor_claim) == "open",
                                     f"record {rid} v{version}: confirmed historical origin lacks its pinned Open v1.0 anchor")
                        break
                    _require(origin is not None and origin_claim is not None and
                             origin_claim.get("publication_revision") and
                             public_claim_status(origin_claim) == provenance["status"] == public_claim_status(lineage_claim),
                             f"record {rid} v{version}: carried correction status has no matching public correction origin")
                    lineage = origin
                    continue
                prior_revision = lineage_claim.get("publication_revision")
                if not prior_revision:
                    legacy_node = (HISTORICAL_SCHEMA2_BRIDGE.get(rid, {}).get(lineage["version"]) or
                                   HISTORICAL_SCHEMA3_ORIGINS.get(rid, {}).get(claim["id"], {}).get(lineage["version"]))
                    if legacy_node:
                        legacy_status = (legacy_node[1] if lineage["version"] == "1.3" else
                                          ("open" if rid == "TA-2026-016" or lineage["version"] == "1.0" else "confirmed"))
                        _require(hashes.get(("record", rid, lineage["version"])) == legacy_node[0] and
                                 public_claim_status(lineage_claim) == legacy_status,
                                 f"record {rid} v{version}: legacy correction lineage node is not the exact pinned public state")
                    virtual_historical_anchor = (rid == "TA-2026-018" and claim["id"] == "c2" and
                                                 lineage["version"] == "1.2" and legacy_node is not None and
                                                 public_claim_status(lineage_claim) == "confirmed" and
                                                 hashes.get(("record", rid, "1.0")) == HISTORICAL_SCHEMA2_BRIDGE[rid]["1.0"][0] and
                                                 public_claim_status(lineage_claim) == "confirmed")
                    verified_update = confirmed_source_update(lineage, successor, claim["id"], hashes.get(("record", rid, lineage["version"])))
                    _require(verified_update or virtual_historical_anchor or (lineage.get("schema") in {2, 3} and
                                                           lineage_claim["result"]["outcome"] == "defect_found" and
                                                           lineage_claim["result"].get("status") == "open"),
                             f"record {rid} v{version}: correction lineage must lead to an originally public Open finding")
                    break
                successor = lineage
                lineage = by_version.get(prior_revision["from_version"])
                _require(lineage is not None,
                         f"record {rid} v{version}: correction lineage prior version is missing")


def public_claim_status(claim):
    revision = claim.get("publication_revision") or {}
    if revision:
        return revision["to_status"]
    provenance = claim.get("status_provenance") or {}
    if provenance:
        return provenance["status"]
    outcome = claim["result"]["outcome"]
    if outcome == "defect_found":
        return claim["result"].get("status")
    if outcome == "unresolved":
        return "unresolved"
    if outcome == "no_defect_found":
        return "negative_audit"
    return outcome


def validate_claim_v2(c, record_where, settled, allow_unresolved_only=False, corrective_rejected=False,
                      public_position_only=False, unresolved_reasons=None, require_hostile=True):
    where = f"{record_where}: {c.get('label', '?')}"
    unknown = set(c) - CLAIM_KEYS_V2
    _require(not unknown, f"{where}: unknown fields {sorted(unknown)}")
    missing = (CLAIM_KEYS_V2 - {"novelty"}) - set(c)
    _require(not missing, f"{where}: missing fields {sorted(missing)}")
    _require(c["kind"] in CLAIM_KINDS and c["role"] in ROLES, f"{where}: bad claim kind or role")
    mathml.check(c["label"], f"{where}: label", math=False)
    mathml.check(c["page"], f"{where}: page", math=False)
    for field in ("gist", "statement", "quantifiers"):
        mathml.check(c[field], f"{where}: {field}", math=True)
    _require(isinstance(c["conditions"], list), f"{where}: conditions must be a list")
    for x in c["conditions"]:
        mathml.check(x, f"{where}: condition", math=True)
    vor = c["vor_check"]
    _require(vor.get("level") in VOR_LEVELS, f"{where}: bad VOR level")
    _keys(vor, {"level", "pages", "detail"}, f"{where}: source check")
    mathml.check(vor["pages"], f"{where}: source pages", math=False)
    mathml.check(vor["detail"], f"{where}: source check", math=False)
    res = c["result"]
    _require(res.get("outcome") in RESULT_KEYS_V2, f"{where}: bad outcome {res.get('outcome')!r}")
    _keys(res, RESULT_KEYS_V2[res["outcome"]], f"{where}: result")
    mathml.check(res["summary"], f"{where}: summary", math=True)
    outcome = res["outcome"]
    if outcome == "unresolved":
        _require(settled or allow_unresolved_only,
                 f"{where}: an unresolved claim needs a qualifying positive context or a prior-public Open correction")
        _require(res.get("unresolved_reason") in (unresolved_reasons or UNRESOLVED_REASONS_V2) and res.get("detail") and res.get("limits"),
                 f"{where}: an unresolved claim needs a reason, a description and its limits")
        mathml.check(res["detail"], f"{where}: detail", math=True)
        mathml.check(res["limits"], f"{where}: limits", math=True)
    elif outcome == "no_defect_found":
        if corrective_rejected:
            _require(res.get("depth") in {"claim_check", "deep_audit"},
                     f"{where}: a rejected former Open finding needs a scoped refuting review")
        else:
            _require(res.get("depth") == "deep_audit", f"{where}: named negative audits must be deep audits")
        _require(res.get("search_scope") and res.get("limits"), f"{where}: a negative audit needs a search scope and limits")
        mathml.check(res["search_scope"], f"{where}: search scope", math=True)
        mathml.check(res["limits"], f"{where}: limits", math=True)
        _require(vor["level"] in {"full", "partial"}, f"{where}: named records need a full or partial source check")
    elif outcome == "defect_found":
        _require(res.get("status") in {"open", "confirmed"}, f"{where}: a defect's status must be open or confirmed")
        _require(res.get("defect_class") in DEFECT_CLASSES, f"{where}: bad defect class")
        _require(res.get("affects") in AFFECTS, f"{where}: bad 'affects'")
        _require(res.get("depth") == "deep_audit", f"{where}: named defects must come from a deep audit")
        for key in ("witness", "argument"):
            _require(res.get(key), f"{where}: a defect needs '{key}'")
            mathml.check(res[key], f"{where}: {key}", math=True)
        _require(res.get("not_claimed"), f"{where}: a defect needs a 'not claimed' list")
        for x in res["not_claimed"]:
            mathml.check(x, f"{where}: not claimed", math=True)
        _require(res.get("repair") in REPAIRS, f"{where}: bad repair value")
        if res.get("repair_note"):
            mathml.check(res["repair_note"], f"{where}: repair note", math=True)
        _require(vor["level"] in {"full", "partial"}, f"{where}: named records need a full or partial source check")
    else:
        raise BuildError(f"{where}: outcome {outcome!r} cannot be published as a named record")

    evidence = c["evidence"]
    _require(isinstance(evidence, list), f"{where}: evidence must be a list")
    for e in evidence:
        _require(set(e) <= EVIDENCE_KEYS_V2 and {"type", "date", "detail"} <= set(e),
                 f"{where}: evidence item needs type, date and detail")
        _require(e["type"] in EVIDENCE_TYPES_V2, f"{where}: evidence type {e['type']!r} is not recognised "
                 "(author agreement belongs in author_response)")
        _require(re.fullmatch(DATE_RE, e["date"]) is not None, f"{where}: evidence date must be YYYY-MM or YYYY-MM-DD")
        mathml.check(e["detail"], f"{where}: evidence detail", math=True)
        if e["type"] == "hostile_ai_recheck":
            _require(e.get("session") in {"blind", "informed"}, f"{where}: an AI recheck needs its session type")
        if e["type"] == "external_check":
            _require(e.get("identity") in {"named", "anonymous"}, f"{where}: an external check needs its identity")
    types = {e["type"] for e in evidence}

    ar = c["author_response"]
    _require(set(ar) <= RESPONSE_KEYS_V2 and {"position", "counts", "basis"} <= set(ar),
             f"{where}: author response needs position, basis and counts")
    _require(ar["position"] in POSITIONS_V2, f"{where}: bad author position {ar['position']!r}")
    _require(ar["basis"] in RESPONSE_BASES, f"{where}: bad author response basis")
    _require(isinstance(ar["counts"], bool), f"{where}: counts must be true or false")
    active = ar["position"] in {"agrees", "partly_agrees", "disagrees"}
    if active:
        _require(ar.get("responder") in RESPONDERS, f"{where}: an author response needs its responder")
    else:
        _require(not ({"responder", "covers", "assessment"} & set(ar)),
                 f"{where}: a {ar['position']} response has no responder, covers or assessment")
    if ar.get("covers") is not None:
        mathml.check(ar["covers"], f"{where}: covers", math=True)
    if ar["position"] in {"disagrees", "partly_agrees"} and not public_position_only:
        _require(ar.get("assessment"), f"{where}: a disagreeing or partly agreeing response needs our assessment of it")
    if ar.get("assessment") is not None:
        _require(ar["position"] in {"disagrees", "partly_agrees"}, f"{where}: an assessment is only for a disagreeing or partly agreeing response")
        mathml.check(ar["assessment"], f"{where}: assessment", math=True)
    _require(ar["counts"] == (ar["position"] == "agrees" and ar["basis"] == "original"),
             f"{where}: an author response counts only as an agreement recorded from the authors' own written reply")

    if outcome == "defect_found":
        if require_hostile:
            _require("hostile_ai_recheck" in types, f"{where}: a defect needs a separate-session hostile AI recheck")
        if res["status"] == "confirmed":
            kinds = types | ({"author_agreement"} if ar["counts"] else set())
            _require(len(kinds) >= 2 and kinds & HUMAN_KINDS,
                     f"{where}: confirmed needs two kinds of evidence, at least one by a human")


def validate_snapshot_shape(snap, stem):
    unknown = set(snap) - SNAPSHOT_KEYS
    _require(not unknown, f"snapshot {stem}: unknown fields {sorted(unknown)}")
    _require(snap["snapshot"] == stem, f"snapshot {stem}: name mismatch")
    _require(not snap.get("sample"), f"snapshot {stem}: sample flag: only real content may be released")
    for metric in snap.get("examined_by_track", {}):
        _require(metric in {"M01", "M02", "M03", "M04"},
                 f"snapshot {stem}: track breakdowns that include unreleased work are allowed only for M01-M04")


def validate_fulltext_fragment(fragment, where):
    tags = {"div", "p", "span", "br", "a", "img", "sub", "sup", "ul", "ol", "li", "table",
            "tbody", "thead", "tr", "td", "th", "hr", "em", "strong", "blockquote", "pre",
            "center", "h1", "h2", "h3", "h4", "h5", "h6", "style"}
    attrs = {"class", "id", "href", "src", "alt", "colspan", "rowspan", "scope"}
    css_props = {"align-items", "border", "border-bottom", "border-collapse", "border-left", "border-right",
                 "border-spacing", "border-top", "clear", "display", "float", "font", "font-family", "font-size",
                 "font-style", "font-weight", "grid-template-columns", "height", "hyphens", "line-height",
                 "list-style-type", "margin", "margin-bottom", "margin-left", "margin-right", "margin-top",
                 "max-width", "overflow-wrap", "padding", "padding-left", "padding-right", "position", "row-gap",
                 "text-align", "text-decoration", "text-indent", "vertical-align", "white-space", "width",
                 "word-break", "word-wrap"}

    class Checker(HTMLParser):
        def __init__(self):
            super().__init__(convert_charrefs=True)
            self.stack = []
            self.styles = []

        def handle_starttag(self, tag, values):
            _require(tag in tags, f"{where}: disallowed full-text HTML element <{tag}>")
            pairs = dict(values)
            _require(len(pairs) == len(values) and set(pairs) <= attrs,
                     f"{where}: disallowed or duplicate full-text HTML attributes")
            if tag == "style":
                _require(not pairs and not self.styles, f"{where}: full-text CSS has invalid attributes or duplicates")
            if tag == "a" and "href" in pairs:
                href = pairs["href"]
                _require((href.startswith("https://") and urlsplit(href).netloc and
                          not urlsplit(href).username and not urlsplit(href).password) or
                          re.fullmatch(r"#[A-Za-z0-9_.:-]+", href) is not None,
                         f"{where}: unsafe full-text hyperlink")
            if tag == "img":
                src, alt = pairs.get("src", ""), pairs.get("alt", "")
                match = re.fullmatch(r"data:image/png;base64,([A-Za-z0-9+/]+={0,2})", src)
                _require(bool(alt.strip()) and match is not None,
                         f"{where}: math images must be self-contained PNGs with alternative text")
                try:
                    raw = base64.b64decode(match.group(1), validate=True)
                except (ValueError, TypeError):
                    raw = b""
                _require(raw.startswith(b"\x89PNG\r\n\x1a\n") and len(raw) <= 250_000,
                         f"{where}: invalid or oversized embedded math image")
            for key in ("class", "id"):
                if key in pairs:
                    _require(re.fullmatch(r"[A-Za-z0-9 _.-]+", pairs[key]) is not None,
                             f"{where}: unsafe HTML {key}")
            if tag not in {"br", "img", "hr"}:
                self.stack.append(tag)

        def handle_startendtag(self, tag, values):
            self.handle_starttag(tag, values)
            if tag not in {"br", "img", "hr"}:
                self.handle_endtag(tag)

        def handle_endtag(self, tag):
            if tag in {"br", "img", "hr"}:
                return
            _require(bool(self.stack) and self.stack[-1] == tag,
                     f"{where}: malformed full-text HTML structure")
            self.stack.pop()

        def handle_data(self, data):
            if self.stack and self.stack[-1] == "style":
                self.styles.append(data)

        def unknown_decl(self, data):
            raise BuildError(f"{where}: declarations are not allowed in full-text HTML")

    _require(not re.search(r"W-\d{4}|[A-Za-z]:\\|[A-Za-z]:/(?:Users|Windows|Program Files)|/Users/|/home/\w|\.tex\b|name\s*=\s*['\"]src", fragment, re.I),
             f"{where}: full-text HTML leaks a private path, internal ID, or TeX source marker")
    _require(not re.search(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f\ufffd]|&#(?:0*(?:18|19)|x0*(?:12|13));?", fragment, re.I),
             f"{where}: full-text HTML contains an unmapped control or replacement character")
    checker = Checker()
    try:
        checker.feed(fragment)
        checker.close()
    except BuildError:
        raise
    except Exception as exc:
        raise BuildError(f"{where}: malformed full-text HTML: {exc}") from None
    _require(not checker.stack and len(checker.styles) == 1,
             f"{where}: full-text HTML is incomplete or missing its scoped style")
    css = checker.styles[0]
    _require(not re.search(r"@|url\s*\(|expression\s*\(|javascript:|\\|</style|[<>]", css, re.I),
             f"{where}: unsafe full-text CSS")
    rules = re.findall(r"([^{}]+)\{([^{}]*)\}", css)
    _require(rules and len("".join(a + b for a, b in rules).strip()) >= len(css.strip()) * .90,
             f"{where}: malformed full-text CSS")
    for selector, declarations in rules:
        _require(all(item.strip().startswith(".report-fulltext-rendered") for item in selector.split(",")) and
                 re.fullmatch(r"[A-Za-z0-9_.:# >+~,*\[\]-]+", selector.strip()) is not None,
                 f"{where}: full-text CSS selectors are not scoped")
        for declaration in declarations.split(";"):
            if not declaration.strip():
                continue
            prop, sep, value = declaration.partition(":")
            _require(bool(sep) and prop.strip().lower() in css_props and
                     re.fullmatch(r"[A-Za-z0-9 .%#()_'\"/,+-]+", value.strip()) is not None,
                     f"{where}: full-text CSS contains a disallowed declaration")


def render_fulltext_fragment(fragment):
    """Render reviewed report LaTeX and retain scrolling for legacy images."""
    fragment = report_math.render(fragment)
    pre = re.compile(r"(<pre\s+class=['\"]report-full-text-body['\"]\s*>)(.*?)(</pre>)", re.I | re.S)

    def normalize_pre(match):
        text = match.group(2).replace("\r\n", "\n").replace("\r", "\n")
        text = re.sub(r"[ \t]{2,}", " ", text)
        lines = [line.strip() for line in text.split("\n")]
        normalized = []
        blank = False
        for line in lines:
            if not line:
                if normalized and not blank:
                    normalized.append("")
                blank = True
            else:
                normalized.append(line)
                blank = False
        return match.group(1) + "\n".join(normalized).strip() + match.group(3)

    fragment = pre.sub(normalize_pre, fragment)
    pattern = re.compile(r"(<div\s+class=['\"](?:[^'\"]*\s)?math-display(?:\s[^'\"]*)?['\"]\s*>.*?</div>)", re.I | re.S)

    def wrap(match):
        block = match.group(1)
        if not re.search(r"<(?:img|math)\b", block, re.I):
            return block
        return ('<div class="report-equation-scroll" tabindex="0" role="region" '
                'aria-label="Scrollable equation"><span class="report-equation-scroll-hint">'
                'Scroll horizontally if needed</span><div class="report-equation-scroll-inner">' +
                block + '</div></div>')

    return pattern.sub(wrap, fragment)


def validate_scholarly_report(report, report_id, edition, records):
    where = f"scholarly report {report_id} v{edition}"
    _require(isinstance(report, dict) and set(report) <= SCHOLARLY_REPORT_KEYS and
             SCHOLARLY_REPORT_KEYS - SCHOLARLY_REPORT_OPTIONAL_KEYS <= set(report),
             f"{where}: unexpected or missing fields")
    _require(report.get("schema") in {1, 2}, f"{where}: unsupported schema")
    _require(SCHOLARLY_REPORT_ID_RE.fullmatch(report_id) is not None and
             re.fullmatch(r"\d+(?:\.\d+)*", edition) is not None,
             f"{where}: malformed report identity or edition")
    _require(SCHOLARLY_REPORT_NUMBER_RE.fullmatch(report.get("report_number", report.get("case_id", ""))) is not None,
             f"{where}: malformed technical-report number")
    for key in ("case_id", "case_version", "note_path", "title"):
        _require(isinstance(report.get(key), str) and report[key].strip(), f"{where}: {key} is required")
    if report["schema"] == 1:
        _require(isinstance(report.get("abstract"), str) and report["abstract"].strip(),
                 f"{where}: abstract is required for schema 1")
    case_versions = records.get(report["case_id"], [])
    case_record = next((item for item in case_versions if item["version"] == report["case_version"]), None)
    _require(case_record is not None, f"{where}: source case version does not exist")
    note = next((item for item in case_record.get("technical_notes", [])
                 if item["path"] == report["note_path"]), None)
    _require(note is not None, f"{where}: source case version does not bind this technical note")
    _require(note["version"] == edition and
             TECH_NOTE_PATH_RE.fullmatch(report["note_path"]) is not None,
             f"{where}: report edition does not match a stable, versioned PDF path")
    if report["schema"] == 2:
        exact_note_dates = [version["released"] for version in case_versions
                            if any(item.get("path") == report["note_path"]
                                   for item in version.get("technical_notes", []))]
        _require(exact_note_dates and report.get("public_release_date") == min(exact_note_dates),
                 f"{where}: public release date must be the earliest exact release of this PDF")
        _require(report.get("disposition") in {"report", "correction", "presentation_alias", "superseded"},
                 f"{where}: invalid report disposition")
        _require(isinstance(report.get("authors"), list) and report["authors"] and
                 all(isinstance(author, str) and author.strip() for author in report["authors"]),
                 f"{where}: authors must be a nonempty list of verified names")
        _require(report.get("author_basis") in {"printed_byline", "pdf_metadata", "release_author_attribution"},
                 f"{where}: authors require an explicit source")
        _require(isinstance(report.get("printed_edition"), str) and
                 re.fullmatch(r"\d+(?:\.\d+)*", report["printed_edition"]) is not None and
                 isinstance(report.get("issued_on"), str) and
                 re.fullmatch(r"\d{4}-\d{2}-\d{2}", report["issued_on"]) is not None and
                 isinstance(report.get("public_release_date"), str) and
                 re.fullmatch(r"\d{4}-\d{2}-\d{2}", report["public_release_date"]) is not None,
                 f"{where}: printed and file editions plus issue/public-release dates must be explicit")
        _require(report.get("access") in {"author_abstract", "full_text_pdf", "full_text_html"},
                 f"{where}: document access route is required")
        if report["access"] == "author_abstract":
            _require(report.get("abstract_basis") in {"verbatim_pdf", "author_approved"},
                     f"{where}: an author abstract must identify its provenance")
            _require(isinstance(report.get("abstract"), str) and report["abstract"].strip(),
                     f"{where}: author-abstract access requires the sourced abstract")
        else:
            _require("abstract_basis" not in report and not report.get("abstract"),
                     f"{where}: a non-abstract access route cannot assert abstract provenance")
        if report["access"] == "full_text_pdf":
            _require("abstract" not in report or not report["abstract"].strip(),
                     f"{where}: a direct-PDF report cannot carry a fabricated abstract")
        if report["access"] == "full_text_html":
            _require(isinstance(report.get("full_text_html"), str) and report["full_text_html"].strip() and
                     re.fullmatch(r"[0-9a-f]{64}", report.get("full_text_sha256", "")) is not None and
                     sha256_bytes(report["full_text_html"].encode("utf-8")) == report["full_text_sha256"],
                     f"{where}: full-text HTML needs complete text and its bound SHA-256")
            fragment = report["full_text_html"]
            validate_fulltext_fragment(fragment, where)
        if report.get("access") == "author_abstract" and report.get("abstract_basis") in {"verbatim_pdf", "author_approved"}:
            _require(isinstance(report.get("abstract"), str) and report["abstract"].strip(),
                     f"{where}: sourced abstract is required")
        if report["disposition"] == "presentation_alias":
            _require(isinstance(report.get("presentation_alias_of"), str) and report["presentation_alias_of"].strip(),
                     f"{where}: presentation aliases require an exact target")
        if report["disposition"] == "superseded":
            _require(isinstance(report.get("supersedes_report_id"), str) and report["supersedes_report_id"].strip(),
                     f"{where}: superseded reports require a target report ID")
        if report["disposition"] == "correction":
            _require(bool(report.get("supersedes_note_version") or report.get("supersedes_report_edition")),
                     f"{where}: corrections must identify the report or note edition they correct")
        if report.get("pdf_sha256") is not None:
            _require(re.fullmatch(r"[0-9a-f]{64}", report["pdf_sha256"]) is not None and
                     report["pdf_sha256"] == note.get("sha256"),
                     f"{where}: PDF hash differs from the released case binding")
    if report.get("reference_issue") is not None:
        _require(isinstance(report["reference_issue"], str) and
                 re.fullmatch(r"[A-Za-z0-9-]+", report["reference_issue"]) is not None,
                 f"{where}: invalid source-paper issue")
    for key in ("supersedes_note_version", "supersedes_report_edition"):
        if report.get(key) is not None:
            _require(isinstance(report[key], str) and re.fullmatch(r"\d+(?:\.\d+)*", report[key]) is not None and
                     vkey(report[key]) < vkey(edition), f"{where}: invalid {key}")
    if report.get("supersedes_note_version"):
        old_path = report["note_path"].rsplit("/", 1)[0] + f"/v{report['supersedes_note_version']}.pdf"
        _require(any(old_path == note["path"] for version in case_versions
                     for note in version.get("technical_notes", [])),
                 f"{where}: superseded technical-note edition is not in public case history")
    mathml.check(report["title"], f"{where}: title", math=False)
    if report.get("abstract"):
        mathml.check(report["abstract"], f"{where}: abstract", math=False)
        _require(len(report["abstract"].split()) >= 15, f"{where}: abstract is too short to describe the report")


def validate_scholarly_report_history(reports, records):
    report_numbers = {}
    note_paths = set()
    landing_paths = {}
    content_hashes = {}
    for report_id, editions in reports.items():
        editions.sort(key=lambda item: vkey(item["edition"]))
        editions = [item for item in editions if item.get("disposition", "report") in {"report", "correction"}]
        if not editions:
            continue
        _require(len({item["edition"] for item in editions}) == len(editions),
                 f"scholarly report {report_id}: duplicate edition")
        _require(len({item.get("report_number", item["case_id"]) for item in editions}) == 1,
                 f"scholarly report {report_id}: report number changed across editions")
        report_number = editions[0].get("report_number", editions[0]["case_id"])
        _require(report_number not in report_numbers,
                 f"technical-report number {report_number} is shared by distinct reports")
        report_numbers[report_number] = report_id
        for index, report in enumerate(editions):
            _require(report["note_path"] not in note_paths,
                     f"technical note {report['note_path']} is assigned to multiple scholarly reports")
            note_paths.add(report["note_path"])
            source_case = next(item for item in records[report["case_id"]]
                               if item["version"] == report["case_version"])
            bound_note = next(item for item in source_case["technical_notes"]
                              if item["path"] == report["note_path"])
            digest = report.get("pdf_sha256", bound_note.get("sha256"))
            if digest:
                _require(digest not in content_hashes,
                         f"scholarly report PDF content hash is indexed more than once: {digest}")
                content_hashes[digest] = (report_id, report["edition"])
            directory = report["note_path"].rsplit("/", 1)[0] + "/"
            _require(directory not in landing_paths or landing_paths[directory] == report_id,
                     f"scholarly report landing-page path is shared: {directory}")
            landing_paths[directory] = report_id
            if index:
                previous = editions[index - 1]
                _require(vkey(report["edition"]) > vkey(previous["edition"]),
                         f"scholarly report {report_id}: editions are not strictly increasing")
                _require(report.get("supersedes_report_edition") == previous["edition"],
                         f"scholarly report {report_id} v{report['edition']}: edition must identify the version it supersedes")
                _require(report["case_id"] == previous["case_id"] and
                         report.get("report_number", report["case_id"]) == previous.get("report_number", previous["case_id"]),
                         f"scholarly report {report_id}: report identity changed across editions")
            else:
                _require(not report.get("supersedes_report_edition"),
                         f"scholarly report {report_id}: first edition cannot supersede a later report edition")


def released_stats(content, as_of, include_legacy_no_reply=False):
    """Counts computable from the records released on or before as_of, read through claim_view."""
    recs = content.latest_all(as_of)
    s = {"papers": len(recs), "claims": 0, "deep": 0, "confirmed": 0, "open": 0, "negative": 0, "rejected": 0, "candidates": 0,
         "ai_blind": 0, "ai_informed": 0, "indep": 0, "external": 0,
         "vor_conf": {"full": 0, "partial": 0, "none": 0}, "vor_neg": {"full": 0, "partial": 0, "none": 0},
         "positions": {"agreed": 0, "partly_agreed": 0, "disagreed": 0, "none_yet": 0}, "notified": 0,
         "unresolved": 0, "previously_reported": 0, "calibration": 0,
         "corrections": {"credits_programme": 0, "none_stated": 0}, "our_corrections": 0,
         "papers_by_track": {t: 0 for t in TRACKS}, "claims_by_track": {t: 0 for t in TRACKS},
         "outcome_by_track": {t: {"confirmed": 0, "open": 0, "negative": 0, "rejected": 0} for t in TRACKS},
         "defect_class": {}, "affects": {}}
    pos_map = {"agrees": "agreed", "partly_agrees": "partly_agreed", "disagrees": "disagreed",
               "reviewing": "none_yet", "no_reply": "none_yet", "none_yet": "none_yet"}
    for r in recs:
        s["papers_by_track"][r["track"]] += 1
        outreach = (r.get("outreach") or {}).get("status")
        paper_notified = outreach in {"awaiting_substantive_response", "substantive_response_received"}
        for c in r["claims"]:
            view = claim_view(r, c)
            pos = view["response"]["position"]
            if r.get("schema") != 3:
                paper_notified = paper_notified or pos in {"agrees", "partly_agrees", "disagrees", "reviewing"}
                if include_legacy_no_reply:
                    paper_notified = paper_notified or pos == "no_reply"
            s["claims"] += 1
            s["claims_by_track"][r["track"]] += 1
            s["deep"] += c["result"].get("depth") == "deep_audit"
            lvl = c["vor_check"]["level"]
            if view["outcome"] == "unresolved":
                s["unresolved"] += 1
            elif view["outcome"] == "rejected":
                s["rejected"] += 1
                s["outcome_by_track"][r["track"]]["rejected"] += 1
            elif view["outcome"] == "defect_found":
                s["candidates"] += 1
                dc = DEFECT_CLASSES[c["result"]["defect_class"]]
                s["defect_class"][dc] = s["defect_class"].get(dc, 0) + 1
                af = "Main result" if c["result"]["affects"] == "main_result" else "Other"
                s["affects"][af] = s["affects"].get(af, 0) + 1
                if view["status"] != "confirmed":
                    s["open"] += 1
                    s["outcome_by_track"][r["track"]]["open"] += 1
                    continue
                # Everything below describes confirmed findings only: Open findings are not counted as confirmed.
                s["confirmed"] += 1
                s["outcome_by_track"][r["track"]]["confirmed"] += 1
                if c["result"].get("previously_reported"):
                    s["previously_reported"] += 1
                    s["calibration"] += 1
                sessions = {e.get("session") for e in view["evidence"] if e["type"] == "hostile_ai_recheck"}
                s["ai_blind"] += "blind" in sessions
                s["ai_informed"] += ("informed" in sessions and "blind" not in sessions)
                types = {e["type"] for e in view["evidence"]}
                s["indep"] += "researcher_reproduction" in types
                s["external"] += "external_check" in types
                if pos in pos_map:
                    s["positions"][pos_map[pos]] += 1
                s["vor_conf"][lvl] += 1
            else:
                s["negative"] += 1
                s["outcome_by_track"][r["track"]]["negative"] += 1
                s["vor_neg"][lvl] += 1
        s["notified"] += paper_notified
        corr = r.get("correction")
        if (corr and corr.get("state", "formal_correction_published") in {"public_revision_verified", "formal_correction_published"}
                and corr["relation"] == "after_notification" and corr["date"] <= as_of):
            s["corrections"][corr["attribution"]] += 1
        s["our_corrections"] += sum(1 for ch in r["changelog"] if ch.get("our_correction"))
    return s


def feasible_intervals(cells, total, lower):
    """Attacker's feasible range for each suppressed (None) cell: zeros are shown, so a suppressed cell is >= 1."""
    sup = [k for k, v in cells.items() if v is None]
    rest = total - sum(v for v in cells.values() if v is not None)
    lo = {k: max(1, lower.get(k, 0)) for k in sup}
    hi = {k: rest for k in sup}
    out = {}
    for k in sup:
        others = [j for j in sup if j != k]
        out[k] = (max(lo[k], rest - sum(hi[j] for j in others)), min(hi[k], rest - sum(lo[j] for j in others)))
    return out


def check_statistics(content):
    """Consistency, subset and reconciliation checks, plus the small-cell reconstruction audit."""
    prev_intervals = {}
    prev_totals = {}
    for snap in sorted(content.snapshots, key=lambda s: s["as_of"]):
        t = snap["totals"]
        tag = f"snapshot {snap['snapshot']}"
        m06 = t["M06"]
        conf = m06["confirmed"]
        _require(m06["open"] + conf + m06["unresolved"] + m06["rejected"] == t["M05"], f"{tag}: M06 does not partition M05")
        _require(m06["open_ai_supported"] <= m06["open"] and m06["confirmed_previously_reported"] <= conf,
                 f"{tag}: M06 sub-counts exceed their status")
        _require(sum(snap["unresolved_reasons"].values()) == m06["unresolved"], f"{tag}: unresolved reasons do not sum")
        m07 = sum(t["M07"].values())
        _require(m07 <= t["M04"] <= t["M03"] and t["M02"] <= t["M01"] and t["M02"] <= t["M03"],
                 f"{tag}: examined counts are not nested (M07 <= M04 <= M03; M02 <= M01, M03)")
        _require(sum(t["M08"].values()) <= conf and t["M09"] <= conf and t["M10"] <= conf,
                 f"{tag}: support counts must be subsets of confirmed claims")
        _require(sum(t["M11"].values()) == conf, f"{tag}: M11 does not partition confirmed claims")
        _require(sum(t["M13"].values()) <= conf, f"{tag}: M13 population exceeds confirmed claims")
        _require(snap["metrics_version"] in {"1.1", "1.2"},
                 f"{tag}: unsupported metrics version {snap['metrics_version']!r}")
        rs = released_stats(content, snap["as_of"], include_legacy_no_reply=snap["metrics_version"] == "1.1")
        checks = [
            ("M01", t["M01"], rs["papers"]), ("M02", t["M02"], rs["papers"]), ("M03", t["M03"], rs["claims"]),
            ("M04", t["M04"], rs["deep"]), ("M05", t["M05"], rs["candidates"] + rs["unresolved"] + rs["rejected"]),
            ("M06 confirmed", conf, rs["confirmed"]), ("M06 open", m06["open"], rs["open"]), ("M06 unresolved", m06["unresolved"], rs["unresolved"]),
            ("M06 rejected", m06["rejected"], rs["rejected"]),
            ("M07", m07, rs["negative"]), ("M08 blind", t["M08"]["blind"], rs["ai_blind"]),
            ("M08 informed", t["M08"]["informed"], rs["ai_informed"]), ("M09", t["M09"], rs["indep"]),
            ("M10", t["M10"], rs["external"]), ("M12", t["M12"], rs["notified"]),
        ]
        checks += [(f"M11 {k}", t["M11"][k], rs["vor_conf"][k]) for k in VOR_LEVELS]
        checks += [(f"M07 {k}", t["M07"]["vor_" + k], rs["vor_neg"][k]) for k in VOR_LEVELS]
        checks += [(f"M13 {k}", t["M13"][k], v) for k, v in rs["positions"].items()]
        for name, public, released in checks:
            _require(public >= released, f"{tag}: {name} = {public} is below the {released} shown by released records")
        for metric, cells in snap.get("examined_by_track", {}).items():
            if "mathematical_analysis" not in cells and not rs["papers_by_track"]["mathematical_analysis"]:
                cells = {**cells, "mathematical_analysis": 0}
            _require(set(cells) == set(TRACKS), f"{tag}: {metric} breakdown must list every track")
            for k, v in cells.items():
                _require(v is None or v == 0 or v >= 5,
                         f"{tag}: {metric} cell '{k}' = {v} is a small count and must be suppressed")
            lower = rs["papers_by_track"] if metric in {"M01", "M02"} else rs["claims_by_track"]
            iv = feasible_intervals(cells, t[metric], lower)
            prev = prev_intervals.get(metric)
            if prev is not None:
                d = t[metric] - prev_totals[metric]
                iv = {k: (max(a, prev[k][0]), min(b, prev[k][1] + d)) for k, (a, b) in iv.items()}
            for k, (a, b) in iv.items():
                _require(b - a + 1 >= 3, f"{tag}: {metric} cell '{k}' can be narrowed to [{a},{b}]; suppress more cells")
            known = {k: (v, v) for k, v in cells.items() if v is not None}
            known.update(iv)
            prev_intervals[metric] = known
            prev_totals[metric] = t[metric]


# ------------------------------------------------------------------ HTML rendering


class Site:
    def __init__(self, content, config, pretty):
        self.c = content
        self.cfg = config
        self.pretty = pretty
        self.pages = {}
        self.indexable_pages = set()
        self.sitemap_paths = set()
        self.reports = {}

    def href(self, page, target):
        """Relative link from a page path (e.g. 'cases/X/index.html') to a site path."""
        prefix = "../" * page.count("/")
        if target.endswith("/") or target == "":
            target = target + ("" if self.pretty else "index.html")
        out = prefix + target
        return out or "./"

    def add(self, path, html_text, indexable=True):
        self.pages[path] = html_text
        if indexable:
            self.indexable_pages.add(path)


NAV = [("cases/", "Records"), ("technical-reports/", "Technical reports"),
       ("methodology/", "Methodology"), ("about/", "About")]
OPTIONAL_PAGES = {"statistics/": "statistics", "updates/": "updates",
                  "benchmark/": "benchmark", "request-verification/": "request_verification"}


def page_on(site, name):
    """Optional pages are built only when enabled in the site configuration."""
    return bool(site.cfg.get("pages", {}).get(name, False))


def nav_items(site):
    return [(t, n) for t, n in NAV if t not in OPTIONAL_PAGES or page_on(site, OPTIONAL_PAGES[t])]
TRACK_SHORT = {"game_theory": "Game theory", "mechanism_design": "Mechanism design",
               "matching_social_choice": "Matching and social choice", "statistics": "Statistics",
               "econometrics": "Econometrics", "operations_research": "Operations research",
               "mathematical_analysis": "Mathematical analysis",
               "theoretical_computer_science": "Theoretical computer science"}
CLAIM_KINDS = {"theorem": "Theorem", "proposition": "Proposition", "lemma": "Lemma", "corollary": "Corollary",
               "remark": "Remark", "algorithm": "Algorithm", "definition": "Definition",
               "construction": "Construction", "application": "Application", "example": "Example"}
ROLES = {"main": "main result", "supporting": "supporting result", "secondary": "secondary result",
         "auxiliary": "auxiliary result", "application": "application", "repair": "corrected version"}
FAMILIES = [
    ("none", "No defect found",
     "A deep audit within a stated scope found no defect. This is not a proof that the claim is correct."),
    ("rejected", "Rejected former finding",
     "New evidence showed that a previously public Open finding does not stand. This is a status correction, not a new negative audit."),
    ("false", "False as stated",
     "The claim, read exactly as printed with its stated assumptions, is false. A counterexample is given."),
    ("definition", "Definition defect",
     "A definition, notation or convention is stated or reused in a way that can materially change the claim's meaning; the intended result need not be false."),
    ("proof", "Proof incomplete",
     "The proof does not establish the claim as written. The claim itself is not shown to be false, and a repair may exist."),
    ("assumption", "Missing assumption", "The claim holds only under an assumption that the paper does not state."),
    ("construction", "Construction fails",
     "A mechanism, algorithm or other construction does not do what the paper says it does."),
    ("unresolved", "Unresolved",
     "The question could not be settled, usually because the relevant version of the source could not be obtained. "
     "Not counted as a defect."),
]
FAMILY_LABEL = {k: lbl for k, lbl, _ in FAMILIES}
DEFECT_FAMILY = {
    "statement_false": ("false", None), "definition_defect": ("definition", None),
    "proof_gap_repairable": ("proof", "repairable gap"), "proof_invalid_statement_open": ("proof", "statement open"),
    "citation_or_dependency_gap": ("proof", "unsupported citation"),
    "missing_or_hidden_assumption": ("assumption", None), "construction_or_algorithm_fails": ("construction", None),
}
POS_SHORT = {"agrees": "Author response agrees", "partly_agrees": "Author response partly agrees",
             "disagrees": "Author response disagrees", "reviewing": "Authors reviewing",
             "no_reply": "No author reply recorded", "none_yet": "No public author position",
             "not_contacted": "Not contacted"}
POS_LONG = {
    "agrees": "A written author response agrees with the finding.",
    "partly_agrees": "A written author response partly agrees with the finding.",
    "disagrees": "A written author response disagrees with the finding.",
    "none_yet": "No public author position is recorded.",
    "not_disclosed": "Not disclosed.",
    "not_contacted": "The authors were not contacted; author notification is not a publication requirement.",
    "previously_corrected": "The authors were not contacted: the error had already been corrected before this audit.",
}
VOR_SHORT = {"full": "full source check", "partial": "partial source check", "none": "source not obtained"}
METHOD_STEPS = [
    ("Select", "Papers are chosen deliberately. Many are screened from their metadata; fewer are investigated claim by claim."),
    ("State the claim exactly", "Every definition, assumption and quantifier is taken from the published version."),
    ("Test our finding", "In a separate session, an AI model tries to show where our reasoning could be wrong."),
    ("Check the interpretation", "We consider the meaning the authors intended and look for a repair."),
    ("Check the source", "The decisive statement, definitions and proof step are checked against the published version."),
    ("Ask the authors", "A technical note may be sent. Their reply is recorded whatever it says; no reply does not block publication."),
    ("Publish and maintain", "Each finding is published as Open, or as Confirmed when that optional standard is met. Releases are immutable; corrections are new versions."),
]


def family(c):
    r = c["result"]
    revision = c.get("publication_revision") or {}
    provenance = c.get("status_provenance") or {}
    if revision.get("to_status") == "rejected" or provenance.get("status") == "rejected":
        return "rejected", FAMILY_LABEL["rejected"], None
    if r["outcome"] == "no_defect_found":
        return "none", FAMILY_LABEL["none"], None
    if r["outcome"] == "unresolved":
        return "unresolved", FAMILY_LABEL["unresolved"], UNRESOLVED_REASON_LABELS.get(r.get("unresolved_reason"))
    fam, q = DEFECT_FAMILY[r["defect_class"]]
    label = "Algorithm fails" if fam == "construction" and c.get("kind") == "algorithm" else FAMILY_LABEL[fam]
    if r.get("previously_reported"):
        q = ", ".join(x for x in (q, "previously reported") if x)
    return fam, label, q


def finding_badge(c, qualifier=True):
    fam, label, q = family(c)
    qh = f' <span class="fd-q">{E(q)}</span>' if q and qualifier else ""
    return f'<span class="fd fd-{fam}"><i class="mk" aria-hidden="true"></i>{E(label)}</span>{qh}'


def fmt_month(s):
    parts = s.split("-")
    if len(parts) == 1:
        return parts[0]
    return f"{MONTH_NAMES[int(parts[1]) - 1][:3]} {parts[0]}"


def author_list(names):
    return names[0] if len(names) == 1 else ", ".join(names[:-1]) + " and " + names[-1]


def venue_line(w):
    vol = f" {w['volume']}" if w.get("volume") else ""
    pages = f", {E(w['pages'])}" if w.get("pages") else ""
    return f"<i>{E(w['venue'])}</i>{E(vol)} ({w['year']}){pages}"


def citation_line(w, issue=None):
    vol = f" {w['volume']}" if w.get("volume") else ""
    issue_value = issue if issue is not None else w.get("issue")
    issue_text = f"({issue_value})" if issue_value else ""
    pages = f", {w['pages']}" if w.get("pages") else ""
    return f"{author_list(w['authors'])} ({w['year']}). {w['title']}. {w['venue']}{vol}{issue_text}{pages}."


def doi_html(site, doi):
    return f'<a class="mono" href="https://doi.org/{E(doi)}">doi:{E(doi)}</a>'


def source_html(site, work):
    if work.get("doi"):
        return doi_html(site, work["doi"])
    if work.get("source_url"):
        return f'<a class="mono" href="{E(work["source_url"])}">publisher version</a>'
    return '<span class="mono">DOI not assigned</span>'



ARXIV_ID_RE = re.compile(r"([0-9]{4}\.[0-9]{4,5}|[a-z][a-z0-9.-]*/[0-9]{7})(?:v[0-9]+)?", re.I)


def work_arxiv_id(work):
    """Read identity only from the released work DOI or direct arXiv URL."""
    doi = (work.get("doi") or "").lower()
    if doi.startswith("10.48550/arxiv."):
        match = ARXIV_ID_RE.fullmatch(doi.removeprefix("10.48550/arxiv."))
        if match:
            return match[1]
    source = urlsplit(work.get("source_url") or "")
    if source.netloc.lower() in {"arxiv.org", "www.arxiv.org", "export.arxiv.org"}:
        path = re.fullmatch(r"/(?:abs|html|pdf)/(.+?)/?", unquote(source.path))
        if path:
            match = ARXIV_ID_RE.fullmatch(path[1].lower().removesuffix(".pdf"))
            if match:
                return match[1]
    return ""


def claim_source_correction(rec, claim):
    correction = rec.get("correction")
    if correction and claim["id"] in correction.get("claims", []):
        return correction
    return None


def source_correction_label(corr):
    state = corr.get("state", "formal_correction_published")
    if state == "formal_correction_published":
        label = f"{corr['type'].capitalize()} published"
    elif state == "public_revision_verified" and corr["type"] == "author_note":
        label = "Public author correction note"
    elif state == "announced":
        label = "Correction announced"
    else:
        label = CORRECTION_STATES[state]
    timing = ", before this audit" if corr["relation"] == "before_audit" else ""
    return f"{label} · {fmt_month(corr['date'])}{timing}"


def dev_html(rec, claim, link):
    items = []
    corr = claim_source_correction(rec, claim)
    if corr:
        items.append(f'<span><a href="{link}#{E(claim["id"])}-source-correction">{E(source_correction_label(corr))}</a></span>')
    response = claim_view(rec, claim)["response"]
    position = response["position"]
    if not response["legacy"] and position in RESPONSE_VERB:
        items.append(f'<span><a href="{link}#{E(claim["id"])}-author-response">{E(POS_SHORT[position])}</a></span>')
    return "".join(items) or '<span class="muted">—</span>'


def latest_snapshot(content):
    return max(content.snapshots, key=lambda s: s["as_of"]) if content.snapshots else None


def paper_rows(site, page, rec):
    rid, w = rec["public_id"], rec["work"]
    link = site.href(page, "cases/" + rid + "/")
    group_text = f"{rid} {w['title']} {' '.join(w['authors'])} {w['venue']} {w['year']}".lower()
    rows = []
    for c in rec["claims"]:
        view = claim_view(rec, c)
        fam = family(c)[0]
        status = view["status"] or (view["outcome"] if view["outcome"] in {"unresolved", "rejected"} else "")
        where = f"{rid} {c['id']}"
        text = (f"{group_text} {c['id']} {c['label']} {c['page']} {mathml.plain(c['gist'])} "
                f"{mathml.plain(c['result'].get('summary', ''))}").lower()
        topics = " ".join(term["id"] for term in topic_terms(w, c))
        rows.append(
            f'<tr class="ix-row" data-fam="{fam}" data-kind="{E(c["kind"])}" data-status="{status}" '
            f'data-text="{E(text)}" data-topics="{E(topics)}">'
            f'<td class="ix-claim" data-label="Claim"><a class="ix-label" href="{link}#{E(c["id"])}">{E(c["label"])}</a>'
            f'<span class="ix-kind">{E(CLAIM_KINDS[c["kind"]])} · {E(ROLES[c["role"]])}</span>'
            f'<span class="ix-gist">{rich(rec, c["gist"], where + " gist")}</span></td>'
            f'<td class="ix-find" data-label="Finding">{finding_badge(c)}'
            f'<span class="ix-sum">{rich(rec, c["result"]["summary"], where + " summary")}</span></td>'
            f'<td class="ix-ver" data-label="Status">{status_cell(site, page, rec, c)}</td>'
            f'<td class="ix-dev" data-label="Development">{dev_html(rec, c, link)}</td></tr>')
    return "".join(rows)


def paper_group(site, page, records):
    rec = records[0]
    rid, w = rec["public_id"], rec["work"]
    link = site.href(page, "cases/" + rid + "/")
    n = sum(len(record["claims"]) for record in records)
    preprint = related_preprint(site.c, rec)
    arxiv_id = work_arxiv_id(w) or (preprint["arxiv_id"] if preprint else "")
    record_links = ""
    if len(records) > 1:
        links = " · ".join(f'<a href="{E(site.href(page, f"cases/{item["public_id"]}/"))}">{E(item["public_id"])}</a>'
                           for item in records)
        record_links = f'<span class="ix-by">Case records · {links}</span>'
    head = (f'<tr class="ix-head"><th colspan="4" scope="colgroup"><div class="ix-head-in">'
            f'<div class="ix-paper"><a class="ix-title" href="{link}">{E(w["title"])}</a>'
            f'<span class="ix-by">{E(author_list(w["authors"]))} · {venue_line(w)}</span>{record_links}</div>'
            f'<div class="ix-upd">{n} claim{"s" if n != 1 else ""} · updated {E(fmt_date(rec["released"]))}</div>'
            f'</div></th></tr>')
    claims = "".join(paper_rows(site, page, record) for record in records)
    return (f'<tbody class="ix-group" data-track="{E(rec["track"])}" '
            f'data-doi="{E(w.get("doi") or "")}" data-arxiv="{E(arxiv_id)}">{head}{claims}</tbody>')


def paper_groups(content, recs):
    """Group only independently corroborated duplicate paper identities."""
    pending = {record["public_id"]: record for record in recs}
    groups = []
    for rec in recs:
        item = pending.pop(rec["public_id"], None)
        if item is not None:
            records = [item]
            for related in same_paper_records(content, item):
                sibling = pending.get(related)
                if sibling is not None and sibling["track"] == item["track"]:
                    records.append(pending.pop(related))
            groups.append(records)
    return groups


def claim_index(site, page, recs):
    return ('<div class="ix-wrap"><table class="ix" id="case-index"><thead><tr>'
            '<th scope="col" class="c1">Claim</th><th scope="col" class="c2">Finding</th>'
            '<th scope="col" class="c3">Status</th><th scope="col" class="c4">Development</th></tr></thead>'
            + "".join(paper_group(site, page, group) for group in paper_groups(site.c, recs)) + "</table></div>")


def counts(content, recs):
    k = {"papers": len(paper_groups(content, recs)), "claims": 0, "none": 0, "defect": 0, "open": 0, "confirmed": 0,
         "unresolved": 0, "rejected": 0}
    for r in recs:
        for c in r["claims"]:
            k["claims"] += 1
            view = claim_view(r, c)
            if view["outcome"] == "no_defect_found":
                k["none"] += 1
            elif view["outcome"] == "rejected":
                k["rejected"] += 1
            elif view["outcome"] == "unresolved":
                k["unresolved"] += 1
            elif view["outcome"] == "defect_found":
                k["defect"] += 1
                k[view["status"]] += 1
    return k


def legend_html():
    return "".join(f'<li><span class="fd fd-{k}"><i class="mk" aria-hidden="true"></i>{E(lbl)}</span>'
                   f'<span class="lg-d">{E(d)}</span></li>' for k, lbl, d in FAMILIES)


def layout(site, page, title, body, active="", description="", indexable=True, cls="", head_html=""):
    cfg = site.cfg
    h = lambda t: site.href(page, t)
    cur = ' aria-current="page"'
    nav = "".join(f'<a href="{h(t)}"{cur if active == t else ""}>{E(n)}</a>' for t, n in nav_items(site))
    feed_link = (f'<link rel="alternate" type="application/atom+xml" title="{E(cfg["name"])} updates" href="{h("feed.xml")}">'
                 if page_on(site, "updates") else "")
    feed_foot = f' · <a href="{h("feed.xml")}">Atom feed</a>' if page_on(site, "updates") else ""
    extra_links = [("related-projects/", "Related projects"), ("governance/", "Governance & People")]
    extra_links += [(path, label) for path, label in (
        ("request-verification/", "Request verification"), ("benchmark/", "Formal verification results"),
        ("statistics/", "Statistics"), ("updates/", "Updates"))
        if page_on(site, OPTIONAL_PAGES[path])]
    secondary_links = " · ".join(f'<a href="{h(path)}"{cur if active == path else ""}>{E(label)}</a>'
                                 for path, label in extra_links)
    full_title = cfg["name"] if title == cfg["name"] else f"{title} · {cfg['name']}"
    robots = "" if indexable else '<meta name="robots" content="noindex,follow">'
    return f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{E(full_title)}</title>
<meta name="description" content="{E(description or cfg['descriptor'])}">
{robots}

<meta name="color-scheme" content="light dark">
<link rel="stylesheet" href="{h('static/style.css')}">
<link rel="icon" href="{h('static/favicon.svg')}" type="image/svg+xml">
{feed_link}
{head_html}</head>
<body class="{cls}">
<a class="skip" href="#main">Skip to content</a>

<header class="mast"><div class="wrap mast-in">
  <a class="brand" href="{h('')}"><span class="brand-mark" aria-hidden="true">⊢</span><span class="brand-name">{E(cfg['name'])}</span></a>
  <nav class="nav" aria-label="Main">{nav}</nav>
</div></header>
<main id="main">
{body}
</main>
<footer class="foot"><div class="wrap foot-in">
  <div class="foot-id"><p class="foot-name"><span class="brand-mark" aria-hidden="true">⊢</span> {E(cfg['name'])}</p>
  <p>{E(cfg['descriptor'])}</p></div>
  <div><p>Independent research led by {E(cfg['owner'])}.</p>
  <p><a href="{h('about/')}#disclosure">Disclosure</a> · <a href="{h('methodology/')}#release">How releases are approved</a>{feed_foot} ·
  <a href="{E(cfg['repository_url'])}">Source</a></p>
  <p>{secondary_links}</p></div>
  <div><p class="muted">Text and data CC BY 4.0; code MIT.<br>Methodology v{E(cfg['methodology_version'])}; metrics v{E(cfg['metrics_version'])}.</p></div>
</div></footer>
<script src="{h('static/app.js')}" defer></script>
</body>
</html>
"""


def render_home(site):
    page = "index.html"
    cfg = site.cfg
    recs = sorted(site.c.latest_all(), key=lambda r: r["released"], reverse=True)
    k = counts(site.c, recs)
    stats_link = f' <a href="{site.href(page, "statistics/")}">Statistics</a>' if page_on(site, "statistics") else ""
    plural = lambda n, w: f"{n} {w}{'s' if n != 1 else ''}"
    if recs:
        aside = f"""<p class="aside-k">Published research</p>
    <p class="aside-v"><strong>{k['claims']}</strong> {'claim' if k['claims'] == 1 else 'claims'} in <strong>{k['papers']}</strong> {'paper' if k['papers'] == 1 else 'papers'}</p>
    <ul class="tally">
      <li><span class="fd fd-none"><i class="mk"></i>No defect found</span><span class="n">{k['none']}</span></li>
      <li><span class="fd fd-false"><i class="mk"></i>Defect found</span><span class="n">{k['defect']}</span></li>
      <li class="sub"><span>Open</span><span class="n">{k['open']}</span></li>
      <li class="sub"><span>Confirmed</span><span class="n">{k['confirmed']}</span></li>
      <li><span class="fd fd-unresolved"><i class="mk"></i>Unresolved</span><span class="n">{k['unresolved']}</span></li>
      <li><span class="fd fd-rejected"><i class="mk"></i>Rejected former finding</span><span class="n">{k['rejected']}</span></li>
    </ul>
    <p class="aside-note">Papers are chosen deliberately, not sampled at random.{stats_link}</p>"""
        recent = f"""<div class="sec-head"><h2>Recent case records</h2>
  <a class="more" href="{site.href(page, 'cases/')}">All {plural(k['papers'], 'paper')} and {plural(k['claims'], 'claim')}</a></div>
  {claim_index(site, page, recs[:4])}"""
    else:
        aside = f"""<p class="aside-k">Case records</p>
    <p class="aside-v">No case records have been released yet.</p>
    <p class="aside-note">Validated Open positives use the standing release rule after the full review; new Confirmed and negative records retain case-specific authorization. <a href="{site.href(page, 'methodology/')}">How this works</a></p>"""
        recent = f"""<div class="sec-head"><h2>Case records</h2></div>
  <p class="sec-lede">No case records have been released yet. Released records will be listed here and on the
  <a href="{site.href(page, 'cases/')}">Cases</a> page, one row per investigated claim, grouped by paper.</p>"""
    steps = "".join(f"<li><span class=\"st-n\">{i}</span><div><strong>{E(a)}</strong><p>{E(b)}</p></div></li>"
                    for i, (a, b) in enumerate(METHOD_STEPS[1:5], start=1))
    body = f"""
<section class="hero"><div class="wrap hero-in">
  <div class="hero-text">
    <h1>{E(cfg['descriptor'])}</h1>
    {''.join(f'<p class="hero-p">{E(x)}</p>' for x in cfg['home']['intro'])}
    <p class="hero-p"><a href="{site.href(page, 'about/')}#positioning">Why focus on theory?</a></p>
    {home_verification_link(site, page)}
  </div>
  <aside class="hero-aside" aria-label="Current record">
    {aside}
  </aside>
</div></section>
<section class="wrap block">
  {recent}
</section>
{home_benchmark_summary(site, page)}
<section class="wrap block two">
  <div><h2>Reading a finding</h2><ul class="legend">{legend_html()}</ul></div>
  <div><h2>How a claim is examined</h2><ol class="steps">{steps}</ol>
  <p><a href="{site.href(page, 'methodology/')}">Methodology and the Open and Confirmed statuses</a></p></div>
</section>
"""
    site.add(page, layout(site, page, cfg["name"], body, "", cfg["descriptor"], cls="home"))



# Public benchmark v0.1: frozen released records only. Never load private benchmark files.
BENCHMARK_RELEASES = (
    ("TA-2026-020", "1.1"),
    ("TA-2026-022", "1.1"),
    ("TA-2026-023", "1.1"),
    ("TA-2026-025", "1.1"),
    ("TA-2026-026", "1.1"),
    ("TA-2026-027", "1.1"),
    ("TA-2026-031", "1.1"),
    ("TA-2026-032", "1.2"),
    ("TA-2026-033", "1.1"),
    ("TA-2026-034", "1.3"),
    ("TA-2026-035", "1.2"),
    ("TA-2026-036", "1.3"),
    ("TA-2026-037", "1.2"),
    ("TA-2026-038", "1.4"),
    ("TA-2026-039", "1.1"),
    ("TA-2026-042", "1.1"),
    ("TA-2026-043", "1.1"),
    ("TA-2026-044", "1.1"),
    ("TA-2026-046", "1.1"),
    ("TA-2026-047", "1.1"),
    ("TA-2026-048", "1.1"),
    ("TA-2026-049", "1.2"),
    ("TA-2026-051", "1.1"),
    ("TA-2026-053", "1.1"),
    ("TA-2026-054", "1.1"),
    ("TA-2026-055", "1.1"),
    ("TA-2026-056", "1.2"),
    ("TA-2026-057", "1.1"),
    ("TA-2026-067", "1.2"),
    ("TA-2026-069", "1.1"),
    ("TA-2026-081", "1.1"),
    ("TA-2026-083", "1.2"),
    ("TA-2026-086", "1.1"),
    ("TA-2026-090", "1.1"),
    ("TA-2026-091", "1.1"),
    ("TA-2026-109", "1.1"),
    ("TA-2026-110", "1.1"),
    ("TA-2026-114", "1.1"),
    ("TA-2026-121", "1.0"),
    ("TA-2026-122", "1.1"),
    ("TA-2026-134", "1.1"),
    ("TA-2026-136", "1.0"),
    ("TA-2026-142", "1.0"),
)


def benchmark_records(site):
    records = []
    for rid, version in BENCHMARK_RELEASES:
        rec = next((r for r in site.c.records.get(rid, []) if r["version"] == version), None)
        _require(rec is not None, f"benchmark: missing released record {rid} v{version}")
        records.append(rec)
    _require(sum(c["role"] == "counterexample" for r in records for c in r.get("formal_checks", [])) == 54,
             "benchmark: unexpected counterexample scope count")
    _require(sum(c["role"] == "supplementary_theorem" for r in records for c in r.get("formal_checks", [])) == 2,
             "benchmark: unexpected supplementary scope count")
    return records



def reproduction_bundles(site):
    """Index only hash-validated public record evidence, including historical versions."""
    bundles = {}
    for rid, versions in sorted(site.c.records.items()):
        for rec in sorted(versions, key=lambda r: vkey(r["version"])):
            for check in rec.get("formal_checks", []):
                assets = check["reproduction"]
                links = {name: next(a for a in assets if a["path"].endswith(suffix))
                         for name, suffix in (("instructions", "/README.md"),
                                              ("results", "/VerificationResults.json"),
                                              ("source", ".zip"))}
                key = links["source"]["path"]
                entry = bundles.setdefault(key, {"links": links, "checks": {}})
                _require(entry["links"] == links, "reproduction archive: inconsistent bundle identity")
                # A carried-forward check is one archived scope, not another result.
                identity = (rid, json.dumps(check, sort_keys=True, ensure_ascii=False))
                entry["checks"][identity] = (rec, check)
    for entry in bundles.values():
        entry["checks"] = list(entry["checks"].values())
        entry["date"] = max(c["checked_on"] for _, c in entry["checks"])
    return sorted(bundles.values(), key=lambda e: (e["date"], e["links"]["source"]["path"]), reverse=True)


def render_reproduction_archive(site):
    page = "benchmark/reproducibility/index.html"
    h = lambda t: site.href(page, t)
    rows = []
    for bundle in reproduction_bundles(site):
        checks = bundle["checks"]
        scopes = []
        for rec, check in checks:
            url = h(f"cases/{rec['public_id']}/v{rec['version']}/") + "#formal-checks"
            scopes.append(f'<a href="{E(url)}">{E(check["label"])}</a> '
                          f'<span class="small muted">({E(rec["public_id"])} v{E(rec["version"])})</span>')
        if len(scopes) == 1:
            scope = scopes[0]
        else:
            ncases = len({rec["public_id"] for rec, _ in checks})
            label = f"{len(scopes)} checked scopes in {ncases} {'case' if ncases == 1 else 'cases'}"
            scope = (f'<details><summary>{E(label)}</summary><ul>'
                     + "".join(f"<li>{item}</li>" for item in scopes) + "</ul></details>")
        links = bundle["links"]
        results = json.loads((site.c.root / "static" / links["results"]["path"]).read_text(encoding="utf-8"))
        commands = (len(results["checks"]) if "checks" in results else
                    sum(name in results for name in ("build_exit_code", "strict_exit_code")))
        elapsed = results.get("elapsed_seconds")
        run_summary = f"{commands}/{commands} commands passed"
        if isinstance(elapsed, (int, float)) and not isinstance(elapsed, bool):
            run_summary += f"; {elapsed:g} s"
        rows.append(f'<tr class="reproduction-bundle"><td>{E(bundle["date"])}</td>'
                    f'<td>{scope}</td>'
                    f'<td><a href="{E(h("static/" + links["instructions"]["path"]))}">Instructions</a></td>'
                    f'<td><a href="{E(h("static/" + links["results"]["path"]))}">Build results</a>'
                    f'<span class="small muted run-summary">{E(run_summary)}</span></td>'
                    f'<td><a href="{E(h("static/" + links["source"]["path"]))}">Source ZIP</a></td></tr>')
    body = f"""
<div class="wrap page-head"><p class="eyebrow">Formal verification</p>
  <h1>Reproducibility archive</h1>
  <p class="lede">Pinned Lean source bundles, reproduction instructions and build results from published case records.</p>
  <p><a href="{h('benchmark/')}">Back to verification results</a></p></div>
<div class="wrap">
  <p>{len(rows)} published bundles. Expand a grouped scope to find the individual results and their versioned case records. Historical evidence remains available through those versions.</p>
  <div class="table-wrap"><table class="data rtable reproduction-archive">
    <thead><tr><th scope="col">Checked</th><th scope="col">Scope</th><th scope="col">Instructions</th>
      <th scope="col">Build results</th><th scope="col">Source</th></tr></thead>
    <tbody>{''.join(rows)}</tbody>
  </table></div>
  <p class="note">Command counts and times describe the recorded runs, including their pinned environments and any cached dependencies. Lean checks the encoded statement; the linked case records describe the separate source-fidelity review and its limits.</p>
</div>"""
    site.add(page, layout(site, page, "Reproducibility archive", body, "benchmark/",
                          "Published Lean reproduction bundles and versioned mathematical evidence", cls="benchmark"))


def home_verification_link(site, page):
    request_link = (f' · <a href="{site.href(page, "request-verification/")}">Request a verification or submit a correction</a>'
                    if page_on(site, "request_verification") else "")
    return (f'<p class="hero-actions"><a class="action-link primary-action" href="{site.href(page, "cases/")}">'
            'Explore verification records</a>'
            f'<a class="action-link" href="{site.href(page, "technical-reports/")}">Technical reports</a></p>'
            f'<p class="small"><a href="{site.href(page, "methodology/")}">How we verify claims</a>{request_link}</p>')


def home_benchmark_summary(site, page):
    if not page_on(site, "benchmark"):
        return ""
    benchmark_records(site)
    return f"""
<section class="wrap block benchmark-summary" aria-labelledby="benchmark-summary-heading">
  <div class="sec-head"><h2 id="benchmark-summary-heading">Reproducible mathematical results</h2>
    <a class="more" href="{site.href(page, 'benchmark/')}">Explore the results</a></div>
  <p class="sec-lede">Lean-checked counterexamples and supplementary results, with source code and reproduction environments.</p>
</section>"""


def render_benchmark(site):
    page = "benchmark/index.html"
    h = lambda t: site.href(page, t)
    rows = []
    for rec in benchmark_records(site):
        rid, version = rec["public_id"], rec["version"]
        url = h(f"cases/{rid}/v{version}/") + "#formal-checks"
        for check in rec["formal_checks"]:
            role = ("Counterexample encoding" if check["role"] == "counterexample" else
                    "Restricted positive specialization" if rid == "TA-2026-033" else "Supplementary positive theorem")
            rows.append(f'<article class="benchmark-scope"><p class="eyebrow">{E(role)}</p>'
                        f'<h3><a href="{E(url)}">{E(check["label"])}</a></h3>'
                        f'<p>{E(check["statement"])}</p><p class="small"><strong>Scope:</strong> {E(check["fidelity"])}</p>'
                        f'<p class="small muted">{E(rid)} &middot; record v{E(version)} &middot; Lean checked {E(check["checked_on"])}</p></article>')
    k = counts(site.c, site.c.latest_all())
    outcomes = [("Confirmed findings", k["confirmed"], "confirmed"),
                ("Open findings", k["open"], "open"),
                ("No defect found", k["none"], "none"),
                ("Unresolved", k["unresolved"], "unresolved"),
                ("Rejected former findings", k["rejected"], "rejected")]
    bars = "".join(f'<li><span>{E(label)}</span><span class="result-track" aria-hidden="true"><span class="result-bar {kind}" style="width:{100*n/max(1,k["claims"]):.4f}%"></span></span><strong>{n}</strong></li>'
                   for label, n, kind in outcomes if n)
    body = f"""
<div class="wrap page-head"><p class="eyebrow">Mathematical evidence</p>
  <h1>Verification results</h1><p class="lede">Mathematical claims, counterexamples and proofs, supported by public evidence and reproducible formal checks.</p></div>
<div class="wrap reading">
<nav class="toc" aria-label="On this page"><a href="#portfolio">Published research</a><a href="#evidence">Formal verification</a><a href="#example">A concrete result</a>
<a href="#scope">Formal results</a><a href="#limits">Evidence standard</a></nav>
<div class="prose">
<section id="portfolio"><h2>Published research</h2>
  <div class="benchmark-metrics"><div><strong>{k['claims']}</strong><span>Published claim records</span></div>
  <div><strong>{k['papers']}</strong><span>Papers with published records</span></div><div><strong>{k['confirmed']}</strong><span>Confirmed findings</span></div></div>
  <ul class="result-bars" aria-label="Current published claim outcomes">{bars}</ul>
  <p class="small"><a href="{h('cases/')}">Explore the case records</a> &middot; <a href="{h('methodology/')}#standard">Evidence standards</a></p></section>
<section id="evidence"><h2>Formal verification</h2>
  <div class="benchmark-metrics"><div><strong>54</strong><span>Counterexample encodings</span></div>
  <div><strong>2</strong><span>Supplementary positive results</span></div><div><strong>{len(reproduction_bundles(site))}</strong><span>Public reproduction bundles</span></div></div>
  <p>Each formal result links to its encoded statement, source-fidelity review and pinned reproduction materials. The recorded build results include command outcomes, axiom output and elapsed times.</p>
  <p><a class="action-link" href="{h('benchmark/reproducibility/')}">Reproducibility archive</a></p></section>
<section id="example"><h2>A concrete result: conditional variance</h2>
  <p>The conditional variance in this example is 4; the published formula gives 3. For one fixed true-one input, with p = 1/2, q = 1/4 and &epsilon; = log(3), the estimator X = 4Y &minus; 1 takes values &minus;1 and 3 with equal probability and has mean 1. The calculation is exact and reproduced in Lean.</p>
  <figure class="benchmark-figure"><a href="{h('static/benchmark/one-bit-counterexample.svg')}"><img src="{h('static/benchmark/one-bit-counterexample.svg')}" alt="Two outcomes minus one and three, each with probability one half; exact variance four versus printed variance three."></a>
  <figcaption>Equation (4), fixed-input conditional count variance; partial source lock. <a href="{h('cases/TA-2026-023/v1.1/')}#formal-checks">Read the mathematical evidence and reproduction materials</a>.</figcaption></figure></section>
<section id="scope"><h2>Formal results</h2><p>Each result links to its versioned case record, mathematical scope and reproducible source.</p>
  {''.join(rows)}</section>
<section id="limits"><h2>Evidence standard</h2><p>Lean verifies the encoded statements. Source-to-formal mappings have received AI review; independent human fidelity review is not established. The timed reproduction measures cached proof checking. The collection comprises selected claims, rather than estimates of auditing accuracy, discovery cost or the prevalence of mathematical errors.</p>
<p><a href="{h('methodology/')}">Read the auditing methodology</a>.</p></section>
</div></div>"""
    site.add(page, layout(site, page, "Verification results", body, "benchmark/",
                          "Published mathematical results and reproducible Lean verification", cls="benchmark"))


def render_request_verification(site):
    page = "request-verification/index.html"
    h = lambda t: site.href(page, t)
    # A clearly labelled example of an existing unsolicited audit, not a new requested record.
    demo_url = h("cases/TA-2026-032/v1.1/") + "#formal-checks"
    example = ""
    if page_on(site, "benchmark"):
        benchmark_records(site)
        absolute = site.cfg["base_url"].rstrip("/") + "/cases/TA-2026-032/v1.1/#formal-checks"
        portable = ("[As Stated verification record: Theorem 3.11; Journal of Inequalities and Applications (2025), 112; "
                    "DOI 10.1186/s13660-025-03374-8; Lean-checked supplementary topology theorem; "
                    "record v1.1](" + absolute + ")")
        example = f"""
  <p class="small muted">Example from the independent audit programme.</p>
  <a class="verification-record-badge" href="{E(demo_url)}"><span class="badge-name">&#8866; As Stated verification record</span>
    <span>Theorem 3.11 &middot; ball-open sets form a topology</span>
    <span class="small">Source: Journal of Inequalities and Applications (2025), 112 &middot; DOI 10.1186/s13660-025-03374-8</span>
    <span class="small">Evidence: Lean-checked supplementary topology theorem &middot; record v1.1</span></a>
  <p class="note">The linked record contains the supplementary topology proof, its AI-reviewed source mapping and the reproduction materials.</p>
  <details class="badge-copy"><summary>Example portable Markdown citation</summary><pre><code>{E(portable)}</code></pre></details>"""
    body = f"""
<div class="wrap page-head"><p class="eyebrow">Independent verification for researchers</p>
<h1>Request independent verification</h1><p class="lede">Request an assessment of a specific claim in a published paper or public preprint.</p>
</div>
<div class="wrap reading">
<nav class="toc" aria-label="On this page"><a href="#request">What to include</a><a href="#process">How it works</a>
<a href="#record">Verification record</a><a href="#badge">Linkable record badge</a></nav>
<div class="prose">
<section id="request"><h2>What to include</h2><p>Send us the claim you want examined, with its source and assumptions.</p>
<ul><li>Public paper or preprint URL (DOI or versioned preprint link) and exact version.</li>
<li>Specific theorem, lemma, proposition, equation or other mathematical claim, including relevant assumptions and its location.</li>
<li>Links to any existing public proof, code or formalization.</li></ul>
<p>Use publicly accessible sources for this pilot.</p>
<p><a class="action-link" href="{h('about/')}#contact">Contact As Stated</a></p></section>
<section id="process"><h2>How it works</h2>
<ol class="steps"><li><span class="st-n">1</span><div><strong>Agree the scope</strong><p>We consider requests individually and agree the claim, timing and disclosure arrangements before work begins.</p></div></li>
<li><span class="st-n">2</span><div><strong>Examine the mathematics</strong><p>We check the exact assumptions, definitions and conclusion, construct proofs or counterexamples, and use Lean where feasible.</p></div></li>
<li><span class="st-n">3</span><div><strong>Document the result</strong><p>The record presents the proof, counterexample, correction or assessment, with its evidence and reproducibility materials.</p></div></li></ol>
<p>Requested and unsolicited audits follow the same <a href="{h('methodology/')}">evidence standards</a> and release policy. Each assessment concerns the specified claim and source version.</p></section>
<section id="record"><h2>What a verification record contains</h2>
<p>A verification record identifies the claim, source version, assessment date, mathematical result and evidence. It documents author-requested status, reviewer type and source-to-formal fidelity, and includes Lean source and reproduction instructions where available.</p></section>
<section id="badge"><h2>Cite the verification record</h2>
<p>A linkable badge identifies the assessed claim, its source version and evidence type, and takes readers directly to the mathematical record.</p>
{example}
<p class="note">The badge identifies the assessed claim, rather than certifying an entire paper. Author-requested badges have yet to be issued; a new assessment receives a new versioned link.</p></section>
</div></div>"""
    site.add(page, layout(site, page, "Request independent verification", body, "request-verification/",
                          "Independent mathematical verification for researchers", cls="request-verification"))


def render_explorer(site):
    page = "cases/index.html"
    recs = sorted(site.c.latest_all(), key=lambda r: r["released"], reverse=True)
    k = counts(site.c, recs)
    fams = {family(c)[0] for r in recs for c in r["claims"]}
    kinds = sorted({c["kind"] for r in recs for c in r["claims"]}, key=list(CLAIM_KINDS).index)
    tracks = [t for t in TRACKS if any(r["track"] == t for r in recs)]
    o_f = "".join(f'<option value="{f}">{E(lbl)}</option>' for f, lbl, _ in FAMILIES if f in fams)
    o_k = "".join(f'<option value="{x}">{E(CLAIM_KINDS[x])}</option>' for x in kinds)
    topics = {tag["id"] for record in recs for claim in record["claims"] for tag in topic_terms(record["work"], claim)}
    o_topics = "".join(f'<option value="{E(code)}">{E(label)}</option>'
                       for code, (label, _) in TOPIC_PHRASES.items() if code in topics)
    topic_filter = (f'<label><span class="f-l">Indexed topic</span><select name="topic" id="f-topic">'
                    f'<option value="">All</option>{o_topics}</select></label>' if o_topics else "")
    o_t = "".join(f'<option value="{t}">{E(TRACK_SHORT[t])}</option>' for t in tracks)
    counted = (f'are counted in the <a href="{site.href(page, "statistics/")}">statistics</a> but not named'
               if page_on(site, "statistics") else "are not named")
    if not recs:
        body = f"""
<div class="wrap page-head">
  <h1>Cases</h1>
  <p class="lede">No case records have been released yet.</p>
  <p class="small muted">Validated Open positives use the standing release rule after the full review; new Confirmed and negative records retain case-specific authorization. Released records will appear here, one row per investigated claim, grouped by paper.
  See the <a href="{site.href(page, 'methodology/')}">methodology</a>.</p>
</div>
"""
        site.add(page, layout(site, page, "Cases", body, "cases/", "Index of investigated claims", cls="cases"))
        return
    body = f"""
<div class="wrap page-head">
  <h1>Cases</h1>
  <p class="lede">Public claim records, grouped by paper, most recently updated first. {k['claims']} claims in
  {k['papers']} papers and {len(recs)} case records.</p>
  <p class="small muted">Browse by finding, status, claim type, field or indexed topic. Topic terms come from published paper titles and claim labels. <a href="{site.href(page, 'methodology/')}">Read the evidence and publication standards.</a> <a href="{site.href(page, CATALOGUE_PATH)}">Download the catalogue (JSON)</a>.</p>
</div>
<div class="wrap">
<form class="filters" id="filters" hidden>
  <div class="filter-primary">
    <label class="f-search"><span class="f-l">Keywords, DOI or arXiv ID</span><input type="search" id="f-text" name="q"></label>
    <button class="btn" type="reset">Clear filters</button>
    <span class="count" id="f-count" aria-live="polite"></span>
  </div>
  <details class="filter-more" id="filter-more" open>
    <summary>More filters</summary>
    <div class="filter-controls">
      <label><span class="f-l">Finding</span><select id="f-fam" name="finding"><option value="">All</option>{o_f}</select></label>
      <label><span class="f-l">Status</span><select id="f-status" name="status"><option value="">All</option><option value="open">Open</option><option value="confirmed">Confirmed</option><option value="unresolved">Unresolved</option><option value="rejected">Rejected</option></select></label>
      <label><span class="f-l">Claim type</span><select id="f-kind" name="type"><option value="">All</option>{o_k}</select></label>
      <label><span class="f-l">Field</span><select id="f-track" name="field"><option value="">All</option>{o_t}</select></label>
      {topic_filter}
    </div>
  </details>
</form>
{claim_index(site, page, recs)}
<p class="note" id="filter-empty" hidden>No claims match these filters.</p>
<p class="note">Finding labels are defined in <a href="{site.href(page, 'definitions/')}#findings">Definitions</a>.
Status is Open, Confirmed, Unresolved or a rejected former Open finding, as defined there; each case page states the basis for its status and lists only the checks that took place.
The authors' responses are recorded separately from those checks. {E(SELECTION_STATEMENT)}</p>
</div>
"""
    site.add(page, layout(site, page, "Cases", body, "cases/", "Index of investigated claims", cls="cases"))


def blk(label, html_text, cls="", anchor=None):
    id_attr = f' id="{E(anchor)}"' if anchor else ""
    return f'<div class="blk {cls}"{id_attr}><h3 class="blk-l">{E(label)}</h3><div class="blk-c">{html_text}</div></div>'



# Reviewed summaries of the version changelogs for position-only responses.
# Each entry applies to one claim in one exact public release.
PUBLISHED_RESPONSE_SCOPES = {
    ("TA-2026-120", "1.1", "6316a7f2cfe1404838c14f1a186962b1265280406e66248caebb515637aea8bc", "c1", "partly_agrees"):
        "The partial agreement concerns the missing sample-size-uniform fitted-overlap condition in the cross-fitting extension.",
    ("TA-2026-134", "1.2", "b37acce583a2b97e57d361a804f4c3af565ff1ef6078ec14478473cc0db078ca", "c1", "agrees"):
        "The agreement concerns the displayed normalization in the official appendix. No public correction is recorded.",
    ("TA-2026-177", "1.1", "dcc59c14668494dba269dba645f947376c0a31d7d1ca692b10cc8881a36f52bf", "c1", "agrees"):
        "The agreement concerns the finite-sample regret bound in Theorem 2, equation (10).",
    ("TA-2026-182", "1.1", "34962078d3a2cb48025402a0a2395a4a44482e946c7ae8d48e654a1419cd9829", "c1", "partly_agrees"):
        "The partial agreement concerns the ordinary logarithm at zero. The proposed repair remains unestablished.",
    ("TA-2026-230", "1.1", "54ce084287f414780fa1783bc45ca4024a2b7b7ca24a2c772894d173c8b1ae4a", "c1", "agrees"):
        "The agreement concerns the coefficient indexing in Corollary 3.14.",
    ("TA-2026-230", "1.1", "54ce084287f414780fa1783bc45ca4024a2b7b7ca24a2c772894d173c8b1ae4a", "c3", "agrees"):
        "The agreement concerns the missing invertibility condition.",
    ("TA-2026-230", "1.1", "54ce084287f414780fa1783bc45ca4024a2b7b7ca24a2c772894d173c8b1ae4a", "c4", "partly_agrees"):
        "The partial agreement concerns the rank wording. The exact-rank finding remains Open.",
}


def render_claim(site, page, rec, c, i, n, digest):
    view = claim_view(rec, c)
    res = c["result"]
    where = f"{rec['public_id']} {c['id']}"
    fam = family(c)[0]
    locator = c["page"]
    if locator[:1].isdigit():
        locator = "p. " + locator
    meta = [f"Claim {i} of {n}" if n > 1 else "Claim", CLAIM_KINDS[c["kind"]].lower(), ROLES[c["role"]], locator]
    stmt_meta = ""
    if c.get("conditions"):
        stmt_meta += f"<dt>Assumptions</dt><dd>{'; '.join(rich(rec, x, where + ' condition') for x in c['conditions'])}</dd>"
    if c.get("quantifiers"):
        stmt_meta += f"<dt>Scope of the claim</dt><dd>{rich(rec, c['quantifiers'], where + ' quantifiers')}</dd>"
    v = c["vor_check"]
    plural = "pp." if re.search(r"[\u2013,;]", v["pages"]) else "p."
    pages = v["pages"]
    if pages[:1].isdigit():
        pages = f"{plural} {pages}"
    source = (f'<strong>{E(VOR_LEVELS[v["level"]].split(":")[0])}</strong> source check, {E(pages)}. '
              f'{rich(rec, v["detail"], where + " source check")}')
    parts = [blk("Source check", f"<p>{source}</p>")]
    _, _, q = family(c)
    qh = f' <span class="fd-q">{E(q)}</span>' if q else ""
    badge = finding_badge(c, qualifier=False) + qh
    if view["status"]:
        badge += " " + status_html(site, page, view["status"])
    finding = f'<p class="verdict">{badge}</p>'
    revision = c.get("publication_revision")
    if revision:
        prior_url = site.href(page, f"cases/{rec['public_id']}/v{revision['from_version']}/") + f"#{E(c['id'])}"
        prior_status = status_html(site, page, revision["from_status"])
        current_status = status_html(site, page, revision["to_status"])
        finding += (f'<p class="revision-note"><strong>Corrective version.</strong> Current status: {current_status}. '
                    f'This version supersedes the prior {prior_status} finding in '
                    f'<a href="{prior_url}">version {E(revision["from_version"])}</a>. '
                    f'{rich(rec, revision["reason"], where + " correction reason")}</p>')
    elif c.get("status_provenance"):
        provenance = c["status_provenance"]
        current_status = status_html(site, page, provenance["status"])
        prior_url = site.href(page, f"cases/{rec['public_id']}/v{provenance['revision_version']}/") + f"#{E(c['id'])}"
        finding += (f'<p class="revision-note"><strong>Status carried forward.</strong> Current status: {current_status}. '
                    f'This status was established in <a href="{prior_url}">correction version '
                    f'{E(provenance["revision_version"])}</a> and remains current.</p>')
    elif c.get("unresolved_context"):
        anchor_id = c["unresolved_context"]["anchor_claim_id"]
        finding += (f'<p class="context-note"><strong>Context only.</strong> This unresolved claim does not support or '
                    f'determine the qualifying positive finding <a href="#{E(anchor_id)}">{E(anchor_id)}</a>.</p>')
    position = view["response"]["position"]
    scope = PUBLISHED_RESPONSE_SCOPES.get((rec["public_id"], rec["version"], digest, c["id"], position))
    public_written_agreement = bool(scope and position == "agrees" and view["status"] == "confirmed")
    basis = basis_text(view, public_written_agreement)
    if basis:
        finding += f'<p class="basis">{E(basis)}</p>'
    if res["summary"] != c["statement"]:
        finding += f"<p>{rich(rec, res['summary'], where + ' summary')}</p>"
    parts.append(blk("As Stated finding", finding))
    if not view["response"]["legacy"] and position in RESPONSE_VERB:
        response = author_html(rec, view, where)
        if scope:
            response += f'<p>{E(scope)} <a href="#version-{E(rec["version"])}">Version history</a></p>'
        parts.append(blk("Author response", response, "claim-development", f"{c['id']}-author-response"))
    correction = claim_source_correction(rec, c)
    if correction:
        public_pdf = correction_pdf_link(rec, digest) if c["id"] in correction.get("claims", []) else ""
        links = f' <a href="#corrections">Correction details</a>' + (f' · {public_pdf}' if public_pdf else "")
        details = f'<p>{E(source_correction_label(correction))}.{links}</p>'
        parts.append(blk("Source-paper correction", details, "claim-development", f"{c['id']}-source-correction"))
    verdict_note = ""
    if res["outcome"] == "defect_found":
        parts.append(blk("Counterexample", f"<p>{rich(rec, res['witness'], where + ' witness')}</p>"))
        if res.get("argument") and res["argument"] != res["witness"]:
            parts.append(blk("Why it works", f"<p>{rich(rec, res['argument'], where + ' argument')}</p>"))
        parts.append(blk("What is not claimed", "<ul>" + "".join(
            f"<li>{rich(rec, x, where + ' not claimed')}</li>" for x in res["not_claimed"]) + "</ul>"))
        repair = E(REPAIRS.get(res.get("repair"), ""))
        if res.get("repair_note"):
            repair += ". " + rich(rec, res["repair_note"], where + " repair note")
        parts.append(blk("Repair", f"<p>{repair}</p>"))
        checked = ""
        if res.get("tested"):
            checked += f"<p>{rich(rec, res['tested'], where + ' tested')}</p>"
        checked += evidence_list(rec, view, where)
        if checked:
            parts.append(blk("How it was checked", checked))
    elif view["outcome"] == "rejected":
        parts.append(blk("Refuting review", f"<p>{rich(rec, res['search_scope'], where + ' refuting review')}</p>"))
        parts.append(blk("Limits of this status correction", f"<p>{rich(rec, res['limits'], where + ' limits')}</p>"))
        if view["evidence"]:
            parts.append(blk("How it was checked", evidence_list(rec, view, where)))
    elif res["outcome"] == "no_defect_found":
        verdict_note = f'<p class="caveat">{E(NEGATIVE_CAVEAT)}</p>'
        parts.append(blk("What was tested", f"<p>{rich(rec, res['search_scope'], where + ' search scope')}</p>"))
        parts.append(blk("Limits", f"<p>{rich(rec, res['limits'], where + ' limits')}</p>"))
        if view["evidence"]:
            parts.append(blk("How it was checked", evidence_list(rec, view, where)))
    else:
        if c.get("publication_revision") or c.get("status_provenance"):
            verdict_note = ('<p class="caveat caveat-open">The former Open finding is now Unresolved and is not counted as a defect. '
                            'The prior positive version remains available in the correction history.</p>')
        elif c.get("unresolved_context"):
            verdict_note = ('<p class="caveat caveat-open">This contextual question is not settled and is not counted as a defect. '
                            'It does not establish or support the record’s qualifying positive finding.</p>')
        else:
            verdict_note = '<p class="caveat caveat-open">This question is not settled. It is not counted as a defect.</p>'
        parts.append(blk("What is known", f"<p>{rich(rec, res['detail'], where + ' detail')}</p>"))
        parts.append(blk("Why unresolved", f"<p>{rich(rec, res['limits'], where + ' limits')}</p>"))
    rep = c.get("reproduction") or {}
    if rep:
        parts.append(blk("Evidence rerun", f"<p>{E(rep.get('result', '').capitalize())}. {E(rep.get('detail', ''))}</p>"))
    if c.get("novelty"):
        parts.append(blk("Earlier reports", f"<p>{rich(rec, c['novelty'], where + ' novelty')}</p>"))
    if not view["response"]["legacy"] and position and position not in RESPONSE_VERB:
        parts.append(blk("Author response", author_html(rec, view, where)))
    history = render_claim_history(site, page, rec, c["id"], claim_view, SUPPORT_KINDS, VOR_SHORT, fmt_date)
    claim_id = c["id"]
    cite_id = f"cite-{claim_id}"
    exact_url = site.cfg["base_url"].rstrip("/") + f"/cases/{rec['public_id']}/v{rec['version']}/#{claim_id}"
    claim_cite = (f"{site.cfg.get('citation_author', site.cfg['name'])} ({rec['released'][:4]}). Case record {rec['public_id']}, "
                  f"version {rec['version']}, claim {claim_id} ({c['label']}). {site.cfg['name']}. {exact_url}")
    latest = site.c.records[rec["public_id"]][-1]
    current_link = ""
    if latest["version"] != rec["version"] and any(item["id"] == claim_id for item in latest["claims"]):
        url = site.href(page, f"cases/{rec['public_id']}/") + f"#{claim_id}"
        current_link = f'<p><a href="{E(url)}">Read the current claim</a></p>'
    citation = (f'<details class="claim-history"><summary>Cite this claim</summary>'
                f'<p class="cite" id="{E(cite_id)}">{E(claim_cite)}</p>'
                f'<button class="btn" type="button" data-copy="{E(cite_id)}">Copy claim citation</button>'
                f'{current_link}</details>')
    meta_dl = f'<dl class="stmt-meta">{stmt_meta}</dl>' if stmt_meta else ""
    stmt = (f'<figure class="stmt"><blockquote><p><span class="stmt-l">{E(c["label"])}.</span> '
            f'<span class="stmt-t">{rich(rec, c["statement"], where + " statement")}</span></p></blockquote>'
            f'{meta_dl}</figure>')
    return f"""
<section class="claim fam-{fam}" id="{E(c['id'])}">
  <header class="claim-head">
    <p class="claim-meta">{' · '.join(E(x) for x in meta)}</p>
    <h2>{E(c['label'])}</h2>
  </header>
  {stmt}
  {verdict_note}
  <div class="blks">{''.join(parts)}</div>
  {history}
  {citation}
</section>"""


def latest_correction_descendant(versions, source_version, claim_id):
    by_version = {record["version"]: record for record in versions}
    latest_record = versions[-1]
    latest_claim = next((item for item in latest_record["claims"] if item["id"] == claim_id), None)

    def reaches_source(record):
        cursor = next((item for item in record["claims"] if item["id"] == claim_id), None)
        seen = set()
        while cursor:
            revision = cursor.get("publication_revision")
            provenance = cursor.get("status_provenance")
            if provenance:
                prior_version = provenance["revision_version"]
            elif revision:
                prior_version = revision["from_version"]
            else:
                return False
            if prior_version == source_version:
                return True
            if prior_version in seen:
                return False
            seen.add(prior_version)
            prior = by_version.get(prior_version)
            cursor = next((item for item in prior["claims"] if item["id"] == claim_id), None) if prior else None
        return False

    if latest_claim and any(reaches_source(record) for record in versions if record["version"] != source_version):
        return latest_claim
    return None


def render_formal_checks(site, page, rec):
    checks = rec.get("formal_checks", [])
    if not checks:
        return ""
    cards = []
    for check in checks:
        role = ("Counterexample certificate" if check["role"] == "counterexample"
                else "Supplementary theorem")
        source = check["source"]
        source_url = site.href(page, "static/" + source["path"])
        assets = {asset["path"]: asset for asset in check["reproduction"]}
        readme = next(asset for path, asset in assets.items() if path.endswith("/README.md"))
        script = next(asset for path, asset in assets.items() if path.endswith("/reproduce.ps1"))
        bundle = next(asset for path, asset in assets.items() if path.endswith(".zip"))
        results = next(asset for path, asset in assets.items() if path.endswith("/VerificationResults.json"))
        readme_url = site.href(page, "static/" + readme["path"])
        script_url = site.href(page, "static/" + script["path"])
        bundle_url = site.href(page, "static/" + bundle["path"])
        related_claim = check.get("claim_id") or rec.get("primary_claim_id") or next(
            (claim["id"] for claim in rec.get("claims", []) if claim.get("role") == "main"), None)
        related_claim_html = (f'<p>Separate from <a href="#{E(related_claim)}">case claim {E(related_claim)}</a>.</p>'
                              if check["role"] == "supplementary_theorem" and related_claim else "")
        dependency_label = "Lean core; no external packages" if check["mathlib"] == "none" else "Mathlib v4.36.0"
        cards.append(f'''<article class="formal-check">
  <p class="formal-check-meta">{E(role)} · Lean check passed on {E(check["checked_on"])} · Lean 4.36.0 · {E(dependency_label)}</p>
  <h3>{E(check["label"])}</h3>
  <p><strong>Encoded target:</strong> {E(check["statement"])}</p>
  <p><strong>Source-to-Lean fidelity:</strong> {E(check["fidelity"])}</p>
  {related_claim_html}
  <p><a href="{E(source_url)}">Download Lean source</a> · SHA-256 <code class="mono">{E(source["sha256"])}</code></p>
  <p><a href="{E(readme_url)}">Reproduction instructions</a> · <a href="{E(script_url)}">PowerShell script</a> ·
     <a href="{E(site.href(page, "static/" + results["path"]))}">Build results and axiom output</a>
     (SHA-256 <code class="mono">{E(results["sha256"])}</code>) ·
     <a href="{E(bundle_url)}">Download pinned source bundle</a></p>
</article>''')
    return ('''<section class="after formal-checks" id="formal-checks">
<h2>Machine-checked Lean formalization (optional)</h2>
  <p>Lean checks the encoded statement with the pinned toolchain. The scope below records the separate AI review of the translation from the published mathematics. Confirmation requires separately recorded human mathematical verification.</p>''' + "\n".join(cards) + "</section>")


def render_record(site, rec, frozen=False):
    rid, ver = rec["public_id"], rec["version"]
    page = f"cases/{rid}/v{ver}/index.html" if frozen else f"cases/{rid}/index.html"
    cfg = site.cfg
    current = site.c.records[rid][-1]
    w = rec["work"]
    digest = next(d for k, i, v, d in site.c.verified if k == "record" and i == rid and v == ver)
    claims = rec["claims"]
    n = len(claims)
    corr = rec.get("correction")
    views = [claim_view(rec, c) for c in claims]
    overview = ""
    if n > 1:
        rows = "".join(
            f'<tr><td class="ov-n">{i}</td><td><a href="#{E(c["id"])}">{E(c["label"])}</a>'
            f'<span class="ov-kind">{E(CLAIM_KINDS[c["kind"]])} · {E(ROLES[c["role"]])}</span></td>'
            f'<td>{finding_badge(c)}</td><td class="ov-ver">{status_cell(site, page, rec, c)}</td></tr>'
            for i, c in enumerate(claims, start=1))
        overview = (f'<section class="overview" aria-label="Claims in this paper"><h2 class="ov-h">{n} claims investigated in this paper</h2>'
                    f'<table class="ov"><tbody>{rows}</tbody></table></section>')
    legacy_response = ""
    if rec.get("schema") not in {2, 3}:
        response_html = author_html(rec, views[0], rid)
        legacy_response = f'<section class="after" id="author-position"><h2>Author position on the case</h2>{response_html}</section>'
    resp = []
    if corr:
        state = corr.get("state", "formal_correction_published")
        if state == "announced":
            ctext = (f"<strong>Announced.</strong> {E(fmt_date(corr['date']))}. {E(corr['note'])} "
                     "No public correction is represented here as completed or independently verified.")
        elif state == "author_supplied":
            ctext = (f"<strong>Author-supplied correction.</strong> {E(fmt_date(corr['date']))}. {E(corr['note'])} "
                     "This records material supplied privately by the authors; it is not presented as a public journal or arXiv correction.")
        elif state == "public_revision_verified":
            link = f" ({doi_html(site, corr['doi'])})" if corr.get("doi") else ""
            ctext = (f"<strong>Public revision verified.</strong> {E(fmt_date(corr['date']))}.{link} {E(corr['note'])}")
        elif corr["relation"] == "before_audit":
            link = f" ({doi_html(site, corr['doi'])})" if corr.get("doi") else ""
            ctext = (f"{E(corr['type'].capitalize())} published in {E(fmt_month(corr['date']))}, before this audit{link}. "
                     "Not an outcome of this audit.")
        else:
            link = f" ({doi_html(site, corr['doi'])})" if corr.get("doi") else ""
            attrib = ("It credits this audit." if corr["attribution"] == "credits_programme" else
                      "It does not mention this audit; we do not claim it resulted from our work.")
            ctext = (f"{E(corr['type'].capitalize())} published {E(fmt_date(corr['date']))}, after the authors were contacted"
                     f"{link}. {E(attrib)} {E(corr['note'])}")
        affected = [f'<a href="#{E(c["id"])}-source-correction">{E(c["label"])}</a>'
                    for c in claims if claim_source_correction(rec, c)]
        scope = f'<p class="small">Affected {"claim" if len(affected) == 1 else "claims"} · {", ".join(affected)}</p>' if affected else ""
        resp.append(f"<dt>Source-paper correction</dt><dd>{ctext}{scope}</dd>")
    else:
        resp.append("<dt>Source-paper correction</dt><dd>None recorded.</dd>")
    preprint = related_preprint(site.c, rec)
    if preprint:
        resp.append(f'<dt>Related preprint</dt><dd><a href="{E(preprint["url"])}">arXiv:{E(preprint["arxiv_id"])}</a></dd>')
    same_paper = same_paper_records(site.c, rec)
    if same_paper:
        links = ", ".join(f'<a href="{E(site.href(page, f"cases/{case_id}/"))}">{E(case_id)}</a>' for case_id in same_paper)
        resp.append(f"<dt>Other findings on this paper</dt><dd>{links}</dd>")
    for item in rec.get("related", []):
        link = doi_html(site, item["doi"]) if item.get("doi") else ""
        note = f" {E(item['note'])}" if item.get("note") else ""
        resp.append(f"<dt>Related work</dt><dd>{E(item['citation'])} {link}.{note}</dd>")
    for ch in rec.get("challenges", []):
        resp.append(f"<dt>{E(ch['type'].capitalize())}</dt><dd>{E(fmt_date(ch['date']))}, by {E(ch['by'])}. {E(ch['outcome'])}.</dd>")
    history_items = []
    for item in sorted(rec["history"], key=lambda x: x["date"]):
        label = E(item["label"])
        if item.get("pull_request"):
            url = item["pull_request"]
            number = url.rsplit("/", 1)[-1]
            label += f' <a href="{E(url)}">GitHub pull request #{E(number)}</a>'
        history_items.append(f'<li><span class="h-d">{E(fmt_date(item["date"]))}</span>'
                             f'<span class="h-t">{label}</span></li>')
    hist = "".join(history_items)
    vers = "".join(
        f'<li id="version-{E(ch["version"])}"><a href="{site.href(page, "cases/" + rid + "/v" + ch["version"] + "/")}">Version {E(ch["version"])}</a>'
        f'<span class="h-d">{E(fmt_date(ch["date"]))}</span><span class="h-t">{E(ch["change"])}'
        f'{" <strong>Our correction.</strong>" if ch.get("our_correction") else ""}</span></li>'
        for ch in rec["changelog"])
    files = "".join(f'<li class="mono">{E(f["name"])}</li>' for f in rec["evidence"]["files"])
    # Only routine single-edition chronology is collapsed. Material developments
    # (including any correction, author position or challenge) stay visible.
    history_html = f'<section class="after" id="history"><h2>History</h2><ol class="hist">{hist}</ol></section>'
    if len(rec["changelog"]) == 1 and len(rec["history"]) == 1 and not corr and not rec.get("challenges") and not any(v["response"]["position"] for v in views):
        history_html = f'<details class="after" id="history"><summary>Record history</summary><ol class="hist">{hist}</ol></details>'
    technical_notes = []
    note_entries = rec.get("technical_notes", [])
    has_addendum = any("addendum" in note for note in note_entries)
    for note in note_entries:
        pdf_url = site.href(page, note["path"])
        note_meta = fmt_date(note["date"])
        addendum = note.get("addendum")
        report = site.reports_by_note_path.get(note["path"])
        title_html = summary_html = code_link = ""
        pdf_label = "Read technical note (PDF)"
        if addendum:
            title_html = f'<h3>{E(addendum["title"])}</h3>'
            summary_html = f'<p>{E(addendum["summary"])}</p>'
            note_meta = f"Addendum · {note_meta}"
            pdf_label = "Read addendum (PDF)"
            if "code" in addendum:
                code_url = site.href(page, addendum["code"]["path"])
                note_meta = f'Reproduction note · {fmt_date(note["date"])}'
                pdf_label = "Read reproduction note (PDF)"
                code_link = f' &middot; <a href="{E(code_url)}" download>Download Python code</a>'
        elif has_addendum and report:
            title_html = f'<h3>{E(report["title"])}</h3>'
            note_meta = f"Original report · Version {note['version']} · {note_meta}"
        elif note["path"] == "technical-notes/principal-strata-mediation-all-four/v3.1.pdf":
            pdf_label = "Read rare-cell counterexample (PDF)"
            note_meta += f" &middot; Version {note['version']}"
        elif len(note_entries) > 1:
            note_meta += f" · Version {note['version']}"
        if note.get("pages"):
            unit = "page" if note["pages"] == 1 else "pages"
            note_meta += f" · {note['pages']} {unit}"
        report_link = (f' &middot; <a href="{E(site.href(page, report.get("catalogue_target") or report["landing_target"]))}">Cite technical report</a>'
                       if report and not frozen else "")
        technical_notes.append(f'''<article class="technical-note">
  {title_html}<p class="technical-note-meta">{E(note_meta)}</p>
  {summary_html}<p><a class="pdf-link" href="{E(pdf_url)}">{pdf_label}</a>{code_link}{report_link}</p>
</article>''')
    technical_note_section = (f'<section class="after technical-notes" id="technical-notes"><h2>As Stated technical note</h2>'
                              f'{"".join(technical_notes)}</section>' if technical_notes else "")
    formal_check_section = render_formal_checks(site, page, rec)
    evidence_package = doi_html(site, rec["evidence"]["package_doi"]) if rec["evidence"].get("package_doi") else ""
    outreach_status = (rec.get("outreach") or {}).get("status")
    outreach_text = OUTREACH_STATES.get(outreach_status)
    outreach_section = (f'<section class="after" id="outreach"><h2>Author outreach</h2><p>{E(outreach_text)}. '
                        'Outreach does not determine the finding status.</p></section>'
                        if outreach_text else "")
    url = cfg["base_url"].rstrip("/") + f"/cases/{rid}/v{ver}/"
    citation_author = cfg.get("citation_author", cfg["name"])
    cite = f"{citation_author} ({rec['released'][:4]}). Case record {rid}, version {ver}: {rec['title']}. {cfg['name']}. {url}"
    bib = (f"@misc{{{rid.replace('-', '_')}_v{ver.replace('.', '_')},\n  author = {{{{{citation_author}}}}},\n"
           f"  title = {{Case record {rid}, version {ver}: {rec['title']}}},\n  howpublished = {{{cfg['name']}}},\n"
           f"  year = {{{rec['released'][:4]}}},\n  url = {{{url}}}\n}}")
    notes = ""
    if frozen and ver != current["version"]:
        changed = []
        versions = site.c.records[rid]
        for old_claim in rec["claims"]:
            newest = latest_correction_descendant(versions, ver, old_claim["id"])
            if newest is not None:
                view = claim_view(current, newest)
                target = site.href(page, f"cases/{rid}/#{newest['id']}")
                changed.append(f'<li>Current status for claim <a href="{target}">{E(newest["id"])}</a>: '
                               f'{status_html(site, page, view["status"])}.</li>')
        status_note = f'<ul>{"".join(changed)}</ul>' if changed else ""
        notes += (f'<p class="notice">Archived version {E(ver)}. The current version is '
                  f'<a href="{site.href(page, "cases/" + rid + "/")}">{E(current["version"])}</a>.</p>{status_note}')
    fams = [family(c)[0] for c in claims]
    open_n = sum(1 for v in views if v["status"] == "open")
    conf_n = sum(1 for v in views if v["status"] == "confirmed")
    unresolved_n = sum(1 for v in views if v["outcome"] == "unresolved")
    rejected_n = sum(1 for v in views if v["outcome"] == "rejected")
    status_fact = " · ".join(x for x in [f"{open_n} Open" if open_n else "", f"{conf_n} Confirmed" if conf_n else "",
                                         f"{unresolved_n} Unresolved" if unresolved_n else "",
                                         f"{rejected_n} Rejected" if rejected_n else ""] if x)
    body = f"""
<div class="wrap case">
<nav class="crumbs" aria-label="Breadcrumb"><a href="{site.href(page, 'cases/')}">Cases</a><span aria-hidden="true">/</span><span>{E(rid)}</span></nav>
{notes}
<header class="case-head">
  <p class="eyebrow">Case record · {E(TRACKS[rec['track']])}</p>
  <h1>{E(w['title'])}</h1>
<p class="byline"><span class="source-kind">Original published paper</span><br>{E(author_list(w['authors']))} · {venue_line(w)} · {source_html(site, w)}</p>
  <p class="lede">{rich(rec, rec['headline'], rid + ' headline')}</p>
  <ul class="case-facts">
    <li><span class="cf-k">Findings</span>{''.join(f'<i class="mk-dot fd-{f}" title="{E(FAMILY_LABEL[f])}"></i>' for f in fams)}<span class="cf-v">{n} claim{"s" if n != 1 else ""}</span></li>
    {f'<li><span class="cf-k">Status</span><span class="cf-v">{E(status_fact)}</span></li>' if status_fact else ''}
    <li><span class="cf-k">Updated</span><span class="cf-v">{E(fmt_date(rec['released']))} · version {E(ver)}</span></li>
  </ul>
</header>
<div class="case-grid">
<article class="case-main">
  {overview}
  {''.join(render_claim(site, page, rec, c, i, n, digest) for i, c in enumerate(claims, start=1))}
  {formal_check_section}
  {technical_note_section}
  {outreach_section}
  {legacy_response}
  <section class="after" id="corrections"><h2>Corrections and related work</h2><dl class="rd">{''.join(resp)}</dl></section>
  {history_html}
  <section class="after" id="versions"><h2>Versions</h2><ol class="hist">{vers}</ol>
  <p class="note">Each released version has a permanent address.</p></section>
  <section class="after" id="ai-use"><h2>Use of AI in this case</h2><p>{E(rec['statements']['ai_use'])}</p></section>
</article>
<aside class="case-aside" aria-label="Record details">
  <dl class="side">
    <dt>Record</dt><dd><span class="mono">{E(rid)}</span>, version {E(ver)}<br>released {E(fmt_date(rec['released']))}</dd>
    <dt>Evidence package</dt><dd>{evidence_package}{"<br>" if evidence_package else ""}
      <span class="small muted">{E(rec['evidence']['licence'])}</span>{f'<ul class="files">{files}</ul>' if files else ''}</dd>
    <dt id="verification">Release verification</dt><dd class="small">Record SHA-256
      <span class="mono hash" title="{E(digest)}">{E(digest[:16])}…</span> verified when the site was built.
      Each version has recorded authorization and release checks. Tests and a privacy scan are required before deployment.
      <a href="{site.href(page, f'data/records/{rid}/v{ver}.json')}">JSON</a> · <a href="{site.href(page, 'methodology/')}#release">How</a></dd>
    <dt>Cite this record</dt><dd><p class="cite" id="cite-text">{E(cite)}</p>
      <button class="btn" type="button" data-copy="cite-text">Copy citation</button>
      <details><summary>BibTeX</summary><pre class="bibtex" id="bibtex">{E(bib)}</pre>
      <button class="btn" type="button" data-copy="bibtex">Copy BibTeX</button></details></dd>
  </dl>
</aside>
</div>
</div>
"""
    current_url = cfg["base_url"].rstrip("/") + f"/cases/{rid}/"
    canonical = f'<link rel="canonical" href="{E(current_url)}">' if not frozen else ""
    site.add(page, layout(site, page, f"{w['title']} ({rid})", body, "cases/", rec["headline"],
                          indexable=not frozen, cls="record", head_html=canonical), indexable=not frozen)



def collect_scholarly_reports(site):
    """Join immutable report descriptions to their exact case version and PDF."""
    site.reports = {}
    site.reports_by_note_path = {}
    landing_paths = {}
    source_path = site.c.root / "report_source_text.json"
    source_text = json.loads(source_path.read_text(encoding="utf-8")) if source_path.is_file() else {}
    _require(isinstance(source_text, dict), "report source projection must be an edition map")
    verified_reports = {(report_id, edition): digest for kind, report_id, edition, digest
                        in site.c.verified if kind == "scholarly_report"}
    source_editions = set()
    for report_id, editions in site.c.scholarly_reports.items():
        editions.sort(key=lambda item: vkey(item["edition"]))
        editions = [item for item in editions if item.get("disposition", "report") in {"report", "correction"}]
        if not editions:
            continue
        rendered = []
        for spec in editions:
            rec = next(item for item in site.c.records[spec["case_id"]]
                       if item["version"] == spec["case_version"])
            note = next(item for item in rec["technical_notes"] if item["path"] == spec["note_path"])
            directory = note["path"].rsplit("/", 1)[0] + "/"
            _require(directory not in landing_paths or landing_paths[directory] == report_id,
                     f"scholarly report landing-page path is shared: {directory}")
            landing_paths[directory] = report_id
            # TECP already has one deployed scholarly identity at its family URL.
            # Keep that URL canonical for the original v1.0 report and make the
            # formerly generated version URL a noindex compatibility alias.
            preserve_landing = report_id == "tecp-candidate-pooling" and spec["edition"] == "1.0"
            page = directory + ("index.html" if preserve_landing else f"v{spec['edition']}.html")
            has_verified_rendition = ((report_id, spec["edition"]) in site.c.scholarly_report_renditions)
            scop_catalog_only = (report_id == "scop-lower-fcr-bound" and spec["edition"] == "2.0" and
                                 spec.get("schema") == 1 and not has_verified_rendition)
            _require(not has_verified_rendition or not spec.get("full_text_html") or
                     spec.get("_full_text_from_additive_rendition"),
                     f"scholarly report {report_id} v{spec['edition']} has competing inline and additive full text")
            pathwise_pdf_pilot = report_id == "pathwise-best-response-spaces" and spec["edition"] == "1.0"
            direct_pdf = not has_verified_rendition and (
                preserve_landing or pathwise_pdf_pilot or spec.get("access") == "full_text_pdf"
            )
            source_key = f"{report_id}/v{spec['edition']}"
            pdf_text = source_text.get(source_key)
            if source_key in source_text:
                source_editions.add(source_key)
                source_fields = {"companion_sha256", "pdf_sha256", "abstract", "references",
                                 "printed_on", "printed_edition_label", "basis"}
                _require(isinstance(pdf_text, dict) and source_fields <= set(pdf_text) <= source_fields | {"claim_id"} and
                         pdf_text["companion_sha256"] == verified_reports[(report_id, spec["edition"])] and
                         pdf_text["pdf_sha256"] == note["sha256"] and
                         pdf_text["basis"] in {"matching_pdf_text", "checked_math_transcription"} and
                         isinstance(pdf_text["abstract"], str) and
                         len(pdf_text["abstract"].split()) >= 15 and
                         isinstance(pdf_text["printed_on"], str) and
                         re.fullmatch(r"\d{4}-\d{2}-\d{2}", pdf_text["printed_on"]) and
                         isinstance(pdf_text["printed_edition_label"], str) and
                         re.fullmatch(r"(?:Draft(?: version)?|Version) \d+(?:\.\d+)*",
                                      pdf_text["printed_edition_label"], re.IGNORECASE) and
                         isinstance(pdf_text["references"], list) and
                         pdf_text["references"] and all(isinstance(item, str) and item.strip()
                                                       for item in pdf_text["references"]),
                         f"{source_key}: PDF text projection does not bind the released edition")
                if "claim_id" in pdf_text:
                    _require(any(c["id"] == pdf_text["claim_id"] for c in rec["claims"]),
                             f"{source_key}: projected report claim is absent from its released case version")
            use_pdf_abstract = direct_pdf and pdf_text is not None and not spec.get("full_text_html")
            if use_pdf_abstract:
                direct_pdf = False
            report_route = "catalog_only" if scop_catalog_only else "direct_pdf" if direct_pdf else "html"
            report = dict(spec, directory=directory, page=page,
                          pdf_text=pdf_text,
                          use_pdf_abstract=use_pdf_abstract,
                          preserve_landing=preserve_landing,
                          report_route=report_route,
                          family_page=directory + "index.html",
                          landing_target=note["path"] if direct_pdf or scop_catalog_only else page,
                          catalogue_target=directory if preserve_landing else page,
                          record=rec, note=note)
            rendered.append(report)
            site.reports_by_note_path[note["path"]] = report
        superseded = {item["supersedes_report_edition"] for item in rendered if item.get("supersedes_report_edition")}
        for item in rendered:
            item["superseded"] = item["edition"] in superseded
        site.reports[report_id] = rendered
    _require(source_editions == set(source_text), "report source projection includes an unknown edition")


def current_case_status(record):
    if record.get("status") == "withdrawn":
        return "Withdrawn"
    labels = []
    for claim in record["claims"]:
        view = claim_view(record, claim)
        if view["status"] == "confirmed":
            label = "Confirmed"
        elif view["status"] == "open":
            label = "Open"
        elif view["outcome"] == "no_defect_found":
            label = "No defect found"
        elif view["outcome"] == "unresolved":
            label = "Unresolved"
        elif view["outcome"] == "rejected":
            label = "Rejected"
        else:
            label = "Current status recorded"
        if label not in labels:
            labels.append(label)
    if len(labels) == 1 and len(record["claims"]) == 1:
        return labels[0]
    if len(labels) == 1:
        return f"{labels[0]} across {len(record['claims'])} claims"
    return f"Mixed across {len(record['claims'])} claims: {', '.join(labels)}"


def report_support_links(site, report, current):
    """Link a report to its frozen source case and to the current scientific record."""
    page = report["page"]
    case = report["case_id"]
    version = report["case_version"]
    claims = report["record"]["claims"]
    exact = f"cases/{case}/v{version}/"
    current_path = f"cases/{case}/"
    label = f"Read case version {version} accompanying this report"
    claim_id = (report.get("pdf_text") or {}).get("claim_id")
    if not claim_id and len(claims) == 1:
        claim_id = claims[0]["id"]
    if claim_id:
        exact += "#" + claim_id
        label = f"Read the claim in case version {version}"
        if any(claim["id"] == claim_id for claim in current["claims"]):
            current_path += "#" + claim_id
    return (f'<nav class="report-support" aria-label="Case records">'
            f'<p><a href="{E(site.href(page, exact))}">{E(label)}</a></p>'
            f'<p><a href="{E(site.href(page, current_path))}">View current case record</a></p></nav>')


def report_version_history(site, page, editions, viewed=None):
    """All editions of one contribution, including exact released PDF predecessors.

    A PDF without a scholarly companion remains a PDF plus its frozen case link;
    do not invent a report identity, title or citation metadata for it.
    """
    latest = editions[-1]
    entries = []
    known = {edition["note"]["path"] for edition in editions}
    for edition in editions:
        num = edition["edition"]
        label = f'Version {E(num)}'
        link = label if edition is viewed else f'<a href="{E(site.href(page, edition["catalogue_target"]))}">{label}</a>'
        status = ' (current)' if edition is latest else ''
        note = edition["note"]
        entries.append((vkey(num), f'<li>{link}{status} &middot; {E(fmt_date(note["date"]))} '
                        f'&middot; <a href="{E(site.href(page, note["path"]))}">PDF</a>'
                        f'<span class="report-history-title">{E(edition["title"])}</span></li>'))
    for case_id in sorted({edition["case_id"] for edition in editions}):
        for record in site.c.records[case_id]:
            for note in record.get("technical_notes", []):
                path = note["path"]
                if (path in known or path.rsplit("/", 1)[0] + "/" != latest["directory"]
                        or vkey(note["version"]) >= vkey(latest["note"]["version"])):
                    continue
                known.add(path)
                case_path = f'cases/{case_id}/v{record["version"]}/'
                entries.append((vkey(note["version"]),
                                f'<li>Version {E(note["version"])} (historical PDF) &middot; {E(fmt_date(note["date"]))} '
                                f'&middot; <a href="{E(site.href(page, path))}">PDF</a> '
                                f'&middot; <a href="{E(site.href(page, case_path))}">Supporting case version</a></li>'))
    if len(entries) <= 1:
        return ""
    items = "".join(html for _, html in sorted(entries, key=lambda item: item[0], reverse=True))
    return f'<section class="report-section report-history" id="report-versions"><h2>Version history</h2><ol>{items}</ol></section>'


def render_scholarly_reports(site):
    """Render stable edition pages and non-indexed report-family gateways."""
    rows = []
    for report_id, editions in site.reports.items():
        latest = editions[-1]
        for report in editions:
            rec, note = report["record"], report["note"]
            report_case = report["case_id"]
            title, abstract = report["title"], report.get("abstract", "")
            author_list = report.get("authors", [note["creator"]])
            display_author = ", ".join(author_list)
            public_date = report.get("public_release_date", note["date"])
            issued_on = report.get("issued_on", note["date"])
            printed_edition = report.get("printed_edition", report["edition"])
            page = report["page"]
            pdf_text = report["pdf_text"]
            abstract_heading = "As Stated scope summary" if report.get("schema") == 1 else "Abstract"
            printed_on = issued_on
            printed_label = f"Printed version {printed_edition}"
            if report["use_pdf_abstract"]:
                abstract = pdf_text["abstract"]
                abstract_heading = "Abstract"
                printed_on = pdf_text["printed_on"]
                printed_label = f"PDF marking: {pdf_text['printed_edition_label']}"
            abstract_html = E(abstract)
            report_description = abstract or title
            if report["use_pdf_abstract"] and pdf_text["basis"] == "checked_math_transcription":
                abstract_html = mathml.render(abstract, f"{report_id} v{report['edition']} abstract")
                report_description = title
            current = site.c.records[report_case][-1]
            support_links = report_support_links(site, report, current)
            edition_history = report_version_history(site, page, editions, report)
            version_link = '<p class="small"><a href="#report-versions">Version history</a></p>' if edition_history else ""
            cite_url = site.cfg["base_url"].rstrip("/") + "/" + report["catalogue_target"].lstrip("/")
            cite_text = (f'{display_author} ({issued_on[:4]}). {title}. Technical report '
                         f'{report["report_number"]}, version {report["edition"]}. {cite_url}')
            bib_authors = " and ".join("{As Stated}" if a == "As Stated" else a for a in author_list)
            bib = (f'@techreport{{{report_id}-{report["edition"]},\n'
                   f'  author = {{{bib_authors}}},\n  title = {{{title}}},\n'
                   f'  institution = {{{site.cfg["name"]}}},\n  year = {{{issued_on[:4]}}},\n'
                   f'  number = {{{report["report_number"]}}},\n  url = {{{cite_url}}}\n}}')
            citation_panel = (f'<section class="report-citation"><h2>Cite this technical report</h2>'
                              f'<p id="cite-report">{E(cite_text)}</p>'
                              f'<button class="btn report-copy" type="button" data-copy="cite-report">Copy citation</button>'
                              f'<details><summary>BibTeX</summary><pre class="bibtex" id="bibtex-report">{E(bib)}</pre>'
                              f'<button class="btn report-copy" type="button" data-copy="bibtex-report">Copy BibTeX</button></details></section>')
            archived_edition = report["superseded"]
            archive_notice = ""
            if archived_edition:
                archive_notice = (f'<p class="report-correction">Superseded report edition. '
                                  f'<a href="{E(site.href(page, latest["catalogue_target"]))}">Read the current report edition</a>.</p>')
            if report.get("report_route") == "direct_pdf":
                if not archived_edition:
                    site.sitemap_paths.add(note["path"])
                current_case_route = f'cases/{report_case}/v{current["version"]}/'
                current_case_href = E(site.href(page, current_case_route))
                current_notice = (f'As Stated case update ({E(fmt_date(current["released"]))}, '
                                  f'case version {E(current["version"])}): {E(current_case_status(current))}. '
                                  f'<a href="{current_case_href}">Open the exact current case record (version {E(current["version"])})</a>.')
                if report.get("preserve_landing"):
                    current_scope = " ".join(claim.get("result", {}).get("summary", "")
                                              for claim in current.get("claims", [])
                                              if claim.get("result", {}).get("summary", "")).strip()
                    direct_body = (f'<main class="wrap scholarly-wrap scholarly-catalog">'
                                   f'<header class="scholarly-head"><p class="eyebrow">Technical report record</p>'
                                   f'<h1>{E(title)}</h1><p class="report-author">{E(display_author)}</p>'
                                   f'<p class="report-meta"><time datetime="{E(public_date)}">Public release {E(fmt_date(public_date))}</time>'
                                   f'<span>Version {E(report["edition"])}</span></p>{version_link}{archive_notice}</header>'
                                   f'{citation_panel}'
                                   f'<section class="report-section"><h2>As Stated scope summary</h2><p>{E(report.get("abstract", ""))}</p></section>'
                                   f'<section class="report-section current-case-note"><h2>Current case status and scope</h2>'
                                   f'<p>As Stated case update ({E(fmt_date(current["released"]))}, case version {E(current["version"])}): '
                                   f'{E(current_case_status(current))}. {E(current_scope)}</p>'
                                   f'<p><a href="{current_case_href}">Open the exact current case record (version {E(current["version"])})</a></p></section>'
                                   f'<p><a class="report-pdf" href="{E(site.href(page, note["path"]))}">Read PDF</a></p>'
                                   f'{support_links}{edition_history}</main>')
                else:
                    direct_body = (f'<div class="wrap scholarly-wrap"><header class="scholarly-head">'
                                   f'<p class="eyebrow">Technical report PDF</p><h1>{E(title)}</h1>'
                                   f'<p class="report-author">{E(display_author)}</p>'
                                   f'<p class="report-meta"><time datetime="{E(public_date)}">Public release {E(fmt_date(public_date))}</time>'
                                   f'<span>Version {E(report["edition"])}</span></p>'
                                   f'{version_link}{archive_notice}<p class="current-case-note">{current_notice}</p></header>'
                                   f'<p><a class="report-pdf" href="{E(site.href(page, note["path"]))}">Read PDF</a></p>'
                                   f'{support_links}{citation_panel}{edition_history}</div>')
                direct_page = layout(site, page, title, direct_body, "technical-reports/",
                                     "Technical report PDF and current case record.",
                                     indexable=False, cls="scholarly-pdf-route")
                site.add(page, direct_page, indexable=False)
                if report.get("preserve_landing"):
                    alias_page = report["directory"] + f"v{report['edition']}.html"
                    alias_body = (f'<main class="wrap scholarly-wrap"><h1>{E(title)}</h1>'
                                  f'<p>This compatibility address points to the searchable report PDF.</p>'
                                  f'<p><a href="{E(site.href(alias_page, note["path"]))}">Read the report PDF</a>.</p></main>')
                    alias_html = layout(site, alias_page, title, alias_body, "technical-reports/",
                                        "Compatibility link to the technical report PDF.",
                                        indexable=False, cls="scholarly-alias")
                    site.add(alias_page, alias_html, indexable=False)
                continue
            if report.get("report_route") == "catalog_only":
                summary = report.get("abstract", "")
                catalog_body = (f'<div class="wrap scholarly-wrap"><header class="scholarly-head">'
                                f'<p class="eyebrow">Technical report record</p><h1>{E(title)}</h1>'
                                f'<p class="report-author">{E(display_author)}</p>{version_link}{archive_notice}</header>'
                                f'<section class="report-section"><h2>As Stated scope summary</h2><p>{E(summary)}</p></section>'
                                f'<p><a href="{E(site.href(page, note["path"]))}">Read the full-text PDF</a></p>'
                                f'{support_links}{citation_panel}{edition_history}</div>')
                catalog_page = layout(site, page, title, catalog_body, "technical-reports/",
                                      "Technical report record and searchable PDF.", indexable=False,
                                      cls="scholarly-catalog-only")
                site.add(page, catalog_page, indexable=False)
                continue
            absolute = site.cfg["base_url"] + (report["directory"] if report.get("preserve_landing") else page)
            pdf_absolute = site.cfg["base_url"] + note["path"]
            tags = {
                "citation_title": title,
                "citation_publication_date": public_date.replace("-", "/"),
                "citation_technical_report_institution": site.cfg["name"],
                "citation_technical_report_number": report["report_number"],
                "citation_pdf_url": pdf_absolute,
            }
            head = "\n".join(f'<meta name="{E(k)}" content="{E(v)}">' for k, v in tags.items())
            head += "\n" + "\n".join(f'<meta name="citation_author" content="{E(author)}">' for author in author_list)
            head += f'\n<link rel="canonical" href="{E(absolute)}">\n'
            h = lambda target: E(site.href(page, target))
            latest_version = current["version"]
            status = current_case_status(current)
            current_notice = (f'As Stated case update ({E(fmt_date(current["released"]))}, '
                              f'case version {E(latest_version)}): {E(status)}. '
                              f'<a href="{h(f"cases/{report_case}/")}">Open the current case record</a>.')
            current_scope_section = ""
            if report.get("preserve_landing"):
                current_scope = " ".join(claim.get("result", {}).get("summary", "")
                                         for claim in current.get("claims", [])).strip()
                if current_scope:
                    current_scope_section = (
                        f'<section class="report-section current-case-note"><h2>Current case scope</h2>'
                        f'<p>{E(current_scope)}</p></section>'
                    )
                current_notice = (
                    f'As Stated case update ({E(fmt_date(current["released"]))}, '
                    f'case version {E(latest_version)}): {E(status)}. '
                    f'<a href="{h(f"cases/{report_case}/v{latest_version}/")}">Open the exact current case record</a>.'
                )
            source_correction = current.get("correction")
            if source_correction:
                correction_status = (f'{source_correction.get("type", "Correction").replace("_", " ")} — '
                                     f'{source_correction.get("state", "recorded").replace("_", " ")}')
                current_notice += f' Audited-paper correction: {E(correction_status)}.'
            else:
                current_notice += ' Audited-paper correction: none recorded in this case version.'
            current_notice_html = f'<p class="current-case-note">{current_notice}</p>'
            correction_links = []
            if report.get("supersedes_note_version"):
                old_path = note["path"].rsplit("/", 1)[0] + f"/v{report['supersedes_note_version']}.pdf"
                correction_links.append(
                    f'<p class="report-correction">This report corrects and supersedes technical-note '
                    f'version {E(report["supersedes_note_version"])}. '
                    f'<a href="{h(old_path)}">Read the superseded note</a>.</p>')
            if report.get("supersedes_report_edition"):
                prior = next(item for item in editions if item["edition"] == report["supersedes_report_edition"])
                correction_links.append(
                    f'<p class="report-correction">This edition supersedes report version '
                    f'{E(report["supersedes_report_edition"])}. '
                    f'<a href="{E(site.href(page, prior["page"]))}">Read the earlier report edition</a>.</p>')
            if report["edition"] != latest["edition"]:
                correction_links.append(
                    f'<p class="report-correction">This edition has been superseded by report version '
                    f'{E(latest["edition"])}. '
                    f'<a href="{E(site.href(page, latest["page"]))}">Read the current report edition</a>.</p>')
            correction_link = "".join(correction_links)
            work = rec["work"]
            reference = citation_line(work, report.get("reference_issue"))
            reference_section = (f'<section class="report-section"><h2>References</h2>'
                                 f'<ol class="report-references"><li>{E(reference)} {source_html(site, work)}</li></ol></section>')
            if pdf_text is not None:
                printed_references = "".join(f"<li>{E(item)}</li>" for item in pdf_text["references"])
                reference_section = (f'<section class="report-section"><h2>References</h2>'
                                     f'<ol class="report-references">{printed_references}</ol>'
                                     f'<p>Audited paper: {source_html(site, work)}</p></section>')
            body = f"""
<div class="wrap scholarly-wrap">
<nav class="crumbs" aria-label="Breadcrumb"><a href="{h('technical-reports/')}">Technical reports</a><span aria-hidden="true">/</span><span>{E(report['report_number'])}</span></nav>
<header class="scholarly-head">
<p class="eyebrow">Independent technical report <span class="report-separator" aria-hidden="true">&middot;</span> {E(report['report_number'])}</p>
<h1>{E(title)}</h1>
<p class="report-author">{E(display_author)}</p>
<p class="report-meta">{(f'<time datetime="{E(printed_on)}">PDF printed {E(fmt_date(printed_on))}</time><span>{E(printed_label)}</span><span>Public release {E(fmt_date(public_date))}</span><span>File edition {E(report["edition"])}</span>' if report.get("schema") == 2 else f'<time datetime="{E(note["date"])}">{E(fmt_date(note["date"]))}</time><span>Version {E(report["edition"])}</span>')}{f'<span>{note["pages"]} page{"s" if note["pages"] != 1 else ""}</span>' if note.get("pages") else ""}</p>
{version_link}
{archive_notice}
{current_notice_html if not report.get('preserve_landing') else ''}
</header>
<div class="scholarly-grid">
<article class="scholarly-main">
{f'<section class="report-section"><h2>{abstract_heading}</h2><p class="report-abstract">{abstract_html}</p></section>' if abstract else ''}
{current_notice_html if report.get('preserve_landing') else ''}
<p class="report-fulltext"><a href="{h(note["path"])}">Read the full-text PDF <span aria-hidden="true">&rarr;</span></a></p>
{current_scope_section}
{'<!-- REPORT_REFERENCES -->' if report.get('full_text_html') else reference_section}
<section class="report-section report-disclosure"><h2>Scope and disclosure</h2>
<p>Independent technical report accompanying case version {E(report["case_version"])}.</p>
<p>Use of AI as recorded in case version {E(report["case_version"])} ({E(fmt_date(rec["released"]))}): {E(rec["statements"]["ai_use"])}</p>
<p class="muted">{E(note["rights"])}</p>
</section>
{correction_link}
{edition_history}
</article>
<aside class="report-sidebar" aria-label="Report access and citation">
<div class="report-access">{support_links}</div>
{citation_panel}
</aside>
</div></div>"""
            if report.get("full_text_html"):
                full_text_html = (f'<section class="report-section report-full-text"><h2>Full text</h2>'
                                  f'{render_fulltext_fragment(report["full_text_html"])}</section>')
                body = body.replace("<!-- REPORT_REFERENCES -->", "")
                if '<ol class="report-references">' in report["full_text_html"]:
                    reference_section = ""
                body = body.replace("</article>", full_text_html + reference_section + "</article>")
            site.add(page, layout(site, page, title, body, "technical-reports/", report_description,
                                  indexable=not archived_edition, cls="scholarly-report", head_html=head),
                     indexable=not archived_edition)
            if report.get("preserve_landing"):
                alias_page = report["directory"] + f"v{report['edition']}.html"
                alias_body = (f'<main class="wrap scholarly-wrap"><h1>{E(title)}</h1>'
                              f'<p>This compatibility address now points to the canonical report page.</p>'
                              f'<p><a href="{E(site.href(alias_page, report["directory"]))}">Read the report at its canonical address</a>.</p></main>')
                alias_html = layout(site, alias_page, title, alias_body, "technical-reports/",
                                    "Compatibility link to the canonical report page.",
                                    indexable=False, cls="scholarly-alias")
                site.add(alias_page, alias_html, indexable=False)
        if any(report.get("preserve_landing") for report in editions):
            rows.append((latest["title"], latest["note"],
                         latest.get("catalogue_target") or latest["landing_target"],
                         latest["report_number"]))
            continue
        family_page = latest["family_page"]
        family_href = lambda target: E(site.href(family_page, target))
        edition_items = "".join(
            f'<li class="report-index-item"><div>'
            f'<a class="report-index-title" href="{family_href(report["page"])}">{E(report["title"])}</a>'
            f'<p class="report-meta"><span>Version {E(report["edition"])}'
            f'{" · current" if report["edition"] == latest["edition"] else ""}</span>'
            f'<span>{E(fmt_date(report["note"]["date"]))}</span>'
            f'<span>{report["note"].get("pages", "—")} page'
            f'{"s" if report["note"].get("pages") != 1 else ""}</span></p></div>'
            f'<a class="report-index-pdf" href="{family_href(report["note"]["path"])}">PDF &rarr;</a></li>'
            for report in reversed(editions))
        current = site.c.records[latest["case_id"]][-1]
        family_notice = (f'Current case ({E(fmt_date(current["released"]))}): '
                         f'{E(current_case_status(current))}. '
                         f'<a href="{family_href(f"cases/{latest["case_id"]}/")}">Open case record</a>.')
        family_body = f"""
<div class="wrap scholarly-wrap">
<nav class="crumbs" aria-label="Breadcrumb"><a href="{family_href('technical-reports/')}">Technical reports</a>
<span aria-hidden="true">/</span><span>{E(latest['report_number'])}</span></nav>
<header class="scholarly-head">
<p class="eyebrow">Technical report {E(latest['report_number'])}</p><h1>{E(latest['title'])}</h1>
<p class="current-case-note">{family_notice}</p></header>
{report_version_history(site, family_page, editions) or f'<section class="report-section"><h2>Report</h2><ul class="report-index">{edition_items}</ul></section>'}
</div>"""
        family_html = layout(site, family_page, f'Technical report family {latest["report_number"]}',
                             family_body, "technical-reports/",
                             "Edition history for an As Stated technical report.",
                             indexable=False, cls="scholarly-family")
        site.add(family_page, family_html, indexable=False)
        rows.append((latest["title"], latest["note"], latest["catalogue_target"], latest["report_number"]))
    page = "technical-reports/index.html"
    items = "".join(
        f'<li class="report-index-item"><div><a class="report-index-title" href="{E(site.href(page, report_page))}">{E(title)}</a>'
        f'<p class="report-meta"><span>{E(note["creator"])}</span><span>{E(fmt_date(note["date"]))}</span>'
        f'<span>{E(report_number)}</span></p></div>'
        f'<a class="report-index-pdf" href="{E(site.href(page, note["path"]))}">PDF &rarr;</a></li>'
        for title, note, report_page, report_number in rows)
    empty_note = '<p class="note">No technical reports have been released yet.</p>' if not items else ""
    results_link = (f'<p><a href="{site.href(page, "benchmark/")}">Formal verification results and Lean reproduction bundles</a></p>'
                    if page_on(site, "benchmark") else "")
    body = f"""<div class="wrap scholarly-wrap"><header class="scholarly-head">
<h1>Technical reports</h1>{results_link}</header>
{empty_note}<ul class="report-index" id="earlier-editions">{items}</ul>
<p class="note">For the complete collection of findings, see <a href="{E(site.href(page, 'cases/'))}">case records</a>.</p></div>"""
    site.add(page, layout(site, page, "Technical reports", body, "technical-reports/", indexable=True,
                          cls="scholarly-index"))



METRIC_ROWS = [
    ("M01", "Papers considered", "paper", "Papers in the programme with any screening, including metadata-only screening.", "monthly"),
    ("M02", "Papers investigated at theorem level", "paper", "Papers with at least one claim checked against a source text or deeply audited.", "monthly"),
    ("M03", "Claims investigated", "claim", "Claims checked against a source text or deeply audited.", "monthly"),
    ("M04", "Claims deeply audited", "claim", "Claims that received a deep audit.", "monthly"),
    ("M05", "Candidate defects raised", "claim", "Claims for which any check ever reported a possible defect. Never decreases.", "monthly"),
    ("M06", "Status of candidate defects", "claim", "M05 split into open, confirmed, unresolved and rejected.", "monthly"),
    ("M07", "Deep audits that found no defect", "claim", "Deeply audited claims with no candidate defect ever raised, by source check.", "monthly"),
    ("M08", "Confirmed: rechecked by a separate AI session", "claim", "Confirmed claims with a confirming AI recheck in a separate session.", "monthly"),
    ("M09", "Confirmed: reproduced by the researcher", "claim", "Re-derived by hand or with separately written code. Package reruns do not count.", "monthly"),
    ("M10", "Confirmed: checked by an external human", "claim", "Checked by someone outside the programme.", "monthly"),
    ("M11", "Confirmed: source check", "claim", "Confirmed claims by full, partial or no check against the published version.", "monthly"),
    ("M12", "Papers with evidenced author contact", "paper", "Schema 3 uses explicit outreach state; legacy records use only supported contact evidence under their recorded metric version. Silence alone is not contact evidence.", "quarterly"),
    ("M13", "Authors' position on confirmed findings", "claim", "Confirmed claims in papers whose authors were contacted, by the authors' latest written position.", "quarterly"),
    ("M14", "Corrections published after author contact", "claim", "Released records only; credited to this audit only if the correction says so.", "monthly"),
    ("M15", "Records released", "record", "Records with status published.", "monthly"),
    ("M16", "Our corrections and withdrawals", "record version", "Released versions that correct our error or withdraw a record.", "monthly"),
    ("M17", "Calibration checks", "claim", "Claims whose error was already corrected in print before the audit, used to test the method.", "monthly"),
]


def render_definitions(site):
    page = "definitions/index.html"
    fams = "".join(f'<div class="def"><dt><span class="fd fd-{k}"><i class="mk" aria-hidden="true"></i>{E(lbl)}</span></dt>'
                   f'<dd>{E(d)}</dd></div>' for k, lbl, d in FAMILIES)
    quals = ("<li><strong>repairable gap</strong>: a short argument or condition closes the gap in the cases checked.</li>"
             "<li><strong>unsupported citation</strong>: the proof relies on a cited result that does not cover the case.</li>"
             "<li><strong>previously reported</strong>: the error was already corrected or reported in print before the audit.</li>"
             "<li><strong>source not available</strong>: the version of the source needed to settle the question could not be obtained.</li>")
    metrics = "".join(f'<tr id="m-{i.lower()}"><td class="mono">{i}</td><td>{E(lbl)}</td><td>{E(u)}</td><td>{E(d)}</td><td>{E(c)}</td></tr>'
                      for i, lbl, u, d, c in METRIC_ROWS)
    vor = "".join(f"<li>{E(v)}</li>" for v in VOR_LEVELS.values())
    kinds = [
        ("hostile_ai_recheck", "An AI model in a new session tries to refute the candidate. Never counted as a human check."),
        ("researcher_reproduction", "Re-derived by hand or with separately written code."),
        ("external_check", "Checked by someone outside the programme, named or anonymous."),
        ("author_agreement", "An author agrees in writing that the identified issue is correct. Under the confirmation standard this is a "
                             "human kind of support, but it is the authors' own statement about their paper, not an independent check. "
                             "It is shown as the author response and counts toward Confirmed only when the original written reply is on file."),
        ("private_human_confirmation", "A human confirmation recorded in the private research file, without disclosing its source."),
    ]
    kind_list = "".join(f'<div class="def"><dt>{E(SUPPORT_KINDS[k])}</dt><dd>{E(d)}</dd></div>' for k, d in kinds)
    body = f"""
<div class="wrap page-head"><h1>Definitions</h1>
<p class="lede">The vocabulary used in every record and statistic. Metric definitions version {E(site.cfg['metrics_version'])}.</p></div>
<div class="wrap reading">
<nav class="toc" aria-label="On this page"><a href="#findings">Findings</a><a href="#open-and-confirmed">Open and Confirmed</a><a href="#statuses">Statuses</a><a href="#checks">Checks</a>
<a href="#vor">Source check</a><a href="#authors">Author responses</a><a href="#corrections">Corrections</a><a href="#metrics">Metrics</a></nav>
<div class="prose">
<section id="findings"><h2>Findings</h2><p>Each investigated claim has one finding or a status correction to a previously public Open finding. A paper with several claims can have
several different findings; there is no verdict on a paper as a whole.</p><dl class="defs">{fams}</dl>
<p>A short qualifier sometimes follows the label:</p><ul>{quals}</ul>
<p>Records also say which result a defect affects and what the finding does <em>not</em> establish.</p></section>
<section id="open-and-confirmed"><h2>Open and Confirmed</h2>
<dl class="defs">
<div class="def"><dt id="open">Open</dt><dd>A published positive finding that has not received the optional, stronger Confirmed label. Open does not mean that the mathematical question is unresolved or that an author response is pending. Outreach is recorded separately. Each case page states the basis on which its finding was published.</dd></div>
<div class="def"><dt id="confirmed">Confirmed</dt><dd>An optional, stronger evidentiary label. It additionally requires at least two different kinds of check, at least one of them by a human, and no refuting check left unaddressed. It is not required for publication.</dd></div>
</dl></section>
<section id="statuses"><h2>Other statuses</h2><dl class="defs">
<div class="def"><dt id="candidate">Candidate</dt><dd>Any possible defect reported by any check. Most candidates come from AI-assisted discovery runs and are never published by name.</dd></div>
<div class="def"><dt id="unresolved">Unresolved</dt><dd>Checks could not settle the question. It is not counted as a defect. In a new record, unresolved material may appear only as clearly labelled context beside a qualifying positive finding about the same paper that independently meets the release standard. It cannot determine or support that finding, and it cannot be the record's principal proposition. A previously public Open finding may also be corrected to Unresolved, with the prior version preserved and linked.</dd></div>
<div class="def"><dt>Rejected</dt><dd>A refuting check showed that a previously public Open finding does not stand. It remains visible as a status correction, not as a new negative audit.</dd></div>
<div class="def"><dt id="withdrawn">Withdrawn</dt><dd>A released record we no longer stand behind. The page stays online with the reason.</dd></div></dl></section>
<section id="checks"><h2>Kinds of check</h2><p>A case page lists only the checks that actually took place. The kinds are:</p>
<dl class="defs">{kind_list}</dl><p>Rerunning the original evidence package shows the package works; it is reported separately and is not counted as a check.</p></section>
<section id="vor"><h2>Source check</h2><p>The decisive elements are the statement, every definition and assumption the finding relies on, the decisive step, and any supplement the claim depends on.</p><ul>{vor}</ul></section>
<section id="authors"><h2>Author responses and outreach</h2><p>Scientific status and outreach are independent. Open never means that a response is pending. When supported by the record, outreach may state that authors have not been contacted, are awaiting a substantive response, or have provided one. A factual author position may also be shown. These public facts never include private correspondence or attachments. Whether an author's written agreement counts toward Confirmed is recorded separately. Contact and reply are not publication requirements.</p></section>
<section id="corrections"><h2>Corrections</h2><p>Finding status, author correction status and our public status corrections are separate. Announced and author-supplied corrections are not presented as completed public corrections. A correction is described as crediting this audit only if its own text says so. When new evidence changes a previously public Open finding's status or material scope, a new immutable version states the current status and links the superseded version; the earlier version stays addressable. This standing correction rule does not authorize a new standalone unresolved finding. A correction published before the audit marks the finding as previously reported; it is not an outcome of this audit.</p></section>
</div></div>
<div class="wrap"><section id="metrics" class="block"><h2>Metrics</h2><div class="table-wrap"><table class="data rtable metrics"><thead><tr><th scope=col>ID</th><th scope=col>Label</th><th scope=col>Unit</th><th scope=col>Counting rule</th><th scope=col>Updated</th></tr></thead><tbody>{metrics}</tbody></table></div>
<p class="note">A ratio is shown only when its numerator is a subset of its denominator, as counts ("6 of 11"). No ratio uses papers or claims examined as its denominator. {E(SELECTION_STATEMENT)}</p></section></div>
"""
    site.add(page, layout(site, page, "Definitions", body, "definitions/", indexable=True, cls="definitions"))


def render_methodology(site):
    page = "methodology/index.html"
    keys_line = "Real releases use exact SHA-256 manifests."
    steps = "".join(f"<li><strong>{E(a)}.</strong> {E(b)}</li>" for a, b in METHOD_STEPS)
    toc = [("question", "The question"), ("process", "Process"), ("standard", "Open and Confirmed"),
           ("findings", "Findings"), ("verification", "Checks and evidence"), ("negative", "Negative audits"),
           ("source", "Source check"), ("authors", "Author responses"), ("ai", "How AI is used"),
           ("responses", "Author responses: policy"), ("corrections", "Corrections and withdrawals"),
           ("challenges", "Challenges and replications"), ("selection", "Selection and statistics"),
           ("release", "How releases are approved"), ("not", "What we do not do"), ("changes", "Changes")]
    body = f"""
<div class="wrap page-head"><p class="eyebrow">Methodology version {E(site.cfg['methodology_version'])}</p><h1>Methodology</h1>
<p class="lede">Evidence, assessment and publication standards.</p>
<p><a href="{site.href(page, 'definitions/')}">Definitions and metrics</a> &middot; <a href="{site.href(page, 'about/')}#disclosure">Research disclosure</a></p></div>
<div class="wrap reading">
<nav class="toc" aria-label="On this page">{''.join(f'<a href="#{a}">{E(b)}</a>' for a, b in toc)}</nav>
<div class="prose">
<section id="question"><h2>The question</h2><p>Does a published theoretical claim follow from the assumptions stated with it?
The claim may be a theorem, proposition, lemma, corollary, remark, algorithm, construction or application, in game
theory, mechanism design, matching and social choice, or related fields. The unit of investigation is the single claim,
read exactly as stated. A paper is not given a verdict as a whole.</p></section>
<section id="process"><h2>Process</h2><ol class="proc">{steps}</ol></section>
<section id="standard"><h2>Open and Confirmed</h2><p class="callout">A positive finding is published as <strong>Open</strong> when it has survived a separate-session hostile AI recheck and a
source review of the published version. <strong>Confirmed</strong> is an optional, stronger evidentiary label: it also
requires at least two different kinds of check, at least one of them by a human, and no refuting check left unaddressed.</p>
<p>Human checking is not a condition of initial Open publication, and no publication waits for an author's reply. Open is not a
judgement that the mathematics is unsettled; a question that could not be settled is <em>Unresolved</em>, a separate status. An Open finding may later receive a corrective version that reports an unresolved or rejected status.</p></section>
<section id="findings"><h2>Findings</h2><p>Each investigated claim has one finding, or a status correction to a previously public Open finding.</p>
<ul class="legend">{legend_html()}</ul></section>
<section id="verification"><h2>Checks and evidence</h2><p>Each case page lists the checks that actually took place, and nothing
else. A check can be a separate-session hostile AI recheck, a reproduction by the researcher, an external check, a
human confirmation recorded privately, or an author's written agreement. Each record also states how far the finding was checked
against the published version of the paper.</p></section>
<section id="negative"><h2>Negative audits</h2><p>{E(NEGATIVE_CAVEAT_GENERAL)} Each negative audit states what was
tested and its limits. Only deep audits are published by name; lighter screens appear only in counts.</p></section>
<section id="source"><h2>Source check</h2><p>Findings are checked against the version of record. Each claim states whether every
decisive element was checked on rendered pages of the published version (full), only partly (partial), or whether the
needed version could not be obtained. A question that depends on an unobtainable version is reported as unresolved, not as
a defect. In a new record it may appear only as clearly labelled context beside a qualifying positive finding about the same paper; it cannot support that finding or be the record's principal proposition. A corrective version of a previously public Open finding may report its new unresolved status directly.</p></section>
<section id="authors"><h2>Author responses and outreach</h2><p>Scientific status and outreach are independent. Open never means that a response is pending. Where the public record supports it, outreach may be stated as not contacted, awaiting a substantive response, or substantive response received. A factual author position is separate. The page does not publish private correspondence or attachments. Whether a written agreement counts toward Confirmed is recorded separately. Author contact is not a publication requirement.</p></section>
<section id="ai"><h2>How AI is used</h2><p>AI models search for counterexamples, check candidate findings in separate sessions
and help write test code. They do not decide what is published. Each finding is checked against the published version, and the
researcher makes every editorial decision. Human checks are recorded when they happen; they are optional, not a condition of
publication. Each record states how AI was used in that case.</p>
<p>AI can misread a proof or overstate the importance of an error. We check which later results rely on the disputed step. A gap in an extension may leave the main conclusions intact. Where the consequences are unclear, we say so.</p></section>
<section id="responses"><h2>Author responses: policy</h2><p>Our outreach concerning audit findings is directed only to the authors of the paper. We never contact journals or editors directly about those findings or ask them to take action.</p><ul>
<li>Author contact is optional and is not required before or after publication. Open is not an outreach state.</li>
<li>If a substantive written response already exists, it is considered in the record and may motivate further checking.</li>
<li>An author's disagreement is evidence to assess, not a veto over publication.</li>
<li>A reply is published only as the authors' own public statement, wording they separately approve for public use, or a link to their public statement.</li>
<li>Private correspondence is never quoted or summarized publicly without separate consent.</li></ul>
<p>When public author-response information exists, it is recorded in the history of the case it concerns.</p></section>
<section id="corrections"><h2>Corrections and withdrawals</h2><ul>
<li>Released versions are never edited. Every change is a new version with a dated change note; earlier versions stay online.</li>
<li>Our own errors are labelled as our corrections. If a finding changes, older versions point to the current one.</li>
<li>A finding we no longer stand behind is withdrawn: the record stays online with the reason.</li>
<li>A published correction by the authors or journal is added to the record, and described as crediting this audit only if it says so.</li>
<li>Material published by mistake is removed, and a short notice records the removal without repeating the content.</li></ul></section>
<section id="challenges"><h2>Challenges and replications</h2><p>Anyone may challenge or replicate a published record.
Substantive challenges are checked and their outcome is added to the record; replications are credited by name with
consent. Allegations about papers not on this site should not be sent through public channels.</p></section>
<section id="selection"><h2>Selection and statistics</h2><p>{E(SELECTION_STATEMENT)} Statistics are counts with stated
units; small counts that could identify an unpublished case are suppressed.</p></section>
<section id="release"><h2>How releases are approved</h2><p>Every real record version has a release manifest containing the
SHA-256 of its exact public data file. The site build refuses a missing or mismatched manifest. Public versions are
immutable: corrections use a new version. A validated positive finding with status Open is released by default after its case-specific scientific, source, evidence, scope, correction, novelty, rights, privacy and presentation checks pass. Author contact is not a gate. An active owner hold blocks an initial Open release. A previously public Open finding may receive a corrective or superseding version without a new per-case publish instruction when new evidence changes its status or material scope. A new Confirmed positive or named negative record retains its case-specific publish authorization. Automated tests, history checks and a privacy scan must pass before deployment.</p>
<p class="small muted">{keys_line}</p></section>
<section id="not"><h2>What we do not do</h2><ul><li>Publish anonymous or unchecked allegations.</li>
<li>Rank journals, fields or authors.</li><li>Report error rates for published research.</li>
<li>Name a paper solely because a new candidate was rejected or remains unresolved. A correction to a previously public Open finding remains visible as a status update.</li></ul></section>
<section id="changes"><h2>Changes</h2><p class="small">Version 2.2, 16 December 2026. Clarified the project's non-confrontational, author-only outreach policy.</p><p class="small">Version 2.1, 23 November 2026. Added the standing release rule for validated Open positives, the narrow same-paper unresolved-context rule, and the corrective-version path for previously public Open findings. Outreach is stated separately from scientific status. Historical releases remain immutable. Earlier versions of this page said that only confirmed defects are published, and that every published defect had been checked by a human. Those statements are withdrawn: neither is a requirement of publication.</p></section>
</div></div>
"""
    site.add(page, layout(site, page, "Methodology", body, "methodology/", indexable=True, cls="methodology"))


def activity_svg(activity):
    kinds = [("discovery", "Discovery runs", "a1"), ("hostile_validation", "Separate rechecks", "a2"),
             ("source_lock", "Source checks", "a3"), ("package_rerun", "Package reruns", "a4")]
    w, h, pl, pb, pt = 560, 170, 28, 22, 8
    n = len(activity)
    mx = max(sum(m[k] for k, _, _ in kinds) for m in activity) or 1
    step = (w - pl - 6) / n
    bw = step * 0.5
    ph = h - pb - pt
    els = []
    for tick in range(0, mx + 1, max(1, mx // 3)):
        y = pt + ph - ph * tick / mx
        els.append(f'<line x1="{pl}" x2="{w - 4}" y1="{y:.1f}" y2="{y:.1f}" class="grid"/>'
                   f'<text x="{pl - 5}" y="{y + 4:.1f}" class="axis" text-anchor="end">{tick}</text>')
    for i, m in enumerate(activity):
        x = pl + step * i + (step - bw) / 2
        y = pt + ph
        for k, _, cls in kinds:
            hh = ph * m[k] / mx
            y -= hh
            els.append(f'<rect x="{x:.1f}" y="{y:.1f}" width="{bw:.1f}" height="{max(hh - 1, 0):.1f}" class="{cls}"/>')
        els.append(f'<text x="{x + bw / 2:.1f}" y="{h - 6}" class="axis" text-anchor="middle">{MONTH_NAMES[int(m["month"][5:]) - 1][:3]}</text>')
    legend = "".join(f'<li><span class="sw {cls}"></span>{E(lbl)}</li>' for _, lbl, cls in kinds)
    rows = "".join(f"<tr><th scope=row>{E(fmt_date(m['month']))}</th>" + "".join(f'<td class="num">{m[k]}</td>' for k, _, _ in kinds) + "</tr>"
                   for m in activity)
    head = "".join(f'<th scope=col class="num">{E(lbl)}</th>' for _, lbl, _ in kinds)
    return (f'<figure class="chart"><svg viewBox="0 0 {w} {h}" role="img" aria-label="Research activity by month">{"".join(els)}</svg>'
            f'<ul class="chart-legend">{legend}</ul><details><summary>Data</summary><div class="table-wrap"><table class="data">'
            f'<thead><tr><th scope=col>Month</th>{head}</tr></thead><tbody>{rows}</tbody></table></div></details></figure>')


def render_statistics(site):
    snaps = sorted(site.c.snapshots, key=lambda s: s["as_of"])
    for i, snap in enumerate(snaps):
        latest = i == len(snaps) - 1
        page = "statistics/index.html" if latest else f"statistics/{snap['snapshot']}/index.html"
        t = snap["totals"]
        rs = released_stats(site.c, snap["as_of"], include_legacy_no_reply=snap["metrics_version"] == "1.1")
        m06 = t["M06"]
        conf = m06["confirmed"]
        m07 = sum(t["M07"].values())
        m13 = t["M13"]
        pop13 = sum(m13.values())
        corr = sum(rs["corrections"].values())
        d = site.href(page, "definitions/")

        def row(mid, label, value, detail=""):
            return (f'<tr><td class="mid"><a href="{d}#m-{mid.lower()}">{mid}</a></td><td>{E(label)}'
                    f'{f"<span class=\"m-d\">{detail}</span>" if detail else ""}</td><td class="num">{value}</td></tr>')

        def table(title, rows_html):
            return f'<section class="mgroup"><h2>{E(title)}</h2><table class="mt"><tbody>{rows_html}</tbody></table></section>'
        examined = "".join([
            row("M01", "Papers considered", t["M01"], "includes metadata-only screening"),
            row("M02", "Papers investigated at theorem level", t["M02"]),
            row("M03", "Claims investigated", t["M03"]),
            row("M04", "Claims deeply audited", t["M04"])])
        found = "".join([
            row("M05", "Candidate defects raised", t["M05"], "cumulative"),
            row("M06", "Confirmed", conf, f"of {t['M05']}; {m06['confirmed_previously_reported']} previously reported elsewhere"),
            row("M06", "Open", m06["open"], f"of {t['M05']}; {m06['open_ai_supported']} supported by AI only; not yet Confirmed"),
            row("M06", "Unresolved", m06["unresolved"], f"of {t['M05']}; " + E(", ".join(f"{v} {k.replace('_', ' ')}" for k, v in snap['unresolved_reasons'].items()))),
            row("M06", "Rejected after checking", m06["rejected"], f"of {t['M05']}"),
            row("M07", "Deep audits that found no defect", m07,
                f"source check: {t['M07']['vor_full']} full, {t['M07']['vor_partial']} partial, {t['M07']['vor_none']} not obtained")])
        survived = "".join([
            row("M08", "Rechecked by a separate AI session", f"{sum(t['M08'].values())} of {conf}", f"{t['M08']['blind']} blind, {t['M08']['informed']} informed; not a human check"),
            row("M09", "Reproduced by the researcher", f"{t['M09']} of {conf}"),
            row("M10", "Checked by an external human", f"{t['M10']} of {conf}"),
            row("M11", "Source check full / partial / none", f"{t['M11']['full']} / {t['M11']['partial']} / {t['M11']['none']}", f"of {conf}")])
        after = "".join([
            row("M12", "Papers whose authors were contacted", t["M12"], f"as of {E(fmt_date(snap['as_of']))}"),
            row("M13", "Authors agreed", f"{m13['agreed']} of {pop13}", "confirmed defects in papers whose authors were contacted"),
            row("M13", "Authors partly agreed", f"{m13['partly_agreed']} of {pop13}"),
            row("M13", "Authors disagree", f"{m13['disagreed']} of {pop13}"),
            row("M13", "No reply recorded", f"{m13['none_yet']} of {pop13}"),
            row("M14", "Corrections after author contact", corr,
                f"{rs['corrections']['credits_programme']} credit this audit, {rs['corrections']['none_stated']} state no attribution")])
        publ = "".join([
            row("M15", "Records released", len(site.c.latest_all(snap["as_of"]))),
            row("M16", "Our corrections and withdrawals", rs["our_corrections"]),
            row("M17", "Calibration claims", t["M17"]["checked"], f"{t['M17']['known_errors_refound']} known errors re-found")])
        ebt = snap.get("examined_by_track", {})
        cell = lambda m, k: "–" if ebt.get(m, {}).get(k) is None else ebt[m][k]
        trk = "".join(
            f"<tr><th scope=row>{E(TRACK_SHORT[k])}</th>"
            f"<td class=num data-label=\"Papers considered\">{cell('M01', k)}</td>"
            f"<td class=num data-label=\"Claims investigated\">{cell('M03', k)}</td>"
            f"<td class=num data-label=\"Defects confirmed*\">{rs['outcome_by_track'][k]['confirmed']}</td>"
            f"<td class=num data-label=\"No defect found*\">{rs['outcome_by_track'][k]['negative']}</td></tr>"
            for k in TRACKS)
        archive = " · ".join(
            f'<a href="{site.href(page, "statistics/" + ("" if j == len(snaps) - 1 else s["snapshot"] + "/"))}">{E(s["snapshot"])}</a>'
            for j, s in enumerate(snaps))
        notes = ""
        if not latest:
            notes += f'<p class="notice">Archived snapshot. <a href="{site.href(page, "statistics/")}">Latest</a>.</p>'
        body = f"""
<div class="wrap">{notes}</div>
<div class="wrap page-head"><p class="eyebrow">Snapshot {E(snap['snapshot'])} · as of {E(fmt_date(snap['as_of']))}</p><h1>Statistics</h1>
<p class="lede">Counts of this programme's work: what was examined, what was found, what survived challenge and what
happened afterwards.</p>
<p class="callout">{E(SELECTION_STATEMENT)} {E(snap['programme']['description'])}</p>
<p class="small muted">Released {E(fmt_date(snap['released']))}; metric definitions v{E(snap['metrics_version'])}.
Snapshots: {archive} · <a href="{site.href(page, f"data/snapshots/{snap['snapshot']}.json")}">JSON</a></p></div>
<div class="wrap mgrid">
{table("What was examined", examined)}{table("What was found", found)}
{table("What survived challenge", survived)}{table("What happened afterwards", after)}
{table("Publication and self-correction", publ)}
<section class="mgroup"><h2>By field</h2><div class="table-wrap"><table class="data rtable ftable"><thead><tr><th scope=col>Field</th>
<th scope=col class=num>Papers considered</th><th scope=col class=num>Claims investigated</th>
<th scope=col class=num>Defects confirmed*</th><th scope=col class=num>No defect found*</th></tr></thead>
<tbody>{trk}</tbody></table></div>
<p class="note">"–" marks a suppressed count. Columns marked * use released records only.</p></section>
<section class="mgroup wide"><h2>Activity by month</h2>{activity_svg(snap['activity'])}</section>
</div>
"""
        site.add(page, layout(site, page, "Statistics" if latest else f"Statistics {snap['snapshot']}", body,
                              "statistics/", "Programme statistics", cls="statistics"))


def render_updates(site):
    page = "updates/index.html"
    items = site.c.updates.get("items", [])

    def link_for(x):
        if x in site.c.records:
            return f'<a href="{site.href(page, "cases/" + x + "/")}">{E(site.c.records[x][-1]["work"]["title"])}</a>'
        if x in {"statistics", "methodology"}:
            return f'<a href="{site.href(page, x + "/")}">{E(x.capitalize())}</a>'
        return ""
    lis = "".join(f'<li><span class="h-d">{E(fmt_date(u["date"]))}<span class="u-type">{E(u["type"])}</span></span>'
                  f'<div class="h-t"><strong>{E(u["title"])}</strong><p>{E(u["body"])}</p>'
                  f'<p class="u-links">{" · ".join(filter(None, map(link_for, u.get("links", []))))}</p></div></li>'
                  for u in items)
    body = f"""
<div class="wrap page-head"><h1>Updates and policies</h1><p class="lede">Releases, revisions, corrections and statistics
snapshots, newest first, followed by the policies that govern them. <a href="{site.href(page, 'feed.xml')}">Atom feed</a>.</p></div>
<div class="wrap reading">
<nav class="toc" aria-label="On this page"><a href="#log">Updates</a><a href="#author-responses">Author responses</a>
<a href="#corrections">Corrections and withdrawals</a><a href="#challenges">Challenges and replications</a></nav>
<div class="prose">
<section id="log"><h2>Updates</h2><ol class="hist updates">{lis}</ol></section>
<section id="author-responses"><h2>Author responses</h2><ul>
<li>Author contact is optional and is not required before or after publication.</li>
<li>If a substantive written response already exists, it is considered in the record and may motivate further checking.</li>
<li>An author's disagreement is evidence to assess, not a veto over publication.</li>
<li>A reply is published only as the authors' own public statement, wording they separately approve for public use, or a link to their public statement.</li>
<li>Private correspondence is never quoted or summarized publicly without separate consent.</li></ul></section>
<section id="corrections"><h2>Corrections and withdrawals</h2><ul>
<li>Released versions are never edited. Every change is a new version with a dated change note; earlier versions stay online.</li>
<li>Our own errors are labelled as our corrections. If a finding changes, older versions point to the current one.</li>
<li>A finding we no longer stand behind is withdrawn: the record stays online with the reason.</li>
<li>A published correction by the authors or journal is added to the record, and described as crediting this audit only if it says so.</li>
<li>Material published by mistake is removed, and a short notice records the removal without repeating the content.</li></ul></section>
<section id="challenges"><h2>Challenges and replications</h2><p>Anyone may challenge or replicate a published record.
Substantive challenges are checked and their outcome is added to the record; replications are credited by name with
consent. Allegations about papers not on this site should not be sent through public channels.</p></section>
</div></div>
"""
    site.add(page, layout(site, page, "Updates and policies", body, "updates/", cls="updates"))
    entries = "".join(
        f"<entry><title>{E(u['title'])}</title><id>{E(site.cfg['base_url'])}updates/#{E(u['date'])}-{i}</id>"
        f"<updated>{E(u['date'])}T00:00:00Z</updated><summary>{E(u['body'])}</summary>"
        f"<link href=\"{E(site.cfg['base_url'])}updates/\"/></entry>" for i, u in enumerate(items))
    feed = (f'<?xml version="1.0" encoding="utf-8"?>\n<feed xmlns="http://www.w3.org/2005/Atom">'
            f"<title>{E(site.cfg['name'])} updates</title><id>{E(site.cfg['base_url'])}</id>"
            f"<updated>{E(site.c.updates.get('updated', items[0]['date'] if items else '2026-01-01'))}T00:00:00Z</updated>"
            f"<author><name>{E(site.cfg.get('citation_author', site.cfg['name']))}</name></author>{entries}</feed>\n")
    site.add("feed.xml", feed)


# Independent initiatives; use their own public pages as the directory sources.
RELATED_PROJECTS = (
    ("sister-initiative", "Sister initiative", (
        ("At Face Value", "https://at-face-value.github.io/",
         "As Stated's sister initiative for independent verification of economic evaluations, including cost-benefit, cost-effectiveness and budget impact analyses."),
    )),
    ("blueprints", "Scientific blueprints", (
        ("Blueprint", "https://github.com/jiaqima/blueprint",
         "Jiaqi Ma's tool for representing research arguments as graphs of claims, assumptions, definitions and evidence."),
    )),
    ("formal-mathematics", "Formal mathematics and statistics", (
        ("Hansen Books Lean", "https://github.com/djachoc/hansen-books-lean",
         "David T. Jacho-Ch\u00e1vez's structured records, Lean proofs and dependency graphs for the 2021 public drafts of Bruce Hansen's probability, statistics and econometrics textbooks."),
        ("Stat-Lean", "https://statlean.github.io/website/",
         "A Lean library of statistical theory, with source statements, corresponding formal hypotheses and proof-dependency graphs."),
        ("CausalSmith", "https://github.com/Jiyuan-Tan/CausalSmith",
         "A formal library for causal inference and an AI research pipeline that develops and machine-checks new theorems."),
    )),
    ("verification", "Verification and research integrity", (
        ("Palomar", "https://palomar-registry.org/",
         "A public registry of Lean-checked results, recording precise formal statements, source versions, dependencies and verification reports."),
        ("qed.bot", "https://qed.bot/",
         "A register of AI contributions to mathematics, with records of attribution, evidence, machine checks and formal-statement fidelity."),
        ("Refine", "https://www.refine.ink/",
         "AI-assisted manuscript review focused on mathematical reasoning, factual discrepancies and other substantive errors."),
        ("The Metascience Observatory", "https://metascienceobservatory.org/",
         "Research on scientific reproducibility, including AI-assisted forensic screening of published statistics, tables, images and data at scale."),
    )),
)


def render_related_projects(site):
    page = "related-projects/index.html"
    toc = "".join(f'<a href="#{E(key)}">{E(label)}</a>' for key, label, _ in RELATED_PROJECTS)
    sections = []
    for key, label, projects in RELATED_PROJECTS:
        entries = "".join(
            f'<li><h3><a href="{E(url)}">{E(name)}</a></h3><p>{E(description)}</p></li>'
            for name, url, description in projects
        )
        sections.append(f'<section id="{E(key)}"><h2>{E(label)}</h2><ul class="related-project-list">{entries}</ul></section>')
    body = f"""
<div class="wrap page-head"><h1>Related projects</h1>
<p class="lede">Scientific verification, formal mathematics and AI-assisted research.</p>
<p class="small muted">Except for our sister initiative At Face Value, these are independent initiatives; inclusion does not imply affiliation or endorsement.</p>
<p><a href="{site.href(page, 'about/')}#positioning">As Stated's focus on theoretical claims</a></p></div>
<div class="wrap reading"><nav class="toc" aria-label="On this page">{toc}</nav>
<div class="prose">{''.join(sections)}</div></div>
"""
    site.add(page, layout(site, page, "Related projects", body, "related-projects/",
                          "Projects in scientific verification, formal mathematics and AI-assisted research",
                          cls="related-projects"))


# Public collaboration address, verified on the founder's public website.
GOVERNANCE_CONTACT_HREF = "mailto:sergei.v.alexeev@gmail.com?subject=As%20Stated%20collaboration"


def render_governance(site):
    page = "governance/index.html"
    cfg = site.cfg
    body = f"""
<div class="wrap governance-wrap">
<header class="governance-head"><h1>Governance &amp; People</h1></header>
<figure class="governance-diagram" aria-label="As Stated's mission, governance roles and research directions">
<div class="gov-mission gov-node">
<strong>{E(cfg['name'])}</strong>
<span>Independent mathematical verification across science</span>
</div>
<div class="gov-branch">
<div class="gov-node gov-advice"><strong>Research Director</strong><span><a href="https://www.alexeev.pw/">{E(cfg['owner'])}</a></span></div>
<div class="gov-node gov-advice"><strong>Scientific Advisory Board</strong><span>To be established</span></div>
<div class="gov-node gov-advice"><strong>Disciplinary advisers</strong><span>Recruitment underway</span></div>
</div>
<section class="gov-research" aria-labelledby="gov-research-title">
<h2 id="gov-research-title">Research directions</h2>
<ul class="gov-programmes">
<li class="gov-node">Published research verification</li>
<li class="gov-node gov-proposed">Textbook verification<span>Proposed</span></li>
<li class="gov-node">Formal mathematics &amp; Lean</li>
<li class="gov-node">AI verification methodology</li>
<li class="gov-node">Scientific benchmarks</li>
<li class="gov-node">Collaborative mathematical research</li>
</ul>
</section>
<figcaption>Research directions are open to collaboration; they are not separate departments or appointments.</figcaption>
</figure>
<div class="gov-contact">
<div class="gov-contact-copy">
<p><strong>Research collaboration: two places available</strong></p>
<p class="small">We welcome researchers interested in mathematical verification and formalisation. Up to two eligible academic collaborators can receive complimentary ChatGPT Plus access through OpenAI's <a href="https://help.openai.com/en/articles/20001406-chatgpt-for-academic-researchers">Academic Researchers programme</a> for the remaining award period.</p>
</div>
<a class="governance-link gov-email" href="{E(GOVERNANCE_CONTACT_HREF)}">Get in touch</a>
</div>
<details class="gov-policy">
<summary>Scientific independence &amp; roles</summary>
<p>Advisers provide voluntary guidance. Independent reviewers assess individual results; collaborators develop joint research. Appointments are listed only with consent. Participation does not imply institutional endorsement.</p>
<p>Findings are assessed on mathematical evidence. Researchers do not independently adjudicate their own work or work with a material conflict. Author feedback, AI assessments, human checks and machine-checked evidence are distinguished. See our <a href="{site.href(page, 'methodology/')}">methodology</a>.</p>
</details>
</div>
"""
    site.add(page, layout(site, page, "Governance & People", body, "governance/",
                          "Leadership, scientific advice, research directions and independence at As Stated",
                          cls="governance"))


def render_about(site):
    page = "about/index.html"
    cfg = site.cfg
    status = "No case records have been released yet." if not site.c.records else ""
    report_link = (f'<p><a href="{E(site.href(page, "technical-reports/"))}">Technical reports</a></p>'
                   if site.reports else "")
    body = f"""
<div class="wrap page-head"><h1>About</h1><p class="lede">{E(cfg['descriptor'])}</p></div>
<div class="wrap reading">
<nav class="toc" aria-label="On this page"><a href="#purpose">Purpose</a><a href="#vision">Vision</a><a href="#positioning">Why focus on theory?</a><a href="#sister-project">Sister project</a><a href="#who">Who</a><a href="#disclosure">Disclosure</a>
<a href="#contact">Contact</a><a href="#licence">Licence and citation</a></nav>
<div class="prose">
{f'<p class="callout">{E(status)}</p>' if status else ''}
<section id="purpose"><h2>Purpose</h2><p>{E(cfg['name'])} investigates whether mathematical claims follow from their stated assumptions.
The project develops counterexamples, examines proofs, identifies repairs and publishes the supporting mathematical evidence.
Its unit of investigation is the individual claim.</p>
<p>We contact only the authors about our findings, not journals or editors.</p></section>
<section id="vision"><h2>Vision</h2>
<p>As Stated extends the credibility revolution in empirical economics and reproducible research to mathematical claims. AI and formal verification help examine published results, develop reusable proofs and test whether conclusions follow from stated assumptions.</p>
<figure class="vision-map" aria-label="As Stated's three complementary research directions">
  <div class="vision-node vision-mission"><strong>As Stated</strong><span>Making scientific reasoning independently verifiable</span></div>
  <ul class="vision-pillars">
    <li class="vision-node"><strong>Scientific integrity</strong><span>Independent audits, corrections and repairs</span></li>
    <li class="vision-node"><strong>Formal foundations</strong><span>Reusable proofs, Lean libraries and verified methods</span></li>
    <li class="vision-node"><strong>Scientific transparency</strong><span>Checkable conclusions and evidence sufficiency</span></li>
  </ul>
  <div class="vision-join" aria-hidden="true"></div>
  <div class="vision-node vision-foundation"><strong>AI-assisted verification at scale</strong></div>
</figure>
</section>
<section id="positioning"><h2>Why focus on theory?</h2>
<p><strong>Mathematical claims are often independently checkable from the published record.</strong> Reproducing an empirical analysis typically requires the relevant data, code and analytical choices, some of which may not be available. A theoretical claim asks whether a conclusion follows from its definitions and assumptions. When the publication and its cited results specify these sufficiently, a proof or an admissible counterexample can settle the claim without reconstructing the author's original work.</p>
<p>AI can search for proofs, counterexamples and repairs. Exact calculations, finite checks and proof assistants such as Lean can test these attempts independently of model confidence or agreement.</p>
<p>The source may be incomplete or ambiguous; a checked formalization still needs to match the original claim. Our audits combine source review, separate rechecking and reproducible evidence, complementing empirical replication. <a href="{site.href(page, 'methodology/')}">Methodology</a>.</p>
</section>
<section id="sister-project"><h2>Sister project</h2>
<p><a href="https://at-face-value.github.io/">At Face Value</a> is our sister initiative for independent verification of economic evaluations. It examines whether reported economic conclusions follow from the stated inputs and assumptions, including in cost-benefit and cost-effectiveness analysis. Some empirical claims require additional data or model information.</p>
<p><a href="{site.href(page, 'related-projects/')}">Explore related research initiatives</a>.</p>
</section>
<section id="who"><h2>Who</h2><p>{E(cfg['owner'])}, Founder &amp; Research Director. {cfg['owner_bio']}</p>
<p>We are developing a network of scientific advisers and research collaborators.</p>
<p><a class="governance-link" href="{site.href(page, 'governance/')}">Governance &amp; People</a></p></section>
<section id="disclosure"><h2>Disclosure</h2><p>AI models support discovery, mathematical reasoning and separate adversarial checks. The researcher makes editorial decisions; each record documents its source review and evidence.</p>
<p>{E(cfg['name'])} is an independent research initiative, separate from employers, journals and publishers. Author-requested reviews are identified and assessed under the same evidence standards; requests do not imply endorsement or determine the outcome.</p></section>
<section id="contact"><h2>Contact</h2><p>{cfg['contact_html']}</p></section>
<section id="licence"><h2>Licence, citation and source</h2><p>Text and data: CC BY 4.0. Code: MIT. Each record shows how
to cite it. Cite the project as: {E(cfg.get('citation_author', cfg['name']))}. <em>{E(cfg['name'])}: {E(cfg['descriptor'].rstrip('.').lower())}</em>.
{E(cfg['base_url'])}. Source code and release history:
<a href="{E(cfg['repository_url'])}">{E(cfg['repository_url'].replace('https://', ''))}</a>.</p>{report_link}</section>
</div></div>
"""
    site.add(page, layout(site, page, "About", body, "about/", indexable=True, cls="about"))


def render_404(site):
    page = "404.html"
    body = (f'<div class="wrap page-head"><h1>Page not found</h1><p class="lede">Released records keep their addresses. '
            f'Try the <a href="{site.href(page, "cases/")}">case index</a>.</p></div>')
    site.add(page, layout(site, page, "Page not found", body))


def rich(rec, text, where):
    """Text for one field. Schema-2 fields may hold \\( \\) and \\[ \\] mathematics; schema-1 text is escaped as written."""
    if rec.get("schema") in {2, 3}:
        return mathml.render(text, where, math=True)
    return E(text)


def claim_view(rec, c):
    """Facts about one claim: outcome, status, evidence that happened and the
    author response. Renderers and statistics read this. It records facts; it does not decide publication."""
    res = c["result"]
    v2 = rec.get("schema") in {2, 3}
    status = (res["status"] if v2 else "confirmed") if res["outcome"] == "defect_found" else None
    outcome = res["outcome"]
    revision = c.get("publication_revision") or {}
    if revision:
        status = revision["to_status"]
        if status == "rejected":
            outcome = "rejected"
    provenance = c.get("status_provenance") or {}
    if provenance:
        status = provenance["status"]
        if status == "rejected":
            outcome = "rejected"
    if v2:
        evidence = [dict(e) for e in c["evidence"]]
        ar = c.get("author_response")
        if rec.get("schema") == 3 and ar is None:
            response = {"position": None, "responder": None, "basis": "none", "counts": False,
                        "covers": None, "assessment": None, "legacy": False, "summary": None}
        else:
            response = {"position": ar["position"], "responder": ar.get("responder"), "basis": ar.get("basis", "none"),
                        "counts": ar.get("counts", False), "covers": ar.get("covers"), "assessment": ar.get("assessment"),
                        "legacy": False, "summary": None}
    else:
        evidence = [{"type": V1_EVIDENCE[k["kind"]], "date": k["date"], "session": k.get("session"),
                     "identity": None, "detail": k["detail"]}
                    for k in c.get("checks", []) if k.get("result") == "confirms" and k["kind"] != "author_agreement"]
        pos = rec["author_position"]
        counts = any(k["kind"] == "author_agreement" and k.get("result") == "confirms" for k in c.get("checks", []))
        response = {"position": pos["position"], "responder": None, "basis": "original" if counts else "none",
                    "counts": counts, "covers": None, "assessment": None, "legacy": True, "summary": pos.get("summary")}
    return {"outcome": outcome, "status": status, "evidence": evidence, "response": response}


AGREEMENT_SENTENCE = {
    "all": "The authors also agreed in writing with the identified defect.",
    "one_of_two": "One of the two authors also agreed in writing with the identified defect.",
    "some": "Some of the authors also agreed in writing with the identified defect.",
}


def basis_text(view, public_written_agreement=False):
    """The positive basis for a defect, in plain words, from what actually happened. Empty for other outcomes."""
    if view["outcome"] != "defect_found":
        return ""
    types = {e["type"] for e in view["evidence"]}
    parts = []
    if "hostile_ai_recheck" in types:
        parts.append("Survived a separate-session hostile AI recheck and a check against the published version.")
    else:
        parts.append("Checked against the published version.")
    if "researcher_reproduction" in types:
        parts.append("The researcher re-derived it independently.")
    if "external_check" in types:
        parts.append("An external check was made.")
    resp = view["response"]
    if resp["counts"]:
        parts.append(AGREEMENT_SENTENCE.get(resp["responder"], "An author also agreed in writing with the identified defect."))
    if "private_human_confirmation" in types:
        if public_written_agreement:
            parts.append("Written author agreement supplies the human support for this finding.")
        else:
            parts.append("A human confirmation is recorded privately.")
    return " ".join(parts)


def status_html(site, page, status):
    label = {"open": "Open", "confirmed": "Confirmed", "unresolved": "Unresolved", "rejected": "Rejected"}[status]
    if status in {"open", "confirmed"}:
        return f'<a class="status status-{status}" href="{site.href(page, "definitions/")}#{status}">{label}</a>'
    return f'<span class="status status-{status}">{label}</span>'


def status_cell(site, page, rec, c):
    """Index cell: Open or Confirmed, the evidence that happened, and the source-check level. No empty slots."""
    view = claim_view(rec, c)
    src = VOR_SHORT[c["vor_check"]["level"]]
    if view["outcome"] == "no_defect_found":
        rerun = " · rerun passes" if (c.get("reproduction") or {}).get("result") == "pass" else ""
        return f'<span class="vt">Deep audit{rerun}</span><span class="vs-sub">{E(src)}</span>'
    if view["outcome"] == "unresolved":
        label = "Unresolved" if c.get("publication_revision") or c.get("status_provenance") else "Not settled"
        return f'<span class="vt status-unresolved">{label}</span><span class="vs-sub">{E(src)}</span>'
    if view["outcome"] == "rejected":
        return f'<span class="vt status-rejected">Rejected</span><span class="vs-sub">Former Open finding · {E(src)}</span>'
    names = [EVIDENCE_SHORT[e["type"]] for e in view["evidence"]]
    if view["response"]["counts"]:
        names.append(EVIDENCE_SHORT["author_agreement"])
    label = {"open": "Open", "confirmed": "Confirmed"}[view["status"]]
    detail = "; ".join(x for x in [" + ".join(dict.fromkeys(names)), src] if x)
    return f'<span class="vt status-{view["status"]}">{label}</span><span class="vs-sub">{E(detail)}</span>'


def evidence_list(rec, view, where):
    """The checks that actually took place, one line each. Nothing is listed for checks that did not happen."""
    items = []
    for i, e in enumerate(view["evidence"]):
        tags = [fmt_month(e["date"]) if e.get("date") else ""]
        tags.append({"blind": "blind session", "informed": "informed session"}.get(e.get("session"), ""))
        tags.append({"named": "named", "anonymous": "anonymous"}.get(e.get("identity"), ""))
        tags = ", ".join(t for t in tags if t)
        head = E(SUPPORT_KINDS[e["type"]]) + (f" · {E(tags)}" if tags else "")
        items.append(f'<li><span class="ev-k">{head}</span><span class="ev-d">'
                     f'{rich(rec, e["detail"], f"{where} evidence {i + 1}")}</span></li>')
    return f'<ul class="evidence">{"".join(items)}</ul>' if items else ""


def author_html(rec, view, where):
    """Render only the author-response facts allowed by the record schema."""
    resp = view["response"]
    if resp["legacy"]:
        out = f"<p>{E(POS_LONG[resp['position']])}</p>"
        if resp.get("summary"):
            out += (f'<blockquote class="resp">{E(resp["summary"])}</blockquote>'
                    '<p class="resp-src">Quoted with the authors\' approval.</p>')
        return out
    pos = resp["position"]
    if pos is None:
        return "<p>No substantive author position is recorded in this version.</p>"
    if pos in RESPONSE_VERB and resp.get("responder") in RESPONDERS:
        singular = resp["responder"] in {"one", "one_of_two"}
        line = f"{RESPONDERS[resp['responder']]} {RESPONSE_VERB[pos][1 if singular else 0]}."
    else:
        line = f"{POSITIONS_V2[pos]}."
    out = f"<p>{E(line)}</p>"
    if resp.get("covers"):
        out += f'<p class="covers">Covers: {rich(rec, resp["covers"], where + " covers")}</p>'
    if resp.get("assessment"):
        out += f'<p class="covers">Our assessment: {rich(rec, resp["assessment"], where + " assessment")}</p>'
    if resp["basis"] == "secondary_record":
        out += '<p class="small muted">Recorded from a secondary account of the reply. It does not count as written agreement.</p>'
    return out


def scan_output(out_dir, denylist):
    # Exact existing public PDF+attachment pairs. The embedded files are C2PA/JUMBF CBOR manifests;
    # raw bytes are checked below, and any changed or new opaque attachment fails closed.
    legacy_c2pa_attachments = {
        ("35788fcacfed91012f9f1f7449c02168abbd9588e75dd636a69876f996e39e4a",
         "b913370333b9a042564b8f5d6c3b5b4577f5b82f0e86bb9213ca50d4b9c8fb44"),
        ("5be28b879699ec9c99142add40ecb02f1ba53025cc93dd09d4c191df1524e3c3",
         "2f32c633312ab135e36ea1aa66c9c0d42c963c1790087117a73cebde8a3978f7"),
        ("8d5bb24abdeee4beb0d34c7c3648c342087be528110c51ca4e264bb5aec0196a",
         "e77d6304375e981468cb8b2c98244dc6585c16a6cb59d85935912f092e1749d6"),
        ("9ebbaea1081ce64e4d7af2c25538d93f0bd1dae5c280c579b21afb6251aa07b2",
         "a4bfed2d7f145630197f94cc05c18ef6db0bcf3fc62186afedf71d0cca83179b"),
        ("ecbb9b5b10f66741f50cec4307f7024ba046022863e02a9e0a33d15ba07a26fe",
         "39be431b783d7ddc04fb9da3fbddd985dca58ab5088ddf2802f975a848dc968d"),
    }
    text_attachment_suffixes = {".csv", ".html", ".htm", ".json", ".md", ".txt", ".xml"}
    formal_static_text_suffixes = FORMAL_BUNDLE_TEXT_SUFFIXES
    problems = []
    pats = [re.compile(p) for p in LEAK_PATTERNS]
    deny = [d for d in denylist if d]

    def dated_formal_bundle_entry(path):
        try:
            parts = PurePosixPath(path.relative_to(out_dir).as_posix()).parts
        except ValueError:
            return None
        if len(parts) < 3 or parts[:2] != ("static", "lean-verification"):
            return None
        try:
            if date.fromisoformat(parts[2]).isoformat() != parts[2]:
                return None
        except ValueError:
            return None
        return parts[2], "/".join(parts[3:])

    def scan_formal_name(name):
        for pattern in pats:
            if pattern.search(name):
                problems.append("dated Lean bundle name matches a privacy rule")
        for term in deny:
            if term.lower() in name.lower():
                problems.append("dated Lean bundle name contains a private-denylist term")
        if re.search(r"[\w.+-]+@[\w-]+\.[\w.]+", name):
            problems.append("dated Lean bundle name contains an e-mail address")

    def scan_text(text, label, redacted=False):
        for pattern in pats:
            scanned = local_home_scan_text(text, label) if pattern.pattern == r"/home/\w" else text
            if pattern.search(scanned):
                problems.append("dated Lean bundle content matches a privacy rule" if redacted
                                else f"{label}: matches {pattern.pattern}")
        for term in deny:
            if term.lower() in text.lower():
                problems.append("dated Lean bundle content contains a private-denylist term" if redacted
                                else f"{label}: contains a private-denylist term")
        # The owner explicitly authorised this already-public contact link on the
        # governance page. Scan all other addresses, and retain every denylist check.
        email_text = text
        if not redacted and label == "governance/index.html":
            email_text = text.replace(f'href="{GOVERNANCE_CONTACT_HREF}"', 'href="public-contact"', 1)
        if re.search(r"[\w.+-]+@[\w-]+\.[\w.]+", email_text):
            problems.append("dated Lean bundle content contains an e-mail address" if redacted
                            else f"{label}: contains an e-mail address")

    def scan_formal_zip(path):
        try:
            with zipfile.ZipFile(path) as archive:
                for member in archive.infolist():
                    member_name = member.orig_filename
                    if member.is_dir() and member_name.endswith("/"):
                        member_name = member_name[:-1]
                    normalized_name = safe_formal_bundle_relative_path(member_name)
                    if normalized_name is not None:
                        scan_formal_name(normalized_name)
                inventory = read_formal_zip_inventory(archive)
        except Exception:
            problems.append("dated Lean ZIP bundle failed structural validation")
            return
        for member_path, content in inventory.items():
            try:
                text = content.decode("utf-8", errors="strict")
            except UnicodeDecodeError:
                problems.append("dated Lean ZIP bundle contains undecodable text")
                continue
            scan_text(text, "dated Lean bundle", redacted=True)

    all_paths = list(out_dir.rglob("*"))
    formal_paths = {}
    formal_path_groups = {}
    formal_entries = set()
    for path in all_paths:
        dated = dated_formal_bundle_entry(path)
        if dated is None or not dated[1]:
            continue
        date_key, relative_name = dated
        if path.is_symlink():
            kind = "special"
        elif path.is_dir():
            kind = "directory"
        elif path.is_file():
            kind = "file"
        else:
            kind = "special"
        formal_entries.add(path)
        formal_path_groups.setdefault(date_key, []).append((relative_name, kind, path))
    for grouped_entries in formal_path_groups.values():
        grouped_entries.sort(key=lambda item: (item[0].count("/"), item[0].casefold(), item[0]))
        try:
            normalized = validate_formal_path_inventory(
                [(name, kind) for name, kind, _path in grouped_entries], allow_directories=True)
        except BuildError:
            problems.append("dated Lean bundle contains an unsafe, aliased, or conflicting path")
            continue
        for (normalized_name, kind), (_name, _kind, path) in zip(normalized, grouped_entries):
            formal_paths[path] = (normalized_name, kind)
            scan_formal_name(normalized_name)

    for f in all_paths:
        if f in formal_entries:
            normalized_name, kind = formal_paths.get(f, (None, "invalid"))
            if kind == "directory":
                continue
            if kind != "file":
                continue
            relative = None
            in_formal_bundle = True
        else:
            if not f.is_file():
                continue
            relative = f.relative_to(out_dir).as_posix()
            normalized_name = None
            in_formal_bundle = False
        text = None
        if in_formal_bundle:
            if f.suffix.lower() == ".zip":
                scan_formal_zip(f)
                continue
            if f.suffix.lower() not in formal_static_text_suffixes and f.name != "lean-toolchain":
                problems.append("dated Lean bundle contains an unsupported file type")
                continue
            try:
                text = f.read_bytes().decode("utf-8", errors="strict")
            except (UnicodeDecodeError, OSError):
                problems.append("dated Lean bundle text could not be decoded")
                continue
        if f.suffix == ".pdf":
            try:
                from pypdf import PdfReader
                from pypdf.generic import ByteStringObject, IndirectObject, NameObject, TextStringObject

                def pdf_object_text(obj, depth=0, seen=None):
                    if depth > 64:
                        raise ValueError("PDF object nesting limit")
                    if seen is None:
                        seen = set()
                    if isinstance(obj, IndirectObject):
                        ref = (obj.idnum, obj.generation)
                        if ref in seen:
                            return ""
                        seen.add(ref)
                        obj = obj.get_object()
                    if isinstance(obj, ByteStringObject):
                        raw = bytes(obj)
                        parts = [raw.decode("latin-1"), raw.decode("utf-8", errors="replace")]
                        if raw.startswith((b"\xff\xfe", b"\xfe\xff")):
                            parts.append(raw.decode("utf-16", errors="replace"))
                        return "\n".join(parts)
                    if isinstance(obj, (TextStringObject, NameObject)):
                        return str(obj)
                    if isinstance(obj, dict):
                        identity = id(obj)
                        if identity in seen:
                            return ""
                        seen.add(identity)
                        return "\n".join(pdf_object_text(value, depth + 1, seen)
                                         for value in obj.values())
                    if isinstance(obj, (list, tuple)):
                        identity = id(obj)
                        if identity in seen:
                            return ""
                        seen.add(identity)
                        return "\n".join(pdf_object_text(value, depth + 1, seen) for value in obj)
                    return ""

                def pdf_text(reader, pdf_digest, depth=0):
                    if depth > 4 or reader.is_encrypted or not reader.pages:
                        raise ValueError("PDF nesting, encryption or page limit")
                    parts = []
                    if reader.metadata:
                        parts.append(str(reader.metadata))
                    xmp = reader.xmp_metadata
                    if xmp:
                        stream = getattr(xmp, "stream", None)
                        if stream is None or not hasattr(stream, "get_data"):
                            raise ValueError("PDF XMP metadata could not be read")
                        xmp_bytes = stream.get_data()
                        parts.append(xmp_bytes.decode("latin-1"))
                        parts.append(xmp_bytes.decode("utf-8", errors="replace"))
                        if xmp_bytes.startswith((b"\xff\xfe", b"\xfe\xff")):
                            parts.append(xmp_bytes.decode("utf-16", errors="replace"))
                    page_text = []
                    for page in reader.pages:
                        extracted = page.extract_text() or ""
                        page_text.append(extracted)
                        parts.append(extracted)
                    if not any(value.strip() for value in page_text):
                        raise ValueError("PDF has no extractable page text")
                    # Covers nested annotation actions (/A -> /URI), additional/catalog actions,
                    # form values, and outline strings. Stream payloads are handled separately.
                    parts.append(pdf_object_text(reader.trailer))
                    fields = reader.get_fields()
                    if fields:
                        parts.append(str(fields))
                    for name, attachments in reader.attachments.items():
                        parts.append(str(name))
                        for attachment in attachments:
                            if not isinstance(attachment, bytes):
                                raise ValueError("invalid embedded file")
                            attachment_digest = sha256_bytes(attachment)
                            if attachment.startswith(b"%PDF-"):
                                parts.append(pdf_text(PdfReader(io.BytesIO(attachment), strict=True),
                                                      attachment_digest, depth + 1))
                            elif Path(str(name)).suffix.lower() in text_attachment_suffixes:
                                if attachment.startswith((b"\xff\xfe", b"\xfe\xff")):
                                    parts.append(attachment.decode("utf-16", errors="strict"))
                                else:
                                    parts.append(attachment.decode("utf-8-sig", errors="strict"))
                            elif (pdf_digest, attachment_digest) in legacy_c2pa_attachments:
                                # CBOR text strings are UTF-8; scanning raw bytes catches ASCII/UTF-8
                                # strings while the exact pair preserves the immutable legacy files.
                                parts.append(attachment.decode("latin-1"))
                                parts.append(attachment.decode("utf-8", errors="replace"))
                            else:
                                raise ValueError("unsupported opaque embedded file")
                    return "\n".join(parts)

                pdf_bytes = f.read_bytes()
                pdf_digest = sha256_bytes(pdf_bytes)
                text = pdf_text(PdfReader(io.BytesIO(pdf_bytes), strict=True), pdf_digest)
            except Exception:
                problems.append(f"{f.relative_to(out_dir)}: PDF privacy scan could not complete")
                continue
        elif text is not None:
            pass
        elif f.suffix in {".html", ".json", ".xml", ".css", ".js", ".txt", ".svg", ".py"}:
            text = f.read_text(encoding="utf-8", errors="replace")
        else:
            continue
        scan_text(text, relative or "", redacted=in_formal_bundle)
    return problems


def load_config(root, config):
    path = Path(config) if Path(config).is_absolute() else root / config
    return json.loads(path.read_text(encoding="utf-8"))


def check_expected_trust(content, expected):
    # Real releases intentionally use no separate signing key.
    want = sorted(x.strip() for x in (expected or "").split(",") if x.strip())
    _require(want, "no expected trust setting given (set the TRUST_FINGERPRINTS repository variable)")
    _require(want == ["none"], f"expected fingerprints {want} do not match: the published channel has no signing key")


def build(channel=None, out=None, pretty=False, denylist_file=None, root=ROOT, config="site.json", expect_trust=None):
    cfg = load_config(root, config)
    channel = channel or cfg.get("channel", CHANNEL)
    content = Content(channel, root).load()
    if expect_trust is not None:
        check_expected_trust(content, expect_trust)
    prefix = cfg.get("id_prefix")
    if prefix:
        wrong = [rid for rid in content.records if not rid.startswith(prefix + "-")]
        _require(not wrong, f"records {wrong} do not use this site's identifier prefix {prefix}")
    site = Site(content, cfg, pretty)
    collect_scholarly_reports(site)
    render_home(site)
    render_explorer(site)
    for rid, versions in content.records.items():
        render_record(site, versions[-1])
        for v in versions:
            render_record(site, v, frozen=True)
    if page_on(site, "statistics"):
        render_statistics(site)
    render_methodology(site)
    render_definitions(site)
    render_related_projects(site)
    if page_on(site, "updates"):
        render_updates(site)
    render_about(site)
    render_governance(site)
    if page_on(site, "benchmark"):
        render_benchmark(site)
        render_reproduction_archive(site)
    if page_on(site, "request_verification"):
        render_request_verification(site)
    render_scholarly_reports(site)
    site.add(CATALOGUE_PATH, catalogue(site, claim_view, family), indexable=False)
    render_404(site)
    out = Path(out) if out else root / cfg.get("out_dir", "dist")
    if out.exists() and any(out.iterdir()):
        if not (out / OUTPUT_MARKER).exists():
            raise BuildError(f"refusing to replace {out}: it is not a previous build output")
        # Remove files, then any directories left empty. Directories held open by a local preview
        # server or by sync software on Windows are kept and refilled rather than deleted.
        for f in sorted(out.rglob("*"), key=lambda p: len(p.parts), reverse=True):
            if f.is_file():
                f.unlink()
            else:
                try:
                    f.rmdir()
                except OSError:
                    pass
    out.mkdir(parents=True, exist_ok=True)
    (out / OUTPUT_MARKER).write_text("Created by build.py; safe to replace.\n", encoding="utf-8")
    for path, text in site.pages.items():
        p = out / path
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text, encoding="utf-8", newline="\n")
    shutil.copytree(root / "static", out / "static", dirs_exist_ok=True)
    for rid, versions in content.records.items():
        for v in versions:
            src = content.croot / "records" / rid / f"v{v['version']}.json"
            dst = out / "data" / "records" / rid / f"v{v['version']}.json"
            dst.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(src, dst)
            for note in v.get("technical_notes", []):
                assets = [note]
                if "code" in note.get("addendum", {}):
                    assets.append(note["addendum"]["code"])
                for asset in assets:
                    relative_path = asset["path"]
                    src = content.croot / "files" / relative_path
                    _require(src.is_file(), f"record {rid} v{v['version']}: technical note asset is missing: {relative_path}")
                    raw = src.read_bytes()
                    if relative_path.endswith(".pdf"):
                        _require(raw.startswith(b"%PDF-"), f"record {rid} v{v['version']}: technical note is not a PDF")
                    _require(sha256_bytes(raw) == asset["sha256"],
                             f"record {rid} v{v['version']}: technical note SHA-256 does not match its immutable file")
                    dst = out / relative_path
                    dst.parent.mkdir(parents=True, exist_ok=True)
                    if dst.exists():
                        _require(dst.read_bytes() == raw, f"technical note path reused with different bytes: {relative_path}")
                    else:
                        dst.write_bytes(raw)
    for s in content.snapshots:
        dst = out / "data" / "snapshots" / f"{s['snapshot']}.json"
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(content.croot / "snapshots" / f"{s['snapshot']}.json", dst)
    listed = sorted(p for p in site.indexable_pages if p.endswith(".html") and p != "404.html")
    # Technical-note PDFs outside the reviewed report catalogue remain public
    # archives but are not crawler submissions. An explicit allow-list keeps
    # old restyles, withdrawn editions and metadata-review candidates out of
    # Scholar discovery until their provenance is cleared.
    allowed_report_routes = set()
    for editions in site.reports.values():
        for report in editions:
            if not report["superseded"]:
                allowed_report_routes.add("/" + report["note_path"])
            if not report.get("preserve_landing"):
                allowed_report_routes.add("/" + report["page"])
    # Keep the stable TECP landing and legacy alias crawlable at exact URLs.
    # The alias stays outside the sitemap. The landing is indexable with full text.
    tecp_routes = {
        "/technical-notes/tecp-candidate-pooling/$",
        "/technical-notes/tecp-candidate-pooling/v1.0.html$",
    }
    robots = ("User-agent: *\nDisallow: /technical-notes/\n" +
              "".join(f"Allow: {path}\n" for path in sorted(allowed_report_routes)) +
              "".join(f"Allow: {path}\n" for path in sorted(tecp_routes)) +
              f"Allow: /technical-reports/\nAllow: /sitemap.xml\nSitemap: {cfg['base_url']}sitemap.xml\n")
    (out / "robots.txt").write_text(robots, encoding="utf-8", newline="\n")
    urls = "".join(f"<url><loc>{E(cfg['base_url'] + p.replace('index.html', ''))}</loc></url>" for p in listed)
    urls += "".join(f"<url><loc>{E(cfg['base_url'] + p)}</loc></url>" for p in sorted(site.sitemap_paths))
    (out / "sitemap.xml").write_text('<?xml version="1.0" encoding="utf-8"?>\n<urlset xmlns="http://www.sitemaps.org/'
                                     f'schemas/sitemap/0.9">{urls}</urlset>\n', encoding="utf-8")
    (out / ".nojekyll").write_text("", encoding="utf-8")
    deny = []
    if denylist_file:
        deny = [ln.strip() for ln in Path(denylist_file).read_text(encoding="utf-8").splitlines() if ln.strip()]
    problems = scan_output(out, deny)
    if problems:
        raise BuildError("leak scan failed:\n  " + "\n  ".join(problems[:20]))
    return site, content, out


# ------------------------------------------------------------------ command line
def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    b = sub.add_parser("build")
    b.add_argument("--config", default="site.json", help="site configuration file (default site.json)")
    b.add_argument("--channel", help="content channel; defaults to the one named in the configuration")
    b.add_argument("--out")
    b.add_argument("--pretty-urls", action="store_true", help="links without index.html (for the hosted site)")
    b.add_argument("--private-denylist", help="file of private terms that must not appear (never commit it)")
    b.add_argument("--expect-trust", help="must be 'none': real releases use no signing key (used by CI)")
    c = sub.add_parser("check")
    c.add_argument("--channel", default=CHANNEL)
    a = ap.parse_args(argv)
    try:
        if a.cmd == "build":
            site, content, out = build(a.channel, a.out, a.pretty_urls, a.private_denylist, config=a.config,
                                       expect_trust=a.expect_trust)
            print(f"built {len(site.pages)} pages ({site.cfg['name']}) into {out} from channel '{content.channel}'; "
                  f"{len(content.verified)} release manifests verified; leak scan passed")
        elif a.cmd == "check":
            content = Content(a.channel).load()
            print(f"channel '{a.channel}': {len(content.verified)} release manifests verified; statistics checks passed")
    except BuildError as e:
        print(f"BUILD REFUSED: {e}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
