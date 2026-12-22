"""Regression tests for the deterministic Oracle AI Data Agent logic.

Run from the backend directory with:
    python -m unittest discover -s tests -v

These tests do not connect to Oracle. They test NLU, SQL generation, and
business-response formatting in isolation.
"""

import unittest
from datetime import date

from services.nlu import understand_question
from services.sql_generator import generate_sql
from services.response_formatter import format_agent_answer


class TestNaturalLanguageUnderstanding(unittest.TestCase):
    def test_single_department_employee_count(self):
        plan = understand_question("How many employees are in IT?")
        self.assertEqual(plan["status"], "supported")
        self.assertEqual(plan["intent"], "employee_count_by_department")
        self.assertEqual(plan["department_filter"]["value"], "it")

    def test_grouped_employee_count(self):
        plan = understand_question("Show employee count for each department")
        self.assertEqual(plan["status"], "supported")
        self.assertEqual(plan["intent"], "aggregation")

    def test_top_five_departments(self):
        plan = understand_question(
            "Show the top 5 departments by employee count"
        )
        self.assertEqual(plan["status"], "supported")
        self.assertEqual(plan["intent"], "top_departments_by_employee_count")
        self.assertEqual(plan["top_n"], 5)

    def test_top_n_out_of_range_is_rejected(self):
        plan = understand_question(
            "Show the top 25 departments by employee count"
        )
        self.assertEqual(plan["status"], "unsupported")
        self.assertIn("between 1 and 20", plan["message"])

    def test_zero_employee_departments(self):
        plan = understand_question("Show departments with zero employees")
        self.assertEqual(plan["status"], "supported")
        self.assertEqual(plan["intent"], "departments_with_zero_employees")

    def test_hire_date_filter(self):
        plan = understand_question("Show employees hired after 2005-01-01")
        self.assertEqual(plan["status"], "supported")
        self.assertEqual(plan["intent"], "employee_list_by_hire_date")
        self.assertEqual(plan["date_filter"]["value"], "2005-01-01")
        self.assertEqual(plan["date_filter"]["operator"], ">")

    def test_department_and_hire_date_filter(self):
        plan = understand_question(
            "Show employees in IT hired after 2005-01-01"
        )
        self.assertEqual(plan["status"], "supported")
        self.assertEqual(
            plan["intent"], "employee_list_by_department_and_hire_date"
        )
        self.assertEqual(plan["department_filter"]["value"], "it")

    def test_invalid_hire_date_is_rejected(self):
        plan = understand_question("Show employees hired after 2025-02-30")
        self.assertEqual(plan["status"], "unsupported")
        self.assertEqual(plan["message"], "Invalid calendar date.")

    def test_empty_question_is_rejected(self):
        plan = understand_question("   ")
        self.assertEqual(plan["status"], "unsupported")


class TestSqlGeneration(unittest.TestCase):
    def test_single_department_count_uses_bind_variable(self):
        plan = understand_question("How many employees are in IT?")
        generated = generate_sql(plan)
        self.assertEqual(generated["status"], "generated")
        self.assertIn("LEFT JOIN HR.AI_V_EMPLOYEES", generated["sql"])
        self.assertIn(":department_name", generated["sql"])
        self.assertEqual(generated["parameters"]["department_name"], "it")

    def test_grouped_count_uses_full_outer_join(self):
        plan = understand_question("Show employee count for each department")
        generated = generate_sql(plan)
        self.assertIn("FULL OUTER JOIN HR.AI_V_EMPLOYEES", generated["sql"])
        self.assertIn("Unassigned", generated["sql"])

    def test_top_five_sql_has_limit_and_deterministic_tie_break(self):
        plan = understand_question(
            "Show the top 5 departments by employee count"
        )
        generated = generate_sql(plan)
        self.assertIn("FETCH FIRST 5 ROWS ONLY", generated["sql"])
        self.assertIn("ORDER BY COUNT(e.EMPLOYEE_ID) DESC, d.DEPARTMENT_NAME", generated["sql"])

    def test_zero_employee_sql_uses_having_count_zero(self):
        plan = understand_question("Show departments with zero employees")
        generated = generate_sql(plan)
        self.assertIn("HAVING COUNT(e.EMPLOYEE_ID) = 0", generated["sql"])

    def test_hire_date_is_bound_as_a_date(self):
        plan = understand_question("Show employees hired after 2005-01-01")
        generated = generate_sql(plan)
        self.assertIn("e.HIRE_DATE > :hire_date", generated["sql"])
        self.assertEqual(generated["parameters"]["hire_date"], date(2005, 1, 1))


class TestBusinessResponseFormatting(unittest.TestCase):
    def test_single_department_answer(self):
        plan = {"intent": "employee_count_by_department"}
        result = {
            "status": "success",
            "row_count": 1,
            "rows": [{"DEPARTMENT_NAME": "IT", "EMPLOYEE_COUNT": 5}],
        }
        self.assertEqual(
            format_agent_answer(plan, result),
            "There are 5 employees in the IT department.",
        )

    def test_top_five_answer(self):
        plan = {"intent": "top_departments_by_employee_count"}
        result = {
            "status": "success",
            "row_count": 2,
            "rows": [
                {"DEPARTMENT_NAME": "Shipping", "EMPLOYEE_COUNT": 45},
                {"DEPARTMENT_NAME": "Sales", "EMPLOYEE_COUNT": 34},
            ],
        }
        self.assertEqual(
            format_agent_answer(plan, result),
            "Top 2 departments by employee count: Shipping (45), Sales (34).",
        )

    def test_zero_employee_departments_answer(self):
        plan = {"intent": "departments_with_zero_employees"}
        result = {
            "status": "success",
            "row_count": 2,
            "rows": [
                {"DEPARTMENT_NAME": "Benefits", "EMPLOYEE_COUNT": 0},
                {"DEPARTMENT_NAME": "Treasury", "EMPLOYEE_COUNT": 0},
            ],
        }
        self.assertEqual(
            format_agent_answer(plan, result),
            "Found 2 departments with zero employees: Benefits, Treasury.",
        )

    def test_grouped_count_pluralization(self):
        plan = {"intent": "aggregation"}
        result = {
            "status": "success",
            "row_count": 2,
            "rows": [
                {"DEPARTMENT_NAME": "IT", "EMPLOYEE_COUNT": 5},
                {"DEPARTMENT_NAME": "Unassigned", "EMPLOYEE_COUNT": 1},
            ],
        }
        self.assertEqual(
            format_agent_answer(plan, result),
            "Employee counts were returned for 2 department categories. "
            "The total is 6 employees, including 1 unassigned employee.",
        )


if __name__ == "__main__":
    unittest.main(verbosity=2)
