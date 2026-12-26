"""A small, explainable heuristic checker for claims against reference text."""

from __future__ import annotations

import re
from typing import Any

_WORD_RE = re.compile(r"[a-z]+(?:'[a-z]+)?|\d+(?:\.\d+)?", re.IGNORECASE)
_SENTENCE_BOUNDARY_RE = re.compile(r"(?<=[.!?])\s+|\n+")
_STOP_WORDS = {
    "a", "an", "and", "are", "as", "at", "be", "been", "being", "by",
    "can", "could", "do", "does", "for", "from", "has", "have", "if",
    "in", "into", "is", "it", "may", "must", "of", "on", "or", "our",
    "the", "their", "then", "this", "to", "was", "were", "will", "with",
}
_NEGATIONS = {"not", "never", "no", "cannot", "can't", "isn't", "aren't", "doesn't", "don't", "won't"}
_OPPOSITES = {
    frozenset(("open", "closed")), frozenset(("available", "closed")),
    frozenset(("available", "unavailable")), frozenset(("allowed", "prohibited")),
}
_FINITE_VERBS = {
    "allow", "allows", "borrow", "borrows", "cancel", "cancels", "cost", "costs",
    "deliver", "delivers", "include", "includes", "issue", "issues", "last", "lasts",
    "offer", "offers", "open", "opens", "provide", "provides", "refund", "refunds",
    "replace", "replaces", "require", "requires", "return", "returns", "serve", "serves",
    "ship", "ships", "support", "supports", "take", "takes", "use", "uses", "hold", "holds",
    "accept", "accepts", "apply", "applies", "be", "is", "are", "was", "were", "has", "have",
    "store", "stores", "stay", "stays", "remain", "remains", "lasts",
    "can", "could", "may", "must", "will", "would", "do", "does", "did",
}
_AUXILIARY_STARTS = {"is", "are", "was", "were", "has", "have", "can", "could", "may", "must", "will", "would", "does", "do"}
_QUANTITY_RE = re.compile(
    r"(?P<currency>[$£€])?\s*(?P<number>\d+(?:\.\d+)?)\s*(?P<unit>"
    r"calendar\s+days?|business\s+days?|days?|hours?|minutes?|weeks?|months?|years?|"
    r"books?|items?|orders?|people|customers|visits?|consultations?|guests?|ml|litres?|liters?|kg|g|%)?\b",
    re.IGNORECASE,
)


def _tokens(text: str) -> list[str]:
    return [token.lower() for token in _WORD_RE.findall(text)]


def _normalize_word(token: str) -> str:
    if len(token) > 4 and token.endswith("ies"):
        return token[:-3] + "y"
    if len(token) > 3 and token.endswith("s") and not token.endswith("ss"):
        return token[:-1]
    if len(token) > 6 and token.endswith("ing"):
        stem = token[:-3]
        return stem + "e" if stem.endswith("v") else stem
    if len(token) > 5 and token.endswith("ed") and token != "closed":
        stem = token[:-2]
        return stem + "e" if stem.endswith("v") else stem
    return token


def _content_tokens(text: str) -> set[str]:
    return {
        _normalize_word(token)
        for token in _tokens(text)
        if token not in _STOP_WORDS and not token.isdigit()
    }


def _split_sentences(text: str) -> list[str]:
    """Split at sentence punctuation while retaining source text.

    A period in ``a.m.``/``p.m.`` is treated as a sentence boundary only when
    the next sentence starts with an uppercase character. The original string
    is returned in each sentence, so evidence is not rewritten.
    """
    pieces: list[str] = []
    start = 0
    for match in _SENTENCE_BOUNDARY_RE.finditer(text):
        before = text[start:match.start()].rstrip()
        after = text[match.end():]
        if re.search(r"\b(?:a|p)\.m\.$", before, re.IGNORECASE):
            next_word = re.match(r"\s*([A-Za-z]+)", after)
            next_raw = next_word.group(1) if next_word else ""
            next_token = next_raw.lower()
            if not next_raw or not next_raw[0].isupper() or next_token in {"eastern", "central", "mountain", "pacific"}:
                continue
        if before:
            pieces.append(before)
        start = match.end()
    tail = text[start:].strip()
    if tail:
        pieces.append(tail)
    return pieces


