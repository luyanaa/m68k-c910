"""Shared spec-table metadata helpers for the NWISA generator.

The generator treats `nwisa_spec.py` as the single machine-readable fact
source.  Version/hash recorded in every meta.json is derived from that file.
"""

from __future__ import annotations

import hashlib
import os

from nwisa.spec import nwisa_spec as SPEC
from nwisa.spec.formats.logical import LogicalProvider

GENERATOR_VERSION = "nwisa-gen-1.0.0"


def spec_hash():
    path = os.path.abspath(SPEC.__file__)
    with open(path, "rb") as f:
        return hashlib.sha256(f.read()).hexdigest()


def catalog_id():
    return LogicalProvider().capability()["catalog_id"]


def spec_meta():
    return {
        "spec_version": SPEC.SPEC_VERSION,
        "spec_hash": spec_hash(),
        "generator_version": GENERATOR_VERSION,
        "catalog_id": catalog_id(),
    }
