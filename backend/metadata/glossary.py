
BUSINESS_GLOSSARY = {
    "terms": [
        {
            "term": "employee",
            "synonyms": ["employees", "staff", "personnel"],
            "description": "A person represented in the employee dataset.",
            "source_view": "HR.AI_V_EMPLOYEES",
            "columns": [
                "EMPLOYEE_ID",
                "FIRST_NAME",
                "LAST_NAME",
                "DEPARTMENT_ID",
                "JOB_ID",
                "HIRE_DATE"
            ]
        },
        {
            "term": "department",
            "synonyms": ["departments", "business unit", "team"],
            "description": "An organizational department.",
            "source_view": "HR.AI_V_DEPARTMENTS",
            "columns": [
                "DEPARTMENT_ID",
                "DEPARTMENT_NAME"
            ]
        },
        {
            "term": "employee name",
            "synonyms": ["name of employee", "staff name"],
            "description": "The employee's first and last name.",
            "source_view": "HR.AI_V_EMPLOYEES",
            "columns": ["FIRST_NAME", "LAST_NAME"]
        },
        {
            "term": "employee count",
            "synonyms": [
                "number of employees",
                "total employees",
                "headcount"
            ],
            "description": "Number of employees.",
            "source_view": "HR.AI_V_EMPLOYEES",
            "aggregation": "COUNT",
            "column": "EMPLOYEE_ID"
        },
        {
            "term": "department name",
            "synonyms": ["name of department"],
            "description": "The descriptive name of a department.",
            "source_view": "HR.AI_V_DEPARTMENTS",
            "column": "DEPARTMENT_NAME"
        },
        {
            "term": "hire date",
            "synonyms": ["joining date", "date of joining"],
            "description": "The date an employee joined the organization.",
            "source_view": "HR.AI_V_EMPLOYEES",
            "column": "HIRE_DATE"
        }
    ]
}


def get_business_glossary():
    """Return approved business terminology and mappings."""
    return BUSINESS_GLOSSARY
