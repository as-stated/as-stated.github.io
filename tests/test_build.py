"""Tests for build.py. Run from the project folder:  python -m unittest discover -s tests -v

Tests generate their data at run time with tests/fixtures.py, so a fresh clone needs nothing else.

The layout tests need Microsoft Edge or Google Chrome; they are skipped when neither is installed."""
import functools
import base64
import html as html_module
import http.server
import importlib.util
import io
import json
import os
import re
import shutil
import stat
import subprocess
import sys
import tempfile
import threading
import zipfile
from unittest import mock
import unittest
import copy
from html.parser import HTMLParser
from pathlib import Path, PurePosixPath

ROOT = Path(__file__).resolve().parent.parent
spec = importlib.util.spec_from_file_location("build", ROOT / "build.py")
build = importlib.util.module_from_spec(spec)
spec.loader.exec_module(build)
sys.path.insert(0, str(ROOT / "tests"))
import fixtures  # noqa: E402

PUBLISHED = "content/published"
LATEST_SNAPSHOT = PUBLISHED + "/snapshots/2000-06.json"
# Assembled so that this file itself passes the public-tree check below.
RETIRED_PREFIX = "DE" + "MO"
BANNED_OUTPUT = (RETIRED_PREFIX + r"[-_]\d|\b" + RETIRED_PREFIX.lower() + r"\b|[Ff]ict" + "ional|[Dd]emon" + "stration|10\\.5555|"
                 + r"\"sample\": true|sample-banner|the authors have been\s+contacted|release has been signed|authors were notified|"
                 + r"[Cc]ourtesy notice|notified papers|after notification")
BANNED_TREE = RETIRED_PREFIX + r"-20\d\d|[Ff]ict" + "ional|[Dd]emon" + r"stration|10\.5555|content/sam" + "ple|sample_allowed_" + "signers"
# Canonical TA-YYYY-NNN IDs are public; bare legacy TA-YYYY identifiers remain prohibited.
OLD_BRANDS = re.compile(r"Theorem Audit|Second Referee|Reviewer\s*(#\s*2|2|Two)|TA-20\d\d(?!-\d{3}\b)|SR-20\d\d", re.I)


def edit_json(path, fn):
    data = json.loads(path.read_text(encoding="utf-8"))
    fn(data)
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n")


class Collector(HTMLParser):
    def __init__(self):
        super().__init__()
        self.links, self.ids, self.h1 = [], set(), 0
        self.lang = None
        self.title = False
        self.robots = None
        self.stylesheets, self.scripts = [], []

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag == "html":
            self.lang = a.get("lang")
        if tag == "h1":
            self.h1 += 1
        if tag == "title":
            self.title = True
        if tag == "meta" and a.get("name") == "robots":
            self.robots = a.get("content")
        if tag == "link" and a.get("rel") == "stylesheet":
            self.stylesheets.append(a.get("href"))
        if tag == "script" and a.get("src"):
            self.scripts.append(a["src"])
        if "id" in a:
            self.ids.add(a["id"])
        for attr in ("href", "src"):
            if a.get(attr):
                self.links.append(a[attr])


def parse(path):
    c = Collector()
    c.feed(path.read_text(encoding="utf-8"))
    return c


class LeanBundlePrivacyTests(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="as_lean_privacy_"))
        self.out = self.tmp / "dist"
        self.bundle = self.out / "static" / "lean-verification" / "2026-12-05"
        self.bundle.mkdir(parents=True)

    def tearDown(self):
        shutil.rmtree(self.tmp)

    def test_lean_source_scans_internal_case_identifiers(self):
        (self.bundle / "FirstWave").mkdir()
        (self.bundle / "FirstWave" / "Example.lean").write_text(
            "/- witness from W-1234.C1 -/\ntheorem safe : True := by trivial\n", encoding="utf-8")
        problems = build.scan_output(self.out, [])
        self.assertTrue(any("dated Lean bundle content matches a privacy rule" == item for item in problems))
        self.assertFalse(any("Example.lean" in item or "W-1234.C1" in item for item in problems))

    def test_zip_readme_uses_private_denylist_and_unrelated_binary_is_ignored(self):
        bundle = self.bundle / "lean-verification.zip"
        (self.out / "static" / "unrelated.png").write_bytes(b"SYNTHETIC_ZIP_DENY_TOKEN")
        with zipfile.ZipFile(bundle, "w", compression=zipfile.ZIP_DEFLATED) as archive:
            archive.writestr("README.md", "SYNTHETIC_ZIP_DENY_TOKEN")
        problems = build.scan_output(self.out, ["SYNTHETIC_ZIP_DENY_TOKEN"])
        matches = [item for item in problems if "private-denylist term" in item]
        self.assertEqual(len(matches), 1)
        self.assertEqual(matches[0], "dated Lean bundle content contains a private-denylist term")
        self.assertNotIn("README.md", matches[0])
        self.assertNotIn("SYNTHETIC_ZIP_DENY_TOKEN", matches[0])
        self.assertFalse(any("unrelated.png" in item for item in problems))

    def test_malformed_dated_bundle_zip_fails_closed(self):
        (self.bundle / "broken.zip").write_bytes(b"not a zip archive")
        problems = build.scan_output(self.out, [])
        self.assertTrue(any(item == "dated Lean ZIP bundle failed structural validation" for item in problems))
        self.assertFalse(any("broken.zip" in item for item in problems))

    def test_unsafe_zip_member_path_fails_closed(self):
        with zipfile.ZipFile(self.bundle / "unsafe.zip", "w") as archive:
            archive.writestr("../README.md", "outside bundle")
        problems = build.scan_output(self.out, [])
        self.assertTrue(any(item == "dated Lean ZIP bundle failed structural validation" for item in problems))
        self.assertFalse(any("unsafe.zip" in item or "README.md" in item for item in problems))

    def test_zip_rejects_windows_path_aliases(self):
        unsafe_names = ["dir\\README.md", "C:/README.md", "dir/file:stream.md", "CON.txt",
                        "dir/name./README.md", "dir/name /README.md", "dir/name<.md",
                        'dir/name".md', "dir/name|.md", "dir/name?.md", "dir/name*.md",
                        "dir/name\x01.md", "LPT1.txt", "CONIN$.log", "CON .txt"]
        bundle = self.bundle / "unsafe-name.zip"
        with zipfile.ZipFile(bundle, "w") as archive:
            archive.writestr("README.md", "text")
        with zipfile.ZipFile(bundle) as archive:
            member = archive.infolist()[0]
        for name in unsafe_names:
            with self.subTest(name=name):
                member.orig_filename = name
                with mock.patch.object(zipfile.ZipFile, "infolist", return_value=[member]):
                    problems = build.scan_output(self.out, [])
                self.assertTrue(any(item == "dated Lean ZIP bundle failed structural validation"
                                    for item in problems))
                self.assertFalse(any(name in item for item in problems))

    def test_zip_rejects_nul_from_original_member_name(self):
        bundle = self.bundle / "nul-name.zip"
        with zipfile.ZipFile(bundle, "w") as archive:
            archive.writestr("README.md", "text")
        with zipfile.ZipFile(bundle) as archive:
            member = archive.infolist()[0]
        member.orig_filename = "README.md\x00.alias"
        with mock.patch.object(zipfile.ZipFile, "infolist", return_value=[member]):
            problems = build.scan_output(self.out, [])
        self.assertTrue(any(item == "dated Lean ZIP bundle failed structural validation" for item in problems))
        self.assertFalse(any("nul-name.zip" in item or "README.md" in item for item in problems))

    def test_zip_rejects_case_insensitive_duplicate_paths(self):
        with zipfile.ZipFile(self.bundle / "duplicate.zip", "w") as archive:
            archive.writestr("README.md", "first")
            archive.writestr("readme.MD", "second")
        problems = build.scan_output(self.out, [])
        self.assertTrue(any(item == "dated Lean ZIP bundle failed structural validation" for item in problems))
        self.assertFalse(any("duplicate.zip" in item or "README.md" in item for item in problems))

    def test_zip_rejects_symlink_and_unsupported_members(self):
        symlink = zipfile.ZipInfo("link.md")
        symlink.create_system = 3
        symlink.external_attr = (stat.S_IFLNK | 0o777) << 16
        with zipfile.ZipFile(self.bundle / "symlink.zip", "w") as archive:
            archive.writestr(symlink, "target.md")
        with zipfile.ZipFile(self.bundle / "unsupported.zip", "w") as archive:
            archive.writestr("image.png", b"binary")
        problems = build.scan_output(self.out, [])
        self.assertEqual(problems.count("dated Lean ZIP bundle failed structural validation"), 2)
        self.assertFalse(any("symlink.zip" in item or "unsupported.zip" in item for item in problems))

    def test_extensionless_toolchain_and_json_are_strict_scanned(self):
        (self.bundle / "lean-toolchain").write_text("SYNTHETIC_TOOLCHAIN_DENY_TOKEN", encoding="utf-8")
        (self.bundle / "VerificationResults.json").write_bytes(b"\xff\xfe")
        problems = build.scan_output(self.out, ["SYNTHETIC_TOOLCHAIN_DENY_TOKEN"])
        self.assertTrue(any(item == "dated Lean bundle content contains a private-denylist term" for item in problems))
        self.assertTrue(any(item == "dated Lean bundle text could not be decoded" for item in problems))
        self.assertFalse(any("lean-toolchain" in item or "VerificationResults.json" in item or
                             "SYNTHETIC_TOOLCHAIN_DENY_TOKEN" in item for item in problems))

    def test_zip_toolchain_and_json_are_strict_scanned(self):
        with zipfile.ZipFile(self.bundle / "strict-text.zip", "w") as archive:
            archive.writestr("FirstWave/lean-toolchain", "SYNTHETIC_ZIP_TOOLCHAIN_DENY_TOKEN")
            archive.writestr("VerificationResults.json", b"\xff\xfe")
        problems = build.scan_output(self.out, ["SYNTHETIC_ZIP_TOOLCHAIN_DENY_TOKEN"])
        self.assertTrue(any(item == "dated Lean bundle content contains a private-denylist term" for item in problems))
        self.assertTrue(any(item == "dated Lean ZIP bundle contains undecodable text" for item in problems))
        self.assertFalse(any("strict-text.zip" in item or "lean-toolchain" in item or
                             "SYNTHETIC_ZIP_TOOLCHAIN_DENY_TOKEN" in item for item in problems))

    def test_archive_and_member_metadata_are_refused(self):
        cases = ("archive-comment", "member-comment", "member-extra")
        for case in cases:
            with self.subTest(case=case):
                bundle = self.bundle / f"{case}.zip"
                info = zipfile.ZipInfo("README.md")
                if case == "member-comment":
                    info.comment = b"synthetic comment"
                elif case == "member-extra":
                    info.extra = b"\xfe\xca\x01\x00x"
                with zipfile.ZipFile(bundle, "w") as archive:
                    if case == "archive-comment":
                        archive.comment = b"synthetic archive comment"
                    archive.writestr(info, "ordinary text")
                problems = build.scan_output(self.out, [])
                self.assertIn("dated Lean ZIP bundle failed structural validation", problems)
                self.assertFalse(any(case in item or "README.md" in item for item in problems))

    def test_explicit_zip_directory_entry_is_refused(self):
        with zipfile.ZipFile(self.bundle / "explicit-dir.zip", "w") as archive:
            archive.writestr("SYNTHETIC_DIR_DENY_TOKEN/", "")
        problems = build.scan_output(self.out, ["SYNTHETIC_DIR_DENY_TOKEN"])
        self.assertIn("dated Lean ZIP bundle failed structural validation", problems)
        self.assertIn("dated Lean bundle name contains a private-denylist term", problems)
        self.assertFalse(any("explicit-dir.zip" in item or "SYNTHETIC_DIR_DENY_TOKEN" in item or
                             "DENY_TOKEN/" in item for item in problems))

    def test_zip_file_ancestor_conflict_is_refused(self):
        with zipfile.ZipFile(self.bundle / "ancestor.zip", "w") as archive:
            archive.writestr("README.md", "file")
            archive.writestr("README.md/sub/Child.lean", "child")
        problems = build.scan_output(self.out, [])
        self.assertIn("dated Lean ZIP bundle failed structural validation", problems)
        self.assertFalse(any("ancestor.zip" in item or "README.md" in item for item in problems))

    def test_denylisted_loose_directory_and_zip_names_are_redacted(self):
        (self.bundle / "SYNTHETIC_DIR_DENY_TOKEN").mkdir()
        (self.bundle / "SYNTHETIC_FILE_DENY_TOKEN.md").write_text("clean", encoding="utf-8")
        with zipfile.ZipFile(self.bundle / "name-test.zip", "w") as archive:
            archive.writestr("SYNTHETIC_ZIP_NAME_DENY_TOKEN.md", "clean")
        problems = build.scan_output(
            self.out, ["SYNTHETIC_DIR_DENY_TOKEN", "SYNTHETIC_FILE_DENY_TOKEN", "SYNTHETIC_ZIP_NAME_DENY_TOKEN"])
        matches = [item for item in problems if item == "dated Lean bundle name contains a private-denylist term"]
        self.assertEqual(len(matches), 3)
        self.assertFalse(any("SYNTHETIC_" in item or "name-test.zip" in item or
                             "FILE_DENY_TOKEN.md" in item for item in problems))

    def test_windows_path_rules_and_loose_inventory_aliases(self):
        invalid = ["dir/name\x01.md", "dir/name\x85.md", "dir/name<.md", 'dir/name".md',
                   "dir/name|.md", "dir/name?.md", "dir/name*.md", "C:/name.md", "name:stream.md",
                   "CON.txt", "CON .txt", "LPT1.txt", "name.", "name ", "dir\\name.md", "/absolute.md"]
        for name in invalid:
            with self.subTest(name=name):
                self.assertIsNone(build.safe_formal_bundle_relative_path(name))
        with self.assertRaisesRegex(build.BuildError, "case-aliased"):
            build.validate_formal_path_inventory([("Readme.md", "file"), ("readme.md", "file")],
                                                 allow_directories=True)
        with self.assertRaisesRegex(build.BuildError, "file/ancestor"):
            build.validate_formal_path_inventory([("README.md", "file"), ("README.md/sub/item.md", "file")],
                                                 allow_directories=True)

    def test_unsupported_loose_bundle_type_fails_closed(self):
        (self.bundle / "unknown.bin").write_bytes(b"binary")
        problems = build.scan_output(self.out, [])
        self.assertTrue(any(item == "dated Lean bundle contains an unsupported file type" for item in problems))
        self.assertFalse(any("unknown.bin" in item for item in problems))

    def test_undecodable_bundle_text_fails_closed(self):
        (self.bundle / "Example.lean").write_bytes(b"\xff\xfe")
        problems = build.scan_output(self.out, [])
        self.assertTrue(any(item == "dated Lean bundle text could not be decoded" for item in problems))
        self.assertFalse(any("Example.lean" in item for item in problems))

    def test_undecodable_zip_text_member_fails_closed(self):
        with zipfile.ZipFile(self.bundle / "undecodable.zip", "w") as archive:
            archive.writestr("README.md", b"\xff\xfe")
        problems = build.scan_output(self.out, [])
        self.assertTrue(any(item == "dated Lean ZIP bundle contains undecodable text" for item in problems))
        self.assertFalse(any("undecodable.zip" in item or "README.md" in item for item in problems))


class BuildTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = Path(tempfile.mkdtemp(prefix="as_test_"))
        cls.proj = fixtures.make_project(build, cls.tmp / "proj")
        cls.site, cls.content, cls.out = build.build(None, cls.tmp / "dist", root=cls.proj)
        cls.site_p, cls.content_p, cls.out_p = build.build(None, cls.tmp / "site", pretty=True, root=cls.proj)

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tmp)

    def html_files(self, out=None):
        return sorted((out or self.out).rglob("*.html"))

    def rel(self, f, out=None):
        return f.relative_to(out or self.out).as_posix()

    def test_brand_and_channel(self):
        self.assertEqual(self.site.cfg["name"], "As Stated")
        self.assertEqual(self.content.channel, "published")
        self.assertTrue(self.content.records)
        home = (self.out / "index.html").read_text(encoding="utf-8")
        self.assertIn("As Stated", home)
        self.assertIn("Independent verification of mathematical research.", home)
        self.assertNotIn("What was claimed. What was tested. What survived.", home)

    def test_no_earlier_brand_names_or_identifiers_in_output(self):
        self.assertIsNone(OLD_BRANDS.search("TA-2026-020"))
        self.assertIsNotNone(OLD_BRANDS.search("TA-2026"))
        for f in sorted(p for p in self.out_p.rglob("*") if p.is_file()):
            found = OLD_BRANDS.search(f.read_text(encoding="utf-8", errors="replace"))
            self.assertIsNone(found, f"{self.rel(f, self.out_p)}: {found and found.group(0)}")

    def test_content_prefix_must_match_site(self):
        root = fixtures.make_project(build, self.tmp / "prefix_proj")
        edit_json(root / "site.json", lambda c: c.update(id_prefix="XYZ"))
        with self.assertRaisesRegex(build.BuildError, "identifier prefix"):
            build.build(None, self.tmp / "dist_prefix", root=root)

    def test_expected_pages_exist(self):
        for p in ["index.html", "cases/index.html", "statistics/index.html", "statistics/2000-03/index.html",
                  "methodology/index.html", "definitions/index.html", "related-projects/index.html", "updates/index.html", "about/index.html", "governance/index.html",
                  "404.html", "feed.xml", "cases/TEST-2000-001/index.html", "cases/TEST-2000-002/v1.0/index.html",
                  "data/records/TEST-2000-002/v1.2.json", "data/snapshots/2000-06.json", "robots.txt",
                  "sitemap.xml", ".nojekyll", "static/style.css", "static/app.js", "static/favicon.svg"]:
            self.assertTrue((self.out_p / p).exists(), p)

    def test_every_page_is_well_formed(self):
        for out in (self.out, self.out_p):
            for f in self.html_files(out):
                text = f.read_text(encoding="utf-8")
                c = Collector()
                c.feed(text)
                self.assertEqual(c.lang, "en", f)
                self.assertTrue(c.title, f)
                self.assertEqual(c.h1, 1, f"{f}: expected exactly one h1")
                self.assertEqual(len(c.stylesheets), 1, f)
                self.assertEqual(len(c.scripts), 1, f)

    def test_sitemap_lists_indexable_pages_and_omits_versioned_cases(self):
        pages = []
        for f in self.html_files(self.out_p):
            page = self.rel(f, self.out_p)
            if re.fullmatch(r"cases/[^/]+/v[\d.]+/index.html", page):
                self.assertEqual(parse(f).robots, "noindex,follow", page)
                continue
            self.assertIsNone(parse(f).robots, page)
            if page != "404.html":
                pages.append(page)
        robots_txt = (self.out_p / "robots.txt").read_text()
        self.assertIn("Allow: /", robots_txt)
        self.assertIn("Sitemap: https://as-stated.github.io/sitemap.xml", robots_txt)
        locs = re.findall(r"<loc>([^<]+)</loc>", (self.out_p / "sitemap.xml").read_text(encoding="utf-8"))
        self.assertEqual(sorted(locs), sorted("https://as-stated.github.io/" + p.replace("index.html", "") for p in pages))

    def test_no_external_scripts_styles_or_fonts(self):
        for f in self.html_files(self.out_p):
            c = parse(f)
            for ref in c.stylesheets + c.scripts:
                self.assertFalse(re.match(r"^(https?:)?//", ref), f"{f}: external resource {ref}")
        css = (self.out_p / "static/style.css").read_text(encoding="utf-8")
        self.assertNotRegex(css, r"@import|url\(\s*['\"]?(https?:)?//")

    def check_links(self, out):
        ids = {f.resolve(): parse(f).ids for f in self.html_files(out)}
        for f in self.html_files(out):
            for link in parse(f).links:
                if re.match(r"^(https?:|mailto:|data:)", link):
                    continue
                path, _, anchor = link.partition("#")
                target = (f.parent / path).resolve() if path else f.resolve()
                if target.is_dir():
                    target = target / "index.html"
                self.assertTrue(target.exists(), f"{f.relative_to(out)} links to missing {link}")
                if anchor and target.suffix == ".html":
                    self.assertIn(anchor, ids[target], f"{f.relative_to(out)}: missing anchor {link}")

    def test_internal_links_and_anchors_resolve(self):
        self.check_links(self.out)

    def test_internal_links_resolve_with_pretty_urls(self):
        self.check_links(self.out_p)
        for f in self.html_files(self.out_p):
            for link in parse(f).links:
                self.assertNotRegex(link, r"(^|/)index\.html", f"{self.rel(f, self.out_p)}: {link}")

    def test_outcome_distinctions_are_defined(self):
        defs = (self.out_p / "definitions/index.html").read_text(encoding="utf-8")
        for label in ["No defect found", "False as stated", "Definition defect", "Proof incomplete", "Missing assumption",
                      "Construction fails", "Unresolved"]:
            self.assertIn(label, defs)
        self.assertIn("not a proof that the claim is correct", defs)

    def test_negative_audits_carry_the_caveat_and_defects_the_non_claims(self):
        for rid, versions in self.content.records.items():
            page = (self.out / "cases" / rid / "index.html").read_text(encoding="utf-8")
            if versions[-1]["kind"] == "negative":
                self.assertIn(build.NEGATIVE_CAVEAT, page, rid)
            else:
                self.assertIn("What is not claimed", page, rid)

    def test_archived_versions_point_to_current(self):
        page = (self.out_p / "cases/TEST-2000-002/v1.0/index.html").read_text(encoding="utf-8")
        self.assertIn("Archived version 1.0. The current version is", page)
        current = (self.out_p / "cases/TEST-2000-002/index.html").read_text(encoding="utf-8")
        self.assertNotIn("Archived version", current)

    def test_selection_statement_on_number_pages(self):
        for p in ["index.html", "statistics/index.html", "cases/index.html"]:
            self.assertIn("not sampled at random", (self.out / p).read_text(encoding="utf-8"), p)

    def test_index_has_one_row_per_claim_grouped_by_paper(self):
        page = (self.out_p / "cases/index.html").read_text(encoding="utf-8")
        recs = self.content.latest_all()
        self.assertEqual(page.count('class="ix-group"'), len(recs))
        self.assertEqual(page.count('<tr class="ix-row"'), sum(len(r["claims"]) for r in recs))

    def test_index_omits_private_fields(self):
        for f in ["cases/index.html", "index.html"]:
            text = (self.out_p / f).read_text(encoding="utf-8").lower()
            for word in ["eligib", "owner approval", "evidence_path", "correspondence"]:
                self.assertNotIn(word, text, f)

    def test_ai_recheck_is_never_presented_as_a_human_check(self):
        page = (self.out_p / "cases/index.html").read_text(encoding="utf-8")
        for vt in re.findall(r'<span class="vt">([^<]*)</span>', page):
            self.assertNotIn("AI", vt)

    def test_unresolved_claims_are_not_counted_as_defects(self):
        recs = self.content.latest_all()
        unresolved = [c for r in recs for c in r["claims"] if c["result"]["outcome"] == "unresolved"]
        self.assertTrue(unresolved)
        rs = build.released_stats(self.content, "2099-12-31")
        self.assertEqual(rs["unresolved"], len(unresolved))
        defects = sum(c["result"]["outcome"] == "defect_found" for r in recs for c in r["claims"])
        self.assertEqual(rs["candidates"], defects)
        self.assertEqual(rs["confirmed"] + rs["open"], defects)

    def test_schema_one_unresolved_reason_enum_remains_frozen(self):
        def newer_reason(record):
            record["claims"][1]["result"]["unresolved_reason"] = "conflicting_checks"
        self.load_with_edit("TEST-2000-023", newer_reason, "unresolved claim needs a reason")

    def test_methodology_states_how_releases_are_controlled(self):
        page = (self.out_p / "methodology/index.html").read_text(encoding="utf-8")
        self.assertIn("exact SHA-256 manifests", page)
        self.assertIn("validated positive finding with status Open is released by default", page)
        self.assertNotIn("protected", page)

    def test_every_author_position_renders(self):
        seen = set()
        for r in self.content.latest_all():
            page = (self.out / "cases" / r["public_id"] / "index.html").read_text(encoding="utf-8")
            for c in r["claims"]:
                pos = build.claim_view(r, c)["response"]["position"]
                seen.add(pos)
                if r.get("schema") != 2:
                    label = build.POS_LONG[pos]
                elif pos in build.RESPONSE_VERB:
                    label = build.RESPONSE_VERB[pos][0]
                else:
                    label = build.POSITIONS_V2[pos]
                self.assertIn(label, page, (r["public_id"], pos))
        self.assertTrue({"agrees", "partly_agrees", "disagrees", "reviewing", "no_reply", "not_contacted"} <= seen)

    def test_single_author_response_uses_singular_verb(self):
        rec = {"schema": 2}
        view = {"response": {"legacy": False, "position": "agrees", "responder": "one",
                              "basis": "original", "covers": None, "assessment": None}}
        self.assertIn("One author agrees.", build.author_html(rec, view, "test"))

    def test_arxiv_alias_uses_only_the_released_work_identifier(self):
        self.assertEqual(build.work_arxiv_id({"doi": "10.48550/arXiv.2502.07062"}), "2502.07062")
        self.assertEqual(build.work_arxiv_id({"source_url": "https://arxiv.org/pdf/math/0301234v2.pdf"}), "math/0301234")
        self.assertEqual(build.work_arxiv_id({"source_url": "https://arxiv.org/html/2401.01234v2"}), "2401.01234")
        self.assertEqual(build.work_arxiv_id({"source_url": "https://example.org/abs/2502.07062"}), "")
        self.assertEqual(build.work_arxiv_id({"doi": "10.1234/arxiv.2502.07062"}), "")

    def test_legacy_author_position_stays_at_case_level_and_correction_is_scoped(self):
        page = self.site.pages["cases/TEST-2000-002/index.html"]
        c1 = page.split('id="c1">', 1)[1].split("</section>", 1)[0]
        c2 = page.split('id="c2">', 1)[1].split("</section>", 1)[0]
        self.assertIn('id="c1-source-correction"', c1)
        self.assertNotIn("Source-paper correction", c2)
        self.assertNotIn("Author response", c1 + c2)
        self.assertIn('id="author-position"', page)
        self.assertEqual(page.count("Test author position."), 1)

    # ------------------------------------------------------------ schema 2: status, evidence, responses, math, privacy
    def load_with_edit(self, rid, fn, expect):
        """Edit one schema-2 record in a fresh copy of the test project, refresh its manifests, and expect a refusal."""
        root = self.tmp / ("edit_" + re.sub(r"\W", "_", rid + expect)[:60])
        if root.exists():
            shutil.rmtree(root)
        proj = fixtures.make_project(build, root)
        edit_json(proj / PUBLISHED / "records" / rid / "v1.0.json", fn)
        fixtures.write_manifests(build, proj)
        with self.assertRaisesRegex(build.BuildError, re.escape(expect)):
            build.Content("published", proj).load()

    def build_with_edit(self, rid, fn, expect):
        """As load_with_edit, but through the whole build, so the leak scan runs too."""
        root = self.tmp / ("bedit_" + re.sub(r"\W", "_", rid + expect)[:60])
        if root.exists():
            shutil.rmtree(root)
        proj = fixtures.make_project(build, root)
        edit_json(proj / PUBLISHED / "records" / rid / "v1.0.json", fn)
        fixtures.write_manifests(build, proj)
        with self.assertRaisesRegex(build.BuildError, re.escape(expect)):
            build.build(None, self.tmp / ("bout_" + root.name), root=proj)

    def page_text(self, rid):
        return (self.out / "cases" / rid / "index.html").read_text(encoding="utf-8")

    def test_open_findings_are_publishable_and_labelled_open(self):
        page = self.page_text("TEST-2000-019")
        self.assertIn('class="status status-open"', page)
        self.assertIn("Survived a separate-session hostile AI recheck", page)
        cases = (self.out / "cases" / "index.html").read_text(encoding="utf-8")
        self.assertIn('class="vt status-open">Open<', cases)
        self.assertNotIn("Not done", cases)

    def test_confirmed_is_optional_and_needs_two_kinds_with_one_human(self):
        page = self.page_text("TEST-2000-020")
        self.assertIn('class="status status-confirmed"', page)
        self.assertIn("The researcher re-derived it independently.", page)
        self.assertIn("One of the two authors also agreed in writing", page)

        def only_ai(r):
            r["claims"][0]["evidence"] = [e for e in r["claims"][0]["evidence"] if e["type"] == "hostile_ai_recheck"]
            r["claims"][0]["author_response"] = {"position": "no_reply", "counts": False, "basis": "none"}
        self.load_with_edit("TEST-2000-020", only_ai, "confirmed needs two kinds")

    def test_only_checks_that_happened_are_listed(self):
        for rid in ["TEST-2000-019", "TEST-2000-021"]:
            page = self.page_text(rid)
            for absent in ["Not done", "Not given", "Not recorded", "External check", "Written author agreement"]:
                self.assertNotIn(absent, page, (rid, absent))
            self.assertIn('<ul class="evidence">', page)
        evidence = self.page_text("TEST-2000-020").split('<ul class="evidence">')[1].split("</ul>")[0]
        self.assertIn("Separate-session hostile AI recheck", evidence)
        self.assertIn("Reproduced by the researcher", evidence)
        self.assertNotIn("Written author agreement", evidence)

    def test_author_position_is_independent_of_whether_it_counts(self):
        page = self.page_text("TEST-2000-022")
        self.assertIn("Some of the authors agree.", page)
        self.assertIn("Recorded from a secondary account of the reply. It does not count as written agreement.", page)
        self.assertIn('class="status status-open"', page)
        self.assertNotIn("agreed in writing", page)
        page = self.page_text("TEST-2000-021")
        self.assertIn("Our assessment:", page)
        self.assertIn("The authors disagree.", page)

    def test_author_agreement_cannot_be_evidence_or_count_from_a_secondary_record(self):
        def as_evidence(r):
            r["claims"][0]["evidence"].append({"type": "author_agreement", "date": "2000-01", "detail": "x"})
        self.load_with_edit("TEST-2000-022", as_evidence, "not recognised")

        def counted_secondary(r):
            r["claims"][0]["author_response"]["counts"] = True
        self.load_with_edit("TEST-2000-022", counted_secondary, "counts only as an agreement")

    def test_math_is_native_mathml_with_a_tex_annotation_and_no_script(self):
        page = self.page_text("TEST-2000-019")
        self.assertIn('<math display="inline"><semantics>', page)
        self.assertIn('<annotation encoding="application/x-tex">P_1</annotation>', page)
        self.assertIn('<span class="math-display" tabindex="0"><math display="block">', page)
        self.assertNotIn("\\(", page)
        self.assertNotIn("\\[", page)
        self.assertNotRegex(page, r'<script[^>]*src="https?:')
        self.assertNotIn("mathjax", page.lower())
        self.assertNotIn("katex", page.lower())

    def test_malformed_math_fails_the_build_naming_the_record(self):
        def bad(r):
            r["claims"][0]["statement"] = "If \\(P_1 holds then done."
        self.load_with_edit("TEST-2000-019", bad, "Theorem 19.1: statement: '\\(' is never closed")

    def test_private_identifiers_are_refused_by_the_leak_scan(self):
        def leak(r):
            r["claims"][0]["result"]["witness"] = "Taken from W-0034 in the private ledger."
        self.build_with_edit("TEST-2000-019", leak, "leak scan failed")

    def test_schema_one_text_is_never_read_as_mathematics(self):
        text = "The sum is \\(x\\) in schema one prose."
        self.assertEqual(build.rich({"schema": 1}, text, "x"), build.E(text))

    def test_unknown_schema_is_refused(self):
        def unknown(r):
            r["schema"] = 4
        self.load_with_edit("TEST-2000-019", unknown, "unknown schema")

    def test_related_work_needs_a_real_doi(self):
        def fake(r):
            r["related"][0]["doi"] = "VERIFY"
        self.load_with_edit("TEST-2000-020", fake, "related DOI is missing or malformed")

    def test_methodology_and_definitions_state_open_and_confirmed_without_old_policy(self):
        for name in ["methodology/index.html", "definitions/index.html", "about/index.html"]:
            text = (self.out / name).read_text(encoding="utf-8")
            for banned in ["Only confirmed defects", "every published defect has also", "awaiting a human",
                           "within 90 days", "stays open until", "A defect is published only after a human check"]:
                self.assertNotIn(banned, text, (name, banned))
        d = (self.out / "definitions/index.html").read_text(encoding="utf-8")
        self.assertIn("does not mean that the mathematical question is unresolved", d)
        self.assertIn("optional, stronger evidentiary label", d)
        self.assertIn("It is not required for publication.", d)

    def test_author_response_without_covers_builds(self):
        """The public response records position and responder; a paraphrase of the correspondence is optional."""
        root = self.tmp / "no_covers"
        if root.exists():
            shutil.rmtree(root)
        proj = fixtures.make_project(build, root)
        path = proj / PUBLISHED / "records" / "TEST-2000-022" / "v1.0.json"
        edit_json(path, lambda r: r["claims"][0]["author_response"].pop("covers"))
        fixtures.write_manifests(build, proj)
        build.Content("published", proj).load()
        page = (self.out / "cases" / "TEST-2000-022" / "index.html").read_text(encoding="utf-8")
        self.assertIn("Some of the authors agree.", page)

    def test_missing_nested_field_is_refused_with_a_message_not_a_traceback(self):
        def no_ai_use(r):
            del r["statements"]["ai_use"]
        self.load_with_edit("TEST-2000-019", no_ai_use, "malformed record")

    def test_math_delimiters_in_a_plain_history_field_are_refused(self):
        def plain(r):
            r["changelog"][0]["change"] = "First release with \\(x\\)."
        self.load_with_edit("TEST-2000-019", plain, "math delimiters are allowed only in mathematical fields")

    def test_external_checks_are_checked_not_verified(self):
        d = (self.out / "definitions/index.html").read_text(encoding="utf-8")
        self.assertNotIn("Verified by an external human", d)
        self.assertIn("checked by an external human", d)
        self.assertIn("not an independent check", d)
        for name in ["index.html", "cases/index.html"]:
            text = (self.out / name).read_text(encoding="utf-8")
            self.assertNotIn("applicable research standard", text, name)

    def test_response_fields_belong_only_to_the_positions_that_use_them(self):
        def covers_on_reviewing(r):
            r["claims"][0]["author_response"] = {"position": "reviewing", "counts": False, "basis": "none", "covers": "x"}
        self.load_with_edit("TEST-2000-022", covers_on_reviewing, "has no responder, covers or assessment")

        def assessment_on_agreement(r):
            r["claims"][0]["author_response"]["assessment"] = "Our view."
        self.load_with_edit("TEST-2000-022", assessment_on_agreement, "an assessment is only for a disagreeing")

    def test_unrecognised_nested_fields_are_refused_not_published(self):
        def stray(r):
            r["claims"][0]["result"]["private_note"] = "Taken from correspondence."
        self.load_with_edit("TEST-2000-019", stray, "unknown fields ['private_note']")

        def stray_work(r):
            r["work"]["secret"] = "x"
        self.load_with_edit("TEST-2000-019", stray_work, "work: unknown fields")

    def test_technical_note_pdf_is_hash_checked_and_rendered_as_one_reader_link(self):
        root = fixtures.make_project(build, self.tmp / "technical_note_project")
        croot = root / PUBLISHED
        from pypdf import PdfWriter
        from pypdf.generic import DecodedStreamObject, DictionaryObject, NameObject

        writer = PdfWriter()
        page = writer.add_blank_page(width=612, height=792)
        font = DictionaryObject({NameObject("/Type"): NameObject("/Font"),
                                 NameObject("/Subtype"): NameObject("/Type1"),
                                 NameObject("/BaseFont"): NameObject("/Helvetica")})
        font_ref = writer._add_object(font)
        page[NameObject("/Resources")] = DictionaryObject({
            NameObject("/Font"): DictionaryObject({NameObject("/F1"): font_ref})})
        stream = DecodedStreamObject()
        stream.set_data(b"BT /F1 12 Tf 72 720 Td (Synthetic technical note) Tj ET")
        page[NameObject("/Contents")] = writer._add_object(stream)
        handle = io.BytesIO()
        writer.write(handle)
        pdf = handle.getvalue()
        public_path = "technical-notes/example-note/v1.0.pdf"
        source = croot / "files" / public_path
        source.parent.mkdir(parents=True, exist_ok=True)
        source.write_bytes(pdf)
        note = {"creator": "As Stated", "date": "2000-06-01", "version": "1.0", "pages": 2,
                "sha256": build.sha256_bytes(pdf), "rights": "CC BY 4.0",
                "path": public_path}
        edit_json(croot / "records/TEST-2000-019/v1.0.json", lambda r: r.update(technical_notes=[note]))
        fixtures.write_manifests(build, root)
        _, _, out = build.build(None, self.tmp / "technical_note_out", pretty=True, root=root)
        page = (out / "cases/TEST-2000-019/index.html").read_text(encoding="utf-8")
        self.assertIn("As Stated technical note", page)
        self.assertIn("Read technical note (PDF)", page)
        self.assertEqual(page.count("Read technical note (PDF)"), 1)
        self.assertNotIn("Download PDF", page)
        self.assertNotIn('class="pdf-viewer"', page)
        self.assertIn("1 June 2000 · 2 pages", page)
        self.assertNotIn(note["sha256"], page)
        technical_note_section = page.split('<section class="after technical-notes"', 1)[1].split("</section>", 1)[0]
        self.assertNotIn("Creator", technical_note_section)
        self.assertNotIn("Rights", technical_note_section)
        self.assertNotIn("Version 1.0", technical_note_section)
        self.assertEqual((out / public_path).read_bytes(), pdf)

    def test_technical_note_rejects_non_versioned_or_internal_paths(self):
        def internal_path(r):
            r["technical_notes"] = [{"creator": "As Stated", "date": "2000-06-01", "version": "1.0",
                                     "sha256": "0" * 64, "rights": "CC BY 4.0", "path": "files/W-0040.pdf"}]
        self.load_with_edit("TEST-2000-019", internal_path, "stable public technical-notes path")

    def test_pages_have_no_duplicate_anchors(self):
        for name in ["definitions/index.html", "methodology/index.html", "cases/TEST-2000-020/index.html"]:
            text = (self.out / name).read_text(encoding="utf-8")
            ids = re.findall(r'\sid="([^"]+)"', text)
            self.assertEqual(len(ids), len(set(ids)), (name, sorted({i for i in ids if ids.count(i) > 1})))

    def test_index_status_states_what_confirmed_rests_on(self):
        """A Confirmed label must show the counted human support; an Open finding must not list agreement it does not count."""
        cases = (self.out / "cases" / "index.html").read_text(encoding="utf-8")
        cells = re.findall(r'<td class="ix-ver"[^>]*>(.*?)</td>', cases, re.S)
        self.assertTrue(cells)
        confirmed = [c for c in cells if ">Confirmed<" in c]
        opened = [c for c in cells if ">Open<" in c]
        self.assertTrue(any("author agreement" in c.lower() for c in confirmed), confirmed)
        for cell in opened:
            self.assertNotIn("author agreement", cell.lower())
        self.assertTrue(any("AI recheck + researcher reproduction + author agreement" in c for c in confirmed), confirmed)
        self.assertTrue(any("AI recheck" in cell for cell in cells))

    def test_challenge_text_and_stray_evidence_or_correction_fields_are_refused(self):
        def challenge_with_text(r):
            r["challenges"] = [{"type": "challenge", "date": "2000-06", "by": "A reader", "outcome": "Under review",
                                "response": "Private rebuttal text."}]
        self.load_with_edit("TEST-2000-019", challenge_with_text, "challenge: unknown fields ['response']")

        def stray_evidence(r):
            r["evidence"]["secret"] = "x"
        self.load_with_edit("TEST-2000-019", stray_evidence, "evidence: unknown fields ['secret']")

        def stray_correction(r):
            r["correction"] = {"type": "corrigendum", "doi": "10.0000/x", "date": "2000-06", "relation": "after_notification",
                               "attribution": "none_stated", "claims": ["c1"], "note": "Note.", "private": "y"}
        self.load_with_edit("TEST-2000-019", stray_correction, "correction: unknown fields ['private']")

    def test_unknown_outcome_is_named_as_such(self):
        def unknown(r):
            r["claims"][0]["result"]["outcome"] = "maybe"
        self.load_with_edit("TEST-2000-019", unknown, "bad outcome 'maybe'")

    def test_status_filter_is_offered_and_rows_carry_it(self):
        cases = (self.out_p / "cases/index.html").read_text(encoding="utf-8")
        self.assertIn('id="f-status"', cases)
        self.assertIn('data-status="open"', cases)
        self.assertIn('data-status="confirmed"', cases)

    def test_generated_data_is_deterministic(self):
        again = fixtures.make_project(build, self.tmp / "again")
        for f in sorted((self.proj / PUBLISHED).rglob("*")):
            if f.is_file():
                self.assertEqual(f.read_bytes(), (again / f.relative_to(self.proj)).read_bytes(), f.name)

    def test_leak_scan_is_clean_and_catches_leaks(self):
        self.assertEqual(build.scan_output(self.out, []), [])
        self.assertEqual(build.scan_output(self.out_p, []), [])
        bad = self.tmp / "bad"
        bad.mkdir()
        (bad / "x.html").write_text("see C:\\Users\\someone\\Dropbox and mail a@b.org", encoding="utf-8")
        problems = build.scan_output(bad, ["secret term"])
        self.assertTrue(any("Dropbox" in p for p in problems))
        self.assertTrue(any("e-mail" in p for p in problems))
        self.assertTrue(all("a@b.org" not in p for p in problems))

    def test_governance_contact_exception_is_exact_and_page_scoped(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            governance = root / "governance" / "index.html"
            governance.parent.mkdir()
            link = f'<a href="{build.GOVERNANCE_CONTACT_HREF}">Get in touch</a>'
            governance.write_text(link, encoding="utf-8")
            self.assertEqual(build.scan_output(root, []), [])
            self.assertTrue(build.scan_output(root, ["sergei.v.alexeev@gmail.com"]))
            for extra in (link, "someone@example.org"):
                governance.write_text(link + extra, encoding="utf-8")
                self.assertTrue(any("e-mail" in p for p in build.scan_output(root, [])))
            governance.write_text(link, encoding="utf-8")
            (root / "other.html").write_text(link, encoding="utf-8")
            self.assertTrue(any("other.html: contains an e-mail address" in p
                                for p in build.scan_output(root, [])))

    def test_private_denylist_blocks_build(self):
        deny = self.tmp / "deny.txt"
        deny.write_text("Author A1\n", encoding="utf-8")
        with self.assertRaises(build.BuildError):
            build.build(None, self.tmp / "dist_deny", denylist_file=deny, root=self.proj)

    def test_pdf_text_metadata_actions_xmp_outline_and_text_attachment_are_scanned(self):
        from pypdf import PdfWriter
        from pypdf.generic import (ArrayObject, DecodedStreamObject, DictionaryObject, NameObject,
                                   NumberObject, TextStringObject)

        out = self.tmp / "pdf_scan"
        out.mkdir()
        path = out / "synthetic.pdf"
        writer = PdfWriter()
        page = writer.add_blank_page(width=612, height=792)
        font = DictionaryObject({NameObject("/Type"): NameObject("/Font"),
                                 NameObject("/Subtype"): NameObject("/Type1"),
                                 NameObject("/BaseFont"): NameObject("/Helvetica")})
        font_ref = writer._add_object(font)
        page[NameObject("/Resources")] = DictionaryObject({
            NameObject("/Font"): DictionaryObject({NameObject("/F1"): font_ref})})
        stream = DecodedStreamObject()
        stream.set_data(b"BT /F1 12 Tf 72 720 Td (SYNTHETIC_BODY_SECRET) Tj ET")
        page[NameObject("/Contents")] = writer._add_object(stream)
        writer.add_metadata({"/Subject": "SYNTHETIC_METADATA_SECRET"})
        writer.add_attachment("synthetic.txt", b"SYNTHETIC_ATTACHMENT_SECRET")
        action = DictionaryObject({NameObject("/S"): NameObject("/URI"),
                                   NameObject("/URI"): TextStringObject("https://example.invalid/SYNTHETIC_ACTION_SECRET")})
        additional_action = DictionaryObject({NameObject("/S"): NameObject("/JavaScript"),
                                              NameObject("/JS"): TextStringObject("SYNTHETIC_ADDITIONAL_ACTION_SECRET")})
        annotation = DictionaryObject({NameObject("/Type"): NameObject("/Annot"),
                                       NameObject("/Subtype"): NameObject("/Link"),
                                       NameObject("/Rect"): ArrayObject([NumberObject(0), NumberObject(0),
                                                                         NumberObject(100), NumberObject(100)]),
                                       NameObject("/A"): action,
                                       NameObject("/AA"): DictionaryObject({NameObject("/E"): additional_action})})
        page[NameObject("/Annots")] = ArrayObject([writer._add_object(annotation)])
        writer.add_outline_item(title="SYNTHETIC_OUTLINE_SECRET", page_number=0)
        xmp = DecodedStreamObject()
        xmp_xml = '''<?xpacket begin=""?><x:xmpmeta xmlns:x="adobe:ns:meta/"><rdf:RDF xmlns:rdf="http://www.w3.org/1999/02/22-rdf-syntax-ns#"><rdf:Description rdf:about="" xmlns:test="https://example.invalid/"><test:private>SYNTHETIC_XMP_SECRET</test:private></rdf:Description></rdf:RDF></x:xmpmeta><?xpacket end="w"?>'''
        xmp.set_data(xmp_xml.encode("utf-16"))
        xmp.update({NameObject("/Type"): NameObject("/Metadata"), NameObject("/Subtype"): NameObject("/XML")})
        writer._root_object[NameObject("/Metadata")] = writer._add_object(xmp)
        with path.open("wb") as handle:
            writer.write(handle)

        problems = build.scan_output(out, ["SYNTHETIC_BODY_SECRET", "SYNTHETIC_METADATA_SECRET",
                                           "SYNTHETIC_ATTACHMENT_SECRET", "SYNTHETIC_ACTION_SECRET",
                                           "SYNTHETIC_ADDITIONAL_ACTION_SECRET", "SYNTHETIC_XMP_SECRET",
                                           "SYNTHETIC_OUTLINE_SECRET"])
        self.assertEqual(sum("private-denylist" in item for item in problems), 7)

    def test_pdf_unknown_opaque_attachment_fails_privacy_scan_closed(self):
        from pypdf import PdfWriter
        from pypdf.generic import (DecodedStreamObject, DictionaryObject, NameObject)

        out = self.tmp / "pdf_opaque_scan"
        out.mkdir()
        writer = PdfWriter()
        page = writer.add_blank_page(width=612, height=792)
        font = DictionaryObject({NameObject("/Type"): NameObject("/Font"),
                                 NameObject("/Subtype"): NameObject("/Type1"),
                                 NameObject("/BaseFont"): NameObject("/Helvetica")})
        font_ref = writer._add_object(font)
        page[NameObject("/Resources")] = DictionaryObject({
            NameObject("/Font"): DictionaryObject({NameObject("/F1"): font_ref})})
        stream = DecodedStreamObject()
        stream.set_data(b"BT /F1 12 Tf 72 720 Td (Visible page text) Tj ET")
        page[NameObject("/Contents")] = writer._add_object(stream)
        writer.add_attachment("opaque.bin", b"\\x00\\x01\\x02opaque")
        with (out / "opaque.pdf").open("wb") as handle:
            writer.write(handle)
        problems = build.scan_output(out, [])
        self.assertTrue(any("PDF privacy scan could not complete" in item for item in problems))

    def test_pdf_without_extractable_text_fails_privacy_scan_closed(self):
        from pypdf import PdfWriter

        out = self.tmp / "pdf_empty_scan"
        out.mkdir()
        with (out / "empty.pdf").open("wb") as handle:
            writer = PdfWriter()
            writer.add_blank_page(width=612, height=792)
            writer.write(handle)
        problems = build.scan_output(out, [])
        self.assertTrue(any("PDF privacy scan could not complete" in item for item in problems))

    def test_expected_trust_must_be_none(self):
        build.build(None, self.tmp / "dist_trust_ok", expect_trust="none", root=self.proj)
        with self.assertRaisesRegex(build.BuildError, "do not match"):
            build.build(None, self.tmp / "dist_trust_bad", expect_trust="SHA256:not-the-key", root=self.proj)
        with self.assertRaisesRegex(build.BuildError, "no expected trust"):
            build.build(None, self.tmp / "dist_trust_none", expect_trust=" ", root=self.proj)


class ReleaseGateTests(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="as_gate_"))
        self.root = fixtures.make_project(build, self.tmp / "proj")

    def tearDown(self):
        shutil.rmtree(self.tmp)

    def load(self):
        return build.Content("published", self.root).load()

    def test_untouched_copy_loads(self):
        self.assertEqual(len(self.load().verified), len(list((self.root / PUBLISHED / "releases").glob("*.txt"))))

    def test_edited_record_is_refused(self):
        f = self.root / PUBLISHED / "records/TEST-2000-004/v1.0.json"
        f.write_bytes(f.read_bytes().replace(b"partly_agrees", b"agrees"))
        with self.assertRaisesRegex(build.BuildError, "does not match"):
            self.load()

    def test_missing_manifest_is_refused(self):
        next((self.root / PUBLISHED / "releases").glob("record__TEST-2000-002*.txt")).unlink()
        with self.assertRaisesRegex(build.BuildError, "not released"):
            self.load()

    def test_unreleased_record_is_refused(self):
        src = self.root / PUBLISHED / "records/TEST-2000-002/v1.0.json"
        dst = self.root / PUBLISHED / "records/TEST-2000-099/v1.0.json"
        dst.parent.mkdir(parents=True)
        shutil.copyfile(src, dst)
        with self.assertRaisesRegex(build.BuildError, "not released"):
            self.load()

    def test_manifest_for_different_content_is_refused(self):
        f = next((self.root / PUBLISHED / "releases").glob("record__TEST-2000-018*.txt"))
        f.write_bytes(build.release_statement("record", "TEST-2000-018", "1.0", "0" * 64))
        with self.assertRaisesRegex(build.BuildError, "does not match"):
            self.load()

    def _add_record(self, *, sample=False, manifest=True):
        src = self.root / PUBLISHED / "records/TEST-2000-018/v1.0.json"
        dst = self.root / PUBLISHED / "records/TEST-2000-098/v1.0.json"
        dst.parent.mkdir(parents=True)
        data = json.loads(src.read_text(encoding="utf-8"))
        data["sample"] = sample
        data["public_id"] = "TEST-2000-098"
        dst.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
        if manifest:
            digest = build.sha256_bytes(dst.read_bytes())
            rel = self.root / PUBLISHED / "releases/record__TEST-2000-098__1.0.txt"
            rel.write_bytes(build.release_statement("record", "TEST-2000-098", "1.0", digest))
        return dst

    def test_empty_channel_loads_without_a_key(self):
        shutil.rmtree(self.root / "content")
        (self.root / PUBLISHED).mkdir(parents=True)
        content = self.load()
        self.assertTrue(content.empty)
        self.assertEqual(content.records, {})

    def test_record_without_manifest_is_refused(self):
        self._add_record(manifest=False)
        with self.assertRaisesRegex(build.BuildError, "no release statement"):
            self.load()

    def test_record_with_matching_manifest_is_accepted(self):
        self._add_record()
        self.assertIn("TEST-2000-098", self.load().records)

    def test_content_flagged_as_not_real_is_refused(self):
        self._add_record(sample=True)
        with self.assertRaisesRegex(build.BuildError, "sample flag"):
            self.load()

    def _refresh_manifests(self):
        fixtures.write_manifests(build, self.root)

    def test_statistics_partition_error_is_refused_even_when_signed(self):
        edit_json(self.root / LATEST_SNAPSHOT,
                  lambda s: s["totals"]["M06"].update(open=3))
        self._refresh_manifests()
        with self.assertRaisesRegex(build.BuildError, "M06 does not partition"):
            self.load()

    def test_statistics_below_released_records_is_refused(self):
        edit_json(self.root / LATEST_SNAPSHOT,
                  lambda s: s["totals"].update(M10=0))
        self._refresh_manifests()
        with self.assertRaisesRegex(build.BuildError, "below the"):
            self.load()

    def test_published_small_cell_is_refused(self):
        def fn(s):
            cells = s["examined_by_track"]["M01"]
            cells["mechanism_design"] = 3
            cells["game_theory"] = None
        edit_json(self.root / LATEST_SNAPSHOT, fn)
        self._refresh_manifests()
        with self.assertRaisesRegex(build.BuildError, "small count"):
            self.load()

    def test_reconstructable_suppression_is_refused(self):
        def fn(s):
            cells = s["examined_by_track"]["M01"]
            known = cells["game_theory"]
            cells["mechanism_design"] = None
            cells["matching_social_choice"] = None
            cells["game_theory"] = s["totals"]["M01"] - 2   # leaves 2 for two suppressed cells, so both must be 1
            del known
        edit_json(self.root / LATEST_SNAPSHOT, fn)
        self._refresh_manifests()
        with self.assertRaisesRegex(build.BuildError, "can be narrowed"):
            self.load()

    def test_confirmation_standard_enforced(self):
        def fn(r):
            r["claims"][0]["checks"] = [k for k in r["claims"][0]["checks"] if k["kind"] == "ai_recheck"]
        edit_json(self.root / PUBLISHED / "records/TEST-2000-015/v1.0.json", fn)
        self._refresh_manifests()
        with self.assertRaisesRegex(build.BuildError, "confirmation standard"):
            self.load()

    def test_unresolved_claim_cannot_be_named(self):
        def fn(r):
            r["claims"][0]["result"]["outcome"] = "inconclusive"
        edit_json(self.root / PUBLISHED / "records/TEST-2000-018/v1.0.json", fn)
        self._refresh_manifests()
        with self.assertRaisesRegex(build.BuildError, "cannot be published"):
            self.load()

    def test_unresolved_claim_cannot_stand_alone(self):
        def fn(r):
            r["claims"] = [c for c in r["claims"] if c["result"]["outcome"] == "unresolved"]
            r["kind"] = "negative"
        edit_json(self.root / PUBLISHED / "records/TEST-2000-007/v1.0.json", fn)
        self._refresh_manifests()
        with self.assertRaisesRegex(build.BuildError, "cannot be the only claim"):
            self.load()

    def test_build_refuses_to_overwrite_unknown_folder(self):
        other = self.tmp / "not_a_build"
        other.mkdir()
        (other / "keep.txt").write_text("x")
        with self.assertRaisesRegex(build.BuildError, "refusing to replace"):
            build.build(None, other, root=self.root)
        self.assertTrue((other / "keep.txt").exists())


