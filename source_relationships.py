"""Source relationships verified against public release bytes and public authorities."""

ARXIV_RELATIONSHIPS = {
    "TA-2026-008": ("1.2", "728a5d740be2be231c64ed203f684da8802a32a33af7ac9150a6b5d7c03846a4",
                    "2208.04433", "https://doi.org/10.52202/068431-1256"),
    "TA-2026-041": ("1.0", "c0ec5ed57bcc5264e00e3168addcd2312f1803906d3918c8bf855a63cb3b94bf",
                    "2603.09048", "https://api.datacite.org/dois/10.4230/lipics.socg.2026.20"),
    "TA-2026-059": ("1.0", "fc4a3218d2e9412a65c9843a9ff693f8c023239d2d6a5758a0735d61fcaf7ff8",
                    "2501.00207", "https://api.datacite.org/dois/10.4230/lipics.stacs.2025.73"),
    "TA-2026-091": ("1.1", "3e4d60e60e5470863267ed7d67d5b19c2836c5fc516d162b650121231977df4e",
                    "2502.13636", "https://api.datacite.org/dois/10.4230/lipics.esa.2025.79"),
    "TA-2026-136": ("1.0", "8202238133711e3d214f9535db257c3197150d484f6fe411a74d3fbfa7547b45",
                    "2502.14611", "https://api.datacite.org/dois/10.4230/lipics.wads.2025.15"),
    "TA-2026-197": ("1.0", "b4d7ef01c8d23837e3128bba88ddb0e81ab755ec4c2d1a1cda84cbe868a5c652",
                    "2502.08267", "https://api.datacite.org/dois/10.4230/lipics.icalp.2025.127"),
    "TA-2026-212": ("1.0", "80fc1ee2495ffd661fe4bf0664208ca9a07d6c7b2ea9bb96714e0785778ecbb0",
                    "2309.01889", "https://doi.org/10.1017/S0266466625100248"),
}

SAME_PAPER = {
    "10.1007/s00285-025-02200-5": ("TA-2026-121", "TA-2026-141"),
    "10.3934/mbe.2026098": ("TA-2026-128", "TA-2026-142"),
}

VERIFIED_ON = "2026-12-16"


def related_preprint(content, record):
    case = record["public_id"]
    relation = ARXIV_RELATIONSHIPS.get(case)
    if not relation:
        return None
    version, digest, arxiv_id, source = relation
    if ("record", case, version, digest) not in content.verified:
        return None
    frozen = next((item for item in content.records.get(case, []) if item["version"] == version), None)
    if not frozen or record["work"] != frozen["work"]:
        return None
    return {"role": "related_preprint", "arxiv_id": arxiv_id, "url": "https://arxiv.org/abs/" + arxiv_id,
            "identity_source": source, "verified_on": VERIFIED_ON}


def same_paper_records(content, record):
    """Retain separate record identities for claims investigated in separate audits."""
    work = record["work"]
    doi = (work.get("doi") or "").casefold()
    group = SAME_PAPER.get(doi, ())
    if record["public_id"] not in group:
        return ()
    return tuple(case for case in group if case != record["public_id"] and content.records.get(case)
                 and content.records[case][-1]["work"] == work)
