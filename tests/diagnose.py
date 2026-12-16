"""Replay forward prefixes, then shrink programs and inputs in batches."""
from dataclasses import asdict, replace
from itertools import batched
import re

from cases import CODE
from engine import compare, differences, observe


def record(sample, models):
    return {**asdict(sample), "models": models, "hardware_vs_model": differences(sample, models)}


def signature(sample, models):
    # Avoid reducing one failure to an unrelated assertion or fault.
    def key(m):
        stop = (m[1]-CODE)//4
        word = sample.case.words[stop] if m[0] and 0 <= stop < len(sample.case.words) else None
        fields = tuple(i for i, (x, y) in enumerate(zip(sample.state, m)) if x != y)
        return m[0], word, fields, m[34] ^ sample.state[34]
    return sample.state[0], tuple(map(key, models))


def rerun(jobs, repeats, size):
    for group in batched(jobs, size):
        samples = observe(group, repeats)
        for batch in batched(samples, size):
            yield from zip(batch, compare(batch), strict=True)


def replay(failures, repeats, size):
    # Rerun the final prefix as well, so transient outcomes stay visible.
    jobs = list(dict.fromkeys((s.case, stop) for s, _ in failures
                             for stop in range(1, len(s.case.words) + 1)))
    traces = {}
    for s, models in rerun(jobs, repeats, size):
        traces.setdefault(s.case, []).append((s, models))
    for original, models in failures:
        trace = traces.get(original.case, [])
        result = next(((s, r) for s, r in trace if r), None)
        if result is None:
            yield {"reproduced": False}
            continue
        s, r = result
        yield {"reproduced": any(x.state == original.state and y == models and
                                 x.stop == original.stop for x, y in trace),
               "index": s.stop-1, "instruction": s.case.asm[s.stop-1],
               "pc": hex(CODE+4*(s.stop-1)), **record(s, r)}


# Keep dependencies that require relocation, pairing, or a preceding SEVL.
LOCKED = {"BranchRegister", "BranchImmediate", "TestBitAndBranch", "BranchConditional",
          "CompareAndBranch", "Address", "LoadLiteral", "LoadStoreAcqExc"}


def deletions(c):
    if len(c.words) == 1 or LOCKED.intersection(c.families) or "wfe" in c.asm:
        return
    for i in range(len(c.words)):
        def remove(xs):
            return xs[:i]+xs[i+1:]
        yield replace(c, words=remove(c.words), asm=remove(c.asm), families=remove(c.families))


def simpler_states(c):
    # Preserve pointer inputs required by the templates. Try zeroing all
    # other fields, then keep only the explicitly named registers and flags.
    fixed = {31}
    if any(f.startswith("Load") or f.endswith("Cache") for f in c.families):
        fixed.add(20)
    if "BranchRegister" in c.families:
        fixed.update((8, 30))
    used = {int(n) for n in re.findall(r"[wx](\d+)", " ".join(c.asm))}
    for keep in (fixed, fixed | used | {32}, fixed | used | set(range(32, 65))):
        yield replace(c, initial=tuple(v if i in keep else 0 for i, v in enumerate(c.initial)))


def minimize(failures, repeats, size):
    best = list(failures)
    expected = [signature(s, r) for s, r in failures]

    def attempt(indices, generate):
        candidates = {}
        for i in indices:
            current = best[i][0].case
            for c in generate(current):
                if c != current:
                    candidates.setdefault(c, set()).add(i)
        changed = set()
        for s, r in rerun(((c, len(c.words)) for c in candidates), repeats, size):
            if not r:
                continue
            for i in candidates[s.case] - changed:
                if signature(s, r) == expected[i]:
                    best[i] = s, r
                    changed.add(i)
        return changed

    pending = set(range(len(best)))
    while pending:
        pending = attempt(pending, deletions)
    pending = set(range(len(best)))
    for index in range(3):
        if pending:
            pending -= attempt(pending, lambda c: [list(simpler_states(c))[index]])
    return best
