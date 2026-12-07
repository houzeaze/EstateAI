"""Regression tests for EstateAI's semantic business-term hints."""
import unittest

from services.business_terms import find_business_term_matches, get_business_context


class BusinessTermsTests(unittest.TestCase):
    def concepts(self, question):
        return {item["concept"] for item in find_business_term_matches(question)}

    def test_common_lead_typo_is_recognized(self):
        self.assertIn("lead_records", self.concepts("how many leeds this mnth"))

    def test_hinglish_booking_question_is_recognized(self):
        self.assertIn("booking_records", self.concepts("kitne bookings hue?"))

    def test_hinglish_sales_question_is_recognized_without_guessing_table(self):
        matches = find_business_term_matches("sales kitni hui")
        sales = next(item for item in matches if item["concept"] == "sales_or_revenue_metric")
        self.assertIsNone(sales["model"])
        self.assertIn("No table is preselected", get_business_context("sales kitni hui"))

    def test_follow_up_pronoun_call_question_finds_call_concept(self):
        self.assertIn("call_activity", self.concepts("show his calls"))

    def test_site_visit_is_recognized_without_guessing_table(self):
        matches = find_business_term_matches("show site visits this month")
        visit = next(item for item in matches if item["concept"] == "site_visit_metric")
        self.assertIsNone(visit["model"])

    def test_employee_performance_wording_is_recognized(self):
        self.assertIn("performance_analysis", self.concepts("show abhijit performance"))

    def test_project_and_performance_are_both_recognized(self):
        found = self.concepts("kon sa project best chal raha")
        self.assertIn("project_entities", found)
        self.assertIn("performance_analysis", found)

    def test_project_name_does_not_falsely_match_prospect(self):
        found = self.concepts("kon sa project best chal raha")
        self.assertNotIn("lead_records", found)

    def test_unrelated_question_does_not_get_a_business_hint(self):
        self.assertEqual(find_business_term_matches("what is the weather outside"), [])


if __name__ == "__main__":
    unittest.main()
