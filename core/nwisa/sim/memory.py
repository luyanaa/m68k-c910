"""Memory backends for the NWISA SRM (byte-addressed, sparse)."""

from __future__ import annotations

import hashlib

MASK64 = (1 << 64) - 1


class SparseMem(object):
    def __init__(self, fault_ranges=None):
        self._bytes = {}
        self._fault_ranges = []
        if fault_ranges:
            for rng in fault_ranges:
                self.add_fault_range(rng[0], rng[1])

    def add_fault_range(self, lo, hi):
        self._fault_ranges.append((int(lo) & MASK64, int(hi) & MASK64))

    def clear_fault_ranges(self):
        self._fault_ranges = []

    def is_fault(self, addr, nbytes):
        """True if any byte address of [addr, addr+nbytes) lies in a
        configured access-fault range (test hook mirroring bus external abort).
        """
        if not self._fault_ranges:
            return False
        for i in range(nbytes):
            a = (addr + i) & MASK64
            for lo, hi in self._fault_ranges:
                if lo <= a <= hi:
                    return True
        return False

    def read_byte(self, addr):
        return self._bytes.get(addr & MASK64, 0)

    def write_byte(self, addr, val):
        addr &= MASK64
        b = val & 0xFF
        if b == 0:
            self._bytes.pop(addr, None)
        else:
            self._bytes[addr] = b

    def read_bytes(self, addr, nbytes):
        return [self.read_byte((addr + i) & MASK64) for i in range(nbytes)]

    def write_bytes(self, addr, data):
        for i, b in enumerate(data):
            self.write_byte((addr + i) & MASK64, b)

    def mem_hash(self):
        h = hashlib.sha256()
        for addr in sorted(self._bytes.keys()):
            h.update(("%016x:%02x\n" % (addr, self._bytes[addr])).encode("ascii"))
        return h.hexdigest()

    def nonzero_count(self):
        return len(self._bytes)