def _numbers(text: str) -> list[str]:
    return [token for token in _tokens(text) if re.fullmatch(r"\d+(?:\.\d+)?", token)]


def _quantities(text: str) -> list[tuple[str, str]]:
    quantities = []
    for match in _QUANTITY_RE.finditer(text):
        unit = (match.group("unit") or "number").lower()
        unit = re.sub(r"\s+", " ", unit)
        unit = _normalize_word(unit)
        prefix = "currency" if match.group("currency") else ""
        if prefix:
            nearby = _tokens(text[max(0, match.start() - 36):match.start()])[-5:]
            amount_words = {"cost", "costs", "price", "prices", "fee", "fees", "charge", "charges", "paid"}
            threshold_words = {"under", "below", "above", "over", "minimum", "maximum", "at", "of", "threshold"}
            markers = [(index, "amount") for index, word in enumerate(nearby) if word in amount_words]
            markers += [(index, "threshold") for index, word in enumerate(nearby) if word in threshold_words]
            if markers:
                prefix += ":" + max(markers)[1]
        quantities.append((prefix + unit, match.group("number")))
    return quantities


def _numeric_conflict(claim: str, evidence: str) -> bool:
    claim_quantities = _quantities(claim)
    evidence_quantities = _quantities(evidence)
    if not claim_quantities or not evidence_quantities:
        return False
    by_unit: dict[str, set[str]] = {}
    for unit, value in evidence_quantities:
        by_unit.setdefault(unit, set()).add(value)
    for unit, value in claim_quantities:
        if unit in by_unit and value not in by_unit[unit]:
            return True
    # Catch a changed bare number only if evidence has a bare number too. Values
    # with explicit units are compared by unit above, avoiding cross-fact matches.
    claim_bare = {value for unit, value in claim_quantities if unit == "number"}
    evidence_bare = by_unit.get("number", set())
    return bool(claim_bare and evidence_bare and not claim_bare <= evidence_bare)


def _negated(text: str) -> bool:
    return any(token in _NEGATIONS for token in _tokens(text))


def _opposite_terms(claim_tokens: set[str], evidence_tokens: set[str]) -> bool:
    return any((left in claim_tokens and right in evidence_tokens)
               or (right in claim_tokens and left in evidence_tokens)
               for pair in _OPPOSITES for left, right in [tuple(pair)])


def _subject(clause: str) -> str | None:
    words = _WORD_RE.findall(clause)
    for index, raw_word in enumerate(words[1:], start=1):
        word = raw_word.lower()
        if word in _FINITE_VERBS:
            subject = " ".join(words[:index])
            return subject if subject else None
    return None


def _has_predicate(clause: str) -> bool:
    return any(word in _FINITE_VERBS for word in _tokens(clause))


def _extract_claims(text: str) -> list[str]:
    """Extract sentences, splitting only conjunctions that introduce a clause.

    Conditions, ranges, and exception phrases are left intact because the right
    side must begin with a recognized predicate or contain its own subject and
    predicate before a split is made.
    """
    extracted: list[str] = []
    for sentence in _split_sentences(text or ""):
        clauses = [sentence.strip()]
        index = 0
        while index < len(clauses):
            clause = clauses[index]
            split_match = None
            for match in re.finditer(r"\s+(and|but)\s+", clause, re.IGNORECASE):
                left, right = clause[:match.start()].strip(), clause[match.end():].strip()
                right_words = _tokens(right)
                if not right_words or not _has_predicate(right):
                    continue
                first = right_words[0]
                if first in _AUXILIARY_STARTS or first in _FINITE_VERBS:
                    subject = _subject(left)
                    if subject:
                        split_match = (left, f"{subject} {right}")
                        break
                elif _subject(right):
                    split_match = (left, right)
                    break
            if split_match:
                clauses[index:index + 1] = [part.rstrip(" ,;") for part in split_match]
                index += 1
            else:
                index += 1
        extracted.extend(clause.rstrip(" .!?;,") + "." for clause in clauses if clause.strip())
    return extracted


