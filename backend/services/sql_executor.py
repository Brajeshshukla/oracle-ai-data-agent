
from datetime import date, datetime, time
from decimal import Decimal

from database import get_connection
from services.sql_validator import validate_sql


MAX_ROWS = 100
QUERY_TIMEOUT_MS = 10000


def serialize_value(value):
    """Convert Oracle values into JSON-compatible values."""

    if isinstance(value, (datetime, date, time)):
        return value.isoformat()

    if isinstance(value, Decimal):
        if value == value.to_integral_value():
            return int(value)
        return float(value)

    return value


def execute_read_only_sql(
    sql: str,
    max_rows: int = MAX_ROWS,
    parameters: dict | None = None
) -> dict:
    """
    Execute validated SELECT SQL using the Oracle pool.

    Returns column names, rows and execution metadata.
    """

    if not isinstance(sql, str) or not sql.strip():
        raise ValueError("SQL cannot be empty.")

    if not 1 <= max_rows <= MAX_ROWS:
        raise ValueError(
            f"Maximum rows must be between 1 and {MAX_ROWS}."
        )

    # Validate SQL again immediately before execution.
    validation = validate_sql(sql)

    if not validation["valid"]:
        raise ValueError(validation["reason"])

    with get_connection() as connection:

        # Timeout for an individual database round trip.
        connection.call_timeout = QUERY_TIMEOUT_MS

        with connection.cursor() as cursor:

            cursor.arraysize = min(max_rows + 1, 1000)

            cursor.execute(sql, parameters or {})

            columns = [
                description[0]
                for description in cursor.description
            ]

            fetched_rows = cursor.fetchmany(max_rows + 1)

            truncated = len(fetched_rows) > max_rows

            selected_rows = fetched_rows[:max_rows]

            rows = [
                {
                    columns[index]: serialize_value(value)
                    for index, value in enumerate(row)
                }
                for row in selected_rows
            ]

            return {
                "status": "success",
                "row_count": len(rows),
                "truncated": truncated,
                "columns": columns,
                "rows": rows,
                "executed_as": "DATA_AGENT_RO",
                "referenced_tables": validation[
                    "referenced_tables"
                ]
            }
