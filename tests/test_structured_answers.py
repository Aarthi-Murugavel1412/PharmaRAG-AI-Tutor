import unittest

from service.structured_answers import find_limit_answer


def section(text, heading="Critical Process Parameters & Operating Limits"):
    return {"text": text, "metadata": {"section_heading": heading}}


class StructuredAnswerTests(unittest.TestCase):
    def test_range_includes_both_bounds_and_units(self):
        rows = [section("- LOD minimum (%): 1.0\n- LOD maximum (%): 2.0")]
        self.assertEqual(find_limit_answer("What is the LOD limit in the dryer?", rows),
                         "LOD operating range: 1.0–2.0%.")

    def test_explained_limit_question_uses_the_explicit_range(self):
        rows = [section("- LOD minimum (%): 1.0\n- LOD maximum (%): 2.0")]
        question = ("I am reviewing the dryer SOP. What is the LOD limit for the dryer, "
                    "and how should I interpret the stated operating limit?")
        self.assertEqual(find_limit_answer(question, rows), "LOD operating range: 1.0–2.0%.")

    def test_single_limit(self):
        rows = [section("- Blend uniformity RSD limit (%): 2.0")]
        self.assertEqual(find_limit_answer("What is the RSD limit?", rows),
                         "Blend uniformity RSD limit: 2.0%.")

    def test_ambiguous_or_incomplete_values_use_normal_tutor(self):
        rows = [section("- Inlet pressure minimum (Pa): 10\n- Inlet pressure maximum (Pa): 20\n"
                        "- Outlet pressure limit (Pa): 25")]
        self.assertIsNone(find_limit_answer("What is the pressure limit?", rows))
        self.assertIsNone(find_limit_answer("What is the pressure limit?", [section("- Pressure minimum (Pa): 10")]))
        self.assertIsNone(find_limit_answer("How should I interpret the pressure limit?", rows))
        self.assertIsNone(find_limit_answer("What is the pressure limit?", [section("- Pressure limit (Pa): 10", "Examples")]))


if __name__ == "__main__":
    unittest.main()