def find_browser():
    candidates = [os.environ.get("BROWSER_BIN", ""),
                  r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
                  r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
                  r"C:\Program Files\Google\Chrome\Application\chrome.exe",
                  shutil.which("google-chrome") or "", shutil.which("chromium") or "",
                  shutil.which("chromium-browser") or "", shutil.which("microsoft-edge") or ""]
    for candidate in dict.fromkeys(c for c in candidates if c and Path(c).exists()):
        try:
            with tempfile.TemporaryDirectory(prefix="as_layout_probe_") as profile:
                result = subprocess.run(
                    [candidate, "--headless=new", "--disable-gpu", "--no-first-run",
                     f"--user-data-dir={profile}", "--dump-dom",
                     "data:text/html,<html><body>AS_STATED_LAYOUT_PROBE</body></html>"],
                    capture_output=True, text=True, encoding="utf-8", timeout=30)
            if result.returncode == 0 and "AS_STATED_LAYOUT_PROBE" in result.stdout:
                return candidate
        except (OSError, subprocess.TimeoutExpired):
            continue
    return None


LAYOUT_PAGES = ["", "cases/", "cases/TEST-2000-001/", "cases/TEST-2000-002/v1.0/", "cases/TEST-2000-007/",
                "statistics/", "statistics/2000-03/", "methodology/", "definitions/", "related-projects/", "updates/", "about/", "governance/", "404.html"]
WIDTHS = [360, 390, 768, 1280, 1360]

# Loads every page in same-origin iframes at fixed widths and reports horizontal overflow, whether the
# stylesheet and script took effect, and whether the case filters work. Written next to the built site.
HARNESS = """<!doctype html><meta charset="utf-8"><body><pre id="result">pending</pre><script>
const pages = %s, widths = %s, out = [];
function load(src, w, h, scripted = true) { return new Promise(res => { const f = document.createElement("iframe");
  if (!scripted) f.setAttribute("sandbox", "allow-same-origin");
  f.style.width = w + "px"; f.style.height = h + "px"; f.style.border = "0"; f.onload = () => res(f); f.src = src;
  document.body.appendChild(f); }); }
(async () => {
  for (const p of pages) for (const w of widths) {
    const h = w === 390 ? 844 : (w >= 1280 ? 900 : 800);
    const f = await load("/" + p, w, h), d = f.contentDocument, html = d.documentElement;
    const wide = [...d.body.querySelectorAll("*")].filter(e => e.getBoundingClientRect().right > w + 1 || e.scrollWidth > e.clientWidth + 1)
      .slice(0, 5).map(e => e.tagName.toLowerCase() + "." + e.className + ":" + e.clientWidth + "/" + e.scrollWidth);
    if (p.includes("agentmixer") && w === 360) out.push({debug: [...d.querySelectorAll(".report-full-text *")]
      .filter(e => e.scrollWidth > e.clientWidth + 1 || e.getBoundingClientRect().right > w + 1)
      .map(e => e.tagName.toLowerCase() + "." + e.className + ":" + e.clientWidth + "/" + e.scrollWidth + ":" + Math.round(e.getBoundingClientRect().right)).slice(0, 30)});
    out.push({page: p, width: w, height: h, scrollWidth: html.scrollWidth, wide: wide,
      styled: f.contentWindow.getComputedStyle(d.querySelector(".mast")).borderBottomStyle === "solid",
      js: html.getAttribute("data-js") === "1"});
    if (p === "cases/" && w === 390 && d.getElementById("f-fam")) {
      const sel = d.getElementById("f-fam"); sel.value = [...sel.options].some(o => o.value === "construction") ? "construction" : "none"; sel.dispatchEvent(new Event("change"));
      const shown = [...d.querySelectorAll("#case-index tr.ix-row")].filter(r => !r.hidden && !r.parentElement.hidden).length;
      out.push({filter: sel.value, shown: shown, count: d.getElementById("f-count").textContent,
                formVisible: !d.getElementById("filters").hidden,
                moreOpen: d.getElementById("filter-more").open});
      const track = d.getElementById("f-track");
      if ([...track.options].some(o => o.value === "operations_research")) {
        sel.value = ""; sel.dispatchEvent(new Event("change"));
        for (const value of ["matching_social_choice", "operations_research", "theoretical_computer_science", "mathematical_analysis"]) {
          track.value = value; track.dispatchEvent(new Event("change"));
          const n = [...d.querySelectorAll("#case-index tr.ix-row")].filter(r => !r.hidden && !r.parentElement.hidden).length;
          out.push({trackFilter: value, shown: n, count: d.getElementById("f-count").textContent});
        }
      }
    }
    if (p === "cases/" && w === 390 && d.getElementById("f-text")) {
      const form = d.getElementById("filters");
      const q = d.getElementById("f-text");
      const visible = doc => [...doc.querySelectorAll(".ix-group:not([hidden]) .ix-row:not([hidden]) .ix-label")]
        .map(a => a.getAttribute("href"));
      const search = value => { q.value = value; q.dispatchEvent(new Event("input")); return visible(d); };
      form.reset();
      const production = !!d.querySelector('[data-arxiv="2502.07062"]');
      const doi = production ? "10.48550/ARXIV.2502.07062" : "10.0000/TEST.0002";
      const encoded = doi.replace(/[A-Z]/, c => "%%" + c.charCodeAt(0).toString(16));
      const forms = [doi, "doi: " + doi, "https://doi.org/" + doi, "doi: https://doi.org/" + encoded, doi + "999"];
      if (production) forms.push("2502.07062", "arXiv:2502.07062v2", "https://arxiv.org/pdf/2502.07062v2.pdf",
                                 "https://arxiv.org/html/2502.07062v2");
      const byIdentifier = forms.map(search);
      search(doi + "999");
      const noResultMessage = !d.getElementById("filter-empty").hidden;
      const words = production ? ["barriers", "breaking"] : ["a2", "work"];
      const byWords = [search(words.join(" ")), search(words.reverse().join(" "))];
      const caseId = production ? "TA-2026-018" : "TEST-2000-002";
      const byClaimId = search(caseId + " c2");
      search(doi);
      const status = d.getElementById("f-status");
      status.value = "confirmed"; status.dispatchEvent(new Event("change"));
      const filtered = visible(d);
      const share = new URL(f.contentWindow.location.href);
      const linked = await load(share.pathname + share.search, w, h);
      const restored = {
        rows: visible(linked.contentDocument),
        q: linked.contentDocument.getElementById("f-text").value,
        status: linked.contentDocument.getElementById("f-status").value,
        open: linked.contentDocument.getElementById("filter-more").open
      };
      linked.remove();
      form.reset();
      const reset = !f.contentWindow.location.search && !q.value && !status.value && visible(d).length;
      const plain = await load(share.pathname + share.search, w, h, false);
      const withoutJs = {hidden: plain.contentDocument.getElementById("filters").hidden, rows: visible(plain.contentDocument).length};
      plain.remove();
      const previousUrl = "/cases/__cached.html?" + new URLSearchParams({q: caseId});
      const cached = await load(previousUrl, w, h);
      const cachedRows = visible(cached.contentDocument);
      cached.remove();
      out.push({caseSearch: true, production, doi, byIdentifier, noResultMessage, byWords, byClaimId,
                filtered, restored, reset, withoutJs, cachedRows});
    }
    if (p.startsWith("technical-notes/") && w === 390 && (d.querySelector(".report-abstract") || d.querySelector(".report-fulltext-rendered"))) {
      const abstract = d.querySelector(".report-abstract"), sidebar = d.querySelector(".report-sidebar");
      const fulltext = d.querySelector(".report-fulltext-rendered") || d.querySelector(".report-fulltext");
      out.push({reportLayout: p, abstractTop: abstract ? abstract.getBoundingClientRect().top : null,
                abstractBottom: abstract ? abstract.getBoundingClientRect().bottom : null,
                sidebarTop: sidebar.getBoundingClientRect().top, fulltextTop: fulltext.getBoundingClientRect().top});
    }
    if (p.startsWith("technical-notes/") && d.querySelector(".report-fulltext-rendered")) {
      const root = d.querySelector(".report-fulltext-rendered"), bounds = root.getBoundingClientRect();
      const equations = [...root.querySelectorAll(".math-display, center, .centerline")]
        .filter(e => !e.closest(".report-equation-scroll"));
      const clipped = equations.flatMap(e => {
        const r = d.createRange(); r.selectNodeContents(e);
        return [...r.getClientRects()].filter(x => x.width > 0 && (x.left < bounds.left - 1 || x.right > bounds.right + 1))
          .map(x => ({tag:e.tagName, cls:e.className, left:Math.round(x.left), right:Math.round(x.right), width:w}));
      });
      const scrollers = [...root.querySelectorAll(".report-equation-scroll")].map(e => {
        const hint = e.querySelector(".report-equation-scroll-hint"), inner = e.querySelector(".report-equation-scroll-inner");
        const keyboard = e.tabIndex === 0 && e.getAttribute("role") === "region" && !!e.getAttribute("aria-label");
        const hinted = !!hint && getComputedStyle(hint).display !== "none" && hint.textContent.includes("Scroll horizontally");
        e.scrollLeft = 0;
        const startVisible = !!inner && inner.getBoundingClientRect().left >= e.getBoundingClientRect().left - 1;
        try { e.focus({focusVisible:true}); } catch (_) { e.focus(); }
        const focusStyle = getComputedStyle(e), focusVisible = e.matches(":focus-visible") && focusStyle.outlineStyle !== "none" && parseFloat(focusStyle.outlineWidth) >= 2 && focusStyle.outlineColor !== "rgba(0, 0, 0, 0)";
        e.scrollLeft = e.scrollWidth;
        const terminalVisible = !!inner && inner.getBoundingClientRect().right <= e.getBoundingClientRect().right + 1;
        const verticalScrollAvailable = getComputedStyle(d.documentElement).overflowY !== "hidden" && d.documentElement.scrollHeight >= d.documentElement.clientHeight;
        const mathPlate = [...e.querySelectorAll("img.math-display, img.math")].every(img => getComputedStyle(img).backgroundColor === "rgb(251, 250, 247)");
        e.scrollLeft = 0;
        return {keyboard, hinted, startVisible, terminalVisible, focusVisible, verticalScrollAvailable, mathPlate, overflow:e.scrollWidth > e.clientWidth + 1};
      });
      const images = [...root.querySelectorAll(".report-equation-scroll-inner img.math-display")]
        .map(img => ({naturalWidth:img.naturalWidth, renderedWidth:img.getBoundingClientRect().width}));
      const nativeMath = root.querySelectorAll("math").length;
      out.push({reportEquations:p, width:w, clipped, scrollers, images, nativeMath});
    }
    f.remove();
  }
  document.getElementById("result").textContent = JSON.stringify(out);
})();
</script>"""


