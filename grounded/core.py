"""Deterministic groundedness checker: token overlap plus hard checks.

check(reference, answer) splits the answer into claims, finds the reference
sentence that best covers each claim, and returns a verdict per claim.
"""
import re

# ---- Tunable knobs ----------------------------------------------------------
SUPPORTED_MIN = 0.75   # share of a claim's content words the evidence must contain
PARTIAL_MIN = 0.40     # below this, the best sentence does not count as evidence
MIN_SPLIT_WORDS = 3    # each side of an "and" needs this many content words to split
MIN_STEM_LEN = 3       # never stem a word down below this many letters
KEY_PREFIX = "MUST:"   # reference lines starting with this are required facts

SUPPORTED, PARTIAL, UNSUPPORTED = "SUPPORTED", "PARTIAL", "UNSUPPORTED"
CONTRADICTS = "CONTRADICTS"  # a hard check failed against a sentence on the same topic

STOPWORDS = set(
    "a an the is are was were be been being am do does did done of to in on at by for from "
    "with as it its this that these those there here you your yours we our us they their them "
    "he she his her i me my will would shall should could may might must can has have had or "
    "if then than so such any all each every per via into onto about also just only very please".split()
)
NEGATIONS = {"not", "no", "never", "non", "without", "none", "nor", "neither"}
NUMBER_WORDS = {w: str(i) for i, w in enumerate(
    "zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen "
    "fifteen sixteen seventeen eighteen nineteen twenty".split())}
NUMBER_WORDS.update(thirty="30", forty="40", sixty="60", ninety="90", hundred="100")
NUM_RE = re.compile(
    r"(\$?)\b(\d+(?:\.\d+)?)(%?)"
    r"(?:[\s-]+(?:business |calendar |working )?(day|week|month|year|hour|minute)s?\b)?"
)


# ---- Normalization ----------------------------------------------------------
def _prep(text):
    """Lowercase, expand negations, and turn number words into digits."""
    t = text.lower().replace("’", "'")
    t = re.sub(r"\bcan ?not\b|\bcan't\b", "can not", t)
    t = t.replace("won't", "will not").replace("n't", " not")
    t = re.sub(r"\bnon-", "non ", t)
    t = re.sub(r"(?<=\d),(?=\d{3})", "", t)  # 1,000 -> 1000
    return re.sub(r"\b(%s)\b" % "|".join(NUMBER_WORDS), lambda m: NUMBER_WORDS[m.group(1)], t)


def _stem(w):
    """Very light suffix stripping: refunds/refunded -> refund, purchase(d) -> purchas."""
    if w.isdigit() or len(w) <= MIN_STEM_LEN:
        return w
    for suf in ("ing", "ed", "es", "ly", "s"):
        if w.endswith(suf) and not w.endswith("ss") and len(w) - len(suf) >= MIN_STEM_LEN:
            w = w[: -len(suf)]
            break
    if len(w) > MIN_STEM_LEN and w[-1] == w[-2] and w[-1] not in "lsz":
        w = w[:-1]  # shipp -> ship
    if len(w) > MIN_STEM_LEN and w.endswith("e"):
        w = w[:-1]  # purchase -> purchas, so it matches "purchased"
    return w


def _words(text):
    return [w for w in re.findall(r"[a-z0-9]+", _prep(text)) if w not in STOPWORDS]


def tokens(text):
    """Content tokens: lowercase, no punctuation, no stopwords, lightly stemmed."""
    return [_stem(w) for w in _words(text)]


def numbers(text):
    """Numbers with their unit, e.g. {'14 day', '$25', '10%'}."""
    found = set()
    for cur, num, pct, unit in NUM_RE.findall(_prep(text)):
        if "." in num:
            num = num.rstrip("0").rstrip(".")
        found.add(f"{cur}{num}{pct}" + (f" {unit}" if unit else ""))
    return found


def negated(text):
    return any(w in NEGATIONS for w in re.findall(r"[a-z]+", _prep(text)))


