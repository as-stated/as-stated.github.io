"""Claim history and external correction links derived from verified releases."""

from html import escape
import json


RESPONSE_LABELS = {
    "agrees": "Agrees",
    "partly_agrees": "Partly agrees",
    "disagrees": "Disagrees",
}
FINDING_LABELS = {
    "open": "Open",
    "confirmed": "Confirmed",
    "unresolved": "Unresolved",
    "rejected": "Rejected",
    "no_defect_found": "No defect found",
}
REVISION_LABELS = {
    "error_correction": "As Stated correction",
    "superseding_evidence": "Superseding evidence",
    "material_narrowing": "Narrowed finding",
}
CORRECTION_LABELS = {
    "announced": "Source-paper correction announced",
    "author_supplied": "Author-supplied source-paper correction recorded",
    "public_revision_verified": "Verified public source-paper revision recorded",
    "formal_correction_published": "Published source-paper correction recorded",
}


def claim_history(records, claim_id, claim_view):
    """Project the observed changes for this claim in release order.

    An edition date dates the public record. A source correction's own date is
    retained separately. The case history and case-level outreach are outside
    this projection because their entries have no claim identifier.
    """
    entries = []
    previous = None
    for record in records:
        claim = next((claim for claim in record["claims"] if claim["id"] == claim_id), None)
        if claim is None:
            continue
        version = record["version"]
        view = claim_view(record, claim)
        finding = view["status"] or view["outcome"]
        response = claim.get("author_response") or {}
        source = claim["vor_check"]
        evidence = view["evidence"]
        formal = [check for check in record.get("formal_checks", []) if check.get("claim_id") == claim_id]
        correction = record.get("correction") or {}
        correction = ({key: correction.get(key) for key in ("type", "date", "state", "relation", "doi", "attribution")}
                      if claim_id in correction.get("claims", []) else None)
        evidence_keys = sorted(json.dumps(check, sort_keys=True) for check in evidence)
        formal_keys = sorted(json.dumps(check, sort_keys=True) for check in formal)
        changes = []
        if previous is None:
            changes.append({"kind": "first_public_release", "finding": finding})
        else:
            revision = claim.get("publication_revision")
            if revision:
                change = next((change for change in record["changelog"] if change["version"] == version), {})
                changes.append({"kind": "finding_revision", "revision_type": change.get("revision_type"),
                                "from_version": revision["from_version"], "from_status": revision["from_status"],
                                "to_status": revision["to_status"], "prior_sha256": revision["prior_sha256"],
                                "reason": revision["reason"]})
            elif finding != previous["finding"]:
                changes.append({"kind": "finding_status", "from_version": previous["version"],
                                "from_status": previous["finding"], "to_status": finding})
            if source != previous["source"]:
                changes.append({"kind": "source_check", "level": source["level"]})
            if evidence_keys != previous["evidence"]:
                changes.append({"kind": "evidence", "types": sorted({check["type"] for check in evidence})})
        if formal and (previous is None or formal_keys != previous["formal"]):
            changes.append({"kind": "formalization"})
        prior_response = previous["response"] if previous else {}
        position = response.get("position")
        if position in RESPONSE_LABELS:
            if position != prior_response.get("position"):
                changes.append({"kind": "author_position", "position": position})
            elif any(key in response and response[key] != prior_response.get(key)
                     for key in ("responder", "basis", "counts", "covers", "assessment")):
                changes.append({"kind": "author_response_detail", "position": position})
        if correction and (previous is None or correction != previous["correction"]):
            changes.append({"kind": "source_paper_correction",
                            "state": correction["state"] or "formal_correction_published",
                            "type": correction["type"], "date": correction["date"],
                            "relation": correction["relation"], "doi": correction["doi"],
                            "attribution": correction["attribution"]})
        if changes:
            entries.append({"version": version, "released": record["released"], "changes": changes})
        previous = {"version": version, "finding": finding, "response": response, "source": source,
                    "evidence": evidence_keys, "formal": formal_keys, "correction": correction}
    return entries


def _finding_label(key):
    return escape(FINDING_LABELS.get(key, key))


def _render_change(change, link, version, evidence_labels, source_levels, format_date):
    kind = change["kind"]
    if kind == "first_public_release":
        return f"First public release. {_finding_label(change['finding'])}."
    if kind in {"finding_revision", "finding_status"}:
        before, after = change["from_status"], change["to_status"]
        transition = (f"{_finding_label(before)} to {_finding_label(after)}" if before != after
                      else f"Status remained {_finding_label(after)}")
        label = REVISION_LABELS.get(change.get("revision_type"), "Finding status")
        prior = change["from_version"]
        reason = f" {escape(change['reason'])}" if change.get("reason") else ""
        return (f"{label}. {transition}.{reason} "
                f'<a href="{link(prior)}">Version {escape(prior)}</a> records the prior finding.')
    if kind == "author_position":
        return f"Recorded author position. {RESPONSE_LABELS[change['position']]}."
    if kind == "author_response_detail":
        return "Updated the published details of the author response."
    if kind == "source_paper_correction":
        label = CORRECTION_LABELS[change["state"]]
        if change["state"] == "public_revision_verified" and change["type"] == "author_note":
            label = "Public author correction note recorded"
        return f'{label}. {escape(format_date(change["date"]))}. <a href="{link(version, "corrections")}">Correction details</a>.'
    if kind == "source_check":
        return f"Source review updated. {escape(source_levels[change['level']].capitalize())}."
    if kind == "evidence":
        labels = ", ".join(escape(evidence_labels[key]) for key in change["types"])
        return f"Updated the checks recorded for this claim. {labels}." if labels else "Updated the checks recorded for this claim."
    if kind == "formalization":
        return f'<a href="{link(version, "formal-checks")}">Machine-checked Lean formalization recorded</a>.'
    raise ValueError(f"Unknown claim history change {kind}")


