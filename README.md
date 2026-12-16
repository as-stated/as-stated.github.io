# As Stated

Independent verification of mathematical research.
*What was claimed. What was tested. What survived.*

Source for the public website at <https://as-stated.github.io/>.

**Current status: production with real released records.** The site is built from the `published` channel.
The first real record is `TA-2026-001`, a negative deep audit of Kamada and Kojima (2018). This repository
holds production code and real approved public data only.

## Contents

| Path | Purpose |
| --- | --- |
| `build.py` | Static site builder and release checker (Python 3.12+; standard library plus pinned build dependencies). |
| `release_safety.py` | CI and local pre-push checks for immutable history, live-source freshness, private authorization, canonical status, and owner holds. |
| `mathml.py` | Build-time mathematics for schema-2 and schema-3 records: delimiter checks and validation of the converted MathML. |
| `requirements.txt` | Build dependencies, pinned to exact versions and SHA-256 hashes. |
| `site.json` | Production configuration: name, descriptor, URLs, owner, channel, optional pages. |
| `static/` | Stylesheet, script (filters and copy buttons; every page works without it), favicon. |
| `content/published/` | Public records allowed by the current operating model, each with an exact SHA-256 release manifest. |
| `tests/` | Unit, release-gate, statistics, link, leak and layout tests. `tests/fixtures.py` generates their data in a temporary folder at run time; none of it is stored here. |
| `.github/workflows/deploy.yml` | Tests, builds and deploys to GitHub Pages. |

## Local use

Requirements: Python 3.12 or later, and the pinned build dependencies:

```
python -m pip install --require-hashes -r requirements.txt
```
The layout tests also need Microsoft Edge or Google Chrome; they are skipped if neither is installed.

```
python -m unittest discover -s tests -v
python build.py build --pretty-urls --out _site
python -m http.server 8000 --directory _site
```

`python build.py build` without `--pretty-urls` writes `dist/` with links that also work when the files
are opened directly from disk. `python build.py check` verifies releases and statistics without writing pages.

## How publication is controlled

1. **Exact release manifests.** Every real record version is built only if a release statement names its exact
   SHA-256. Statistics snapshots are currently blocked by the release guard. Editing a released file without a matching
   new version makes the build fail.
2. **Real content only.** The build reads only `content/published` and refuses anything flagged as not real.
3. **Private release control.** The existing private release record binds the exact JSON bytes to canonical claim and
   event evidence, per-claim readiness, the applicable authorization, and a complete hash inventory of owner-hold notes.
   It is not copied here.
4. **Leak scan.** Every build scans generated text and PDF searchable text, metadata, annotations, form fields, and
   embedded file names and supported contents for local paths, sync-folder names, e-mail addresses and credential patterns (the single authorised public contact link on Governance & People is allowed).
   Unsupported opaque attachments are refused; the five exact existing C2PA manifest pairs are retained by hash and raw-byte
   scanned. Raster-only image text is not OCR scanned. A release-specific private denylist can add terms that must remain private.
   The public operator README files are also checked by tests so local control paths stay out of this repository.
5. **Deployment freshness.** Before any push, the local guard compares the checkout with the real remote and requires a
   hashed live-audit marker. It validates every public addition since that deployed source. GitHub Actions separately
   checks the full immutable history and confirms that a deployment commit is still the real remote `main`. Actions
   cannot read the private project-control release files.

## Deployment workflow

1. Stage and review the intended changes. Run the tests and build locally; inspect the pages.
2. Commit locally so the worktree is clean, then run `python release_safety.py pre-push --control-root "<project-control-root>" --deployment-dir "<project-control-root>\05_Website\Deployment"`.
   The guard fetches the actual remote, rejects stale or ambiguous state, requires current hashed live-audit evidence,
   checks every unpublished public addition since that audited commit, and validates private release and hold controls.
3. Push only after the guard passes. If the live-state marker is missing or the audit fails, leave the commit local.
4. GitHub Actions runs the tests, checks immutable public history, builds the site (verifying every release manifest) and
   uploads the result. Only a push to `main` deploys; `workflow_dispatch` runs checks but does not deploy.
5. Immediately before deployment, the workflow confirms that the built commit is still the real remote `main`.
6. Check <https://as-stated.github.io/> and a nested page (for example a case record) over HTTPS, run the live audit, and
   record the source commit, run ID and hashed audit evidence.

Pull requests run the tests and build but never deploy.

## Related projects

The public directory is maintained in the RELATED_PROJECTS collection in build.py. Check each description and link against the project's public sources; keep descriptions concise and distinguish independent initiatives from actual affiliations. Definitions retains its original route and is linked from Methodology.

## Governance & People