# ---- Splitting --------------------------------------------------------------
def split_sentences(text):
    lines = [ln for ln in text.splitlines() if not ln.strip().startswith("#")]
    parts = re.split(r"(?<=[.!?])\s+|\n+", "\n".join(lines))
    return [p.strip() for p in parts if p.strip()]


def _split_and(piece):
    """Split on 'and' only when both sides are substantial clauses."""
    out = []
    for part in re.split(r",?\s+and\s+", piece):
        if out and min(len(tokens(out[-1])), len(tokens(part))) < MIN_SPLIT_WORDS:
            out[-1] += " and " + part
        else:
            out.append(part)
    return out


def split_claims(answer):
    claims = []
    for sentence in split_sentences(answer):
        for piece in re.split(r"\s*;\s*", sentence):
            claims += [c.strip(" ,;.") for c in _split_and(piece)]
    return [c for c in claims if tokens(c)]


def _parse_reference(reference):
    sents = []
    for s in split_sentences(reference):
        key = s.upper().startswith(KEY_PREFIX)
        text = s[len(KEY_PREFIX):].strip() if key else s
        sents.append({"text": text, "key": key, "tokens": set(tokens(text))})
    return sents


# ---- Judging ----------------------------------------------------------------
def _overlap(claim_toks, sent_toks):
    """(claim coverage, jaccard): coverage decides, jaccard breaks ties."""
    shared = len(claim_toks & sent_toks)
    return shared / len(claim_toks), shared / len(claim_toks | sent_toks)


def _result(claim, verdict, evidence, reason):
    return {"claim": claim, "verdict": verdict, "evidence": evidence, "reason": reason}


def _judge(claim, ref):
    ctoks = set(tokens(claim))
    best = max(ref, key=lambda s: _overlap(ctoks, s["tokens"]), default=None)
    cov = _overlap(ctoks, best["tokens"])[0] if best else 0.0
    if cov < PARTIAL_MIN:
        return _result(claim, UNSUPPORTED, None,
                       f"no reference sentence covers this (best overlap {cov:.2f})")

    ev = best["text"]
    extra = numbers(claim) - numbers(ev)
    if extra:
        # Evidence with its own (different) numbers contradicts; evidence with none just doesn't say.
        has = ", ".join(sorted(numbers(ev)))
        verdict = CONTRADICTS if has else UNSUPPORTED
        return _result(claim, verdict, ev, f"number mismatch: claim says {', '.join(sorted(extra))}, "
                                           f"evidence has {has or 'no numbers'}")
    if negated(claim) != negated(ev):
        side = "evidence" if negated(ev) else "claim"
        return _result(claim, CONTRADICTS, ev, f"negation mismatch: only the {side} is negated")
    if cov >= SUPPORTED_MIN:
        return _result(claim, SUPPORTED, ev, f"overlap {cov:.2f}; numbers and negation agree")

    missing = dict.fromkeys(w for w in _words(claim) if _stem(w) not in best["tokens"])
    return _result(claim, PARTIAL, ev, f"overlap {cov:.2f}; not in evidence: {', '.join(missing)}")


def check(reference, answer):
    """Return one {claim, verdict, evidence, reason} dict per claim in the answer."""
    ref = _parse_reference(reference)
    return [_judge(claim, ref) for claim in split_claims(answer)]


def overall(results):
    """Roll claims up: all supported, none supported, or in between."""
    verdicts = {r["verdict"] for r in results}
    if verdicts == {SUPPORTED}:
        return SUPPORTED
    if verdicts <= {UNSUPPORTED, CONTRADICTS}:
        return UNSUPPORTED
    return PARTIAL


def missing_facts(reference, results):
    """Required (MUST:) reference sentences that no supported/partial claim used as evidence."""
    used = {r["evidence"] for r in results if r["verdict"] in (SUPPORTED, PARTIAL)}
    return [s["text"] for s in _parse_reference(reference) if s["key"] and s["text"] not in used]
