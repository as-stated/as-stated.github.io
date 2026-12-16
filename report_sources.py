"""Inspect the released PDF behind every public technical-report edition.

Usage: python report_sources.py --inventory PATH [--projection PATH]
The inventory is an operator artifact. The projection contains only transcribed
text from released PDFs and can be compared with the checked-in projection.
Install PyMuPDF for this command; the site builder itself does not need it.
"""
import argparse
import json
import re
import unicodedata
from datetime import date
from pathlib import Path
from statistics import median

from pypdf import PdfReader

from build import Content, sha256_bytes

ROOT = Path(__file__).resolve().parent
PROJECTION = ROOT / "report_source_text.json"
LIGATURES = str.maketrans({"ﬀ": "ff", "ﬁ": "fi", "ﬂ": "fl", "ﬃ": "ffi", "ﬄ": "ffl"})
# The PDF character maps sometimes emit a spacing accent before its
# printed letter. Restrict substitutions to the checked accent-letter pairs.
SPACING_ACCENTS = {
    "ˇc": "č", "ˇn": "ň", "´c": "ć", "´n": "ń",
    "˘a": "ă", "˘g": "ğ", "¸S": "Ş", "¸s": "ş", "˙I": "İ",
}
SPACING_ACCENT = re.compile("|".join(map(re.escape, SPACING_ACCENTS)))
DETACHED_ACCENT = re.compile(r"(?<=á)[ \t]+(?=ˇn)|(?<=y)[ \t]+(?=´n)")
ABSTRACT = re.compile(r"^Abstract(?:[.:]\s*|\s*$)", re.IGNORECASE)
REFERENCES = re.compile(r"^(?:References|Bibliography)\s*$", re.IGNORECASE)
PRINTED_EDITION = re.compile(r"\b((?:Draft\s+)?Version|Draft)\s+(\d+(?:\.\d+)*)", re.IGNORECASE)
MONTHS = "January February March April May June July August September October November December".split()
PRINTED_DATE = re.compile(r"\b(\d{1,2}) (" + "|".join(MONTHS) + r") (\d{4})\b")
FOLIO = re.compile(r"^(?:Draft(?: version)?|Version)\s+\d+(?:\.\d+)*\s*·\s*\d{1,2} "
                   + "(?:" + "|".join(MONTHS) + r") \d{4}\s+\d+$", re.IGNORECASE)
RUNNING_HEADER = re.compile(r"^AS\s+STATED(?:\s+TECHNICAL\s+NOTE)?$", re.IGNORECASE)
UNSAFE_GLYPHS = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\ufffd\ue000-\uf8ff]")


# Each split report and the frozen case claim name the same distinguishing
# printed locator. These links do not use the case's primary-claim flag.
SCOPED_CLAIMS = {
    "approximate-w-matching-queue-update/v1.0": ("c3", "Eq. (12)", "Equation (12)"),
    "approximate-w-matching-stationary-tail/v1.0": ("c1", "Proposition 5", "Proposition 5"),
    "five-vertex-path-state-maps/v1.0": ("c1", "§3.1", "Section 3.1"),
    "tree-q4-polynomial-counts/v1.0": ("c2", "§5", "Section 5"),
    "tropical-fermat-weber-flow-optimality/v1.0": ("c1", "Proposition 5", "Proposition 5"),
    "tropical-fermat-weber-minimizer-cells/v1.0": ("c2", "Theorem 4", "Theorem 4"),
    "w-matching-stopped-path-count/v1.0": ("c2", "Definition 3", "Definition 3"),
}


def normalized(text):
    text = DETACHED_ACCENT.sub("", text)
    text = SPACING_ACCENT.sub(lambda match: SPACING_ACCENTS[match[0]], text)
    return " ".join(unicodedata.normalize("NFC", text).translate(LIGATURES).split())


def compact(text):
    return re.sub(r"\s+", "", normalized(text))


