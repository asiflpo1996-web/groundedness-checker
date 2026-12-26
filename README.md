# NovaCart Groundedness Checker

## Problem and objective

AI answers can sound convincing while adding facts that are absent from their source. This small command-line project breaks an answer into claims and checks each claim against a supplied reference document. It returns a claim-level verdict, evidence when it finds a match, and an overall verdict.

The included NovaCart policy and answers are fictional and were written for this assessment.

## Architecture and workflow

`groundedness/checker.py` contains the reusable `check_groundedness(reference, answer)` function. It preserves the original sentence text, then conservatively splits sentence-level claims when `and` or `but` introduces a recognizable new predicate. It carries the subject forward for clauses such as “The mug holds 500 ml and is microwave safe.” It leaves conjunctions intact when the right side does not look like a clause, which helps preserve ranges and conditions.

For each resulting claim, the checker ranks reference sentences by informative-term overlap. It can combine directly relevant evidence sentences when one sentence does not cover the claim. A claim is supported only when the evidence covers at least 90% of its informative terms and its recognized quantities match. Quantities are compared by a small set of common units, and relevant polarity or opposite-term conflicts produce a contradicted verdict. Otherwise the claim is unsupported. The evidence field contains the original reference sentence text used by the check.

This is intentionally deterministic and explainable. Keyword similarity alone cannot establish factual correctness: matching terms can help find candidate evidence, but they do not prove that the evidence entails the claim. This checker does not guarantee factual correctness.

## Requirements

Python 3.9 or newer is recommended. There are no third-party dependencies.

## Run the examples

```bash
python main.py --demo
```

To print machine-readable results:

```bash
python main.py --demo --json
```

## Check custom text

```bash
python main.py --reference data/support_policy.txt --answer "NovaCart issues refunds to the original payment method within 5 business days after approving a return."
```

Or provide the answer in a text file:

```bash
python main.py --reference data/support_policy.txt --answer-file answer.txt
```

Add `--json` to either command for structured JSON output. The checker reports `supported`, `unsupported`, or `contradicted` for each claim, and `fully_supported`, `partially_supported`, or `not_supported` overall. If the answer or reference is empty, the CLI reports the issue; an empty answer passed directly to the function returns zero claims and `not_supported`.

## Example output

```text
Result: fully_supported
  1. [supported] Express shipping costs $12.99 on every order.
     Evidence: Express shipping costs $12.99 on every order.
     The claim's key terms and stated values match the reference. Matched 6 of 6 claim terms across the cited evidence.
  Counts: supported=1, unsupported=0, contradicted=0, total=1
```

## Tests

```bash
python -m unittest
```

Tests cover all five demo scenarios, evidence return, numeric and negation contradictions, empty input, and a separate library reference to check that matching is not tied to NovaCart.

## Limitations and next improvement

Claim extraction uses a small English predicate list. It can miss an independent clause when its verb is not recognized, and it can make a poor split around unusual grammar, nested conditions, or punctuation that looks like an abbreviation. Number and unit comparison covers common quantities but does not understand every unit, range, exchange rate, or relationship between values. Polarity and opposite-meaning checks are also limited rules; paraphrases with low shared informative-term coverage and claims that require multi-step reasoning can be misclassified.

With more time, I would evaluate a Natural Language Inference (NLI) model to improve semantic entailment and contradiction detection, while keeping evidence sentences visible and retaining deterministic checks for clear numerical mismatches.