class FormalCheckAssetTests(unittest.TestCase):
    """The optional formal-check lane is path-bound and hash-bound, outside claim evidence."""

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="as_formal_assets_"))
        self.static = self.tmp / "static"
        self.paths = {
            "source": "lean-verification/2026-12-05/FirstWave/Counterexample.lean",
            "readme": "lean-verification/2026-12-05/README.md",
            "script": "lean-verification/2026-12-05/reproduce.ps1",
            "results": "lean-verification/2026-12-05/VerificationResults.json",
            "bundle": "lean-verification/2026-12-05/lean-verification.zip",
        }
        self.contents = {
            "source": b"theorem checked : True := by trivial\n",
            "readme": b"Pinned reproduction instructions.\n",
            "script": b"Write-Output 'Reproduce'\n",
            "bundle": b"versioned bundle bytes",
        }
        self.pin_paths = [
            "FirstWave/lean-toolchain", "FirstWave/lakefile.lean", "FirstWave/lake-manifest.json",
            "SecondWave/lean-toolchain", "SecondWave/lakefile.lean", "SecondWave/lake-manifest.json",
        ]
        self.pin_contents = {path: ("pin " + path + "\n").encode() for path in self.pin_paths}
        for name, path in self.paths.items():
            if name == "results":
                continue
            target = self.static.joinpath(*PurePosixPath(path).parts)
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(self.contents[name])
        for path, content in self.pin_contents.items():
            target = self.static.joinpath(*PurePosixPath("lean-verification/2026-12-05/" + path).parts)
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(content)
        self.write_results()
        self.check = {
            "claim_id": "c1", "role": "counterexample", "label": "Encoded failure",
            "statement": "The encoded conclusion fails for the supplied witness.",
            "fidelity": "The translation was checked against the cited source scope.",
            "source": self.asset("source"),
            "reproduction": [self.asset("readme"), self.asset("script"), self.asset("results"), self.asset("bundle"),
                             *[self.asset_path("lean-verification/2026-12-05/" + path,
                                              self.pin_contents[path]) for path in self.pin_paths]],
            "toolchain": "leanprover/lean4:v4.36.0", "mathlib": "v4.36.0",
            "result": "passed", "checked_on": "2026-12-05",
        }
        self.record = {"claims": [{"id": "c1", "result": {"outcome": "defect_found", "status": "open"}}],
                       "formal_checks": [self.check]}
        self.refresh_bundle()

    def tearDown(self):
        shutil.rmtree(self.tmp)

    def asset(self, name):
        return {"path": self.paths[name], "sha256": build.sha256_bytes(self.contents[name])}

    def asset_path(self, path, content):
        return {"path": path, "sha256": build.sha256_bytes(content)}

    def write_results(self, **updates):
        source_hash = build.sha256_bytes(self.contents["source"])
        result = {
            "schema": 1, "status": "passed", "toolchain": "leanprover/lean4:v4.36.0",
            "mathlib_tag": "v4.36.0", "mathlib_revision": build.FORMAL_MATHLIB_REVISION,
            "lean_version": "Lean (version 4.36.0, fixture)", "lake_version": "Lake version 5.0.0 fixture",
            "checks": [{"label": "fixture", "exit_code": 0}],
            "source_hashes": [{"path": "FirstWave/Counterexample.lean", "sha256": source_hash}],
            "pin_hashes": [{"path": path, "sha256": build.sha256_bytes(self.pin_contents[path])}
                           for path in self.pin_paths],
            "package_revisions_before": [{"name": "mathlib", "revision": build.FORMAL_MATHLIB_REVISION}],
            "package_revisions_after": [{"name": "mathlib", "revision": build.FORMAL_MATHLIB_REVISION}],
        }
        result.update(updates)
        result_path = self.static.joinpath(*PurePosixPath(self.paths["results"]).parts)
        result_path.write_text(json.dumps(result), encoding="utf-8")
        self.contents["results"] = result_path.read_bytes()
        if hasattr(self, "check"):
            for asset in self.check["reproduction"]:
                if asset["path"] == self.paths["results"]:
                    asset["sha256"] = build.sha256_bytes(self.contents["results"])
            self.refresh_bundle()

    def refresh_bundle(self, entries=None):
        if entries is None:
            entries = {
                "FirstWave/Counterexample.lean": self.contents["source"],
                "README.md": self.contents["readme"],
                "reproduce.ps1": self.contents["script"],
                "VerificationResults.json": self.contents["results"],
                **self.pin_contents,
            }
        output = io.BytesIO()
        with zipfile.ZipFile(output, "w", compression=zipfile.ZIP_STORED) as archive:
            for path, content in sorted(entries.items()):
                archive.writestr(path, content)
        self.contents["bundle"] = output.getvalue()
        bundle_path = self.static.joinpath(*PurePosixPath(self.paths["bundle"]).parts)
        bundle_path.write_bytes(self.contents["bundle"])
        if hasattr(self, "check"):
            for asset in self.check["reproduction"]:
                if asset["path"] == self.paths["bundle"]:
                    asset["sha256"] = build.sha256_bytes(self.contents["bundle"])

    def test_matching_versioned_assets_are_accepted(self):
        build.validate_formal_checks(self.record, "TA-2026-001", "1.0", self.static)

    def test_pinned_lean_core_bundle_is_accepted_without_mathlib(self):
        prefix = PurePosixPath("lean-verification/2026-12-13/CoreOnly")
        files = {
            "Campaign.lean": b"theorem witness : True := by trivial\n",
            "lakefile.lean": b"import Lake\nopen Lake DSL\npackage coreOnly where\n",
            "lake-manifest.json": b'{"name":"coreOnly","packages":[]}\n',
            "lean-toolchain": b"leanprover/lean4:v4.36.0\n",
            "README.md": b"Run the pinned Lean checks.\n",
            "reproduce.ps1": b"Write-Output 'Reproduce'\n",
        }
        digests = {name: build.sha256_bytes(content) for name, content in files.items()}
        files["VerificationResults.json"] = json.dumps({
            "toolchain": "Lean 4.36.0", "build_exit_code": 0, "strict_exit_code": 0,
            "axiom_dependencies": "none_for_all_five_lemmas", "dependencies": [],
            "file_hashes": {name: digests[name] for name in
                            ("Campaign.lean", "lakefile.lean", "lake-manifest.json", "lean-toolchain")},
        }).encode()

        def install(contents):
            assets = []
            for name, content in contents.items():
                target = self.static.joinpath(*(prefix / name).parts)
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_bytes(content)
                assets.append({"path": (prefix / name).as_posix(), "sha256": build.sha256_bytes(content)})
            archive_path = self.static.joinpath(*(prefix / "core-only.zip").parts)
            with zipfile.ZipFile(archive_path, "w") as archive:
                for name, content in sorted(contents.items()):
                    archive.writestr(name, content)
            assets.append({"path": (prefix / "core-only.zip").as_posix(),
                           "sha256": build.sha256_bytes(archive_path.read_bytes())})
            source = next(item for item in assets if item["path"].endswith("/Campaign.lean"))
            check = {**self.check, "source": source,
                     "reproduction": [item for item in assets if item != source], "mathlib": "none"}
            return {"claims": self.record["claims"], "formal_checks": [check]}

        record = install(files)
        build.validate_formal_checks(record, "TA-2026-001", "1.1", self.static)

        files["lake-manifest.json"] = b'{"name":"coreOnly","packages":[{"name":"mathlib"}]}\n'
        manifest_digest = build.sha256_bytes(files["lake-manifest.json"])
        result = json.loads(files["VerificationResults.json"])
        result["file_hashes"]["lake-manifest.json"] = manifest_digest
        files["VerificationResults.json"] = json.dumps(result).encode()
        record = install(files)
        with self.assertRaisesRegex(build.BuildError, "empty dependency manifest"):
            build.validate_formal_checks(record, "TA-2026-001", "1.1", self.static)

    def test_changed_asset_hash_is_refused(self):
        target = self.static.joinpath(*PurePosixPath(self.paths["source"]).parts)
        target.write_bytes(b"changed source bytes\n")
        with self.assertRaisesRegex(build.BuildError, "hash does not match"):
            build.validate_formal_checks(self.record, "TA-2026-001", "1.0", self.static)

    def test_missing_asset_is_refused(self):
        target = self.static.joinpath(*PurePosixPath(self.paths["source"]).parts)
        target.unlink()
        with self.assertRaisesRegex(build.BuildError, "asset is missing"):
            build.validate_formal_checks(self.record, "TA-2026-001", "1.0", self.static)

    def test_malformed_machine_results_are_refused(self):
        target = self.static.joinpath(*PurePosixPath(self.paths["results"]).parts)
        target.write_text("{not JSON", encoding="utf-8")
        self.check["reproduction"][2]["sha256"] = build.sha256_bytes(target.read_bytes())
        with self.assertRaisesRegex(build.BuildError, "not valid UTF-8 JSON"):
            build.validate_formal_checks(self.record, "TA-2026-001", "1.0", self.static)

    def test_nonzero_machine_check_is_refused(self):
        self.write_results(checks=[{"label": "fixture", "exit_code": 1}])
        self.check["reproduction"][2]["sha256"] = build.sha256_bytes(self.contents["results"])
        with self.assertRaisesRegex(build.BuildError, "every linked machine check must have exit code 0"):
            build.validate_formal_checks(self.record, "TA-2026-001", "1.0", self.static)

    def test_zip_member_hash_mismatch_is_refused(self):
        with zipfile.ZipFile(self.static.joinpath(*PurePosixPath(self.paths["bundle"]).parts)) as archive:
            entries = {item.filename: archive.read(item) for item in archive.infolist()}
        entries["README.md"] = b"different readme bytes\n"
        self.refresh_bundle(entries)
        with self.assertRaisesRegex(build.BuildError, "ZIP files and hashes must exactly match"):
            build.validate_formal_checks(self.record, "TA-2026-001", "1.0", self.static)

    def test_zip_case_alias_is_refused(self):
        with zipfile.ZipFile(self.static.joinpath(*PurePosixPath(self.paths["bundle"]).parts)) as archive:
            entries = {item.filename: archive.read(item) for item in archive.infolist()}
        entries["readme.md"] = b"case alias\n"
        self.refresh_bundle(entries)
        with self.assertRaisesRegex(build.BuildError, "duplicate or case-aliased paths"):
            build.validate_formal_checks(self.record, "TA-2026-001", "1.0", self.static)

    def test_noncanonical_asset_path_alias_is_refused(self):
        self.check["source"]["path"] = self.paths["source"].replace("FirstWave/", "FirstWave/../FirstWave/")
        with self.assertRaisesRegex(build.BuildError, "formal-check asset path is not canonical"):
            build.validate_formal_checks(self.record, "TA-2026-001", "1.0", self.static)

    def test_unsupported_extensionless_asset_is_refused(self):
        asset = self.check["reproduction"][0]
        asset["path"] = "lean-verification/2026-12-05/FirstWave/unlisted"
        with self.assertRaisesRegex(build.BuildError, "unsupported formal-check asset type"):
            build.validate_formal_checks(self.record, "TA-2026-001", "1.0", self.static)

    def test_resolved_asset_escape_is_refused(self):
        outside = self.tmp / "outside" / "Counterexample.lean"
        outside.parent.mkdir(parents=True)
        outside.write_bytes(self.contents["source"])
        target = self.static.joinpath(*PurePosixPath(self.paths["source"]).parts)
        original_resolve = Path.resolve

        def resolve(path, strict=False):
            if path == target:
                return outside
            return original_resolve(path, strict=strict)

        with mock.patch.object(Path, "resolve", resolve):
            with self.assertRaisesRegex(build.BuildError, "resolves outside the static root"):
                build.validate_formal_checks(self.record, "TA-2026-001", "1.0", self.static)

    def test_future_dated_bundle_directory_is_accepted(self):
        old = self.static / "lean-verification/2026-12-05"
        new = self.static / "lean-verification/2027-01-03"
        shutil.copytree(old, new)
        for asset in [self.check["source"], *self.check["reproduction"]]:
            asset["path"] = asset["path"].replace("lean-verification/2026-12-05/",
                                                   "lean-verification/2027-01-03/")
        build.validate_formal_checks(self.record, "TA-2026-001", "1.0", self.static)

    def test_counterexample_check_requires_open_or_confirmed_defect_claim(self):
        self.record["claims"][0]["result"] = {"outcome": "no_defect_found", "status": "negative_audit"}
        with self.assertRaisesRegex(build.BuildError, "Open or Confirmed defect claim"):
            build.validate_formal_checks(self.record, "TA-2026-001", "1.0", self.static)


@unittest.skipUnless(find_browser(), "Edge or Chrome is needed for the layout tests")
class LayoutTests(unittest.TestCase):
    """Layout of a build from generated data, which exercises every component."""
    PAGES = LAYOUT_PAGES

    @classmethod
    def project_root(cls):
        return fixtures.make_project(build, cls.tmp / "proj")

    @classmethod
    def setUpClass(cls):
        cls.tmp = Path(tempfile.mkdtemp(prefix="as_layout_"))
        build.build(None, cls.tmp / "site", pretty=True, root=cls.project_root())
        (cls.tmp / "site" / "__harness.html").write_text(
            HARNESS % (json.dumps(cls.PAGES), json.dumps(WIDTHS)), encoding="utf-8")
        cases = cls.tmp / "site/cases/index.html"
        if cases.exists():
            previous = re.sub(r' (?:data-doi|data-arxiv|name)="[^"]*"', "", cases.read_text(encoding="utf-8"))
            previous = re.sub(r'<p class="note" id="filter-empty" hidden>[^<]*</p>', "", previous)
            cases.with_name("__cached.html").write_text(previous, encoding="utf-8")
        class Quiet(http.server.SimpleHTTPRequestHandler):
            def log_message(self, *args):
                pass
        handler = functools.partial(Quiet, directory=str(cls.tmp / "site"))
        cls.server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler)
        threading.Thread(target=cls.server.serve_forever, daemon=True).start()
        url = f"http://127.0.0.1:{cls.server.server_address[1]}/__harness.html"
        profile = cls.tmp / "profile"
        # Ubuntu 24.04 CI runners block Chrome's sandbox; the page loaded is this repository's own built site.
        sandbox = ["--no-sandbox"] if os.environ.get("CI") and os.name != "nt" else []
        r = subprocess.run([find_browser(), "--headless=new", "--disable-gpu", "--no-first-run", *sandbox,
                            f"--user-data-dir={profile}", "--virtual-time-budget=60000", "--dump-dom", url],
                           capture_output=True, text=True, encoding="utf-8", timeout=300)
        m = re.search(r'<pre id="result">(.*?)</pre>', r.stdout, re.S)
        raw = m.group(1).replace("&quot;", '"').replace("&amp;", "&").replace("&lt;", "<").replace("&gt;", ">") if m else ""
        cls.results = json.loads(raw) if raw.startswith("[") else None
        cls.raw = raw or r.stdout[-2000:] + r.stderr[-2000:]
        cls.report_320_results = None
        if getattr(cls, "REPORT_320_PAGES", None):
            (cls.tmp / "site" / "__report_320_harness.html").write_text(
                HARNESS % (json.dumps(cls.REPORT_320_PAGES), json.dumps([320])), encoding="utf-8")
            report_url = f"http://127.0.0.1:{cls.server.server_address[1]}/__report_320_harness.html"
            report_profile = cls.tmp / "report_profile"
            result = subprocess.run([find_browser(), "--headless=new", "--disable-gpu", "--no-first-run", *sandbox,
                                     f"--user-data-dir={report_profile}", "--virtual-time-budget=60000", "--dump-dom", report_url],
                                    capture_output=True, text=True, encoding="utf-8", timeout=300)
            match = re.search(r'<pre id="result">(.*?)</pre>', result.stdout, re.S)
            report_raw = match.group(1).replace("&quot;", '"').replace("&amp;", "&").replace("&lt;", "<").replace("&gt;", ">") if match else ""
            cls.report_320_results = json.loads(report_raw) if report_raw.startswith("[") else None

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def test_harness_ran(self):
        self.assertIsNotNone(self.results, self.raw)
        self.assertEqual(len([r for r in self.results if "page" in r]), len(self.PAGES) * len(WIDTHS))

    def test_no_horizontal_overflow_at_phone_tablet_and_desktop_widths(self):
        self.assertIsNotNone(self.results, self.raw)
        for r in (x for x in self.results if "page" in x):
            self.assertLessEqual(r["scrollWidth"], r["width"], f"/{r['page']} at {r['width']}px: {r['wide']}")

    def test_stylesheet_and_script_load_on_nested_pages(self):
        self.assertIsNotNone(self.results, self.raw)
        for r in (x for x in self.results if "page" in x):
            self.assertTrue(r["styled"], f"/{r['page']}: stylesheet not applied")
            self.assertTrue(r["js"], f"/{r['page']}: script did not run")

    def test_case_filters_work(self):
        self.assertIsNotNone(self.results, self.raw)
        f = next(x for x in self.results if "filter" in x)
        self.assertTrue(f["formVisible"])
        # Four fixture claims have a construction defect: TEST-2000-002, -003, -017 and the schema-2 TEST-2000-020.
        self.assertEqual(f["shown"], 4)
        self.assertTrue(f["count"].startswith("4 of "))

    def test_case_search_shared_urls_and_no_script_browse(self):
        self.assertIsNotNone(self.results, self.raw)
        result = next(x for x in self.results if x.get("caseSearch"))
        identifier = "TA-2026-018" if result["production"] else "TEST-2000-002"
        expected = [f"../cases/{identifier}/#c1", f"../cases/{identifier}/#c2"]
        self.assertEqual(result["byIdentifier"][:5], [expected, expected, expected, expected, []])
        if result["production"]:
            self.assertEqual(result["byIdentifier"][5:], [expected] * 4)
        self.assertTrue(result["noResultMessage"])
        self.assertTrue(result["byWords"][0])
        self.assertEqual(result["byWords"][0], result["byWords"][1])
        self.assertEqual(result["byClaimId"], expected[1:])
        self.assertEqual(result["filtered"], expected if result["production"] else expected[:1])
        self.assertEqual(result["restored"], {"rows": result["filtered"], "q": result["doi"],
                                             "status": "confirmed", "open": True})
        self.assertGreater(result["reset"], len(expected))
        self.assertEqual(result["withoutJs"], {"hidden": True, "rows": result["reset"]})
        self.assertEqual(result["cachedRows"], expected)


class ProductionLayoutTests(LayoutTests):
    """Layout of the production build (published channel, optional pages off)."""
    PAGES = ['', 'cases/', 'cases/TA-2026-001/', 'cases/TA-2026-002/', 'cases/TA-2026-003/', 'cases/TA-2026-004/', 'cases/TA-2026-005/', 'cases/TA-2026-006/', 'cases/TA-2026-007/', 'cases/TA-2026-008/', 'cases/TA-2026-010/', 'cases/TA-2026-012/', 'cases/TA-2026-013/', 'cases/TA-2026-014/', 'cases/TA-2026-015/', 'cases/TA-2026-016/', 'cases/TA-2026-017/', 'cases/TA-2026-018/', 'cases/TA-2026-019/', 'cases/TA-2026-020/', 'cases/TA-2026-021/', 'cases/TA-2026-022/', 'cases/TA-2026-023/', 'cases/TA-2026-024/', 'cases/TA-2026-025/', 'cases/TA-2026-026/', 'cases/TA-2026-027/', 'cases/TA-2026-028/', 'methodology/', 'definitions/', 'about/', 'technical-reports/', 'technical-notes/tecp-candidate-pooling/', 'technical-notes/tecp-candidate-pooling/v1.0.html', '404.html', 'technical-notes/scop-lower-fcr-bound/', 'technical-notes/scop-lower-fcr-bound/v2.0.html', 'technical-notes/pathwise-best-response-spaces/', 'technical-notes/pathwise-best-response-spaces/v1.0.html']
    PAGES += ["benchmark/", "benchmark/reproducibility/", "request-verification/", "related-projects/", "governance/"]
    PAGES += [f"cases/TA-2026-{n}/" for n in (177, 182, 230)]
    PAGES += [f'technical-notes/{slug}/v{edition}.html' for slug, edition in (
        ('agentmixer', '1.1'), ('imperfect-synthetic-controls', '1.1'), ('paths-to-equilibrium', '1.1'),
        ('principal-strata-mediation', '1.1'), ('randomization-confidence-intervals', '1.1'),
        ('utility-heterogeneity-bne', '1.1'), ('ancova-randomization-interval', '1.1'),
        ('shi-fixed-point-theorem', '1.0'), ('exact-approaches-convex-adjustable-robust-optimization', '1.0'),
        ('stochastic-delay-transmission', '1.0'), ('fairness-accuracy-adversarial-robustness', '1.1'),
        ('real-time-trajectory-publishing', '1.0'))]
    PROJECTED_REPORTS = {
        "technical-notes/adaptive-welfare-finite-grid-regret/v1.0.html",
        "technical-notes/relu-log-angle-and-variance/v1.0.html",
        "technical-notes/panel-regression-remainder-and-coverage/v1.0.html",
        "technical-notes/pathwise-best-response-spaces/v1.1.html",
    }
    PAGES += sorted(PROJECTED_REPORTS)
    RENDITION_PAGES = set()
    for rendition in (ROOT / "content/published/scholarly_report_renditions").glob("*/*.json"):
        slug = rendition.parent.name
        route = (f"technical-notes/{slug}/" if (slug, rendition.stem) == ("tecp-candidate-pooling", "v1.0")
                 else f"technical-notes/{slug}/{rendition.stem}.html")
        RENDITION_PAGES.add(route)
    PAGES += sorted(RENDITION_PAGES.difference(PAGES))
    REPORT_320_PAGES = ["technical-notes/scop-lower-fcr-bound/v2.0.html"] + [
        f"technical-notes/{slug}/v{edition}.html" for slug, edition in (
            ('agentmixer', '1.1'), ('imperfect-synthetic-controls', '1.1'), ('paths-to-equilibrium', '1.1'),
            ('principal-strata-mediation', '1.1'), ('randomization-confidence-intervals', '1.1'),
            ('utility-heterogeneity-bne', '1.1'), ('ancova-randomization-interval', '1.1'),
            ('shi-fixed-point-theorem', '1.0'), ('exact-approaches-convex-adjustable-robust-optimization', '1.0'),
            ('stochastic-delay-transmission', '1.0'), ('fairness-accuracy-adversarial-robustness', '1.1'),
            ('real-time-trajectory-publishing', '1.0'))]

    @classmethod
    def project_root(cls):
        return ROOT

    def test_all_thirteen_fulltext_reports_fit_a_320px_viewport(self):
        self.assertIsNotNone(self.report_320_results, self.raw)
        pages = [r for r in self.report_320_results if "page" in r]
        self.assertEqual(len(pages), 13)
        for r in pages:
            self.assertLessEqual(r["scrollWidth"], r["width"], f"/{r['page']} at 320px: {r['wide']}")

    def test_report_equations_reflow_or_have_accessible_scrollers(self):
        self.assertIsNotNone(self.results, self.raw)
        checks = [r for r in self.results if "reportEquations" in r]
        self.assertTrue(checks)
        self.assertFalse([r for r in checks if r["clipped"]], checks)
        for r in checks:
            for scroller in r["scrollers"]:
                self.assertTrue(scroller["keyboard"], r)
                self.assertTrue(scroller["hinted"], r)
                self.assertTrue(scroller["startVisible"], r)
                self.assertTrue(scroller["terminalVisible"], r)
                self.assertTrue(scroller["focusVisible"], r)
                self.assertTrue(scroller["verticalScrollAvailable"], r)
                self.assertTrue(scroller["mathPlate"], r)

    def test_desktop_reports_have_native_math_and_no_equation_images(self):
        self.assertIsNotNone(self.results, self.raw)
        desktop = [r for r in self.results if r.get("reportEquations") and r.get("width") == 1360]
        principal = next((r for r in desktop if "principal-strata-mediation" in r["reportEquations"]), None)
        self.assertIsNotNone(principal, desktop)
        self.assertGreaterEqual(principal["nativeMath"], 4, principal)
        self.assertFalse([report for report in desktop if report["images"]], desktop)

    def test_case_filters_work(self):
        self.assertIsNotNone(self.results, self.raw)
        f = next(x for x in self.results if "filter" in x)
        self.assertTrue(f["formVisible"])
        self.assertFalse(f["moreOpen"], "secondary filters should start collapsed on a phone")
        self.assertEqual(f["filter"], "construction")
        self.assertEqual(f["shown"], 45)

    def test_new_track_filters_return_their_claim_counts(self):
        self.assertIsNotNone(self.results, self.raw)
        by_track = {x["trackFilter"]: x for x in self.results if "trackFilter" in x}
        self.assertEqual(by_track["matching_social_choice"]["shown"], 8)
        self.assertEqual(by_track["matching_social_choice"]["count"], "8 of 471 claims, in 4 papers")
        self.assertEqual(by_track["operations_research"]["shown"], 62)
        self.assertEqual(by_track["operations_research"]["count"], "62 of 471 claims, in 47 papers")
        self.assertEqual(by_track["theoretical_computer_science"]["shown"], 45)
        self.assertEqual(by_track["theoretical_computer_science"]["count"], "45 of 471 claims, in 35 papers")
        self.assertEqual(by_track["mathematical_analysis"]["shown"], 213)
        self.assertEqual(by_track["mathematical_analysis"]["count"], "213 of 471 claims, in 134 papers")

    def test_scholarly_abstract_and_full_text_precede_citation_panel_on_phone(self):
        self.assertIsNotNone(self.results, self.raw)
        pages = {x["reportLayout"]: x for x in self.results if "reportLayout" in x}
        expected = {"technical-notes/scop-lower-fcr-bound/v2.0.html"}
        expected.update(f"technical-notes/{slug}/v{edition}.html" for slug, edition in (
            ("agentmixer", "1.1"), ("imperfect-synthetic-controls", "1.1"), ("paths-to-equilibrium", "1.1"),
            ("principal-strata-mediation", "1.1"), ("randomization-confidence-intervals", "1.1"),
            ("utility-heterogeneity-bne", "1.1"), ("ancova-randomization-interval", "1.1"),
            ("shi-fixed-point-theorem", "1.0"), ("exact-approaches-convex-adjustable-robust-optimization", "1.0"),
            ("stochastic-delay-transmission", "1.0"), ("fairness-accuracy-adversarial-robustness", "1.1"),
            ("real-time-trajectory-publishing", "1.0")))
        self.assertEqual(set(pages), expected | self.PROJECTED_REPORTS | self.RENDITION_PAGES)
        for path, positions in pages.items():
            if positions["abstractBottom"] is not None:
                self.assertLess(positions["abstractBottom"], positions["sidebarTop"], path)
                if path in self.PROJECTED_REPORTS:
                    self.assertLess(positions["abstractTop"], 844, f"printed abstract starts below the first screen: {path}")
                else:
                    self.assertLessEqual(positions["abstractBottom"], 844, f"full abstract should fit the 390x844 target: {path}")
            self.assertLess(positions["fulltextTop"], positions["sidebarTop"], path)


