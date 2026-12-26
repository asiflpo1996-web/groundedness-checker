import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from groundedness import check_groundedness

ROOT = Path(__file__).resolve().parents[1]


class GroundednessTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.reference = (ROOT / "data" / "support_policy.txt").read_text(encoding="utf-8")
        cls.examples = json.loads((ROOT / "data" / "examples.json").read_text(encoding="utf-8"))

    def test_all_five_examples_match_expected_verdicts(self):
        for case in self.examples:
            with self.subTest(case=case["id"]):
                result = check_groundedness(self.reference, case["answer"])
                self.assertEqual(case["expected_overall"], result["overall_verdict"])
                self.assertEqual(case["expected_claims"], [item["verdict"] for item in result["claims"]])

    def test_support_includes_evidence(self):
        result = check_groundedness(self.reference, "Express shipping costs $12.99 on every order.")
        self.assertEqual("supported", result["claims"][0]["verdict"])
        self.assertIn("Express shipping", result["claims"][0]["evidence"])

    def test_numeric_mismatch_is_contradicted_even_with_high_overlap(self):
        result = check_groundedness(self.reference, "Unused items may be returned within 60 calendar days after delivery.")
        self.assertEqual("contradicted", result["claims"][0]["verdict"])
        self.assertIn("30", result["claims"][0]["evidence"])

    def test_negation_mismatch_is_contradicted(self):
        result = check_groundedness(self.reference, "Shipped orders can be cancelled.")
        self.assertEqual("contradicted", result["claims"][0]["verdict"])

    def test_unrelated_second_reference_is_supported(self):
        reference = "The Aurora library opens at 8 a.m. on weekdays. Visitors may borrow up to 4 books for 21 days."
        result = check_groundedness(reference, "Visitors may borrow up to 4 books for 21 days.")
        self.assertEqual("fully_supported", result["overall_verdict"])
        self.assertIn("Visitors may borrow up to 4 books for 21 days", result["claims"][0]["evidence"])

    def test_empty_answer_has_zero_claims(self):
        result = check_groundedness(self.reference, "  ")
        self.assertEqual("not_supported", result["overall_verdict"])
        self.assertEqual(0, result["claim_counts"]["total"])

    def test_fully_supported_compound_claim_is_split_and_cites_each_fact(self):
        reference = "The Tern mug holds 500 ml. The Tern mug is dishwasher safe."
        result = check_groundedness(reference, "The Tern mug holds 500 ml and is dishwasher safe.")
        self.assertEqual(["The Tern mug holds 500 ml.", "The Tern mug is dishwasher safe."],
                         [item["claim"] for item in result["claims"]])
        self.assertEqual(["supported", "supported"], [item["verdict"] for item in result["claims"]])
        self.assertIn("500 ml", result["claims"][0]["evidence"])
        self.assertIn("dishwasher safe", result["claims"][1]["evidence"])

    def test_mixed_compound_claim_does_not_spread_evidence(self):
        reference = "The Tern mug holds 500 ml."
        result = check_groundedness(reference, "The Tern mug holds 500 ml and is microwave safe.")
        self.assertEqual(["supported", "unsupported"], [item["verdict"] for item in result["claims"]])
        self.assertEqual("partially_supported", result["overall_verdict"])
        self.assertIsNone(result["claims"][1]["evidence"])

    def test_compound_claim_with_two_contradictions(self):
        reference = "The Tern mug holds 500 ml. The Tern mug is dishwasher safe."
        result = check_groundedness(reference, "The Tern mug holds 750 ml and is not dishwasher safe.")
        self.assertEqual(["contradicted", "contradicted"], [item["verdict"] for item in result["claims"]])
        self.assertIn("500 ml", result["claims"][0]["evidence"])
        self.assertIn("dishwasher safe", result["claims"][1]["evidence"])

    def test_numbers_are_matched_to_their_units_and_facts(self):
        reference = "The Falcon pass allows 2 guests for 30 days. The Falcon pass includes 5 visits."
        answer = "The Falcon pass allows 2 guests for 30 days and includes 6 visits."
        result = check_groundedness(reference, answer)
        self.assertEqual(["The Falcon pass allows 2 guests for 30 days.", "The Falcon pass includes 6 visits."],
                         [item["claim"] for item in result["claims"]])
        self.assertEqual(["supported", "contradicted"], [item["verdict"] for item in result["claims"]])
        self.assertIn("5 visits", result["claims"][1]["evidence"])

    def test_currency_amount_is_not_confused_with_order_threshold(self):
        reference = "Standard delivery costs $4.99 for orders under $50. Free delivery applies for orders of $50 or more."
        result = check_groundedness(reference, "Standard delivery costs $50 for orders under $50.")
        self.assertEqual("contradicted", result["claims"][0]["verdict"])
        self.assertIn("$4.99", result["claims"][0]["evidence"])

    def test_negation_and_opposite_meaning(self):
        reference = "The Fern Hotel is open on Sundays."
        result = check_groundedness(reference, "The Fern Hotel is not open on Sundays.")
        self.assertEqual("contradicted", result["claims"][0]["verdict"])
        self.assertEqual(reference, result["claims"][0]["evidence"])

    def test_abbreviation_boundary_preserves_original_evidence(self):
        reference = "The Fern Hotel serves breakfast from 7 a.m. to 10 a.m. Checkout begins at 11 a.m."
        result = check_groundedness(reference, "Breakfast is served from 7 a.m. to 10 a.m.")
        self.assertEqual("supported", result["claims"][0]["verdict"])
        self.assertEqual("The Fern Hotel serves breakfast from 7 a.m. to 10 a.m.", result["claims"][0]["evidence"])

    def test_ranges_and_condition_phrases_are_not_blindly_split(self):
        claim = "The pool is open from 8 a.m. to 10 a.m. and on holidays only."
        result = check_groundedness(claim, claim)
        self.assertEqual([claim], [item["claim"] for item in result["claims"]])
        self.assertEqual(["supported"], [item["verdict"] for item in result["claims"]])

    def test_unrelated_policy_and_answer_remain_unsupported(self):
        reference = "Alder Farm delivers seed packets every Tuesday. Orders cost $3 to ship."
        result = check_groundedness(reference, "The moon is made of cheese.")
        self.assertEqual(["unsupported"], [item["verdict"] for item in result["claims"]])
        self.assertIsNone(result["claims"][0]["evidence"])

    def test_demo_works_outside_project_directory(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            completed = subprocess.run(
                [sys.executable, str(ROOT / "main.py"), "--demo", "--json"],
                cwd=temp_dir, capture_output=True, text=True, check=False,
            )
        self.assertEqual(0, completed.returncode, completed.stderr)
        demo_results = json.loads(completed.stdout)
        self.assertEqual(5, len(demo_results))

    def test_cli_custom_input_and_missing_reference(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            reference_path = Path(temp_dir) / "policy.txt"
            reference_path.write_text("Members may borrow 4 books for 21 days.", encoding="utf-8")
            answer_path = Path(temp_dir) / "answer.txt"
            answer_path.write_text("Members may borrow 4 books for 21 days.", encoding="utf-8")
            completed = subprocess.run(
                [sys.executable, str(ROOT / "main.py"), "--reference", str(reference_path),
                 "--answer", "Members may borrow 6 books for 21 days.", "--json"],
                cwd=temp_dir, capture_output=True, text=True, check=False,
            )
            answer_file = subprocess.run(
                [sys.executable, str(ROOT / "main.py"), "--reference", str(reference_path),
                 "--answer-file", str(answer_path), "--json"],
                cwd=temp_dir, capture_output=True, text=True, check=False,
            )
            missing = subprocess.run(
                [sys.executable, str(ROOT / "main.py"), "--reference", str(Path(temp_dir) / "missing.txt"),
                 "--answer", "Any answer"],
                cwd=temp_dir, capture_output=True, text=True, check=False,
            )
        self.assertEqual(0, completed.returncode, completed.stderr)
        custom_result = json.loads(completed.stdout)
        self.assertEqual(["contradicted"], [item["verdict"] for item in custom_result["claims"]])
        self.assertIn("4 books", custom_result["claims"][0]["evidence"])
        self.assertEqual(0, answer_file.returncode, answer_file.stderr)
        file_result = json.loads(answer_file.stdout)
        self.assertEqual(["supported"], [item["verdict"] for item in file_result["claims"]])
        self.assertEqual(2, missing.returncode)
        self.assertIn("Could not read input file", missing.stderr)


if __name__ == "__main__":
    unittest.main()
