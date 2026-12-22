"""Deterministic, parameterized SQL generator for the Oracle AI Data Agent.

Only the reviewed HR views are referenced:
    HR.AI_V_EMPLOYEES
    HR.AI_V_DEPARTMENTS

This module generates read-only SELECT statements. SQL validation and Oracle
account privileges remain separate enforcement layers.
"""

from __future__ import annotations

from collections.abc import Mapping
from datetime import date, datetime
from typing import Any


EMPLOYEE_VIEW = "HR.AI_V_EMPLOYEES"
DEPARTMENT_VIEW = "HR.AI_V_DEPARTMENTS"
EMPLOYEE_COLUMNS = """\
    e.EMPLOYEE_ID,
    e.FIRST_NAME,
    e.LAST_NAME,
    e.DEPARTMENT_ID,
    e.JOB_ID,
    e.HIRE_DATE"""
MAX_TOP_N = 20


def _mapping(value: Any) -> Mapping[str, Any]:
    return value if isinstance(value, Mapping) else {}


def _first_value(source: Mapping[str, Any], *keys: str) -> Any:
    for key in keys:
        value = source.get(key)
        if value is not None:
            return value
    return None


def _get_filters(plan: Mapping[str, Any]) -> Mapping[str, Any]:
    return _mapping(_first_value(plan, "filters", "filter"))


def _get_department_name(plan: Mapping[str, Any]) -> str:
    filters = _get_filters(plan)
    entities = _mapping(plan.get("entities"))
    value = _first_value(filters, "department_name", "department", "dept_name")
    if value is None:
        value = _first_value(plan, "department_name", "department", "dept_name")
    if value is None:
        value = _first_value(entities, "department_name", "department")
    if value is None:
        value = _first_value(
            _mapping(plan.get("department_filter")), "value", "name", "text"
        )

    if isinstance(value, Mapping):
        value = _first_value(value, "value", "name", "text")

    if not isinstance(value, str) or not value.strip():
        raise ValueError("The NLU plan does not contain a valid department name.")
    return value.strip()


def _get_hire_date(plan: Mapping[str, Any]) -> date | datetime:
    filters = _get_filters(plan)
    value = _first_value(filters, "hire_date", "date_value", "date")
    if value is None:
        value = _first_value(plan, "hire_date", "date_value", "date")
    if value is None:
        value = _first_value(_mapping(plan.get("date_filter")), "value", "date")

    if isinstance(value, Mapping):
        value = _first_value(value, "value", "date", "hire_date")
    if isinstance(value, datetime):
        return value
    if isinstance(value, date):
        return value
    if isinstance(value, str):
        try:
            return date.fromisoformat(value.strip())
        except ValueError as exc:
            raise ValueError(
                f"Invalid hire date '{value}'. Expected YYYY-MM-DD."
            ) from exc
    raise ValueError("The NLU plan does not contain a valid hire date.")


def _get_date_operator(plan: Mapping[str, Any]) -> str:
    filters = _get_filters(plan)
    date_filter = _mapping(plan.get("date_filter"))
    value = _first_value(
        filters, "hire_date_operator", "date_operator", "operator", "comparison"
    )
    if value is None:
        value = _first_value(
            plan, "hire_date_operator", "date_operator", "operator", "comparison"
        )
    if value is None:
        value = _first_value(date_filter, "operator", "comparison")
    if value is None:
        return ">"

    operators = {
        ">": ">", "after": ">", "greater than": ">",
        ">=": ">=", "on or after": ">=", "since": ">=",
        "<": "<", "before": "<", "less than": "<",
        "<=": "<=", "on or before": "<=",
        "=": "=", "equal": "=", "equals": "=", "on": "=",
    }
    normalized = str(value).strip().lower()
    if normalized not in operators:
        raise ValueError(f"Unsupported hire-date comparison: {value!r}")
    return operators[normalized]


def _get_top_n(plan: Mapping[str, Any]) -> int:
    value = plan.get("top_n", 5)
    if isinstance(value, bool) or not isinstance(value, int):
        raise ValueError("The requested top-N value must be an integer.")
    if not 1 <= value <= MAX_TOP_N:
        raise ValueError(f"Top-N must be between 1 and {MAX_TOP_N}.")
    return value


def _result(
    intent: str,
    sql: str,
    explanation: str,
    parameters: dict[str, Any] | None = None,
) -> dict[str, Any]:
    return {
        "status": "generated",
        "intent": intent,
        "sql": sql.strip(),
        "parameters": parameters or {},
        "explanation": explanation,
    }


