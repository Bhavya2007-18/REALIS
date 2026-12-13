"""REALIS Canonical Intermediate Representation (IR) & Dependency Versioning."""

from .versioning import (
    DOMAIN_DEPENDENCIES,
    canonical_json,
    compute_dependency_hashes,
    compute_result_hash,
    compute_stale_domains,
    sha256_hex,
)

__all__ = [
    "DOMAIN_DEPENDENCIES",
    "canonical_json",
    "compute_dependency_hashes",
    "compute_result_hash",
    "compute_stale_domains",
    "sha256_hex",
]
