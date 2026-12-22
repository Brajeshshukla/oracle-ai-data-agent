"""Deterministic natural-language understanding for the Oracle AI Data Agent.

This module intentionally supports a bounded set of business questions and
returns structured intent plans. It does not generate or execute SQL.
"""

import re
from datetime import datetime


EMPLOYEE_COUNT_PHRASES = [
    "employee count",
    "number of employees",
    "total employees",
    "headcount",
    "how many employees",
    "count employees",
    "count of employees",
    "how many staff",
]

DEPARTMENT_PHRASES = [
    "department",
    "departments",
    "business unit",
    "team",
]

GROUP_BY_PHRASES = [
    "by department",
    "per department",
    "in each department",
    "for each department",
    "for every department",
    "by business unit",
    "per business unit",
]

EMPLOYEE_LIST_PHRASES = [
    "show all employees",
    "list all employees",
    "list employees",
    "show employees",
    "show employee details",
    "employee details",
    "employee records",
]

ZERO_EMPLOYEE_PHRASES = [
    "departments with zero employees",
    "department with zero employees",
    "departments having zero employees",
    "departments with no employees",
    "department with no employees",
    "departments without employees",
    "departments without any employees",
    "which departments have no employees",
    "which departments have zero employees",
    "departments with no staff",
]

TOP_DEPARTMENT_METRIC_PHRASES = [
    "employee count",
    "number of employees",
    "headcount",
    "employees",
    "staff count",
]

MAX_TOP_N = 20
DEFAULT_TOP_N = 5


def normalize_question(question: str) -> str:
    """Normalize punctuation and casing for deterministic phrase matching."""
    return re.sub(r"[^a-z0-9]+", " ", question.lower()).strip()


def contains_phrase(text: str, phrases: list[str]) -> bool:
    """Return True when a complete phrase occurs in normalized text."""
    return any(
        re.search(
            rf"(?<![a-z0-9]){re.escape(phrase)}(?![a-z0-9])",
            text,
        )
        for phrase in phrases
    )


def extract_department_name(text: str):
    """Extract a department name from supported employee questions."""
    patterns = [
        r"\b(?:employees?|staff|personnel)\s+"
        r"(?:are\s+)?(?:in|from|within)\s+(?:the\s+)?(.+)$",
        r"\b(?:how many|count|number of|total)\s+"
        r"(?:the\s+)?(?:employees?|staff)\s+"
        r"(?:are\s+(?:there\s+)?)?"
        r"(?:in|from|within|for)\s+(?:the\s+)?(.+)$",
        r"\b(?:employee count|staff count|headcount)\s+"
        r"(?:for|in)\s+(?:the\s+)?(.+)$",
    ]

    department = None
    for pattern in patterns:
        match = re.search(pattern, text)
        if match:
            department = match.group(1).strip()
            break

    if not department:
        return None

    department = re.sub(r"\s+department$", "", department).strip()

    if department in {"", "department", "departments", "each", "every", "all", "any"}:
        return None

    if len(department) > 60:
        return None

    return department


def extract_top_n(normalized_question: str):
    """Extract a requested top-N count; default to five when omitted."""
    match = re.search(r"\btop\s+(\d{1,3})\s+departments?\b", normalized_question)
    if match:
        try:
            value = int(match.group(1))
        except ValueError:
            return None, "Please provide a valid number of departments."
    else:
        value = DEFAULT_TOP_N

    if not 1 <= value <= MAX_TOP_N:
        return None, f"Please request between 1 and {MAX_TOP_N} departments."

    return value, None


def extract_date_filter(question: str):
    """Extract a hire-date condition from the original question."""
    match = re.search(
        r"\bhired\s+(on\s+or\s+after|on\s+or\s+before|after|before)"
        r"\s+(\d{4}-\d{2}-\d{2})(?!\d)",
        question,
        flags=re.IGNORECASE,
    )

    if not match:
        return None, question

    operator_text = re.sub(r"\s+", " ", match.group(1).lower())
    date_value = match.group(2)

    try:
        datetime.strptime(date_value, "%Y-%m-%d")
    except ValueError:
        return {"invalid": True}, question

    operators = {
        "after": ">",
        "before": "<",
        "on or after": ">=",
        "on or before": "<=",
    }

    date_filter = {
        "column": "HIRE_DATE",
        "operator": operators[operator_text],
        "value": date_value,
    }

    remaining_question = question[:match.start()] + " " + question[match.end():]
    return date_filter, remaining_question


def _unsupported(message: str) -> dict:
    return {"status": "unsupported", "intent": None, "message": message}


