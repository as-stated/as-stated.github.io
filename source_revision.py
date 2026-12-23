"""Shared lineage rule for evidence updates to an originally confirmed finding."""

def confirmed_source_update(prior, current, claim_id, prior_digest):
    """Allow only a verified source update, preserving the mathematical claim."""
    if prior.get("public_id") != "TA-2026-008" or claim_id != "c1":
        return False
    if prior.get("schema") not in (2, 3) or current.get("schema") != 3:
        return False
    if prior_digest != "728a5d740be2be231c64ed203f684da8802a32a33af7ac9150a6b5d7c03846a4" or prior.get("public_id") != current.get("public_id") or prior.get("work") != current.get("work"):
        return False
    before = next((c for c in prior["claims"] if c["id"] == claim_id), None)
    after = next((c for c in current["claims"] if c["id"] == claim_id), None)
    if not before or not after or before.get("publication_revision") or before.get("status_provenance"):
        return False
    correction = current.get("correction") or {}
    revision = after.get("publication_revision") or {}
    change = next((c for c in current["changelog"] if c["version"] == current["version"]), {})
    if not (before["result"].get("status") == after["result"].get("status") == "confirmed"
            and before["result"].get("outcome") == "defect_found"
            and revision.get("from_status") == revision.get("to_status") == "confirmed"
            and revision.get("from_version") == prior["version"]
            and revision.get("prior_sha256") == prior_digest
            and change.get("revision_type") == "superseding_evidence"
            and (prior.get("correction") or {}).get("state") == "announced"
            and correction.get("state") == "public_revision_verified"
            and claim_id in correction.get("claims", [])):
        return False
    # Drop only the obsolete verification disclaimer. Compare all other content.
    def science(claim):
        return {k: v for k, v in claim.items()
                if k not in {"publication_revision", "author_response", "evidence"}}
    expected = science(before)
    result = dict(expected["result"])
    obsolete = "A revised arXiv version has been independently verified in this record."
    result["not_claimed"] = [v for v in result["not_claimed"] if v != obsolete]
    return {**expected, "result": result} == science(after)
