from database import get_connection

# Only approved database views are available to the Data Agent.
APPROVED_VIEWS = [
    ("HR", "AI_V_EMPLOYEES"),
    ("HR", "AI_V_DEPARTMENTS")
]


def get_approved_view_metadata():
    """Retrieve column metadata for approved Oracle views."""

    query = """
        SELECT
            COLUMN_ID,
            COLUMN_NAME,
            DATA_TYPE,
            DATA_LENGTH,
            DATA_PRECISION,
            DATA_SCALE,
            NULLABLE
        FROM ALL_TAB_COLUMNS
        WHERE OWNER = :owner
          AND TABLE_NAME = :table_name
        ORDER BY COLUMN_ID
    """

    views = []

    with get_connection() as connection:
        with connection.cursor() as cursor:

            for owner, view_name in APPROVED_VIEWS:

                cursor.execute(
                    query,
                    owner=owner,
                    table_name=view_name
                )

                rows = cursor.fetchall()

                if not rows:
                    continue

                columns = []

                for row in rows:
                    columns.append({
                        "position": row[0],
                        "column_name": row[1],
                        "data_type": row[2],
                        "data_length": row[3],
                        "data_precision": row[4],
                        "data_scale": row[5],
                        "nullable": row[6] == "Y"
                    })

                views.append({
                    "owner": owner,
                    "view_name": view_name,
                    "columns": columns
                })

    return {"views": views}
