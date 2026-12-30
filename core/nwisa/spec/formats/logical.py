"""LogicalProvider: architectural-capability-only FormatCatalog stub.

T2/T3 use this provider to decouple the constraint checker from unfrozen
encoding details.  It checks only logical/architectural upper bounds; it has
NO encoding implementation (encode/decode raise NotImplementedError).
"""

from __future__ import annotations

from .catalog import FormatCatalog, NO_FIT
from .. import nwisa_spec as SPEC

DEFAULT_CATALOG_ID = "logical-0"


class LogicalProvider(FormatCatalog):
    def __init__(self,
                 max_ops_per_group=13,      # T4 factual reference cap (SG-11 param)
                 max_ops_per_bundle=13,
                 temp_index_max=SPEC.TEMP_WINDOW - 1,
                 imm_ranges=None,
                 operand_classes_supported=None,
                 catalog_id=DEFAULT_CATALOG_ID):
        self._max_ops_per_group = int(max_ops_per_group)
        self._max_ops_per_bundle = int(max_ops_per_bundle)
        self._temp_index_max = int(temp_index_max)
        self._imm_ranges = imm_ranges if imm_ranges is not None else {
            "mem_offset": [SPEC.LEGALITY["imm12_min"],
                           SPEC.LEGALITY["imm12_max"]],
            "small_imm": [-32, 31],
            "imm64": [SPEC.LEGALITY["imm64_min"],
                      SPEC.LEGALITY["imm64_max"]],
        }
        self._operand_classes = set(
            operand_classes_supported if operand_classes_supported is not None
            else SPEC.OPERAND_KINDS)
        self._catalog_id = catalog_id

    def capability(self):
        return {
            "catalog_id": self._catalog_id,
            "max_ops_per_group": self._max_ops_per_group,
            "max_ops_per_bundle": self._max_ops_per_bundle,
            "imm_ranges": dict(self._imm_ranges),
            "temp_index_max": self._temp_index_max,
            "operand_classes_supported": sorted(self._operand_classes),
        }

    def select_format(self, bundle_ir):
        cap = self.capability()
        groups = bundle_ir.get("groups", [])
        total = sum(len(g.get("ops", [])) for g in groups)
        if total > cap["max_ops_per_bundle"]:
            return NO_FIT
        for g in groups:
            if len(g.get("ops", [])) > cap["max_ops_per_group"]:
                return NO_FIT
        for g in groups:
            for op in g.get("ops", []):
                for operand in op.get("operands", []):
                    if operand.get("kind") not in self._operand_classes:
                        return NO_FIT
        return "%s-flat" % self._catalog_id

    def encode(self, bundle_ir, format_id):
        raise NotImplementedError(
            "LogicalProvider has no encoder (T4/T9 encoding work is out of scope)")

    def decode(self, data):
        raise NotImplementedError(
            "LogicalProvider has no decoder (T4/T9 encoding work is out of scope)")


def _temp_index(value):
    if isinstance(value, str) and value.startswith("@"):
        try:
            return int(value[1:], 10)
        except ValueError:
            return None
    return None
