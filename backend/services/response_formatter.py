"""Deterministic business-language formatting for Oracle Data Agent results."""


def _employee_word(count: int) -> str:
    return "employee" if count == 1 else "employees"


def format_agent_answer(interpretation: dict, result: dict) -> str:
    """Convert successful SQL results into concise business-friendly text."""
    if result.get("status") != "success":
        return "The database query could not be completed."

    intent = interpretation.get("intent")
    rows = result.get("rows") or []
    row_count = int(result.get("row_count") or 0)
    truncated = bool(result.get("truncated", False))

    if intent == "employee_count_by_department":
        if not rows:
            return "No matching department was found."
        department = rows[0].get("DEPARTMENT_NAME", "Unknown")
        count = int(rows[0].get("EMPLOYEE_COUNT") or 0)
        return f"There are {count} {_employee_word(count)} in the {department} department."

    if intent == "aggregation":
        total = sum(int(row.get("EMPLOYEE_COUNT") or 0) for row in rows)
        unassigned = sum(
            int(row.get("EMPLOYEE_COUNT") or 0)
            for row in rows
            if str(row.get("DEPARTMENT_NAME", "")).strip().upper() == "UNASSIGNED"
        )
        unassigned_phrase = f"{unassigned} unassigned {_employee_word(unassigned)}"
        return (
            f"Employee counts were returned for {len(rows)} department categories. "
            f"The total is {total} {_employee_word(total)}, including {unassigned_phrase}."
        )

    if intent == "top_departments_by_employee_count":
        if not rows:
            return "No department data was found."
        ranked = ", ".join(
            f"{row.get('DEPARTMENT_NAME', 'Unknown')} "
            f"({int(row.get('EMPLOYEE_COUNT') or 0)})"
            for row in rows
        )
        return f"Top {len(rows)} departments by employee count: {ranked}."

    if intent == "departments_with_zero_employees":
        if not rows:
            return "All departments currently have at least one assigned employee."
        names = ", ".join(str(row.get("DEPARTMENT_NAME", "Unknown")) for row in rows)
        return f"Found {len(rows)} departments with zero employees: {names}."

    if intent and intent.startswith("employee_list"):
        if row_count == 0:
            return "No employees matched your search criteria."
        if truncated:
            return f"Found at least {row_count} employee records. The displayed results are truncated."
        return f"Found {row_count} employee records."

    if row_count == 0:
        return "The query completed but returned no records."
    return f"The query completed successfully and returned {row_count} rows."