def title_key(text):
    # The printed Θ6 and the catalogue's Theta-6 express the same title.
    return compact(text).casefold().replace("’", "'").replace("θ6", "theta-6")


def edition_key(value):
    parts = tuple(int(part) for part in value.split("."))
    return parts + (0,) * (4 - len(parts))


def pdf_lines(page, flags):
    return [line["spans"] for block in page.get_text("dict", flags=flags)["blocks"]
            for line in block.get("lines", []) if line["spans"]]


def line_text(line):
    return normalized("".join(span["text"] for span in line))


def source_words(raw_pages, work, report):
    """Find spellings already attested in contiguous released source text."""
    sources = [*raw_pages, report["title"], work["title"], work["venue"], *work["authors"]]
    return set(re.findall(r"[^\W\d_]+(?:-[^\W\d_]+)*", "\n".join(sources).casefold()))


def join_pdf_lines(left, right, words):
    """Retain printed hyphens unless a released source attests the closed word."""
    if left.endswith("-"):
        before = re.search(r"([^\W\d_]+)-$", left)
        after = re.match(r"([^\W\d_]+)", right)
        if before and after:
            closed = (before[1] + after[1]).casefold()
            hyphenated = (before[1] + "-" + after[1]).casefold()
            if closed in words and hyphenated not in words:
                return left[:-1] + right
        return left + right
    return left + " " + right


DOI_PREFIX = re.compile(
    r"\b(?:https?\s*:\s*/\s*/\s*(?:dx\s*\.\s*)?doi\s*\.\s*org\s*/\s*)?"
    r"10\s*\.\s*\d{4,9}\s*/\s*(?=[\w.])", re.IGNORECASE
)


def restore_doi_spacing(text, source_doi):
    """Rejoin a printed identifier without changing its non-space characters."""
    text = DOI_PREFIX.sub(lambda match: re.sub(r"\s+", "", match[0]), text)
    if source_doi:
        # For a line break inside the suffix, require the DOI already bound
        # to the audited paper. Other suffixes stay as printed.
        exact = re.compile(r"(?<!\w)" + r"\s*".join(map(re.escape, source_doi)) + r"(?![\w/-])",
                           re.IGNORECASE)
        text = exact.sub(lambda match: re.sub(r"\s+", "", match[0]), text)
    return text


def reference_text(raw_pages, words, source_doi=None):
    entries = []
    active = False
    for raw in raw_pages:
        lines = [normalized(line) for line in raw.splitlines()]
        for line in lines:
            if REFERENCES.fullmatch(line):
                if active:
                    return [], "more than one printed references section"
                active = True
                continue
            if not active or not line or FOLIO.fullmatch(line) or RUNNING_HEADER.fullmatch(line):
                continue
            numbered = re.fullmatch(r"\[(\d+)\]\s+(.+)", line)
            if numbered:
                if int(numbered[1]) != len(entries) + 1:
                    return [], "printed reference numbers are discontinuous"
                entries.append(numbered[2])
            elif not entries:
                return [], "reference list starts without a numbered citation"
            elif entries[-1].endswith(("/", "https:", "http:", "www.", "doi:")):
                entries[-1] += line
            else:
                entries[-1] = join_pdf_lines(entries[-1], line, words)
    if not entries:
        return [], "no numbered printed reference list"
    if any(UNSAFE_GLYPHS.search(entry) or len(entry.split()) < 5 for entry in entries):
        return [], "printed references contain unresolved text extraction"
    return [restore_doi_spacing(entry, source_doi) for entry in entries], ""


