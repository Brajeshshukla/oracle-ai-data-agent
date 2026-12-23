
# Approved relationships between application views.
# These relationships are explicitly configured and reviewed.

APPROVED_RELATIONSHIPS = [
    {
        "relationship_name": "EMPLOYEE_DEPARTMENT",

        "from_view": "HR.AI_V_EMPLOYEES",
        "from_column": "DEPARTMENT_ID",

        "to_view": "HR.AI_V_DEPARTMENTS",
        "to_column": "DEPARTMENT_ID",

        "cardinality": "many-to-one",

        "source_constraint": "EMP_DEPT_FK",

        "join_condition": (
            "AI_V_EMPLOYEES.DEPARTMENT_ID = "
            "AI_V_DEPARTMENTS.DEPARTMENT_ID"
        ),

        "description": (
            "Connects each employee to their department."
        )
    }
]


def get_approved_relationships():
    """Return approved relationships available to the Data Agent."""

    return {
        "relationships": APPROVED_RELATIONSHIPS
    }