def _evidence_coverage(claim_terms: set[str], evidence_text: str) -> float:
    evidence_terms = _content_tokens(evidence_text)
    return len(claim_terms & evidence_terms) / max(1, len(claim_terms))


def _explanation(verdict: str, reason: str) -> str:
    return {
        "supported": f"The claim's key terms and stated values match the reference. {reason}".strip(),
        "contradicted": f"The reference contains relevant information that conflicts with the claim. {reason}".strip(),
        "unsupported": "No sufficiently relevant reference sentence was found to support this claim.",
    }[verdict]


def check_groundedness(reference: str, answer: str) -> dict[str, Any]:
    """Extract clause-level claims and compare them with reference sentences.

    This deterministic lexical heuristic is transparent but is not an entailment
    model. When evidence does not cover enough of a claim, it returns unsupported.
    """
    evidence_sentences = _split_sentences(reference or "")
    claims = _extract_claims(answer or "")
    results: list[dict[str, Any]] = []

    for claim in claims:
        claim_terms = _content_tokens(claim)
        candidates: list[tuple[float, int, str]] = []
        for evidence in evidence_sentences:
            evidence_terms = _content_tokens(evidence)
            overlap = len(claim_terms & evidence_terms)
            if overlap >= (1 if len(claim_terms) <= 2 else 2):
                candidates.append((_evidence_coverage(claim_terms, evidence), overlap, evidence))
        candidates.sort(key=lambda item: (item[0], item[1]), reverse=True)

        verdict = "unsupported"
        evidence_text = None
        reason = ""
        if candidates:
            coverage, _, best_evidence = candidates[0]
            best_terms = _content_tokens(best_evidence)
            numeric_conflict = _numeric_conflict(claim, best_evidence)
            polarity_conflict = _negated(claim) != _negated(best_evidence) and len(claim_terms & best_terms) >= 2
            opposite_conflict = _opposite_terms(claim_terms, best_terms)
            opposite_evidence = next((evidence for _, _, evidence in candidates
                                      if _opposite_terms(claim_terms, _content_tokens(evidence))), None)
            if numeric_conflict:
                verdict = "contradicted"
                evidence_text = best_evidence
                reason = f"Claim quantities {_quantities(claim)} differ from relevant reference quantities {_quantities(best_evidence)}."
            elif polarity_conflict:
                verdict = "contradicted"
                evidence_text = best_evidence
                reason = "The claim and evidence use opposite negation/polarity."
            elif opposite_conflict or opposite_evidence:
                verdict = "contradicted"
                evidence_text = opposite_evidence or best_evidence
                reason = "The claim uses terms that conflict with the reference."
            else:
                # Combine only directly relevant sentences when one sentence does
                # not cover the entire claim (for example, return window + packaging).
                selected = [best_evidence]
                covered_terms = set(best_terms)
                for _, _, candidate_evidence in candidates[1:]:
                    new_terms = _content_tokens(candidate_evidence) & claim_terms - covered_terms
                    if new_terms:
                        selected.append(candidate_evidence)
                        covered_terms.update(new_terms)
                    if len(claim_terms & covered_terms) / max(1, len(claim_terms)) >= 0.90:
                        break
                combined_coverage = len(claim_terms & covered_terms) / max(1, len(claim_terms))
                if combined_coverage >= 0.90:
                    verdict = "supported"
                    evidence_text = " ".join(selected)
                    reason = f"Matched {len(claim_terms & covered_terms)} of {len(claim_terms)} claim terms across the cited evidence."
                else:
                    reason = f"Best evidence matched {len(claim_terms & covered_terms)} of {len(claim_terms)} claim terms, below the support threshold."

        results.append({
            "claim": claim,
            "verdict": verdict,
            "evidence": evidence_text,
            "explanation": _explanation(verdict, reason),
        })

    counts = {name: sum(item["verdict"] == name for item in results)
              for name in ("supported", "unsupported", "contradicted")}
    if not results or counts["supported"] == 0:
        overall = "not_supported"
    elif counts["unsupported"] or counts["contradicted"]:
        overall = "partially_supported"
    else:
        overall = "fully_supported"

    return {
        "overall_verdict": overall,
        "claim_counts": {**counts, "total": len(results)},
        "claims": results,
    }
