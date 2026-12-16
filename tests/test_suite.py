"""Fast checks that do not require the model build or the native worker."""
from dataclasses import replace
from pathlib import Path
import unittest

from cases import CODE, DEFAULT, EXCLUDED, constructors, fuzz, handwritten, systematic
from diagnose import deletions
from engine import FIELDS, Sample, changes, differences
from registry import ISSUES, classify, fingerprint, load_registry


class CorpusTests(unittest.TestCase):
    def test_constructor_inventory(self):
        cases = [*handwritten(), *systematic()]
        names = {c.name for c in cases}
        families = {f for c in cases for f in c.families}
        self.assertEqual(constructors(), families | EXCLUDED.keys())
        self.assertFalse(families.intersection(EXCLUDED))
        self.assertEqual(len(names), len(cases))
        self.assertFalse(load_registry().keys() - names)
        for ident, issue in ISSUES.items():
            self.assertEqual(load_registry()[issue["case"]][0], ident)
            if issue["patch"]:
                self.assertTrue((Path("tests") / issue["patch"]).is_file())

    def test_fuzz_reproducible(self):
        self.assertEqual(list(fuzz(42, 6)), list(fuzz(42, 12))[:6])
        self.assertNotEqual(list(fuzz(42, 6)), list(fuzz(43, 6)))

    def test_reducer_preserves_branch_and_wait_dependencies(self):
        for c in [*handwritten(), *systematic()]:
            if c.name in ("link-target", "event-wait", "branch", "exclusive"):
                c = replace(c, words=(0,)*len(c.asm))
                self.assertFalse(list(deletions(c)))


class ComparatorTests(unittest.TestCase):
    def setUp(self):
        self.s = Sample(next(handwritten()), 1, (0, CODE+4, *DEFAULT), (5, 1, CODE+4), 1)
        self.models = [[0, CODE+4, 3, *DEFAULT[1:]]]

    def test_registry_requires_exact_observation(self):
        s, models = self.s, self.models
        registry = {s.case.name: ("SA01", fingerprint(s, models))}
        self.assertEqual(classify(s, [], {}), "pass")
        self.assertEqual(classify(s, models, {}), "new")
        self.assertEqual(classify(s, models, registry), "known")
        self.assertEqual(classify(s, [], registry), "unexpected-pass")
        self.assertEqual(classify(s, [list(s.state)], registry), "changed")
        changed = replace(s, case=s.case.with_inputs({25:0}))
        self.assertEqual(classify(changed, models, registry), "changed")

    def test_sparse_encoding_and_field_names(self):
        self.assertEqual(len(FIELDS), len(self.s.state))
        for i in range(len(DEFAULT)):
            updated = list(DEFAULT)
            updated[i] = 255
            self.assertEqual(changes(DEFAULT, updated), f"[({i}%nat,255)]")
            diff, = differences(self.s, [[0, CODE+4, *updated]])
            self.assertEqual(list(diff), [FIELDS[i+2]])
