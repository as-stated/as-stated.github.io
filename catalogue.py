"""Build a versioned discovery catalogue from the exact public case record files."""

from collections import Counter
import json
import re
import unicodedata

from source_relationships import related_preprint, same_paper_records


CATALOGUE_PATH = "data/catalogue/v1.json"

# Phrases document subject matter present in the released title or claim locator.
# They describe the language of the record, without inferring its methods or result.
TOPIC_PHRASES = {
    "conformal_prediction": ("Conformal prediction", r"conformal prediction"),
    "convexity": ("Convexity and nonconvexity", r"(?:non[ -]?)?convex(?:ity)?"),
    "differential_privacy": ("Differential privacy", r"differential(?:ly private| privacy)"),
    "distributionally_robust_optimization": ("Distributionally robust optimization", r"distributionally robust optimi[sz]ation"),
    "equilibrium": ("Equilibrium", r"equilibri(?:um|a)"),
    "fixed_point": ("Fixed points", r"fixed[- ‑–]points?"),
    "identification": ("Identification", r"(?:non[ -]?)?identification"),
    "lyapunov": ("Lyapunov", r"lyapunov"),
    "markov_chain": ("Markov chains", r"markov chains?"),
    "martingale": ("Martingales", r"martingales?"),
    "reinforcement_learning": ("Reinforcement learning", r"reinforcement learning"),
    "regret": ("Regret", r"regret"),
    "submodularity": ("Submodularity", r"submodular(?:ity)?"),
}


def topic_terms(work, claim):
    sources = (
        ("claim.label", claim["label"]),
        ("work.title", work["title"]),
    )
    tags = []
    for code, (_, expression) in TOPIC_PHRASES.items():
        for field, text in sources:
            match = re.search(rf"\b(?:{expression})\b", unicodedata.normalize("NFC", text), re.IGNORECASE)
            if match:
                tags.append({"id": code, "field": field, "text": match.group()})
                break
    return tags


def catalogue(site, claim_view, finding_family):
    """Serialize only public release fields, their edition anchors, and derived tags."""
    cases = []
    digests = {(case_id, version): digest for kind, case_id, version, digest in site.c.verified if kind == "record"}
    version_counts = Counter()
    base = site.cfg["base_url"]
    for case_id, versions in sorted(site.c.records.items()):
        editions = []
        for record in versions:
            version = record["version"]
            case_path = f"cases/{case_id}/v{version}/"
            record_path = f"data/records/{case_id}/v{version}.json"
            digest = digests[(case_id, version)]
            claims = []
            for claim in record["claims"]:
                claim_id = claim["id"]
                view = claim_view(record, claim)
                terms = topic_terms(record["work"], claim)
                claims.append({
                    "id": claim_id,
                    "label": claim["label"],
                    "source_locator": claim["page"],
                    "url": base + case_path + "#" + claim_id,
                    "statement_kind": claim["kind"],
                    "role": claim["role"],
                    "status": view["status"],
                    "outcome": view["outcome"],
                    "finding_family": finding_family(claim)[0],
                    "topic_terms": terms,
                    "source_research_method": None,
                })
                version_counts["claim_entries"] += 1
            editions.append({
                "version": version,
                "released": record["released"],
                "case_url": base + case_path,
                "record_url": base + record_path,
                "record_sha256": digest,
                "claims": claims,
            })
            version_counts["case_editions"] += 1
        latest = versions[-1]
        work = latest["work"]
        cases.append({
            "id": case_id,
            "current_url": base + f"cases/{case_id}/",
            "current_version": latest["version"],
            "source": {name: work.get(name) for name in ("title", "authors", "year", "venue", "doi", "source_url")},
            "track": latest["track"],
            "related_preprint": related_preprint(site.c, latest),
            "other_case_ids_for_paper": same_paper_records(site.c, latest),
            "editions": editions,
        })

    payload = {
        "schema_version": 1,
        "as_of": max((edition["released"] for case in cases for edition in case["editions"]), default=None),
        "provenance": "As Stated public case record releases. Each edition cites its exact record and SHA-256.",
        "classification": {
            "statement_kind": "Value recorded in each released claim.",
            "track": "Research field recorded in the current case release.",
            "topic_terms": "Exact controlled phrase in the released paper title or claim label. Empty means no controlled phrase matched.",
            "source_research_method": "Null means the catalogue does not independently classify the original paper's method.",
            "topics": {code: label for code, (label, _) in TOPIC_PHRASES.items()},
        },
        "counts": {
            "case_records": len(cases),
            "current_claims": sum(len(case["editions"][-1]["claims"]) for case in cases),
            **version_counts,
        },
        "cases": cases,
    }
    return json.dumps(payload, ensure_ascii=False, separators=(",", ":")) + "\n"
