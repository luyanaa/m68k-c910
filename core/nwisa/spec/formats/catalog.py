"""FormatCatalog interface (toolchain-design §1.6).

Encoding is NOT frozen (B1/B2/B3); this layer is deliberately capability-only.
The checker asks `capability()` and `select_format(bundle_ir)`; no bytes are
produced in T0..T3.  T4/T9 will supply a real provider without changing the
frontend/checker/simulator.
"""

from __future__ import annotations

import abc

# Sentinel returned by select_format when no format can contain the bundle.
NO_FIT = "NO_FIT"


class FormatCatalog(abc.ABC):
    """Pluggable encoding format catalog interface."""

    @abc.abstractmethod
    def capability(self):
        """Return a dict with at least:
           max_ops_per_group, max_ops_per_bundle, imm_ranges,
           temp_index_max, operand_classes_supported, catalog_id.
        """
        raise NotImplementedError

    @abc.abstractmethod
    def select_format(self, bundle_ir):
        """Return format_id string, or NO_FIT if no format can contain it."""
        raise NotImplementedError

    @abc.abstractmethod
    def encode(self, bundle_ir, format_id):
        """Encode a legal bundle to bytes (only after encoding freeze)."""
        raise NotImplementedError

    @abc.abstractmethod
    def decode(self, data):
        """Decode bytes to BundleIR or ILLEGAL (only after encoding freeze)."""
        raise NotImplementedError