The governance page is maintained in render_governance in build.py and linked from the main navigation and About. Publish individual names and roles only with explicit appointment and public-listing consent. Keep the private recruitment register and correspondence outside this repository. Distinguish existing work from proposed directions.

## Optional pages

`site.json` → `pages` switches on pages that are kept but not shown:

- `"statistics": true` builds the Statistics page from released snapshots and adds it to the navigation. Leave it
  off until enough real records are released for the counts to be useful.
- `"updates": true` builds a project-wide updates log and Atom feed. Case-specific revisions, author responses and
  corrections live in each case's history instead.
- `"benchmark": true` enables the Results page at the stable benchmark URL, with the current public claim inventory
  and the frozen formal-verification collection. The prospective evaluation design belongs in the research programme.
  Its single Reproducibility archive link opens benchmark/reproducibility/, generated from the hash-validated
  formal_checks of released records (including historical versions). Identical carried-forward scopes and shared
  source ZIPs are deduplicated. Publish new bundles through the ordinary record and evidence release process;
  never append individual bundle links or campaign-by-campaign reproduction paragraphs to the benchmark template.
  The archive is not the frozen scientific benchmark selection; keep that selection and its counts independently reviewed.
- `"request_verification": true` enables the claim-level author-request pilot and its neutral version-linked badge concept.
  It uses the existing contact route; it does not accept submissions or issue certificates automatically.

For an offline review build, run `python build.py build --out _site` and open `_site/index.html`.
Do not include private research tooling, data or previews in a public commit.


## Test data

Tests call `tests/fixtures.py`, which builds a temporary project with generated records, statistics and
manifests, and runs them through the same published channel the site uses. It stores nothing in this repository.

## Schema 2 and 3 records and mathematics

Released schema-1 and schema-2 records are never reinterpreted. New public versions use `"schema": 3`, which retains the
schema-2 claim checks and adds:

- **Primary claim and unresolved context.** `primary_claim_id` identifies the record's principal claim. An unresolved
  claim in a new record needs `unresolved_context.anchor_claim_id` pointing to that same-paper primary positive claim.
  The contextual claim must be secondary; it cannot determine or support the positive finding. A prior-public correction
  uses `publication_revision` instead of the context field.
- **Status corrections.** `publication_revision` records the immediate prior version and status, current status, exact
  prior JSON SHA-256 and reason. Every correction chain must trace to an originally public Open finding and keep each
  prior version and manifest unchanged. Changelog `revision_type` distinguishes programme error correction, superseding
  evidence and material narrowing; only an actual programme error sets `our_correction`. Rejected former findings render
  as status corrections, not new negative audits.
- **Carried corrected status.** When a later version leaves a corrected claim unchanged, `status_provenance` records its
  current status and the version that established it. The builder verifies that pointer against the immutable correction
  history and renders the status as carried forward, not as a new correction or an unresolved context claim.
- **Outreach.** Record-level `outreach.status` may state `not_contacted`,
  `awaiting_substantive_response`, and `substantive_response_received`. Absence is omitted, and `Open` never implies an
  outreach state. Canonical outreach is optional in the public record: omission never gates release. If included, its
  status must match the latest canonical event for each case; `note_drafted` supports `not_contacted`, while states
  without a safe public equivalent must be omitted. Schema-3 author responses carry factual position fields only; they
  cannot contain correspondence summaries, identities, or correspondence text. A private-human-confirmation evidence
  item uses fixed public wording.

- **Status.** Each defect is `open` or `confirmed`. Open is a published finding that has not received the optional
  Confirmed label. Confirmed needs at least two kinds of evidence, one of them human. The build checks that label is
  backed by the evidence; whether a finding meets the research standard is decided upstream, not here.
- **Evidence and author responses.** `evidence` lists only checks that took place. A written author agreement is never
  evidence: it is the claim's `author_response`, and `counts` is true only for an original written agreement.
- **Mathematics.** Write `\( ... \)` for inline and `\[ ... \]` for display formulas in mathematical fields (statement,
  conditions, quantifiers, gist, summary, witness, argument, not_claimed, repair_note, covers, assessment, evidence
  detail). Other fields are plain text. Dollar signs are refused: write money in words. Formulas are converted at build
  time by the pinned latex2mathml into MathML, with the TeX kept in an annotation. The build refuses delimiters that do not
  balance, line breaks, unknown environments, links, styling, and any output outside MathML Core.

Schema-2 records may also list versioned As Stated technical-note PDFs. Each entry gives its creator, date, version,
SHA-256, rights statement, stable `technical-notes/.../vX.Y.pdf` path and optional page count. The build verifies the
exact PDF bytes and renders one direct-open `Read technical note (PDF)` link with the date and, when known, page count.
Other integrity and rights metadata remains in the record JSON and release manifest. The page remains useful without an
inline PDF viewer; corrections use a new version and path.