def generate_sql(plan: dict[str, Any]) -> dict[str, Any]:
    """Generate one approved SELECT statement for a recognized NLU intent."""
    if not isinstance(plan, Mapping):
        raise TypeError("generate_sql expects the NLU plan to be a dictionary.")

    intent = plan.get("intent")
    if not isinstance(intent, str) or not intent.strip():
        raise ValueError("The NLU plan is missing a valid 'intent'.")
    intent = intent.strip()

    # SCENARIO 1: Department and hire-date filtered employee listing.
    if intent == "employee_list_by_department_and_hire_date":
        department_name = _get_department_name(plan)
        hire_date = _get_hire_date(plan)
        date_operator = _get_date_operator(plan)
        sql = f"""
            SELECT {EMPLOYEE_COLUMNS}
            FROM {EMPLOYEE_VIEW} e
            JOIN {DEPARTMENT_VIEW} d
              ON e.DEPARTMENT_ID = d.DEPARTMENT_ID
            WHERE UPPER(d.DEPARTMENT_NAME) = UPPER(:department_name)
              AND e.HIRE_DATE {date_operator} :hire_date
            ORDER BY e.HIRE_DATE, e.EMPLOYEE_ID
        """
        return _result(
            intent, sql,
            f"Retrieves employees in {department_name} hired {date_operator} {hire_date.isoformat()}.",
            {"department_name": department_name, "hire_date": hire_date},
        )

    # SCENARIO 2: Hire-date filtered employee listing.
    if intent == "employee_list_by_hire_date":
        hire_date = _get_hire_date(plan)
        date_operator = _get_date_operator(plan)
        sql = f"""
            SELECT {EMPLOYEE_COLUMNS}
            FROM {EMPLOYEE_VIEW} e
            WHERE e.HIRE_DATE {date_operator} :hire_date
            ORDER BY e.HIRE_DATE, e.EMPLOYEE_ID
        """
        return _result(
            intent, sql,
            f"Retrieves employees hired {date_operator} {hire_date.isoformat()}.",
            {"hire_date": hire_date},
        )

    # SCENARIO 3: Employees in one department.
    if intent == "employee_list_by_department":
        department_name = _get_department_name(plan)
        sql = f"""
            SELECT {EMPLOYEE_COLUMNS}
            FROM {EMPLOYEE_VIEW} e
            JOIN {DEPARTMENT_VIEW} d
              ON e.DEPARTMENT_ID = d.DEPARTMENT_ID
            WHERE UPPER(d.DEPARTMENT_NAME) = UPPER(:department_name)
            ORDER BY e.EMPLOYEE_ID
        """
        return _result(
            intent, sql,
            f"Retrieves employees belonging to {department_name}.",
            {"department_name": department_name},
        )

    # SCENARIO 4: All employees.
    if intent == "employee_list":
        sql = f"""
            SELECT {EMPLOYEE_COLUMNS}
            FROM {EMPLOYEE_VIEW} e
            ORDER BY e.EMPLOYEE_ID
        """
        return _result(intent, sql, "Retrieves employees from the approved employee view.")

    # SCENARIO 5: Employee count for one department.
    if intent == "employee_count_by_department":
        department_name = _get_department_name(plan)
        sql = f"""
            SELECT
                d.DEPARTMENT_NAME,
                COUNT(e.EMPLOYEE_ID) AS EMPLOYEE_COUNT
            FROM {DEPARTMENT_VIEW} d
            LEFT JOIN {EMPLOYEE_VIEW} e
              ON d.DEPARTMENT_ID = e.DEPARTMENT_ID
            WHERE UPPER(d.DEPARTMENT_NAME) = UPPER(:department_name)
            GROUP BY d.DEPARTMENT_ID, d.DEPARTMENT_NAME
        """
        return _result(
            intent, sql,
            f"Counts employees assigned to the {department_name} department, including zero.",
            {"department_name": department_name},
        )

    # SCENARIO 6: Counts for all departments, including zero and unassigned.
    if intent == "aggregation":
        sql = f"""
            SELECT
                CASE
                    WHEN d.DEPARTMENT_ID IS NULL THEN 'Unassigned'
                    ELSE d.DEPARTMENT_NAME
                END AS DEPARTMENT_NAME,
                COUNT(e.EMPLOYEE_ID) AS EMPLOYEE_COUNT
            FROM {DEPARTMENT_VIEW} d
            FULL OUTER JOIN {EMPLOYEE_VIEW} e
              ON d.DEPARTMENT_ID = e.DEPARTMENT_ID
            GROUP BY d.DEPARTMENT_ID, d.DEPARTMENT_NAME
            ORDER BY DEPARTMENT_NAME
        """
        return _result(
            intent, sql,
            "Counts employees in every department, including zero-count departments and unassigned employees.",
        )

    # SCENARIO 7: Top N departments by employee count.
    if intent == "top_departments_by_employee_count":
        top_n = _get_top_n(plan)
        sql = f"""
            SELECT
                d.DEPARTMENT_NAME,
                COUNT(e.EMPLOYEE_ID) AS EMPLOYEE_COUNT
            FROM {DEPARTMENT_VIEW} d
            LEFT JOIN {EMPLOYEE_VIEW} e
              ON d.DEPARTMENT_ID = e.DEPARTMENT_ID
            GROUP BY d.DEPARTMENT_ID, d.DEPARTMENT_NAME
            ORDER BY COUNT(e.EMPLOYEE_ID) DESC, d.DEPARTMENT_NAME
            FETCH FIRST {top_n} ROWS ONLY
        """
        return _result(
            intent, sql,
            f"Returns the top {top_n} departments ranked by employee count.",
        )

    # SCENARIO 8: Departments with no assigned employees.
    if intent == "departments_with_zero_employees":
        sql = f"""
            SELECT
                d.DEPARTMENT_NAME,
                COUNT(e.EMPLOYEE_ID) AS EMPLOYEE_COUNT
            FROM {DEPARTMENT_VIEW} d
            LEFT JOIN {EMPLOYEE_VIEW} e
              ON d.DEPARTMENT_ID = e.DEPARTMENT_ID
            GROUP BY d.DEPARTMENT_ID, d.DEPARTMENT_NAME
            HAVING COUNT(e.EMPLOYEE_ID) = 0
            ORDER BY d.DEPARTMENT_NAME
        """
        return _result(
            intent, sql,
            "Returns departments that currently have no assigned employees.",
        )

    raise ValueError(
        f"Unsupported intent '{intent}'. No SQL was generated. "
        "Check the intent returned by services/nlu.py."
    )