def render_claim_history(site, page, record, claim_id, claim_view, evidence_labels, source_levels, format_date):
    """Render a collapsed timeline through the edition currently being read."""
    case_id = record["public_id"]
    versions = site.c.records[case_id]
    end = next(i for i, edition in enumerate(versions) if edition["version"] == record["version"]) + 1
    entries = claim_history(versions[:end], claim_id, claim_view)
    if not entries or not any(change["kind"] != "first_public_release" for entry in entries for change in entry["changes"]):
        return ""

    def link(version, anchor=claim_id):
        url = site.href(page, f"cases/{case_id}/v{version}/")
        return escape(f"{url}#{anchor}", quote=True)

    items = []
    for entry in reversed(entries):
        version = entry["version"]
        changes = "".join(
            f"<li>{_render_change(change, link, version, evidence_labels, source_levels, format_date)}</li>"
            for change in entry["changes"]
        )
        date = escape(format_date(entry["released"]))
        items.append(f'<li><a href="{link(version)}">Version {escape(version)}</a> · {date}<ul>{changes}</ul></li>')
    return f'<details class="claim-history" id="{escape(claim_id)}-history"><summary>Claim history</summary><ol>{"".join(items)}</ol></details>'


# This public source and its scope were checked against this exact release.
_CORRECTION_CASE = "TA-2026-177"
_CORRECTION_VERSION = "1.1"
_CORRECTION_CLAIM = "c1"
_CORRECTION_RELEASE_SHA256 = "dcc59c14668494dba269dba645f947376c0a31d7d1ca692b10cc8881a36f52bf"
_CORRECTION_PDF_SHA256 = "5acc97dc19cfe902dfc5460328098e6016bddade53b0544dfd999972c47f2205"
_CORRECTION_HREF = "https://maxkasy.github.io/home/files/papers/adaptive_welfare_correction.pdf"
_CORRECTION_ANCHOR = (
    f'<a href="{_CORRECTION_HREF}" data-pdf-sha256="{_CORRECTION_PDF_SHA256}" '
    f'data-record-sha256="{_CORRECTION_RELEASE_SHA256}">Read the author correction (PDF)</a>'
)
_CORRECTION_PAGES = {
    f"cases/{_CORRECTION_CASE}/index.html",
    f"cases/{_CORRECTION_CASE}/v{_CORRECTION_VERSION}/index.html",
}


def correction_pdf_link(record, digest):
    """Return the reviewed anchor for the exact public correction edition."""
    correction = record.get("correction") or {}
    if (record["public_id"], record["version"], digest) == (
            "TA-2026-120", "1.1", "6316a7f2cfe1404838c14f1a186962b1265280406e66248caebb515637aea8bc"):
        if (correction.get("state") == "public_revision_verified"
                and correction.get("type") == "author_note" and correction.get("claims") == ["c1"]
                and any(claim["id"] == "c1" for claim in record["claims"])):
            return (
                '<a href="https://psantanna.com/files/DiD_CC_erratum.pdf" '
                'data-pdf-sha256="82693626a0ae47e720943090eb85cdf832969a9ed15cf8a3f37a46e8ad9bd2bf" '
                'data-record-sha256="6316a7f2cfe1404838c14f1a186962b1265280406e66248caebb515637aea8bc">'
                'Read the author erratum (PDF)</a>'
            )
        return ""
    if (record["public_id"], record["version"], digest) != (
            _CORRECTION_CASE, _CORRECTION_VERSION, _CORRECTION_RELEASE_SHA256):
        return ""
    if correction.get("state") != "public_revision_verified" or correction.get("type") != "author_note":
        return ""
    if correction.get("claims") != [_CORRECTION_CLAIM] or not any(
            claim["id"] == _CORRECTION_CLAIM for claim in record["claims"]):
        return ""
    return _CORRECTION_ANCHOR


def local_home_scan_text(text, page):
    """Mask only the reviewed anchor for the local-home path regex.

    The original text remains the input to every other scan, including the
    release denylist and email checks. Duplicate anchors have no exception.
    """
    if page in _CORRECTION_PAGES and text.count(_CORRECTION_ANCHOR) == 1:
        return text.replace(_CORRECTION_ANCHOR, _CORRECTION_ANCHOR.replace(_CORRECTION_HREF, "#public-author-correction"), 1)
    return text
