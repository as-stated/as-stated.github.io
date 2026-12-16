# As Stated repository instructions

Read [README.md](README.md) before making changes. This repository contains the public website and released evidence. The private project-control workspace is authoritative for discoveries, scientific status, editorial policy and release authorization. When working on the research project, read its root AGENTS.md, START_HERE.md, active editorial and mathematical presentation standard, and applicable release procedure. If that workspace is unavailable, prepare code or local previews only; do not infer authorization to publish new findings or bypass release checks.

## Writing

- Lead with the strongest defensible mathematical result and its evidence. Use precise, confident, natural academic prose, simple verbs and a clear hierarchy of ideas.
- Review every changed sentence, heading, label and caption in context. Remove formulaic AI-style prose, apologies, generic hedges, artificial contrasts, repetitive caveats, empty significance claims, unnecessary transitions and internal workflow narration.
- State each material qualification once where it matters. Preserve the exact claim, assumptions, scope, status, source version, citations, numbers, evidence provenance and AI-use disclosure. Authority comes from precision, not overstatement. Results pages should emphasize completed work, rather than unrun experiments.

## Report catalogue

One stable report family, one catalogue row, latest edition only. Never add a separate catalogue-wide archive of superseded reports, even a collapsed one. Earlier editions and exact released predecessor PDFs belong in the individual report's Version history; preserve permanent URLs, citations, PDF bytes and supporting cases. Test exact catalogue membership and historical edition reachability.

## Mathematics and presentation

- Keep mathematical notation in editable LaTeX. Use the existing supported inline and display delimiters and pinned LaTeX-to-MathML renderer described in README.md, including mathml.render for new mathematical copy in static pages. Respect plain-text fields and immutable legacy renditions.
- Compare every new or changed expression with the source: subscripts, superscripts, grouping, signs, Greek symbols, fractions, quantifiers, inequalities and equation references.
- Build and inspect actual rendered output at desktop and narrow mobile widths. Check glyphs, escaping, unintended question marks, clipping, wrapping and equation scrolling. For new or revised PDFs, compile and visually inspect every page. A successful build is not a substitute for reading the mathematics.
- Preserve UTF-8 source and add focused regression tests for recurring rendering or encoding defects.

## Release

Preserve immutable released versions and their manifests. Keep private research, correspondence, credentials and local paths out of this public repository. Follow the existing README deployment workflow, including private release controls, tests, build, pre-push guard and live-site audit. Record actual editorial and rendering checks in the existing review or handoff; do not introduce another approval layer.
