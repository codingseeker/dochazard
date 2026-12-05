from __future__ import annotations

import hashlib

__all__ = ["make_correlation_id"]


def make_correlation_id(
    *,
    seed: int,
    campaign_id: str,
    module_id: str,
    artifact_sha256: str,
) -> str:
    material = str(seed) + "\x00" + campaign_id + "\x00" + module_id + "\x00" + artifact_sha256
    return hashlib.sha256(material.encode("utf-8")).hexdigest()[:32]
