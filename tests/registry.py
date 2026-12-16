"""Only exact, reviewed observations can be marked as known."""
from hashlib import sha256
import json
from pathlib import Path

ISSUES = json.loads(Path("tests/issues.json").read_text())


def fingerprint(s, models):
    values = [s.case.words, s.case.initial, s.state, models]
    return sha256(json.dumps(values, separators=(",", ":")).encode()).hexdigest()


def load_registry():
    known = {}
    for line in Path("tests/known.tsv").read_text().splitlines():
        name, issue, digest = line.split("\t")
        if name in known or issue not in ISSUES or len(digest) != 64:
            raise ValueError(f"Invalid registry entry for {name}")
        known[name] = (issue, digest)
    return known


def classify(s, models, known):
    entry = known.get(s.case.name)
    if not entry:
        return "new" if models else "pass"
    if not models:
        return "unexpected-pass"
    return "known" if fingerprint(s, models) == entry[1] else "changed"