## Publishing a real record

For an initial Open positive, the standing release authorization applies after the complete case-specific release review
passes; no separate `publish` instruction is required. An active owner hold blocks that default. New Confirmed positives
and named negative audits retain their case-specific `publish` instruction. A correction to a previously public Open
finding uses the standing correction authorization and must match the verified deployed version.

For any new public record version:

1. Add the exact public record under `content/published/records/<ID>/vX.Y.json`.
2. Add the matching SHA-256 release statement under `content/published/releases/`.
3. Add the machine-readable `ASSTATED_RELEASE_CONTROL_V1` block to the same private release record. It binds
   `record_sha256` to the exact JSON bytes, maps every public claim and evidence item to current canonical IDs/events,
   records per-claim readiness and authorization, and inventories every Markdown note under the case's `Publication/`
   and `04_Publication/Reviews/`. A changed or unclassified note blocks a push. A lifted hold needs a later dated
   resolution note tied to this paper.
4. Run tests and a production build with the release-specific private denylist; inspect generated pages.
5. Review and commit locally, then run the pre-push guard above. Push only if source, canonical state, live deployment,
   exact release bytes and holds pass.
6. Verify deployment, run the live-site audit and record the source commit, run ID, and audit-evidence hash in
   `05_Website/Deployment/`. A corrective version requires every predecessor in its lineage to remain in the verified
   live deployment; prior versions stay addressable.

Nothing in the private research archive is copied here automatically.

## Scholarly report editions

Report-specific title and abstract text live in immutable companions at
`content/published/scholarly_reports/<report-id>/v<edition>.json`, each bound by its own release manifest. A companion
identifies one exact published case version and one released technical-note PDF. Its report ID and edition distinguish
the citable report from the evolving case record. The case record and PDF remain the source for the creator, release
date, report version, path, rights and file hash; issue information for the cited source paper is stored with the report
description only when verified. The builder joins these inputs and generates the HTML, metadata tags, references, index
entry and citation together. No report metadata is repeated in `site.json`.

Schema-v2 companions distinguish reports, corrections, presentation aliases and superseded editions. They also separate
author abstracts from direct searchable PDFs and full-text HTML; no editorial summary is presented as an author-written
abstract. A full-text HTML artifact is sanitized, self-contained, hash-bound, and followed by its ordered References
section. The three historical schema-v1 pilots remain compatible and their curated abstracts are labelled “As Stated
scope summary.”

For new full-text HTML, keep formulas as editable TeX escaped for HTML:
use a span with class report-tex-inline for inline formulas, or a div with
class report-tex-display for display formulas. The build applies the same pinned
strict LaTeX-to-MathML conversion as case records. Do not embed equation images.
Existing released TeX/image and source-checked plain-text fragments are kept
byte-for-byte; their rendering is projected from exact hash-bound transcriptions
through the pinned renderer. Unreviewed equation images fail the report build.


Each edition normally has a permanent version-specific HTML and PDF URL. TECP v1.0 keeps its deployed family URL
`technical-notes/tecp-candidate-pooling/` as the canonical landing page; its former `v1.0.html` address is a noindex
compatibility link without citation metadata. Future editions keep versioned URLs. Other report-family URLs are
non-indexed gateways, and presentation aliases and superseded editions are excluded from report indexing. A case update
automatically regenerates the current-case notices and every dependent view from the newest public case version. It does
not change the abstract provenance, byline, report date or report PDF, and needs no scholarly companion update. Preparing
a genuinely new report or report edition requires its companion, exact manifest and a hash-bound private metadata review
addendum in the existing `04_Publication/Release_Records` inventory. That addendum checks source consistency; it does not
replace case-level scientific review or publication authorization. The private project path and review record are never
copied to this repository.

### PDF-derived landing pages

An edition already bound to a released PDF and report companion can use the
printed author abstract and references at its existing HTML address. The
projection in `report_source_text.json` binds those excerpts to both source
hashes. Source-marked dates and editions are shown separately from the public
release date and file edition. The PDF and exact supporting case version stay
available, together with a link to the current case.

To regenerate the eligibility inventory and compare the projection, install
PyMuPDF in the operator environment alongside the pinned build dependencies and
run:

```sh
python report_sources.py --inventory report-eligibility.json --projection report-source-text.new.json
```

The inventory covers all report companions and case-linked technical-note PDFs
without companions. The command preserves checked mathematical transcriptions
only for the exact hashes they were reviewed against. It gives the reason for
keeping each remaining edition on the existing PDF route. Check any new
transcription against the rendered PDF and render its mathematical notation
before changing the projection. A revised source report goes through the
existing release procedure.

## Licence

Code: MIT (see `LICENSE`). Text and data on the site: CC BY 4.0.