def extract_abstract(lines, raw_first, words):
    """Use the printed paragraph's baseline and spacing, checked against PDF content order."""
    start = next((i for i, line in enumerate(lines) if ABSTRACT.match(line_text(line))), None)
    if start is None:
        return "", "no printed author abstract"
    first = lines[start]
    subtitle = ABSTRACT.sub("", line_text(first), count=1)
    if not subtitle:
        return "", "standalone abstract heading requires exact paragraph-boundary review"

    text_lines = [subtitle]
    baseline = first[0]["origin"][1]
    body_size = median(span["size"] for span in first if span["text"].strip())
    last_x = first[0]["origin"][0]
    abstract_lines = [first[1:]]
    for line in lines[start + 1:]:
        text = line_text(line)
        if not text:
            continue
        y = median(span["origin"][1] for span in line if span["text"].strip())
        gap = y - baseline
        if ((line[0]["flags"] & 16 and line[0]["text"].strip() == text)
                or gap > body_size * 1.58 or text.startswith("This note concerns the stated claims in ")):
            break
        if gap < body_size * .78 or abs(line[0]["origin"][0] - last_x) > 2.1:
            return "", "abstract line geometry needs source-fidelity review"
        text_lines.append(text)
        abstract_lines.append(line)
        baseline = y
    else:
        return "", "no unambiguous printed end of the abstract"

    for line in abstract_lines:
        spans = [span for span in line if span["text"].strip()]
        y = median(span["origin"][1] for span in spans)
        if any(abs(span["origin"][1] - y) > .9 or "Blackboard" in span["font"]
               for span in spans):
            return "", "abstract contains raised, lowered or special notation requiring transcription"
    # Keep every visible line-ending hyphen. Joining a word split across lines
    # does not guess whether the typesetter supplied a discretionary hyphen.
    abstract = re.sub(r"-\s*\n\s*", "-", "\n".join(text_lines)).replace("\n", " ")
    if len(abstract.split()) < 15 or not abstract.endswith((".", "?", "!", ".”", ".)")):
        return "", "printed abstract is short or its end is ambiguous"
    if UNSAFE_GLYPHS.search(abstract):
        return "", "abstract contains unresolved characters"
    raw = compact(raw_first)
    selected = compact(abstract)
    if ("Abstract." + selected not in raw and "Abstract:" + selected not in raw):
        return "", "independent PDF text extraction disagrees with the abstract"
    reflowed = text_lines[0]
    for following in text_lines[1:]:
        reflowed = join_pdf_lines(reflowed, following, words)
    return reflowed, ""


