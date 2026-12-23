
import sqlglot
from sqlglot import exp
from sqlglot.errors import ParseError


# Explicit database object allowlist
APPROVED_TABLES = {
    ("HR", "AI_V_EMPLOYEES"),
    ("HR", "AI_V_DEPARTMENTS")
}


def validate_sql(sql: str) -> dict:
    """
    Validate SQL before Oracle execution.

    Rules:
    1. Exactly one SQL statement.
    2. SELECT statements only.
    3. Only approved HR views.
    """

    if not sql or not sql.strip():
        return {
            "valid": False,
            "reason": "SQL cannot be empty."
        }

    try:
        statements = sqlglot.parse(sql, read="oracle")

        # Reject multiple statements
        if len(statements) != 1 or statements[0] is None:
            return {
                "valid": False,
                "reason": "Multiple SQL statements are not allowed."
            }

        statement = statements[0]

        # Allow SELECT only
        if not isinstance(statement, exp.Select):
            return {
                "valid": False,
                "reason": "Only SELECT statements are allowed."
            }

        # Reject SELECT FOR UPDATE
        if statement.args.get("locks"):
            return {
                "valid": False,
                "reason": "Locking SELECT statements are not allowed."
            }

        # Validate every referenced database object
        tables = list(statement.find_all(exp.Table))

        if not tables:
            return {
                "valid": False,
                "reason": "SQL must reference an approved database view."
            }

        referenced_tables = set()

        for table in tables:
            owner = (table.db or "").upper()
            table_name = table.name.upper()

            object_name = (owner, table_name)

            if object_name not in APPROVED_TABLES:
                return {
                    "valid": False,
                    "reason": (
                        f"Unapproved database object: "
                        f"{owner}.{table_name}"
                    )
                }

            referenced_tables.add(object_name)

        return {
            "valid": True,
            "statement_type": "SELECT",
            "referenced_tables": sorted(
                f"{owner}.{name}"
                for owner, name in referenced_tables
            ),
            "reason": "SQL validation successful."
        }

    except ParseError:
        return {
            "valid": False,
            "reason": "Invalid Oracle SQL syntax."
        }
