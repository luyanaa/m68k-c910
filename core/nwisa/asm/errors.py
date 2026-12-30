"""Assembler diagnostics (stable error codes from spec.CHECK_RULES)."""


class AsmError(Exception):
    def __init__(self, code, message, line=None, bundle_id=None, slot=None,
                 stage="checker"):
        Exception.__init__(self, "%s: %s" % (code, message))
        self.code = code
        self.message = message
        self.line = line
        self.bundle_id = bundle_id
        self.slot = slot
        self.stage = stage

    def to_dict(self):
        return {
            "code": self.code,
            "message": self.message,
            "line": self.line,
            "bundle_id": self.bundle_id,
            "slot": self.slot,
            "stage": self.stage,
        }

    def __repr__(self):
        loc = []
        if self.bundle_id is not None:
            loc.append("bundle=%d" % self.bundle_id)
        if self.slot is not None:
            loc.append("slot=%d" % self.slot)
        if self.line is not None:
            loc.append("line=%d" % self.line)
        return "AsmError(%s, %s%s)" % (
            self.code, ", ".join(loc), (": " + self.message) if self.message else "")