def review(content, pymupdf):
    inventory = []
    projection = {}
    released_projection = json.loads(PROJECTION.read_bytes()) if PROJECTION.exists() else {}
    transcriptions = {key: item for key, item in released_projection.items()
                      if item.get("basis") == "checked_math_transcription"}
    for report_id, editions in sorted(content.scholarly_reports.items()):
        for report in editions:
            key = f"{report_id}/v{report['edition']}"
            record = next(case for case in content.records[report["case_id"]]
                          if case["version"] == report["case_version"])
            note = next(item for item in record["technical_notes"] if item["path"] == report["note_path"])
            pdf_path = content.croot / "files" / report["note_path"]
            pdf_digest = sha256_bytes(pdf_path.read_bytes())
            if pdf_digest != note["sha256"]:
                raise ValueError(f"{key}: PDF differs from its public case hash")
            companion_digest = sha256_bytes(
                (content.croot / "scholarly_reports" / f"{key}.json").read_bytes())
            reader = PdfReader(pdf_path, strict=True)
            raw = [page.extract_text() for page in reader.pages]
            with pymupdf.open(pdf_path) as pdf:
                flags = pymupdf.TEXTFLAGS_DICT & ~pymupdf.TEXT_PRESERVE_IMAGES
                lines = pdf_lines(pdf[0], flags)
            start = next((i for i, line in enumerate(lines) if ABSTRACT.match(line_text(line))), None)
            header = " ".join(line_text(line) for line in lines[:start if start is not None else 16])
            title_matches = (title_key(report["title"]) in title_key(header.replace("- ", "")) or
                             title_key(report["title"]) in title_key(header))
            authors = report.get("authors", [note["creator"]])
            author_matches = all(compact(author).casefold() in compact(header).casefold() for author in authors)
            issue = report.get("issued_on", note["date"])
            folios = [line for page in raw for line in page.splitlines() if FOLIO.fullmatch(normalized(line))]
            printed_label = PRINTED_EDITION.search(header) or (PRINTED_EDITION.search(folios[0]) if folios else None)
            version_matches = (printed_label is not None and edition_key(printed_label[2]) ==
                               edition_key(report.get("printed_edition", report["edition"])))
            visible_date = PRINTED_DATE.search(header) or (PRINTED_DATE.search(folios[0]) if folios else None)
            printed_on = (date(int(visible_date[3]), MONTHS.index(visible_date[2]) + 1,
                               int(visible_date[1])).isoformat() if visible_date else None)
            date_matches = printed_on == issue
            public_date = report.get("public_release_date", note["date"])
            folio_dates = {PRINTED_DATE.search(line)[0] for line in folios}
            date_verified = printed_on and printed_on <= public_date and (
                date_matches or (folio_dates == {visible_date[0]} and visible_date[0] in normalized(raw[0])))
            meta = reader.metadata
            reasons = []
            words = source_words(raw, record["work"], report)
            abstract, abstract_failure = extract_abstract(lines, raw[0], words)
            basis = "matching_pdf_text"
            if key in transcriptions:
                transcribed = transcriptions.pop(key)
                if (transcribed["pdf_sha256"], transcribed["companion_sha256"]) != (pdf_digest, companion_digest):
                    raise ValueError(f"{key}: checked transcription needs review against changed source bytes")
                if start is None:
                    raise ValueError(f"{key}: checked transcription has no printed Abstract heading")
                abstract, abstract_failure = transcribed["abstract"], ""
                basis = "checked_math_transcription"
            references, reference_failure = reference_text(raw, words, record["work"].get("doi"))
            if reference_failure:
                reasons.append(reference_failure)
            already_indexable = bool(report.get("full_text_html") or report.get("access") == "author_abstract")
            if not already_indexable:
                if abstract_failure:
                    reasons.append(abstract_failure)
                if not title_matches:
                    reasons.append("printed title could not be reconciled with the companion")
                if not author_matches:
                    reasons.append("printed byline could not be reconciled with the companion")
                if not date_verified:
                    reasons.append("printed issue date could not be reconciled with the companion")
                if not version_matches:
                    reasons.append("printed edition could not be reconciled with the companion")
            disposition = report.get("disposition", "report")
            if disposition not in {"report", "correction"}:
                reasons.append("immutable companion marks this PDF as an alias or non-report")
            if disposition in {"report", "correction"} and not already_indexable and not reasons:
                projection[key] = {"companion_sha256": companion_digest, "pdf_sha256": pdf_digest,
                                   "basis": basis, "abstract": abstract, "references": references,
                                   "printed_on": printed_on, "printed_edition_label": printed_label[0]}
                if key in SCOPED_CLAIMS:
                    claim_id, report_locator, case_locator = SCOPED_CLAIMS[key]
                    source_claim = next((claim for claim in record["claims"] if claim["id"] == claim_id), None)
                    if not source_claim or report_locator not in abstract or case_locator not in source_claim["label"]:
                        raise ValueError(f"{key}: explicit report-to-claim locator no longer agrees")
                    projection[key]["claim_id"] = claim_id
            route = ("released HTML" if already_indexable
                     else "PDF-derived HTML" if key in projection else "PDF")
            inventory.append({"edition": key, "report_number": report["report_number"],
                              "case": report["case_id"], "case_version": report["case_version"],
                              "pdf": note["path"], "companion_sha256": companion_digest,
                              "pdf_sha256": pdf_digest, "title": report["title"],
                              "authors": authors, "issued_on": issue,
                              "public_release_date": report.get("public_release_date", note["date"]),
                              "printed_edition": report.get("printed_edition", note["version"]),
                              "pdf_pages": len(reader.pages), "companion_pages": note.get("pages"),
                              "pdf_metadata_title": meta.title if meta else None,
                              "pdf_metadata_author": meta.author if meta else None,
                              "pdf_metadata_creation_date": meta.get("/CreationDate") if meta else None,
                              "pdf_metadata_title_matches": bool(meta and meta.title and
                                                                 title_key(meta.title) == title_key(report["title"])),
                              "pdf_metadata_author_matches": bool(meta and meta.author and all(
                                  compact(author).casefold() in compact(meta.author).casefold() for author in authors)),
                              "printed_title_matches": title_matches, "printed_author_matches": author_matches,
                              "printed_issue_matches": date_matches, "printed_edition_matches": version_matches,
                              "pdf_printed_on": printed_on,
                              "pdf_printed_edition": printed_label[0] if printed_label else None,
                              "abstract": ("released author abstract" if report.get("access") == "author_abstract"
                                           else basis if abstract else abstract_failure),
                              "references": len(references), "disposition": disposition,
                              "route": route, "limits": reasons})
    if transcriptions:
        raise ValueError("checked transcription has no released report edition")
    return inventory, projection