class ProductionTests(unittest.TestCase):
    """The deployed configuration: published channel only, real records, no test data."""

    @classmethod
    def setUpClass(cls):
        cls.tmp = Path(tempfile.mkdtemp(prefix="as_prod_"))
        cls.site, cls.content, cls.out = build.build(None, cls.tmp / "site", pretty=True)

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tmp)

    def pages(self):
        return {p.relative_to(self.out).as_posix(): p.read_text(encoding="utf-8")
                for p in self.out.rglob("*") if p.is_file() and p.suffix in {".html", ".xml", ".txt", ".json"}}

    def test_builds_from_the_published_channel_only(self):
        self.assertEqual(self.content.channel, "published")
        self.assertEqual(set(self.content.records),
                         {f"TA-2026-{i:03}" for i in range(1, 326) if i not in {135, 152}})
        for rid in self.content.records:
            self.assertTrue((self.out / f"data/records/{rid}/v1.0.json").exists())

    def test_optional_lean_checks_are_separate_and_hash_bound(self):
        ids = ["TA-2026-020", "TA-2026-022", "TA-2026-023", "TA-2026-027", "TA-2026-032", "TA-2026-033"]
        for rid in ids:
            versions = self.content.records[rid]
            old = next(item for item in versions if item["version"] == "1.0")
            frozen_v11 = next(item for item in versions if item["version"] == "1.1")
            self.assertEqual(frozen_v11["claims"], old["claims"], rid)
            self.assertEqual(frozen_v11.get("author_position"), old.get("author_position"), rid)
            self.assertEqual(frozen_v11["status"], old["status"], rid)
            self.assertEqual(frozen_v11["evidence"], old["evidence"], rid)
            self.assertTrue(frozen_v11["formal_checks"], rid)
            self.assertNotIn("formal_checks", frozen_v11["claims"][0], rid)
            frozen_json = json.loads((self.out / "data" / "records" / rid / "v1.1.json").read_text(encoding="utf-8"))
            self.assertEqual(frozen_json, frozen_v11, rid)
            page = (self.out / "cases" / rid / "v1.1" / "index.html").read_text(encoding="utf-8")
            self.assertIn("Machine-checked Lean formalization (optional)", page, rid)
            self.assertIn("Confirmation requires separately recorded human mathematical verification.", page, rid)
            self.assertIn("Source-to-Lean fidelity", page, rid)
            self.assertIn("Lean check passed on 2026-12-05", page, rid)
            self.assertIn("the separate AI review of the translation from the published mathematics", page, rid)
            self.assertIn("Build results and axiom output", page, rid)
        ta032_v11 = next(item for item in self.content.records["TA-2026-032"] if item["version"] == "1.1")
        ta032_checks = ta032_v11["formal_checks"]
        self.assertEqual([item["claim_id"] for item in ta032_checks], ["c1", None])
        self.assertTrue(all(item["claim_id"] != "c2" for item in ta032_checks))
        ta032_page = (self.out / "cases/TA-2026-032/v1.1/index.html").read_text(encoding="utf-8")
        self.assertIn("The induced topology uses all positive q; its q=1 balls force every nonempty open set to be the whole space, so it is not Hausdorff.", ta032_page)
        self.assertIn("For arbitrary real-valued P, the family of sets U satisfying", ta032_page)
        self.assertNotIn("In the checked witness, the q=1 balls are all X", ta032_page)
        self.assertIn('href="#c1">case claim c1</a>', ta032_page)
        ta033_v11 = next(item for item in self.content.records["TA-2026-033"] if item["version"] == "1.1")
        ta033_checks = ta033_v11["formal_checks"]
        self.assertEqual([item["role"] for item in ta033_checks], ["counterexample", "supplementary_theorem"])
        self.assertIsNone(ta033_checks[1]["claim_id"])

    def test_navigation_links_cases_reports_and_methods(self):
        nav = re.search(r'<nav class="nav"[^>]*>(.*?)</nav>', (self.out / "index.html").read_text(encoding="utf-8")).group(1)
        self.assertEqual(re.findall(r">([^<]+)</a>", nav), ["Records", "Technical reports", "Methodology", "About"])
        home = (self.out / "index.html").read_text(encoding="utf-8")
        self.assertLess(home.index("Recent case records"), home.index("Reproducible mathematical results"))
        self.assertNotIn('class="benchmark-metrics"', home)
        self.assertIn('class="action-link primary-action" href="cases/">Explore verification records', home)
        for link in ("request-verification/", "related-projects/", "governance/", "benchmark/"):
            self.assertIn(f'href="{link}"', home)
        reports = (self.out / "technical-reports/index.html").read_text(encoding="utf-8")
        self.assertIn('href="../benchmark/">Formal verification results', reports)
        self.assertNotIn("Earlier report editions", reports)
        self.assertNotIn('href="#earlier-editions"', reports)

    def test_case_developments_and_archive_anchors_remain_reachable(self):
        for case in ("TA-2026-120", "TA-2026-005"):
            page = (self.out / "cases" / case / "index.html").read_text(encoding="utf-8")
            for anchor in ("history", "versions", "ai-use", "corrections", "verification"):
                self.assertIn(f'id="{anchor}"', page)
            self.assertNotIn('<details class="after" id="history">', page)
            self.assertIn('id="version-1.0"', page)
            self.assertIn('id="cite-text"', page)
        report_index = (self.out / "technical-reports/index.html").read_text(encoding="utf-8")
        self.assertIn('id="earlier-editions"', report_index)
        self.assertNotIn("Earlier report editions", report_index)

    def test_catalogue_lists_only_latest_report_and_history_is_per_family(self):
        from urllib.parse import urljoin
        base = self.site.cfg["base_url"]
        index = (self.out / "technical-reports/index.html").read_text(encoding="utf-8")
        links = re.findall(r'<a class="report-index-title" href="([^"]+)">', index)
        actual = [urljoin(base + "technical-reports/", link) for link in links]
        expected = [base + editions[-1]["catalogue_target"] for editions in self.site.reports.values()]
        self.assertCountEqual(actual, expected)
        self.assertEqual(len(actual), len(set(actual)))
        self.assertNotIn("Earlier report editions", index)
        self.assertNotIn('id="report-versions"', index)
        for editions in self.site.reports.values():
            latest = editions[-1]
            current = (self.out / latest["page"]).read_text(encoding="utf-8")
            known = {e["note"]["path"] for e in editions}
            legacy = {n["path"] for case in {e["case_id"] for e in editions}
                      for rec in self.site.c.records[case] for n in rec.get("technical_notes", [])
                      if n["path"] not in known and n["path"].rsplit("/", 1)[0]+"/" == latest["directory"]
                      and build.vkey(n["version"]) < build.vkey(latest["note"]["version"])}
            if len(editions) == 1 and not legacy:
                self.assertNotIn('id="report-versions"', current)
                continue
            self.assertIn('href="#report-versions"', current)
            history = current.split('id="report-versions"', 1)[1].split('</section>', 1)[0]
            linked = [urljoin(base + latest["catalogue_target"], h) for h in re.findall(r'href="([^"]+)"', history)]
            for path in known | legacy:
                self.assertIn(base + path, linked, path)
            for old in editions[:-1]:
                self.assertNotIn(base + old["catalogue_target"], actual)
                self.assertIn(base + old["catalogue_target"], linked)
                self.assertTrue((self.out / old["page"]).is_file())

    def test_project_record_citations_use_collective_not_owner(self):
        about = (self.out / "about/index.html").read_text(encoding="utf-8")
        self.assertIn("Cite the project as: As Stated.", about)
        self.assertIn("Sergey Alexeev, Founder &amp; Research Director", about)
        for path in ["cases/TA-2026-120/index.html", "cases/TA-2026-120/v1.0/index.html"]:
            page = (self.out / path).read_text(encoding="utf-8")
            self.assertIn('id="cite-text">As Stated (2026). Case record TA-2026-120', page)
            self.assertIn('id="cite-c1">As Stated (2026). Case record TA-2026-120', page)
            self.assertIn('author = {{As Stated}}', page)
            self.assertNotIn('author = {Sergey Alexeev}', page)
        report = (self.out / "technical-notes/acga-optimality-certificate/v1.0.html").read_text(encoding="utf-8")
        self.assertIn('name="citation_author" content="As Stated"', report)

    def test_governance_people_and_independence(self):
        page = (self.out / "governance/index.html").read_text(encoding="utf-8")
        about = (self.out / "about/index.html").read_text(encoding="utf-8")
        self.assertIn('<h1>Governance &amp; People</h1>', page)
        self.assertIn('href="../governance/" aria-current="page">Governance &amp; People</a>', page)
        self.assertIn('class="governance-link" href="../governance/"', about)
        self.assertIn("Founder &amp; Research Director", about)
        mission = page.split('<div class="gov-mission gov-node">', 1)[1].split("</div>", 1)[0]
        self.assertIn("<strong>As Stated</strong>", mission)
        self.assertIn("Independent mathematical verification across science", mission)
        self.assertNotIn("Sergey Alexeev", mission)
        self.assertEqual(page.count('class="gov-node gov-advice"'), 3)
        self.assertIn('<strong>Research Director</strong><span><a href="https://www.alexeev.pw/">Sergey Alexeev</a></span>', page)
        self.assertNotIn("Founder &amp; Research Director", page)
        self.assertIn("To be established", page)
        self.assertIn('class="gov-node gov-proposed">Textbook verification<span>Proposed</span>', page)
        self.assertIn('class="governance-diagram"', page)
        self.assertIn('class="gov-branch"', page)
        self.assertEqual(page.count('class="gov-node">'), 5)
        self.assertIn('Research collaboration: two places available', page)
        self.assertIn('Up to two eligible academic collaborators can receive complimentary ChatGPT Plus access', page)
        self.assertIn('for the remaining award period.', page)
        self.assertIn('https://help.openai.com/en/articles/20001406-chatgpt-for-academic-researchers', page)
        self.assertIn('<details class="gov-policy">', page)
        self.assertIn("do not independently adjudicate their own work", page)
        self.assertIn(f'href="{build.GOVERNANCE_CONTACT_HREF}">Get in touch</a>', page)
        self.assertIn('href="../methodology/"', page)
        self.assertNotIn("ADVISER_RECRUITMENT", page)

    def test_about_vision_and_theoretical_focus(self):
        about = (self.out / "about/index.html").read_text(encoding="utf-8")
        home = (self.out / "index.html").read_text(encoding="utf-8")
        vision = about.split('<section id="vision">', 1)[1].split("</section>", 1)[0]
        focus = about.split('<section id="positioning">', 1)[1].split("</section>", 1)[0]
        self.assertIn('href="#vision">Vision</a>', about)
        self.assertIn("As Stated extends the credibility revolution", vision)
        self.assertIn("credibility revolution in empirical economics", vision)
        self.assertIn('class="vision-map"', vision)
        self.assertEqual(vision.count('<li class="vision-node">'), 3)
        for title in ("Scientific integrity", "Formal foundations", "Scientific transparency",
                      "AI-assisted verification at scale"):
            self.assertIn(f"<strong>{title}</strong>", vision)
        self.assertLess(about.index('id="purpose"'), about.index('id="vision"'))
        self.assertLess(about.index('id="vision"'), about.index('id="positioning"'))
        self.assertIn('href="about/#positioning"', home)
        self.assertIn("Mathematical claims are often independently checkable", focus)
        self.assertIn("still needs to match the original claim", focus)
        self.assertIn('<section id="sister-project">', about)
        self.assertIn('href="https://at-face-value.github.io/"', about)
        self.assertIn("our sister initiative", about)

    def test_related_projects_directory_and_navigation(self):
        home = (self.out / "index.html").read_text(encoding="utf-8")
        method = (self.out / "methodology/index.html").read_text(encoding="utf-8")
        directory = (self.out / "related-projects/index.html").read_text(encoding="utf-8")
        hero = home.split('<section class="hero">', 1)[1].split("</section>", 1)[0]
        self.assertNotIn('href="related-projects/"', hero)
        self.assertIn('href="related-projects/">Related projects</a>', home)
        self.assertIn('href="../definitions/">Definitions and metrics</a>', method)
        self.assertIn('<h1>Related projects</h1>', directory)
        self.assertIn('href="../related-projects/" aria-current="page">Related projects</a>', directory)
        self.assertIn("independent initiatives", directory)
        for url in ("https://github.com/jiaqima/blueprint",
                    "https://github.com/djachoc/hansen-books-lean",
                    "https://statlean.github.io/website/",
                    "https://github.com/Jiyuan-Tan/CausalSmith",
                    "https://palomar-registry.org/",
                    "https://qed.bot/",
                    "https://www.refine.ink/",
                    "https://at-face-value.github.io/",
                    "https://metascienceobservatory.org/"):
            self.assertEqual(directory.count(f'href="{url}"'), 1, url)
        self.assertIn('<section id="sister-initiative">', directory)
        self.assertIn("The Metascience Observatory", directory)
        self.assertIn('href="../about/#positioning"', directory)
        self.assertIn("2021 public drafts", directory)
        self.assertIn("Jacho-Ch\u00e1vez", html_module.unescape(directory))
        self.assertNotIn("\ufffd", directory)
        self.assertNotIn(" ? ", directory)

    def test_benchmark_public_scope_and_no_controlled_results(self):
        home = (self.out / "index.html").read_text(encoding="utf-8")
        page = (self.out / "benchmark/index.html").read_text(encoding="utf-8")
        self.assertIn('href="benchmark/"', home)
        self.assertIn("Reproducible mathematical results", home)
        self.assertNotIn("The controlled evaluation has not yet run", home)
        self.assertEqual(page.count('class="benchmark-scope"'), 56)
        decoded = html_module.unescape(page)
        self.assertIn("Verification results", decoded)
        self.assertIn("Mathematical evidence", decoded)
        self.assertIn("Published claim records", page)
        self.assertIn("Confirmed findings", page)
        self.assertEqual(page.count('href="../benchmark/reproducibility/"'), 1)
        self.assertNotIn('static/lean-verification/', page)
        self.assertIn("Public reproduction bundles", page)
        self.assertIn("q = 1/4 and \u03b5 = log(3), the estimator X = 4Y \u2212 1 takes values \u22121 and 3", decoded)
        self.assertNotIn(" ? ", decoded)
        self.assertNotIn("\ufffd", decoded)
        for rid, version in build.BENCHMARK_RELEASES:
            self.assertIn(f'../cases/{rid}/v{version}/#formal-checks', page)
        self.assertIn("Restricted positive specialization", page)
        self.assertIn("independent human fidelity review is not established", page)
        self.assertNotIn("Controlled evaluation", page)
        self.assertNotIn("false-alarm-precision.svg", page)
        self.assertIn("The collection comprises selected claims", page)
        self.assertNotIn("TA-2026-028", page)
        for forbidden in ("W-0063", "claims.csv", "source_manifest.json", "73 registered", "492 registry"):
            self.assertNotIn(forbidden, page)
        assets = self.out / "static/benchmark"
        self.assertEqual({p.name for p in assets.iterdir()},
                         {"one-bit-counterexample.svg", "false-alarm-precision.svg"})
        for asset in assets.glob("*.svg"):
            raw = asset.read_text(encoding="utf-8")
            self.assertNotRegex(raw, r'W-\d{4}|<script|<foreignObject|(?:href|src)="https?://')
            self.assertIn("As Stated benchmark v0.1", raw)

    def test_reproduction_archive_lists_every_public_bundle_once(self):
        page = (self.out / "benchmark/reproducibility/index.html").read_text(encoding="utf-8")
        expected = {a["path"] for versions in self.content.records.values() for rec in versions
                    for check in rec.get("formal_checks", []) for a in check["reproduction"]
                    if a["path"].endswith((".zip", "/README.md", "/VerificationResults.json"))}
        zips = {p for p in expected if p.endswith(".zip")}
        self.assertEqual(page.count('class="reproduction-bundle"'), len(zips))
        self.assertEqual(set(re.findall(r'href="([.]{2}/[.]{2}/static/lean-verification/[^"]+)"', page)),
                         {"../../static/" + p for p in expected})
        for p in expected:
            self.assertEqual(page.count(f'href="../../static/{p}"'), 1, p)
            self.assertTrue((self.out / "static" / p).is_file(), p)
        self.assertIn('href="../../benchmark/"', page)
        self.assertIn("12/12 commands passed", page)
        self.assertIn("Historical evidence remains available", page)
        self.assertIn('href="../../cases/TA-2026-055/v1.2/#formal-checks"', page)
        self.assertIn("<details>", page)

    def test_reproduction_archive_accepts_new_bundle_without_benchmark_edits(self):
        # Exercise the index using released record shapes, including an unchanged later version
        # and a future bundle not present in the pinned benchmark selection.
        site = mock.Mock()
        rec = copy.deepcopy(self.content.records["TA-2026-055"][-1])
        check = rec["formal_checks"][0]
        future = copy.deepcopy(rec)
        future["public_id"] = "TA-2099-001"
        future["version"] = "1.0"
        new_check = future["formal_checks"][0]
        new_check["checked_on"] = "2099-01-01"
        for asset in [new_check["source"], *new_check["reproduction"]]:
            asset["path"] = asset["path"].replace("2026-12-08", "2099-01-01")
        earlier = copy.deepcopy(rec)
        earlier["version"] = "1.1"
        site.c.records = {rec["public_id"]: [earlier, rec], future["public_id"]: [future]}
        bundles = build.reproduction_bundles(site)
        self.assertEqual(len(bundles), 2)
        self.assertEqual(bundles[0]["date"], "2099-01-01")
        self.assertEqual(bundles[0]["checks"], [(future, new_check)])
        self.assertEqual(bundles[1]["checks"], [(rec, check)])
        # Historical-only bundles stay indexed even if a newer revision has no formal panel.
        later = copy.deepcopy(rec)
        later["version"] = "2.0"
        later.pop("formal_checks")
        site.c.records[rec["public_id"]].append(later)
        self.assertEqual(build.reproduction_bundles(site)[1]["checks"], [(rec, check)])

    def test_request_verification_and_versioned_badge(self):
        home = (self.out / "index.html").read_text(encoding="utf-8")
        page = (self.out / "request-verification/index.html").read_text(encoding="utf-8")
        self.assertIn('href="request-verification/"', home)
        self.assertIn('href="../about/#contact"', page)
        decoded = html_module.unescape(page)
        self.assertIn("\u22a2 As Stated verification record", decoded)
        self.assertIn("Theorem 3.11 \u00b7 ball-open sets form a topology", decoded)
        self.assertIn("Cite the verification record", decoded)
        self.assertNotIn(" ? ", decoded)
        self.assertNotIn("\ufffd", decoded)
        self.assertIn('href="../cases/TA-2026-032/v1.1/#formal-checks"', page)
        for phrase in ("Example from the independent audit programme", "DOI 10.1186/s13660-025-03374-8",
                       "Lean-checked supplementary topology theorem", "record v1.1",
                       "We consider requests individually", "same",
                       "Author-requested badges have yet to be issued"):
            self.assertIn(phrase, page)
        self.assertNotIn("<form", page)
        self.assertNotIn("mailto:", page)

    def test_statistics_and_updates_are_not_built_or_linked(self):
        for path in ["statistics/index.html", "updates/index.html", "feed.xml"]:
            self.assertFalse((self.out / path).exists(), path)
        for name, text in self.pages().items():
            local_hrefs = re.findall(r'href="((?:\.\.?/|/)[^"]+)"', text)
            for href in local_hrefs:
                self.assertNotRegex(href, r'(^|/)(statistics|updates)/|feed\.xml', name)

    def test_no_generated_test_data_in_production(self):
        items = fixtures.records()
        names = {a for r in items for a in r["work"]["authors"]} | {r["work"]["title"] for r in items}
        for name, text in self.pages().items():
            self.assertNotRegex(text, r"TEST-2000", name)
            for n in names:
                self.assertNotIn(n, text, name)

    def test_no_retired_or_superseded_wording_in_any_output_file(self):
        for path in sorted(p for p in self.out.rglob("*") if p.is_file() and p.suffix in {".html", ".css", ".js", ".json", ".xml", ".txt"}):
            self.assertNotRegex(path.read_text(encoding="utf-8"), BANNED_OUTPUT, str(path))

    def test_public_tree_holds_only_production_code_and_real_data(self):
        self.assertEqual(sorted(p.name for p in (ROOT / "content").iterdir() if p.is_dir()), ["published"])
        for rid in self.content.records:
            self.assertRegex(rid, r"^TA-\d{4}-\d{3}$")
        ignored = {".git", "_site", "dist", "__pycache__"}
        # The public tree is every tracked file (even if ignored) and every
        # nonignored addition. Local-only research tools are excluded by Git.
        if (ROOT / ".git").exists():
            files = subprocess.check_output(
                ["git", "ls-files", "-z", "--cached", "--others", "--exclude-standard"],
                cwd=ROOT).decode("utf-8").split("\0")
            candidates = [ROOT / name for name in files if name]
        else:
            candidates = ROOT.rglob("*")
        for path in candidates:
            if path.is_file() and not ignored & set(path.relative_to(ROOT).parts):
                self.assertNotRegex(path.read_text(encoding="utf-8", errors="replace"), BANNED_TREE, str(path))

    def test_public_operator_docs_do_not_expose_local_paths_or_sync_names(self):
        for path in (ROOT / "README.md", ROOT / "content" / "published" / "README.txt"):
            text = path.read_text(encoding="utf-8")
            for pattern in build.LEAK_PATTERNS:
                self.assertNotRegex(text, pattern, str(path))
            self.assertNotRegex(text, r"[\w.+-]+@[\w-]+\.[\w.]+", str(path))

    def test_cases_page_contains_the_real_records(self):
        cases = (self.out / "cases/index.html").read_text(encoding="utf-8")
        home = (self.out / "index.html").read_text(encoding="utf-8")
        records = [
            ("TA-2026-001", "Stability and strategy-proofness for matching with constraints", "Kamada"),
            ("TA-2026-002", "Safe implementation", "Gavan"),
            ("TA-2026-003", "A Qualitative Theory of Large Games with Strategic Complementarities", "Balbus"),
            ("TA-2026-004", "Non-emptiness of the alpha-core: sufficient and necessary conditions", "Basile"),
            ("TA-2026-005", "Symbiotic Positioning, Navigation, and Timing via Game Theory and Reinforcement Learning", "Siraj"),
            ("TA-2026-006", "Axiomatizations of the proportional division value", "Zou"),
            ("TA-2026-007", "Nonbossy mechanisms: Mechanism design robust to secondary goals", "Paes Leme"),
            ("TA-2026-008", "Peer Prediction for Learning Agents", "Feng"),
            ("TA-2026-009", "Achieving Equilibrium Under Utility Heterogeneity", "Zhuhui Li"),
            ("TA-2026-010", "AgentMixer: Multi-Agent Correlated Policy Factorization", "Zhiyuan Li"),
            ("TA-2026-011", "Imperfect Synthetic Controls", "Powell"),
            ("TA-2026-012", "Randomization-based confidence intervals for cluster randomized trials", "Rabideau"),
            ("TA-2026-013", "Identification and multiply robust estimation in causal mediation analysis across principal strata", "Cheng"),
            ("TA-2026-014", "Paths to Equilibrium in Games", "Yongacoglu"),
            ("TA-2026-015", "On exact randomization-based covariate-adjusted confidence intervals", "Fiksel"),
            ("TA-2026-016", "Selective conformal inference with false coverage-statement rate control", "Bao"),
            ("TA-2026-017", "Decision Space Decomposition for Multiobjective Optimization", "Soriano"),
            ("TA-2026-018", "Breaking Barriers: Combinatorial Algorithms for Non-Monotone Submodular Maximization with Sublinear Adaptivity and 1/e Approximation", "Kuhnle"),
        ]
        for rid, title, author in records:
            self.assertIn(rid, cases)
            self.assertIn(title, cases)
            self.assertIn(author, cases)
        # The home page shows the four most recently released/updated case records.
        latest_four = sorted(self.content.latest_all(), key=lambda r: r["released"], reverse=True)[:4]
        home_case_ids = re.findall(r'class="ix-title" href="cases/(TA-\d{4}-\d{3})/', home)
        self.assertEqual(home_case_ids, [rec["public_id"] for rec in latest_four])
        self.assertNotIn("No case records have been released yet.", cases)

    def test_scholarly_report_pilot_matches_immutable_pdf(self):
        report_url = "technical-notes/tecp-candidate-pooling/"
        page = (self.out / "technical-notes/tecp-candidate-pooling/index.html").read_text(encoding="utf-8")
        pdf = "technical-notes/tecp-candidate-pooling/v1.0.pdf"
        tags = dict(re.findall(r'<meta name="(citation_[^"]+)" content="([^"]+)">', page))
        key = ("tecp-candidate-pooling", "1.0")
        if key in self.content.scholarly_report_renditions:
            base = "https://as-stated.github.io/"
            self.assertEqual(tags["citation_pdf_url"], base + pdf)
            self.assertIn(f'<link rel="canonical" href="{base}{report_url}">', page)
            self.assertIn("<h2>As Stated scope summary</h2>", page)
            self.assertIn("<h2>Full text</h2>", page)
            self.assertEqual(page.count('<ol class="report-references">'), 1)
            self.assertIn("technical-notes/tecp-candidate-pooling/index.html", self.site.indexable_pages)
            self.assertNotIn(pdf, self.site.sitemap_paths)
            alias = (self.out / "technical-notes/tecp-candidate-pooling/v1.0.html").read_text(encoding="utf-8")
            self.assertIn('name="robots" content="noindex,follow"', alias)
            self.assertIn("Read the report at its canonical address", alias)
            self.assertNotIn('name="citation_title"', alias)
            self.assertEqual(build.sha256_bytes((self.out / pdf).read_bytes()),
                             "fd5a720c7fa01b1c20470ca40c0d7633db2d5b5252b7c37688d132138ca6fbc6")
            return
        self.assertEqual(tags, {})
        self.assertIn('name="robots" content="noindex,follow"', page)
        self.assertIn(pdf, page)
        self.assertNotIn(" ? ", page)
        self.assertNotIn(" ? ", (self.out / "technical-reports/index.html").read_text(encoding="utf-8"))
        self.assertIn("Technical report PDF", page)
        sitemap = (self.out / "sitemap.xml").read_text(encoding="utf-8")
        self.assertIn("https://as-stated.github.io/" + pdf, sitemap)
        self.assertNotIn("https://as-stated.github.io/" + report_url + "</loc>", sitemap)
        alias = (self.out / "technical-notes/tecp-candidate-pooling/v1.0.html").read_text(encoding="utf-8")
        self.assertIn('name="robots" content="noindex,follow"', alias)
        self.assertEqual(dict(re.findall(r'<meta name="(citation_[^"]+)" content="([^"]+)"', alias)), {})
        self.assertIn("Read the report PDF", alias)
        self.assertNotIn("https://as-stated.github.io/technical-notes/tecp-candidate-pooling/v1.0.html</loc>", sitemap)
        robots = (self.out / "robots.txt").read_text(encoding="utf-8").splitlines()
        self.assertIn("Disallow: /technical-notes/", robots)
        self.assertIn("Allow: /technical-notes/tecp-candidate-pooling/$", robots)
        self.assertIn("Allow: /technical-notes/tecp-candidate-pooling/v1.0.html$", robots)
        # Indexable Scholar routes remain explicitly crawlable under the broad
        # technical-notes disallow.
        self.assertIn("Allow: /technical-notes/shi-fixed-point-theorem/v1.0.html", robots)
        self.assertIn("Allow: /technical-notes/shi-fixed-point-theorem/v1.0.pdf", robots)
        case = (self.out / "cases/TA-2026-024/index.html").read_text(encoding="utf-8")
        self.assertIn("Cite technical report", case)
        self.assertNotIn('name="citation_title"', case)
        self.assertEqual(case.count("Read technical note (PDF)"), 1)
        self.assertIn("Question-level coverage and candidate pooling in TECP",
                      (self.out / "technical-reports/index.html").read_text(encoding="utf-8"))
        reports = (self.out / "technical-reports/index.html").read_text(encoding="utf-8")
        self.assertIn("technical-notes/tecp-candidate-pooling/v1.0.pdf", reports)
        self.assertIn("Cite this technical report", page)
        self.assertIn("As Stated scope summary", page)
        tecp_report = self.content.scholarly_reports["tecp-candidate-pooling"][0]
        self.assertIn(tecp_report["abstract"], page)
        latest_case = self.content.records["TA-2026-024"][-1]
        self.assertIn("Confirmed", page)
        self.assertIn(latest_case["claims"][0]["result"]["summary"], page)
        self.assertIn(f"cases/TA-2026-024/v{latest_case['version']}/", page)
        case = (self.out / "cases/TA-2026-024/index.html").read_text(encoding="utf-8")
        self.assertRegex(case, r'href="[^"]*technical-notes/tecp-candidate-pooling/"[^>]*>Cite technical report</a>')
        self.assertIn("technical-notes/tecp-candidate-pooling/v1.0.pdf",
                      (self.out / "technical-reports/index.html").read_text(encoding="utf-8"))
        self.assertEqual(build.sha256_bytes((self.out / pdf).read_bytes()),
                         "fd5a720c7fa01b1c20470ca40c0d7633db2d5b5252b7c37688d132138ca6fbc6")

    def test_tecp_report_family_title_links_to_catalogue_and_pdf_action_to_pdf(self):
        reports = (self.out / "technical-reports/index.html").read_text(encoding="utf-8")
        item = re.search(
            r'<li class="report-index-item"><div><a class="report-index-title" href="([^"]+)">'
            r'Question-level coverage and candidate pooling in TECP</a>.*?'
            r'<a class="report-index-pdf" href="([^"]+)">PDF',
            reports, re.S)
        self.assertIsNotNone(item)
        self.assertEqual(item.group(1), "../technical-notes/tecp-candidate-pooling/")
        self.assertEqual(item.group(2), "../technical-notes/tecp-candidate-pooling/v1.0.pdf")

    def test_citation_links_open_html_and_pdf_links_keep_pdf_for_all_reports(self):
        from urllib.parse import urljoin
        base = self.site.cfg["base_url"]
        sitemap = (self.out / "sitemap.xml").read_text(encoding="utf-8")
        robots = (self.out / "robots.txt").read_text(encoding="utf-8")
        index = (self.out / "technical-reports/index.html").read_text(encoding="utf-8")
        for report_id, editions in self.site.reports.items():
            report = editions[-1]
            case = (self.out / "cases" / report["case_id"] / "index.html").read_text(encoding="utf-8")
            pdf = report["note"]["path"]
            expected = base + report["catalogue_target"]
            edition_html = self.out / report["page"]
            self.assertTrue(edition_html.is_file(), report_id)
            landing = edition_html.read_text(encoding="utf-8")
            self.assertIn('id="cite-report"', landing, report_id)
            self.assertIn('id="bibtex-report"', landing, report_id)
            links = re.findall(r'<a\b[^>]*href="([^"]+)"[^>]*>Cite technical report</a>', case)
            # A corrected latest case can omit a historical report's note.
            if any(n["path"] == pdf for n in self.content.latest(report["case_id"]).get("technical_notes", [])):
                self.assertIn(expected, [urljoin(base + "cases/" + report["case_id"] + "/", h) for h in links], report_id)
                self.assertTrue(all(not h.endswith(".pdf") for h in links), report_id)
            items = re.findall(r'<a class="report-index-title" href="([^"]+)">', index)
            self.assertIn(expected, [urljoin(base + "technical-reports/", h) for h in items], report_id)
            self.assertIn("Allow: /" + pdf, robots, report_id)
            if report["report_route"] == "direct_pdf":
                self.assertIn("<loc>" + base + pdf + "</loc>", sitemap, report_id)
                self.assertIn('name="robots" content="noindex,follow"', landing, report_id)
                self.assertNotIn('name="citation_title"', landing, report_id)
            elif report["report_route"] == "html":
                self.assertIn('name="citation_pdf_url" content="' + base + pdf + '"', landing, report_id)
                self.assertIn("<loc>" + expected + "</loc>", sitemap, report_id)

    def test_report_source_projection_preserves_each_edition_and_complete_references(self):
        projected = json.loads((ROOT / "report_source_text.json").read_bytes())
        sitemap = (self.out / "sitemap.xml").read_text(encoding="utf-8")
        robots = (self.out / "robots.txt").read_text(encoding="utf-8")
        base = self.site.cfg["base_url"]
        seen = set()
        for report_id, editions in self.site.reports.items():
            for report in editions:
                key = f"{report_id}/v{report['edition']}"
                if key not in projected:
                    continue
                seen.add(key)
                source = projected[key]
                pdf = report["note"]["path"]
                landing = (self.out / report["page"]).read_text(encoding="utf-8")
                self.assertEqual(report["report_route"], "html", key)
                self.assertIn(f'<link rel="canonical" href="{base}{report["catalogue_target"]}">', landing, key)
                self.assertIn(f'name="citation_pdf_url" content="{base}{pdf}"', landing, key)
                listed = f'<loc>{base}{report["catalogue_target"]}</loc>'
                if report["superseded"]:
                    self.assertNotIn(listed, sitemap, key)
                    self.assertNotIn(f"Allow: /{pdf}", robots, key)
                    self.assertIn('name="robots" content="noindex,follow"', landing, key)
                    self.assertIn("Superseded report edition.", landing, key)
                    self.assertIn("Read the current report edition", landing, key)
                else:
                    self.assertIn(listed, sitemap, key)
                    self.assertIn(f"Allow: /{pdf}", robots, key)
                self.assertIn('<h2>Abstract</h2>', landing, key)
                self.assertIn(f'cases/{report["case_id"]}/v{report["case_version"]}/', landing, key)
                self.assertIn("View current case record", landing, key)
                self.assertEqual(build.sha256_bytes((self.out / pdf).read_bytes()), source["pdf_sha256"], key)
                start = landing.index('<ol class="report-references">')
                end = landing.index("</ol>", start)
                self.assertEqual(landing[start:end].count("<li>"), len(source["references"]), key)
                for reference in source["references"]:
                    self.assertIn(html_module.escape(reference), landing[start:end], key)
        self.assertEqual(seen, set(projected))
        self.assertGreater(len(seen), 200)

        kasy = (self.out / "technical-notes/adaptive-welfare-finite-grid-regret/v1.0.html").read_text(encoding="utf-8")
        self.assertIn("cases/TA-2026-177/v1.0/#c1", kasy)
        self.assertIn("cases/TA-2026-177/#c1", kasy)
        self.assertIn("The finite-sample inequality in Theorem 2", kasy)
        relu = (self.out / "technical-notes/relu-log-angle-and-variance/v1.0.html").read_text(encoding="utf-8")
        self.assertIn("<msubsup>", relu)
        self.assertIn(r"O(n_\ell^{-2})", relu)
        self.assertNotIn("cases/TA-2026-182/v1.0/#c1", relu)
        self.assertIn("cases/TA-2026-182/v1.0/", relu)
        tree = (self.out / "technical-notes/tree-q4-polynomial-counts/v1.0.html").read_text(encoding="utf-8")
        self.assertIn("cases/TA-2026-226/v1.0/#c2", tree)
        self.assertIn("cases/TA-2026-226/#c2", tree)

    def test_report_source_projection_rejects_a_different_pdf_hash(self):
        approved = json.loads((ROOT / "report_source_text.json").read_bytes())
        approved["adaptive-welfare-finite-grid-regret/v1.0"]["pdf_sha256"] = "0" * 64
        real_read = Path.read_text

        def read_edited(path, *args, **kwargs):
            if path == ROOT / "report_source_text.json":
                return json.dumps(approved)
            return real_read(path, *args, **kwargs)

        site = build.Site(self.content, self.site.cfg, pretty=True)
        with mock.patch.object(Path, "read_text", read_edited):
            with self.assertRaisesRegex(build.BuildError, "does not bind the released edition"):
                build.collect_scholarly_reports(site)

    def test_scop_without_verified_additive_rendition_is_catalog_only(self):
        content = copy.deepcopy(self.content)
        content.scholarly_report_renditions.pop(("scop-lower-fcr-bound", "2.0"), None)
        site = build.Site(content, self.site.cfg, pretty=True)
        build.collect_scholarly_reports(site)
        build.render_scholarly_reports(site)
        path = "technical-notes/scop-lower-fcr-bound/v2.0.html"
        page = site.pages[path]
        self.assertIn('name="robots" content="noindex,follow"', page)
        self.assertNotIn('name="citation_title"', page)
        self.assertNotIn('<link rel="canonical"', page)
        self.assertIn("technical-notes/scop-lower-fcr-bound/v2.0.pdf", page)
        self.assertNotIn("technical-notes/scop-lower-fcr-bound/v2.0.pdf", site.sitemap_paths)
        self.assertNotIn(path, site.sitemap_paths)

    def test_scop_v3_schema_two_correction_uses_inline_fulltext_without_sidecar(self):
        content = copy.deepcopy(self.content)
        report_id = "scop-lower-fcr-bound"
        prior = content.scholarly_reports[report_id][-1]
        case_id = prior["case_id"]
        latest = copy.deepcopy(content.records[case_id][-1])
        latest["version"] = "1.4"
        latest["released"] = "2026-12-03"
        note = copy.deepcopy(latest["technical_notes"][-1])
        note.update({"version": "3.0", "path": "technical-notes/scop-lower-fcr-bound/v3.0.pdf",
                     "date": "2026-12-03", "sha256": "a" * 64})
        latest["technical_notes"].append(note)
        latest["changelog"].append({"version": "1.4", "date": "2026-12-03",
                                    "change": "Added the third report edition.", "our_correction": False})
        content.records[case_id].append(latest)
        fragment = '<div class="report-fulltext-rendered"><p>Complete third edition full text.</p></div>'
        edition = {"schema": 2, "disposition": "correction", "case_id": case_id,
                   "case_version": "1.4", "note_path": note["path"], "title": "SCOP corrected report",
                   "authors": ["As Stated"], "author_basis": "release_author_attribution",
                   "access": "full_text_html", "printed_edition": "3", "issued_on": "2026-12-03",
                   "public_release_date": "2026-12-03", "pdf_sha256": "a" * 64,
                   "full_text_html": fragment, "full_text_sha256": build.sha256_bytes(fragment.encode()),
                   "supersedes_report_edition": "2.0", "edition": "3.0", "report_number": case_id}
        content.scholarly_reports[report_id].append(edition)
        self.assertNotIn((report_id, "3.0"), content.scholarly_report_renditions)
        site = build.Site(content, self.site.cfg, pretty=True)
        build.collect_scholarly_reports(site)
        build.render_scholarly_reports(site)
        current = site.pages["technical-notes/scop-lower-fcr-bound/v3.0.html"]
        self.assertEqual(site.reports[report_id][-1]["report_route"], "html")
        self.assertIn('<link rel="canonical" href="https://as-stated.github.io/technical-notes/scop-lower-fcr-bound/v3.0.html">', current)
        self.assertIn('name="citation_title"', current)
        self.assertIn(fragment, current)
        self.assertIn("technical-notes/scop-lower-fcr-bound/v3.0.html", site.indexable_pages)
        self.assertIn("technical-notes/scop-lower-fcr-bound/v2.0.html", site.pages)

    def test_competing_inline_and_additive_scop_fulltext_is_rejected(self):
        content = copy.deepcopy(self.content)
        report = content.scholarly_reports["scop-lower-fcr-bound"][0]
        inline = '<div class="report-fulltext-rendered"><p>Inline body.</p></div>'
        rendition_html = '<div class="report-fulltext-rendered"><p>Different sidecar body.</p></div>'
        report.pop("_full_text_from_additive_rendition", None)
        report["full_text_html"] = inline
        report["full_text_sha256"] = build.sha256_bytes(inline.encode())
        original_path = ROOT / "content/published/scholarly_reports/scop-lower-fcr-bound/v2.0.json"
        companion = json.loads(original_path.read_text(encoding="utf-8"))
        companion.update({"full_text_html": inline, "full_text_sha256": build.sha256_bytes(inline.encode())})
        companion_bytes = (json.dumps(companion, ensure_ascii=False, indent=2) + "\n").encode("utf-8")
        pdf_path = ROOT / "content/published/files" / report["note_path"]
        pdf_bytes = pdf_path.read_bytes()
        content.scholarly_report_renditions[("scop-lower-fcr-bound", "2.0")] = {
            "schema": 1, "companion_sha256": build.sha256_bytes(companion_bytes),
            "pdf_sha256": build.sha256_bytes(pdf_bytes), "full_text_html": rendition_html,
            "full_text_sha256": build.sha256_bytes(rendition_html.encode())}
        site = build.Site(content, self.site.cfg, pretty=True)
        with self.assertRaisesRegex(build.BuildError, "competing inline and additive full text"):
            build.collect_scholarly_reports(site)

    def test_content_load_rejects_inline_scop_body_when_hash_bound_sidecar_exists(self):
        original = build.Content.released
        inline = '<div class="report-fulltext-rendered"><p>Competing inline content.</p></div>'
        def inject_inline(content, kind, report_id, edition, path):
            value = original(content, kind, report_id, edition, path)
            if kind == "scholarly_report" and report_id == "scop-lower-fcr-bound" and edition == "2.0":
                value["full_text_html"] = inline
                value["full_text_sha256"] = build.sha256_bytes(inline.encode())
            return value
        with mock.patch.object(build.Content, "released", inject_inline):
            with self.assertRaisesRegex(build.BuildError, "conflicts with inline full text"):
                build.Content("published", ROOT).load()

    def test_pathwise_pdf_exception_is_limited_to_v1_0(self):
        content = copy.deepcopy(self.content)
        edition = next(item for item in content.scholarly_reports["pathwise-best-response-spaces"]
                       if item["edition"] == "1.0")
        case_records = content.records[edition["case_id"]]
        case = next(item for item in case_records if item["version"] == edition["case_version"])
        # Isolate the original edition before adding a synthetic future edition.
        # Real subsequent releases must not collide with this test fixture.
        content.scholarly_reports["pathwise-best-response-spaces"] = [edition]
        content.records[edition["case_id"]] = [case]
        content.root = self.tmp / "manifest-fixture"
        prior_note = next(item for item in case["technical_notes"] if item["path"] == edition["note_path"])
        pdf_bytes = (ROOT / "content/published/files" / prior_note["path"]).read_bytes() + b"\n% distinct future-edition test PDF\n"
        pdf_path = self.tmp / "manifest-fixture" / "content" / "published" / "files" / "technical-notes/pathwise-best-response-spaces/v1.1.pdf"
        pdf_path.parent.mkdir(parents=True, exist_ok=True)
        pdf_path.write_bytes(pdf_bytes)
        note_hash = build.sha256_bytes(pdf_bytes)
        note = dict(prior_note, version="1.1", path="technical-notes/pathwise-best-response-spaces/v1.1.pdf",
                    date="2026-12-03", sha256=note_hash)
        case["technical_notes"].append(note)
        case_bytes = (json.dumps(case, ensure_ascii=False, indent=2) + "\n").encode("utf-8")
        case_path = self.tmp / "manifest-fixture" / "content" / "published" / "records" / edition["case_id"] / f"v{case['version']}.json"
        case_path.parent.mkdir(parents=True, exist_ok=True)
        case_path.write_bytes(case_bytes)
        manifest = build.release_statement("record", edition["case_id"], case["version"], build.sha256_bytes(case_bytes))
        manifest_path = self.tmp / "manifest-fixture" / "content" / "published" / "releases" / f"record__{edition['case_id']}__{case['version']}.txt"
        manifest_path.parent.mkdir(parents=True, exist_ok=True)
        manifest_path.write_bytes(manifest)
        self.assertIn(build.sha256_bytes(case_bytes).encode("ascii"), manifest)
        self.assertNotEqual(note_hash, prior_note["sha256"])
        future = dict(edition, edition="1.1", note_path=note["path"],
                      title=edition["title"] + " revised", supersedes_report_edition="1.0")
        content.scholarly_reports["pathwise-best-response-spaces"].append(future)
        site = build.Site(content, self.site.cfg, pretty=True)
        build.collect_scholarly_reports(site)
        build.render_scholarly_reports(site)
        self.assertEqual([r["report_route"] for r in site.reports["pathwise-best-response-spaces"]],
                         ["direct_pdf", "html"])
        current = site.pages["technical-notes/pathwise-best-response-spaces/v1.1.html"]
        self.assertIn('name="citation_title"', current)
        self.assertIn('<link rel="canonical"', current)
        self.assertIn("technical-notes/pathwise-best-response-spaces/v1.1.html", site.indexable_pages)
        index = site.pages["technical-reports/index.html"]
        self.assertEqual(index.count("Pathwise best responses and equilibrium products"), 1)
        self.assertNotIn("pathwise-best-response-spaces/v1.0.html", index)
        self.assertIn('href="#report-versions"', current)
        self.assertIn('pathwise-best-response-spaces/v1.0.html', current.split('id="report-versions"', 1)[1])
        old = site.pages["technical-notes/pathwise-best-response-spaces/v1.0.html"]
        self.assertIn('pathwise-best-response-spaces/v1.1.html', old.split('id="report-versions"', 1)[1])

    def test_varied_scholarly_reports_have_distinct_references_and_corrections(self):
        cases = {
            "scop-lower-fcr-bound": ("technical-notes/scop-lower-fcr-bound/v2.0.html", "Correction: the lower FCR bound for SCOP",
                                     "technical-notes/scop-lower-fcr-bound/v2.0.pdf", "Biometrika 111(3)"),
            "pathwise-best-response-spaces": ("technical-notes/pathwise-best-response-spaces/v1.0.html",
                                               "Pathwise best responses and equilibrium products",
                                               "technical-notes/pathwise-best-response-spaces/v1.0.pdf",
                                               "Mathematics 14(12), 2134"),
        }
        for report_id, (directory, title, pdf, reference) in cases.items():
            page = (self.out / directory).read_text(encoding="utf-8")
            tags = dict(re.findall(r'<meta name="(citation_[^"]+)" content="([^"]+)">', page))
            if report_id == "scop-lower-fcr-bound":
                self.assertEqual(tags["citation_title"], title, report_id)
                self.assertEqual(tags["citation_author"], "As Stated", report_id)
                self.assertEqual(tags["citation_pdf_url"], "https://as-stated.github.io/" + pdf, report_id)
                self.assertIn(reference, page, report_id)
                self.assertIn("As Stated case update (", page, report_id)
                self.assertIn("Open the current case record", page, report_id)
                self.assertLess(page.index('class="report-abstract"'), page.index('class="report-sidebar"'), report_id)
            else:
                self.assertNotIn('name="citation_title"', page, report_id)
                self.assertIn('name="robots" content="noindex,follow"', page, report_id)
                self.assertIn(pdf, page, report_id)
            self.assertEqual(build.sha256_bytes((self.out / pdf).read_bytes()),
                             next(report["note"]["sha256"] for report in self.site.reports[report_id]), report_id)
        scop = (self.out / "technical-notes/scop-lower-fcr-bound/v2.0.html").read_text(encoding="utf-8")
        self.assertIn("corrects and supersedes technical-note version 1.0", scop)
        self.assertIn("scop-lower-fcr-bound/v1.0.pdf", scop)
        self.assertIn("The remaining Open issue", scop)
        self.assertIn("Appendix A.1 states", scop)
        self.assertIn(r'<annotation encoding="application/x-tex">p=T_{(\hat\kappa+1)},</annotation>', scop)
        self.assertIn(r'<annotation encoding="application/x-tex">F_T(T_{(\hat\kappa+1)})</annotation>', scop)
        fulltext_end = scop.index("</div>", scop.index('class="report-fulltext-rendered"'))
        self.assertGreater(scop.rfind("<h2>References</h2>"), fulltext_end)
        pathwise = (self.out / "technical-notes/pathwise-best-response-spaces/v1.0.html").read_text(encoding="utf-8")
        self.assertIn("technical-notes/pathwise-best-response-spaces/v1.0.pdf", pathwise)
        self.assertNotIn('name="citation_title"', pathwise)
        self.assertIn("Superseded report edition.", pathwise)
        self.assertIn("Read the current report edition", pathwise)
        self.assertNotIn("<loc>https://as-stated.github.io/technical-notes/pathwise-best-response-spaces/v1.0.pdf</loc>",
                         (self.out / "sitemap.xml").read_text(encoding="utf-8"))
        home = (self.out / "index.html").read_text(encoding="utf-8")
        directory = (self.out / "cases/index.html").read_text(encoding="utf-8")
        for page in (home, directory):
            self.assertRegex(page, r'href="(?:\.\./)?technical-reports/"')
        self.assertIn("statistics and econometrics", home)

    def test_cases_index_current_pages_and_group_verified_duplicate_sources(self):
        index = (self.out / "cases/index.html").read_text(encoding="utf-8")
        groups = re.findall(r'<tbody class="ix-group"[^>]*>.*?</tbody>', index, re.S)
        self.assertEqual(len(groups), 321)
        for one, two in ((121, 141), (128, 142)):
            selected = [group for group in groups if
                        f"cases/TA-2026-{one}/#c1" in group or f"cases/TA-2026-{two}/#c1" in group]
            self.assertEqual(len(selected), 1)
            self.assertIn(f"cases/TA-2026-{one}/#c1", selected[0])
            self.assertIn(f"cases/TA-2026-{two}/#c1", selected[0])
        sitemap = (self.out / "sitemap.xml").read_text(encoding="utf-8")
        self.assertNotRegex(sitemap, r"<loc>[^<]*/cases/TA-[^<]*/v[0-9.]+/</loc>")
        for case_id, versions in self.content.records.items():
            case = (self.out / "cases" / case_id / "index.html").read_text(encoding="utf-8")
            self.assertIn(f'<link rel="canonical" href="https://as-stated.github.io/cases/{case_id}/">', case)
            self.assertIn(f"<loc>https://as-stated.github.io/cases/{case_id}/</loc>", sitemap)
            for item in versions:
                frozen = self.out / "cases" / case_id / f"v{item['version']}" / "index.html"
                self.assertIn('name="robots" content="noindex,follow"', frozen.read_text(encoding="utf-8"))
        welfare = (self.out / "cases/TA-2026-177/index.html").read_text(encoding="utf-8")
        self.assertIn("Written author agreement supplies the human support for this finding.", welfare)
        original = self.content.latest("TA-2026-177")["claims"][0]["statement"]
        finding = welfare.split("Written author agreement supplies the human support for this finding.", 1)[1]
        finding = finding.split('id="c1-author-response"', 1)[0]
        self.assertNotIn(html_module.escape(original), finding)
        tensor = (self.out / "cases/TA-2026-230/index.html").read_text(encoding="utf-8")
        self.assertEqual(tensor.count("Written author agreement supplies the human support for this finding."), 2)

    def test_related_papers_and_preprints_retain_separate_case_identity(self):
        for one, two in ((121, 141), (128, 142)):
            for current, sibling in ((one, two), (two, one)):
                case = f"TA-2026-{current:03d}"
                other = f"TA-2026-{sibling:03d}"
                page = (self.out / "cases" / case / "index.html").read_text(encoding="utf-8")
                self.assertIn(f"cases/{other}/", page)
                self.assertIn("Other findings on this paper", page)
                self.assertIn(f"Case record {case}, version", page)
        index = (self.out / "cases/index.html").read_text(encoding="utf-8")
        lane = (self.out / "cases/TA-2026-008/index.html").read_text(encoding="utf-8")
        self.assertIn('data-arxiv="2208.04433"', index)
        self.assertIn('href="https://arxiv.org/abs/2208.04433"', lane)
        self.assertIn("Related preprint", lane)
        self.assertIn("doi:10.52202/068431-1256", lane)
        self.assertIn('data-arxiv="2309.01889"', index)
        released = (self.out / "cases/TA-2026-028/v1.0/index.html").read_text(encoding="utf-8")
        self.assertIn("Cite this claim", released)
        self.assertIn('data-copy="cite-c1"', released)
        self.assertIn("https://as-stated.github.io/cases/TA-2026-028/v1.0/#c1", released)
        self.assertIn("Read the current claim", released)

    def test_case_updates_regenerate_current_notice_without_changing_report_edition(self):
        record = self.content.latest("TA-2026-024")
        previous_date = record["released"]
        try:
            record["released"] = "2026-12-03"
            build.collect_scholarly_reports(self.site)
            build.render_scholarly_reports(self.site)
            page = self.site.pages["technical-notes/tecp-candidate-pooling/index.html"]
            self.assertIn("As Stated case update (3 December 2026", page)
            self.assertIn("Version 1.0", page)
            self.assertIn("case version 1.1", page)
        finally:
            record["released"] = previous_date
            build.collect_scholarly_reports(self.site)
            build.render_scholarly_reports(self.site)

    def test_schema_v2_html_is_rendered_bound_and_references_follow_full_text(self):
        fulltext = [report for editions in self.site.reports.values() for report in editions
                    if report.get("schema") == 2 and (
                        report.get("access") == "full_text_html" or
                        (report["report_id"], report["edition"]) == ("symbiotic-pnt", "2.0"))]
        self.assertEqual(len(fulltext), 13)
        for report in fulltext:
            fragment = report["full_text_html"]
            self.assertEqual(build.sha256_bytes(fragment.encode("utf-8")), report["full_text_sha256"])
            page = self.site.pages[report["page"]]
            rendered_body = re.search(r'<div class="report-fulltext-rendered(?: [^"]*)?">', page)
            self.assertIsNotNone(rendered_body, report["report_id"])
            self.assertNotRegex(page, r'&lt;div class="report-fulltext-rendered(?: |")')
            self.assertLess(rendered_body.start(), page.index('<h2>References</h2>', rendered_body.end()))
            self.assertNotRegex(fragment, r'[\x00-\x08\x0b\x0c\x0e-\x1f\x7f\ufffd]|&#(?:0*(?:18|19)|x0*(?:12|13));?')
            rendered = self.site.pages[report["page"]]
            rendered_fragment = build.render_fulltext_fragment(fragment)
            self.assertEqual(rendered.count('class="report-equation-scroll"'),
                             rendered_fragment.count('<math display="block">'))
            if 'class="report-equation-scroll"' in rendered:
                self.assertIn('tabindex="0" role="region" aria-label="Scrollable equation"', rendered)
                self.assertIn("Scroll horizontally if needed", rendered)
        for report in [r for editions in self.site.reports.values() for r in editions
                       if r.get("schema") == 2 and r.get("access") in {"author_abstract", "full_text_html"}]:
            page = self.site.pages[report["page"]]
            tags = dict(re.findall(r'<meta name="(citation_[^\"]+)" content="([^\"]*)">', page))
            self.assertEqual(re.findall(r'<meta name="citation_author" content="([^"]*)">', page), [html_module.escape(a, quote=True) for a in report["authors"]])
            self.assertEqual(tags.get("citation_publication_date"), report["public_release_date"].replace("-", "/"))
        exact = next(r["full_text_html"] for r in fulltext if r["report_id"] == "exact-approaches-convex-adjustable-robust-optimization")
        stochastic = next(r["full_text_html"] for r in fulltext if r["report_id"] == "stochastic-delay-transmission")
        real_time = next(r["full_text_html"] for r in fulltext if r["report_id"] == "real-time-trajectory-publishing")
        shi = next(r["full_text_html"] for r in fulltext if r["report_id"] == "shi-fixed-point-theorem")
        fairness = next(r["full_text_html"] for r in fulltext if r["report_id"] == "fairness-accuracy-adversarial-robustness")
        real_time_flat = re.sub(r"\s+", " ", real_time)
        shi_flat = re.sub(r"\s+", " ", shi)
        shi_visible_flat = html_module.unescape(shi_flat)
        fairness_flat = re.sub(r"\s+", " ", fairness)
        self.assertIn("−t (x₀ + (1 + x²)/2)", exact)
        self.assertIn("Mathematical Programming 218 (2026), 439–476", exact)
        self.assertIn("Φ((1 + 0.5h) / (0.05√h))", stochastic)
        self.assertIn("Theorem 11’s population bound fails even for the zero-noise rational update.", stochastic)
        self.assertIn("g̃(x) = (g − nq)/(p − q)", real_time)
        self.assertIn("[mp(1 − p) + (n − m)q(1 − q)]/(p − q)²", real_time_flat)
        self.assertIn("n[4e<sup>ε</sup>/(e<sup>ε</sup> − 1)²] + nf<sub>x</sub>", real_time_flat)
        self.assertIn("4e<sup>ε</sup>/[n(e<sup>ε</sup> − 1)²] + f<sub>x</sub>/n", real_time_flat)
        self.assertIn("4e<sup>ε</sup>/(e<sup>ε</sup> − 1)² = 3", real_time_flat)
        self.assertIn("e<sup>ε</sup>", real_time)
        self.assertIn("f<sub>x</sub>", real_time)
        self.assertIn("the omitted p<sub>g</sub>/n term", real_time_flat)
        self.assertNotIn("omitted p g /n term", real_time_flat)
        self.assertNotIn("e^ε", real_time)
        self.assertIn("Ξ ⊆ ℝ<sub>+</sub><sup>n<sub>Ξ</sub></sup>", exact)
        self.assertNotIn("ℝ₊ⁿξ", exact)
        self.assertIn("d(T<sup>k</sup>n, p) = 1 + 1/(n + k) → 1", shi_flat)
        self.assertIn("T<sup>k</sup>", shi)
        self.assertNotIn("Tᵏ", shi)
        self.assertIn("d(Tp, Tn) = 1 + 1/(n + 1) < 1 + 1/n = d(p, n)", shi_visible_flat)
        self.assertIn("d(Tn, Tm) = 1 + (m − n)/[(n + 1)(m + 1)] &lt; 1 + (m − n)/(nm) = d(n, m).", shi)
        self.assertIn("L<sub>DP</sub> = |(1 − q<sub>1</sub>)μ<sub>01</sub> + q<sub>1</sub>μ<sub>11</sub> − {(1 − q<sub>0</sub>)μ<sub>00</sub> + q<sub>0</sub>μ<sub>10</sub>}|", fairness_flat)
        self.assertIn("L<sub>EOd</sub> = |μ<sub>00</sub> − μ<sub>01</sub>| + |μ<sub>10</sub> − μ<sub>11</sub>|", fairness_flat)
        self.assertIn("q<sub>0</sub> ≠ q<sub>1</sub>", fairness_flat)
        self.assertIn("L<sub>EOd</sub> ≥ |μ<sub>00</sub> + μ<sub>10</sub> − μ<sub>01</sub> − μ<sub>11</sub>|", fairness_flat)
        exact_page = self.site.pages["technical-notes/exact-approaches-convex-adjustable-robust-optimization/v1.0.html"]
        stochastic_page = self.site.pages["technical-notes/stochastic-delay-transmission/v1.0.html"]
        self.assertIn("218(1-2)", exact_page)
        self.assertIn("10.1007/s10107-025-02311-3", exact_page)
        self.assertIn("IET Systems Biology 20(1)", stochastic_page)
        self.assertIn("10.1049/syb2.70086", stochastic_page)
        imperfect_page = self.site.pages["technical-notes/imperfect-synthetic-controls/v1.1.html"]
        self.assertIn("41(3), 253–264", imperfect_page)
        self.assertIn("10.1002/jae.70035", imperfect_page)

    def test_abstract_order_and_literal_printed_editions_match_source(self):
        alpha = self.content.scholarly_reports["alpha-core-nonemptiness"][0]
        believe = "I believe the proposition is false on the unrestricted strategy-space domain used in the paper."
        proof = "The proof passes from pointwise openness along an entire blocking fibre to one neighborhood that works uniformly along that fibre; this requires a compactness or other uniformity argument."
        self.assertLess(alpha["abstract"].index(believe), alpha["abstract"].index(proof))
        self.assertIn("R²", alpha["abstract"])
        for report_id in ("exact-approaches-convex-adjustable-robust-optimization", "stochastic-delay-transmission"):
            report = self.content.scholarly_reports[report_id][0]
            self.assertEqual(report["printed_edition"], "1", report_id)
            self.assertEqual(report["edition"], "1.0", report_id)

    def test_shi_inequalities_have_grouped_fractions_without_orphan_rows(self):
        shi = next(report["full_text_html"] for editions in self.site.reports.values()
                   for report in editions if report["report_id"] == "shi-fixed-point-theorem")
        self.assertIn("d(Tn, Tm) = 1 + (m − n)/[(n + 1)(m + 1)] &lt; 1 + (m − n)/(nm) = d(n, m).", shi)
        self.assertIn("d(Tp, Tn) = 1 + 1/(n + 1) &lt; 1 + 1/n = d(p, n).", shi)
        self.assertIn("d(T<sup>k</sup>n, p) = 1 + 1/(n + k) → 1", shi)
        for orphan in ("m−n             m−n", "1       1"):
            self.assertNotIn(orphan, shi)
        self.assertNotRegex(shi, r"\r\n\s*1\s*\r\n\s*d\(T<sup>k</sup>")

    def test_png_equation_alt_text_and_light_plate_contrast(self):
        report_files = list((ROOT / "content/published/scholarly_reports").rglob("v*.json"))
        sources = []
        for path in report_files:
            data = json.loads(path.read_text(encoding="utf-8"))
            if data.get("full_text_html") and re.search(r"<img\b", data["full_text_html"]):
                sources.append((path.parent.name, data["full_text_html"]))
        scop_path = ROOT / "content/published/scholarly_report_renditions/scop-lower-fcr-bound/v2.0.json"
        scop = json.loads(scop_path.read_text(encoding="utf-8"))["full_text_html"]
        sources.append(("scop-lower-fcr-bound", scop))
        symbiotic_path = ROOT / "content/published/scholarly_report_renditions/symbiotic-pnt/v2.0.json"
        symbiotic = json.loads(symbiotic_path.read_text(encoding="utf-8"))["full_text_html"]
        sources.append(("symbiotic-pnt", symbiotic))
        total = 0
        for report_id, fragment in sources:
            alts = re.findall(r"<img\s+alt='([^']*)'", fragment, re.S)
            self.assertTrue(all(alt.strip() and not re.search(r"\d\s*-{2,}|\b√\s*--", alt) for alt in alts), report_id)
            for encoded in re.findall(r"src=\"data:image/png;base64,([^\"]+)\"", fragment):
                total += 1
                png = base64.b64decode(encoded, validate=True)
                self.assertTrue(png.startswith(b"\x89PNG\r\n\x1a\n"), report_id)
                position = 8
                color_type = None
                palette = None
                transparency = b""
                saw_idat = False
                saw_iend = False
                while position + 12 <= len(png):
                    length = int.from_bytes(png[position:position + 4], "big")
                    kind = png[position + 4:position + 8]
                    start = position + 8
                    end = start + length
                    self.assertLessEqual(end + 4, len(png), report_id)
                    data = png[start:end]
                    if kind == b"IHDR":
                        self.assertEqual(length, 13, report_id)
                        color_type = data[9]
                    elif kind == b"PLTE":
                        palette = data
                    elif kind == b"tRNS":
                        transparency = data
                    elif kind == b"IDAT":
                        saw_idat = True
                    elif kind == b"IEND":
                        saw_iend = True
                        break
                    position = end + 4
                self.assertEqual(color_type, 3, report_id)
                self.assertTrue(saw_idat and saw_iend, report_id)
                self.assertIsNotNone(palette, report_id)
                self.assertEqual(len(palette) % 3, 0, report_id)
                entries = [palette[i:i + 3] for i in range(0, len(palette), 3)]
                self.assertLessEqual(len(transparency), len(entries), report_id)
                visible = [tuple(entry) for i, entry in enumerate(entries)
                           if (transparency[i] if i < len(transparency) else 255) >= 128]
                self.assertTrue(visible, report_id)
                def luminance(channel):
                    value = channel / 255
                    return value / 12.92 if value <= 0.04045 else ((value + 0.055) / 1.055) ** 2.4
                plate = 0.2126 * luminance(251) + 0.7152 * luminance(250) + 0.0722 * luminance(247)
                for r, g, b in visible:
                    glyph = 0.2126 * luminance(r) + 0.7152 * luminance(g) + 0.0722 * luminance(b)
                    self.assertGreaterEqual((plate + 0.05) / (glyph + 0.05), 4.5,
                                            (report_id, r, g, b))
        self.assertEqual(total, 91)
        ancova_report = json.loads((ROOT / "content/published/scholarly_reports/ancova-randomization-interval/v1.1.json").read_text(encoding="utf-8"))
        ancova_alts = re.findall(r"<img\s+alt='([^']*)'", ancova_report["full_text_html"], re.S)
        expected_ancova = "min_{q∈𝒵}(2q−1)′r_q=12/23&gt;0; max_{q∈𝒵}(2q−1)′r_q=4"
        self.assertIn(expected_ancova, ancova_alts)
        self.assertFalse(any(alt.endswith("max_{q∈𝒵}=4") for alt in ancova_alts))
        css = (ROOT / "static/style.css").read_text(encoding="utf-8")
        self.assertIn("background: #fbfaf7", css)
        self.assertRegex(css, r"\.report-equation-scroll:focus-visible\s*\{[^}]*outline:\s*2px solid var\(--accent\)")

    def test_fulltext_guard_rejects_active_or_external_markup(self):
        good = next(report["full_text_html"] for editions in self.site.reports.values() for report in editions
                    if report.get("schema") == 2 and report.get("access") == "full_text_html")
        for bad in (good.replace("</div>", "<script>alert(1)</script></div>", 1),
                    good.replace("<div class=", '<div onclick="bad" class=', 1),
                    good.replace("data:image/png;base64,", "https://example.com/image.png", 1),
                    good + chr(18), good + "&#x12;", good + "&#19;", good + "\uFFFD"):
            with self.assertRaises(build.BuildError):
                build.validate_fulltext_fragment(bad, "test fulltext")

    def test_changed_scholarly_abstract_fails_its_release_hash(self):
        report = self.content.scholarly_reports["tecp-candidate-pooling"][0]
        altered = dict(report)
        altered["abstract"] += " Altered after release."
        tmp = self.tmp / "altered-report.json"
        tmp.write_text(json.dumps(altered, ensure_ascii=False), encoding="utf-8")
        with self.assertRaisesRegex(build.BuildError, "release statement does not match"):
            self.content.released("scholarly_report", "tecp-candidate-pooling", "1.0", tmp)

    def test_new_report_edition_keeps_old_page_and_supersedes_it_explicitly(self):
        content = copy.deepcopy(self.content)
        records = content.records["TA-2026-024"]
        latest = copy.deepcopy(records[-1])
        latest["version"] = "1.2"
        latest["released"] = "2026-12-03"
        note = copy.deepcopy(latest["technical_notes"][0])
        note.update({"version": "1.1", "path": "technical-notes/tecp-candidate-pooling/v1.1.pdf",
                     "date": "2026-12-03"})
        note["sha256"] = "a" * 64
        latest["technical_notes"].append(note)
        records.append(latest)
        new_edition = {
            "schema": 1, "case_id": "TA-2026-024", "case_version": "1.2",
            "note_path": "technical-notes/tecp-candidate-pooling/v1.1.pdf",
            "title": "Revised report title", "abstract": "A later report edition documents the revised analysis and its exact scope. "
            "It replaces the previous edition while preserving that earlier edition and PDF as citable history.",
            "supersedes_report_edition": "1.0",
        }
        build.validate_scholarly_report(new_edition, "tecp-candidate-pooling", "1.1", content.records)
        history = content.scholarly_reports["tecp-candidate-pooling"] + [
            dict(new_edition, report_id="tecp-candidate-pooling", edition="1.1", report_number="TA-2026-024")]
        build.validate_scholarly_report_history({"tecp-candidate-pooling": history}, content.records)
        content.scholarly_reports["tecp-candidate-pooling"] = history
        site = build.Site(content, self.site.cfg, pretty=True)
        build.collect_scholarly_reports(site)
        build.render_scholarly_reports(site)
        older = site.pages["technical-notes/tecp-candidate-pooling/index.html"]
        alias = site.pages["technical-notes/tecp-candidate-pooling/v1.0.html"]
        current = site.pages["technical-notes/tecp-candidate-pooling/v1.1.html"]
        self.assertIn('name="robots" content="noindex,follow"', older)
        self.assertIn("tecp-candidate-pooling/v1.0.pdf", older)
        self.assertNotIn("technical-notes/tecp-candidate-pooling/index.html", site.indexable_pages)

        self.assertIn('name="robots" content="noindex,follow"', alias)
        self.assertNotIn('name="citation_title"', alias)
        if ("tecp-candidate-pooling", "1.0") in content.scholarly_report_renditions:
            self.assertIn('name="citation_title"', older)
            self.assertIn("Read the report at its canonical address", alias)
        else:
            self.assertNotIn('name="citation_title"', older)
            self.assertIn("Read the report PDF", alias)
        self.assertIn("This edition supersedes report version 1.0", current)
        self.assertIn('rel="canonical" href="https://as-stated.github.io/technical-notes/tecp-candidate-pooling/v1.1.html"', current)
        self.assertIn("technical-notes/tecp-candidate-pooling/v1.1.html", site.pages)
        self.assertNotIn("index.html", current.split('id="cite-report"', 1)[1])
        self.assertIn("Version history", current)


    def test_distinct_reports_can_bind_to_one_case_but_numbers_stay_unique(self):
        abstract = "This report gives a precise account of its scope and finding with enough context for an independent scholarly citation."
        records = {"TA-2026-999": [
            {"version": "1.0", "technical_notes": [
                {"version": "1.0", "path": "technical-notes/first-report/v1.0.pdf"}]},
            {"version": "1.1", "technical_notes": [
                {"version": "1.1", "path": "technical-notes/first-report/v1.1.pdf"},
                {"version": "1.0", "path": "technical-notes/supplement/v1.0.pdf"}]},
        ]}
        first = {"schema": 1, "case_id": "TA-2026-999", "case_version": "1.0",
                 "note_path": "technical-notes/first-report/v1.0.pdf", "title": "First report", "abstract": abstract}
        revised = {"schema": 1, "case_id": "TA-2026-999", "case_version": "1.1",
                   "note_path": "technical-notes/first-report/v1.1.pdf", "title": "First report, revised",
                   "abstract": abstract, "supersedes_report_edition": "1.0"}
        supplemental = {"schema": 1, "case_id": "TA-2026-999", "case_version": "1.1",
                        "note_path": "technical-notes/supplement/v1.0.pdf", "title": "Supplementary report",
                        "abstract": abstract, "report_number": "TA-2026-999-SUPP"}
        build.validate_scholarly_report(first, "first-report", "1.0", records)
        build.validate_scholarly_report(revised, "first-report", "1.1", records)
        build.validate_scholarly_report(supplemental, "supplement-report", "1.0", records)
        build.validate_scholarly_report_history({
            "first-report": [dict(first, edition="1.0"), dict(revised, edition="1.1")],
            "supplement-report": [dict(supplemental, edition="1.0")],
        }, records)
        supplemental["report_number"] = "TA-2026-999"
        with self.assertRaisesRegex(build.BuildError, "shared by distinct reports"):
            build.validate_scholarly_report_history({
                "first-report": [dict(first, edition="1.0")],
                "supplement-report": [dict(supplemental, edition="1.0")],
            }, records)

    def test_public_technical_notes_have_one_simple_action_and_verified_assets(self):
        expected = {
            "TA-2026-002": ("v1.3", "technical-notes/safe-implementation/v2.1.pdf"),
            "TA-2026-003": ("v1.3", "technical-notes/large-games-strategic-complementarities/v1.1.pdf"),
            "TA-2026-004": ("v1.4", "technical-notes/alpha-core-nonemptiness/v1.1.pdf"),
            "TA-2026-005": ("v1.4", "technical-notes/symbiotic-pnt/v2.0.pdf"),
            "TA-2026-006": ("v1.2", "technical-notes/proportional-division-value/v1.1.pdf"),
            "TA-2026-007": ("v1.2", "technical-notes/nonbossy-mechanisms/v2.1.pdf"),
            "TA-2026-008": ("v1.3", "technical-notes/peer-prediction-learning-agents/v1.1.pdf"),
            "TA-2026-009": ("v1.1", "technical-notes/utility-heterogeneity-bne/v1.1.pdf"),
            "TA-2026-010": ("v1.2", "technical-notes/agentmixer/v1.1.pdf"),
            "TA-2026-011": ("v1.1", "technical-notes/imperfect-synthetic-controls/v1.1.pdf"),
            "TA-2026-012": ("v1.3", "technical-notes/randomization-confidence-intervals/v1.1.pdf"),
            "TA-2026-013": ("v1.2", "technical-notes/principal-strata-mediation/v1.2.pdf"),
            "TA-2026-014": ("v1.1", "technical-notes/paths-to-equilibrium/v1.1.pdf"),
            "TA-2026-015": ("v1.1", "technical-notes/ancova-randomization-interval/v1.1.pdf"),
            "TA-2026-016": ("v1.0", "technical-notes/scop-lower-fcr-bound/v1.0.pdf"),
            "TA-2026-017": ("v1.0", "technical-notes/decision-space-decomposition/v1.0.pdf"),
            "TA-2026-018": ("v1.0", "technical-notes/breaking-barriers/v1.0.pdf"),
        }
        for rid, (version, path) in expected.items():
            page = (self.out / "cases" / rid / "index.html").read_text(encoding="utf-8")
            self.assertEqual(page.count("Read technical note (PDF)"), 1, rid)
            self.assertNotIn("Download PDF", page, rid)
            technical_note_section = page.split('<section class="after technical-notes"', 1)[1].split("</section>", 1)[0]
            self.assertNotIn("SHA-256", technical_note_section, rid)
            self.assertNotIn("Rights", technical_note_section, rid)
            self.assertTrue((self.out / path).read_bytes().startswith(b"%PDF-"), path)
            rec = json.loads((self.out / "data" / "records" / rid / f"{version}.json").read_text(encoding="utf-8"))
            if rid == "TA-2026-013":
                extra = rec["technical_notes"][1]
                self.assertEqual(page.count("Read rare-cell counterexample (PDF)"), 1)
                self.assertIn(extra["path"], page)
                self.assertEqual(build.sha256_bytes((self.out / extra["path"]).read_bytes()), extra["sha256"])
            note = rec["technical_notes"][0]
            self.assertEqual(note["path"], path)
            self.assertEqual(build.sha256_bytes((self.out / path).read_bytes()), note["sha256"])

        prior_page = (self.out / "cases/TA-2026-015/v1.0/index.html").read_text(encoding="utf-8")
        self.assertIn("Archived version 1.0. The current version is", prior_page)
        self.assertTrue((self.out / "data/records/TA-2026-015/v1.0.json").is_file())
        self.assertTrue((self.out / "technical-notes/ancova-randomization-interval/v1.0.pdf").is_file())

    def test_new_tracks_render_in_browse_filter_and_case_pages(self):
        cases = (self.out / "cases/index.html").read_text(encoding="utf-8")
        self.assertIn('<option value="operations_research">Operations research</option>', cases)
        self.assertIn('<option value="theoretical_computer_science">Theoretical computer science</option>', cases)
        index = cases.split('id="case-index"', 1)[1]
        self.assertIn('data-track="operations_research"', index)
        self.assertIn('data-track="theoretical_computer_science"', index)
        self.assertEqual(self.content.latest("TA-2026-017")["track"], "operations_research")
        self.assertEqual(self.content.latest("TA-2026-018")["track"], "theoretical_computer_science")
        self.assertIn("Operations research", (self.out / "cases/TA-2026-017/index.html").read_text(encoding="utf-8"))
        self.assertIn("Theoretical computer science", (self.out / "cases/TA-2026-018/index.html").read_text(encoding="utf-8"))

    def test_new_records_preserve_two_distinct_findings(self):
        one = self.content.latest("TA-2026-017")
        self.assertEqual(one["claims"][0]["result"]["status"], "open")
        self.assertEqual(one["claims"][0]["result"]["defect_class"], "statement_false")
        two = self.content.latest("TA-2026-018")
        self.assertEqual(len(two["claims"]), 2)
        self.assertEqual([c["result"]["status"] for c in two["claims"]], ["confirmed", "confirmed"])
        self.assertTrue(all(c["result"]["defect_class"] == "construction_or_algorithm_fails" for c in two["claims"]))


    def test_public_response_scope_is_claim_and_version_specific(self):
        expected = {
            "TA-2026-177": {"c1": "finite-sample regret bound in Theorem 2"},
            "TA-2026-182": {"c1": "the ordinary logarithm at zero"},
            "TA-2026-230": {"c1": "the coefficient indexing", "c3": "the missing invertibility condition",
                            "c4": "the rank wording"},
        }
        for rid, scopes in expected.items():
            page = (self.out / "cases" / rid / "index.html").read_text(encoding="utf-8")
            prior = (self.out / "cases" / rid / "v1.0/index.html").read_text(encoding="utf-8")
            self.assertEqual(set(re.findall(r'id="(c\d+)-author-response"', page)), set(scopes))
            for claim, statement in scopes.items():
                with self.subTest(case=rid, claim=claim):
                    block = page.split(f'id="{claim}-author-response">', 1)[1].split("</div>", 1)[0]
                    self.assertIn(statement, block)
                    self.assertIn('href="#version-1.1"', block)
                    self.assertNotIn(f'id="{claim}-author-response"', prior)
        corrected = (self.out / "cases/TA-2026-177/index.html").read_text(encoding="utf-8")
        self.assertEqual(re.findall(r'id="(c\d+)-source-correction"', corrected), ["c1"])
        self.assertIn("Public author correction note", corrected)
        self.assertIn('href="#c1-source-correction"', corrected)

    def test_breaking_barriers_latest_is_author_confirmed_with_correction_pending(self):
        rec = self.content.latest("TA-2026-018")
        self.assertEqual(rec["version"], "1.3")
        self.assertEqual([c["result"]["status"] for c in rec["claims"]], ["confirmed", "confirmed"])
        self.assertTrue(all(c["author_response"]["position"] == "agrees" for c in rec["claims"]))
        self.assertTrue(all(set(c["author_response"]) == {"position"} for c in rec["claims"]))
        self.assertEqual(rec["claims"][1]["role"], "secondary")
        self.assertEqual(rec["claims"][1]["result"]["affects"], "secondary_result")
        page = (self.out / "cases/TA-2026-018/index.html").read_text(encoding="utf-8")
        self.assertIn("Confirmed", page)
        self.assertEqual(rec["correction"]["state"], "announced")
        self.assertIn("Announced.", page)
        self.assertIn("corrected arXiv version", page)
        self.assertIn("independently verified", page)
        self.assertEqual(page.count(">Agrees.</p>"), 2)

    def test_correction_progress_is_separate_from_finding_status(self):
        supplied = self.content.latest("TA-2026-006")
        self.assertEqual(supplied["version"], "1.2")
        self.assertEqual(supplied["claims"][0]["result"]["status"], "confirmed")
        self.assertEqual(supplied["correction"]["state"], "author_supplied")
        page6 = (self.out / "cases/TA-2026-006/index.html").read_text(encoding="utf-8")
        self.assertIn("Author-supplied correction.", page6)
        self.assertIn("not presented as a public journal or arXiv correction", page6)

        announced = next(r for r in self.content.records["TA-2026-008"] if r["version"] == "1.2")
        self.assertEqual(announced["version"], "1.2")
        self.assertEqual(announced["claims"][0]["result"]["status"], "confirmed")
        self.assertEqual(announced["correction"]["state"], "announced")
        page8 = (self.out / "cases/TA-2026-008/v1.2/index.html").read_text(encoding="utf-8")
        self.assertIn("Announced.", page8)
        self.assertIn("No public correction is represented here as completed or independently verified.", page8)

        verified = self.content.latest("TA-2026-008")
        self.assertEqual(verified["claims"][0]["result"]["status"], "confirmed")
        self.assertEqual(verified["correction"]["state"], "public_revision_verified")
        current = (self.out / "cases/TA-2026-008/index.html").read_text(encoding="utf-8")
        self.assertIn("Public revision verified.", current)

        # Pending/private correction states do not count as published corrections.
        stats = build.released_stats(self.content, "2026-11-18")
        self.assertEqual(sum(stats["corrections"].values()), 0)

    def test_rabideau_wang_latest_reflects_author_clarification(self):
        rec = self.content.latest("TA-2026-012")
        claim = rec["claims"][0]
        self.assertEqual(rec["version"], "1.3")
        self.assertEqual(claim["result"]["defect_class"], "missing_or_hidden_assumption")
        self.assertEqual(claim["author_response"]["position"], "partly_agrees")
        self.assertEqual(claim["result"]["status"], "open")
        page = (self.out / "cases/TA-2026-012/index.html").read_text(encoding="utf-8")
        self.assertIn("Missing assumption", page)
        self.assertIn("partly agrees.", page)
        self.assertIn("genuine null-removing transformation", page)

    def test_fiksel_latest_records_limited_author_agreement(self):
        rec = self.content.latest("TA-2026-015")
        claim = rec["claims"][0]
        self.assertEqual(rec["version"], "1.2")
        self.assertEqual(claim["author_response"]["position"], "partly_agrees")
        self.assertFalse(claim["author_response"]["counts"])
        self.assertEqual(claim["result"]["status"], "open")
        page = (self.out / "cases/TA-2026-015/index.html").read_text(encoding="utf-8")
        self.assertIn("One author partly agrees.", page)
        self.assertIn("does not have time to undertake a full investigation", page)
        self.assertIn("note to Biometrics", page)
        self.assertIn(">Open<", page)
        self.assertNotIn(">Confirmed<", page)

    def test_latest_case_pages_do_not_expose_unmarked_mathematics(self):
        # Immutable legacy releases known to predate this gate. The exemption is exact-version only:
        # any later release of these records must satisfy the same rule as every new case.
        legacy = {
            ("TA-2026-006", "1.1"),
            ("TA-2026-014", "1.1"),
            ("TA-2026-017", "1.0"),
            ("TA-2026-018", "1.0"),
        }
        raw_math = re.compile(
            r"(?:"
            r"\\\\[A-Za-z]+"
            r"|\\b[A-Za-z][A-Za-z0-9]*_[A-Za-z0-9({]"
            r"|\\b[A-Za-z][A-Za-z0-9]*\\s*(?:<=|>=|=|<|>)\\s*[-+A-Za-z0-9({]"
            r"|\\b\\d+(?:/\\d+)?\\s*(?:<=|>=|=|<|>)\\s*[-+A-Za-z0-9({]"
            r"|\\b[A-Za-z0-9)\\]]\\s*\\^\\s*[-+A-Za-z0-9({]"
            r")"
        )
        problems = []
        for rid in sorted(self.content.records):
            rec = self.content.latest(rid)
            if (rid, rec["version"]) in legacy:
                continue
            page = (self.out / f"cases/{rid}/index.html").read_text(encoding="utf-8")
            claims = "\n".join(re.findall(r'<section class="claim\\b.*?</section>', page, flags=re.S))
            without_math = re.sub(r"<math\\b.*?</math>", " ", claims, flags=re.S)
            visible = html_module.unescape(re.sub(r"<[^>]+>", " ", without_math))
            m = raw_math.search(visible)
            if m:
                excerpt = visible[max(0, m.start() - 60):m.end() + 100].replace("\n", " ")
                problems.append(f"{rid} v{rec['version']}: {m.group()!r} in {excerpt!r}")
        self.assertFalse(
            problems,
            "Math-like source is visible as plain text instead of MathML. "
            "Wrap formulas in schema-2 \\( ... \\) or \\[ ... \\]:\n" + "\n".join(problems),
        )

    def test_scop_latest_reflects_author_clarification(self):
        rec = self.content.latest("TA-2026-016")
        claim = rec["claims"][0]
        self.assertEqual(rec["version"], "1.3")
        self.assertEqual(claim["result"]["defect_class"], "definition_defect")
        self.assertEqual(claim["author_response"]["position"], "partly_agrees")
        self.assertEqual(claim["result"]["status"], "open")
        self.assertIn("intended probability-scale lower FCR bound", claim["result"]["not_claimed"][0])
        page = (self.out / "cases/TA-2026-016/index.html").read_text(encoding="utf-8")
        self.assertIn("Definition defect", page)
        self.assertNotIn('<span class="fd fd-false"><i class="mk" aria-hidden="true"></i>False as stated</span>', page)
        self.assertIn("Partly agrees.", page)
        self.assertIn("probability-scale", page)
        self.assertIn("not refuted", page)
        self.assertGreaterEqual(page.count("<math"), 8)
        visible = re.sub(r"<math\b.*?</math>", "", page, flags=re.S)
        for raw in ["T_i=g(X_i)", "F_T(T_i)", "T_(khat+1)", "T_i,R_i"]:
            self.assertNotIn(raw, visible)

    def test_policies_live_on_the_methodology_page(self):
        m = (self.out / "methodology/index.html").read_text(encoding="utf-8")
        for anchor in ["responses", "corrections", "challenges", "release", "standard"]:
            self.assertIn(f'id="{anchor}"', m)
        self.assertIn("exact SHA-256 manifests", m)
        self.assertIn("Author contact is not a publication requirement", m)
        self.assertIn("Open is not an outreach state", m)

    def test_links_resolve(self):
        BuildTests.check_links(self, self.out)

    def html_files(self, out=None):
        return sorted((out or self.out).rglob("*.html"))

    def test_trust_pin_none_for_real_published_channel(self):
        build.check_expected_trust(self.content, "none")
        with self.assertRaisesRegex(build.BuildError, "do not match"):
            build.check_expected_trust(self.content, "SHA256:some-key")


if __name__ == "__main__":
    unittest.main()