def understand_question(question: str) -> dict:
    """Interpret supported business questions into structured intent plans."""
    if not isinstance(question, str) or not question.strip():
        return _unsupported("Please provide a valid business question.")

    normalized = normalize_question(question)

    has_employee_count = contains_phrase(normalized, EMPLOYEE_COUNT_PHRASES)
    has_employee_list = contains_phrase(normalized, EMPLOYEE_LIST_PHRASES)

    date_filter, remaining_question = extract_date_filter(question)
    if date_filter and date_filter.get("invalid"):
        return _unsupported("Invalid calendar date.")

    required_both_views = [
        "HR.AI_V_EMPLOYEES",
        "HR.AI_V_DEPARTMENTS",
    ]

    # SCENARIO 1: Departments with no assigned employees.
    if contains_phrase(normalized, ZERO_EMPLOYEE_PHRASES):
        return {
            "status": "supported",
            "intent": "departments_with_zero_employees",
            "metric": {
                "name": "employee_count",
                "aggregation": "COUNT",
                "view": "HR.AI_V_EMPLOYEES",
                "column": "EMPLOYEE_ID",
            },
            "group_by": {
                "name": "department",
                "view": "HR.AI_V_DEPARTMENTS",
                "column": "DEPARTMENT_NAME",
            },
            "required_views": required_both_views,
            "relationship": "EMPLOYEE_DEPARTMENT",
        }

    # SCENARIO 2: Top N departments ranked by employee count.
    has_top_departments = bool(
        re.search(r"\btop(?:\s+\d{1,3})?\s+departments?\b", normalized)
    )
    has_top_metric = contains_phrase(normalized, TOP_DEPARTMENT_METRIC_PHRASES)

    if has_top_departments and has_top_metric:
        top_n, error = extract_top_n(normalized)
        if error:
            return _unsupported(error)

        return {
            "status": "supported",
            "intent": "top_departments_by_employee_count",
            "top_n": top_n,
            "metric": {
                "name": "employee_count",
                "aggregation": "COUNT",
                "view": "HR.AI_V_EMPLOYEES",
                "column": "EMPLOYEE_ID",
            },
            "group_by": {
                "name": "department",
                "view": "HR.AI_V_DEPARTMENTS",
                "column": "DEPARTMENT_NAME",
            },
            "required_views": required_both_views,
            "relationship": "EMPLOYEE_DEPARTMENT",
        }

    # SCENARIO 3: Employee count by each department.
    is_grouped_count = contains_phrase(normalized, GROUP_BY_PHRASES)
    if has_employee_count and is_grouped_count:
        return {
            "status": "supported",
            "intent": "aggregation",
            "metric": {
                "name": "employee_count",
                "aggregation": "COUNT",
                "view": "HR.AI_V_EMPLOYEES",
                "column": "EMPLOYEE_ID",
            },
            "group_by": {
                "name": "department",
                "view": "HR.AI_V_DEPARTMENTS",
                "column": "DEPARTMENT_NAME",
            },
            "required_views": required_both_views,
            "relationship": "EMPLOYEE_DEPARTMENT",
        }

    # SCENARIO 4: Employee count in one department.
    if has_employee_count:
        department = extract_department_name(normalized)
        if department:
            return {
                "status": "supported",
                "intent": "employee_count_by_department",
                "metric": {
                    "name": "employee_count",
                    "aggregation": "COUNT",
                    "view": "HR.AI_V_EMPLOYEES",
                    "column": "EMPLOYEE_ID",
                },
                "department_filter": {
                    "column": "DEPARTMENT_NAME",
                    "value": department,
                    "view": "HR.AI_V_DEPARTMENTS",
                },
                "required_views": required_both_views,
                "relationship": "EMPLOYEE_DEPARTMENT",
            }

    # SCENARIO 5: Department and hire-date filters.
    if date_filter and has_employee_list:
        department = extract_department_name(normalize_question(remaining_question))
        if department:
            return {
                "status": "supported",
                "intent": "employee_list_by_department_and_hire_date",
                "department_filter": {
                    "column": "DEPARTMENT_NAME",
                    "value": department,
                    "view": "HR.AI_V_DEPARTMENTS",
                },
                "date_filter": date_filter,
                "required_views": required_both_views,
                "relationship": "EMPLOYEE_DEPARTMENT",
            }

    # SCENARIO 6: Hire-date filtering.
    if date_filter:
        return {
            "status": "supported",
            "intent": "employee_list_by_hire_date",
            "date_filter": date_filter,
            "required_views": ["HR.AI_V_EMPLOYEES"],
        }

    # SCENARIO 7: Department-filtered employee listing.
    if has_employee_list:
        department = extract_department_name(normalized)
        if department:
            return {
                "status": "supported",
                "intent": "employee_list_by_department",
                "department_filter": {
                    "column": "DEPARTMENT_NAME",
                    "value": department,
                    "view": "HR.AI_V_DEPARTMENTS",
                },
                "required_views": required_both_views,
                "relationship": "EMPLOYEE_DEPARTMENT",
            }

    # SCENARIO 8: Employee listing.
    if has_employee_list:
        return {
            "status": "supported",
            "intent": "employee_list",
            "required_views": ["HR.AI_V_EMPLOYEES"],
            "columns": [
                "EMPLOYEE_ID",
                "FIRST_NAME",
                "LAST_NAME",
                "DEPARTMENT_ID",
                "JOB_ID",
                "HIRE_DATE",
            ],
        }

    return _unsupported(
        "Currently supported: employee listing, department filtering, "
        "hire-date filtering, employee counts by department, top departments "
        "by employee count, and departments with zero employees."
    )