def legacy_pdf_inventory(content, edition_rows):
    """Account for historically released notes without a scholarly report companion."""
    bound = {row["pdf"] for row in edition_rows}
    notes = {}
    for case_id, versions in content.records.items():
        latest = versions[-1]
        current_notes = {note["path"] for note in latest.get("technical_notes", [])}
        for version in versions:
            for note in version.get("technical_notes", []):
                path = note["path"]
                if path in bound:
                    continue
                if path not in notes:
                    pdf = content.croot / "files" / path
                    digest = sha256_bytes(pdf.read_bytes())
                    if digest != note["sha256"]:
                        raise ValueError(f"{path}: PDF differs from its public case hash")
                    reader = PdfReader(pdf, strict=True)
                    directory = Path(path).parent
                    notes[path] = {
                        "pdf": path, "pdf_sha256": digest, "case": case_id,
                        "case_versions": [], "current_case_version": latest["version"],
                        "current_case_links_pdf": path in current_notes,
                        "same_family_current_pdfs": sorted(item for item in current_notes
                                                           if item != path and Path(item).parent == directory),
                        "pdf_metadata_title": reader.metadata.title if reader.metadata else None,
                        "pdf_metadata_author": reader.metadata.author if reader.metadata else None,
                        "pdf_metadata_creation_date": (reader.metadata.get("/CreationDate")
                                                       if reader.metadata else None),
                        "pdf_pages": len(reader.pages),
                        "printed_author_abstract": any(ABSTRACT.match(normalized(line))
                                                       for line in reader.pages[0].extract_text().splitlines()),
                        "route": "current case PDF" if path in current_notes else "historical case PDF",
                        "missing": "released scholarly report companion for this exact PDF",
                    }
                notes[path]["case_versions"].append(version["version"])
    all_pdfs = set(bound) | set(notes)
    files = content.croot / "files"
    published_pdfs = {p.relative_to(files).as_posix()
                      for p in (files / "technical-notes").rglob("*.pdf")}
    if all_pdfs != published_pdfs:
        raise ValueError("technical note PDF inventory does not reconcile to the published files")
    return [notes[path] for path in sorted(notes)]


def write_json(path, data):
    path.write_bytes((json.dumps(data, ensure_ascii=False, indent=2) + "\n").encode("utf-8"))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--inventory", type=Path, required=True)
    parser.add_argument("--projection", type=Path)
    args = parser.parse_args()
    import pymupdf

    content = Content().load()
    editions, projection = review(content, pymupdf)
    legacy = legacy_pdf_inventory(content, editions)
    write_json(args.inventory, {"report_editions": editions, "pdfs_without_report_companions": legacy})
    if args.projection:
        write_json(args.projection, projection)


if __name__ == "__main__":
    main()
