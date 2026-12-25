"""Conservative SQL validator for the Oracle AI Data Agent.

This validator is an application-level guard, not a replacement for Oracle
privileges. Keep the DATA_AGENT_RO account restricted to SELECT on the
explicitly approved views.
"""

from __future__ import annotations

from typing import Any

import sqlglot
from sqlglot import exp
from sqlglot.errors import SqlglotError


# Explicit database-object allowlist. Keep in sync with the reviewed metadata
# catalog and the privileges granted to DATA_AGENT_RO.
APPROVED_TABLES = {
    ("HR", "AI_V_EMPLOYEES"),
    ("HR", "AI_V_DEPARTMENTS"),
}

# Only functions currently required by the deterministic SQL generator.
# SQLGlot may normalize Oracle NVL to COALESCE, so both names are accepted.
APPROVED_FUNCTIONS = {
    "COUNT",
    "UPPER",
    "NVL",
    "COALESCE",
}

# SQLGlot models some SQL syntax expressions using classes that also inherit
# from exp.Func. They are operators/expressions, not callable database
# functions, so they must not be checked against APPROVED_FUNCTIONS.
NON_CALLABLE_FUNCTION_NODES = {
    "AND",
    "OR",
    "NOT",
    "CASE",
}


# SQLGlot AST node names that should never occur in an accepted query.
# The root SELECT check and table/function allowlists provide the main checks;
# this is additional defense for hints, locking and SELECT-INTO constructs.
FORBIDDEN_NODE_NAMES = {
    "COMMAND",
    "HINT",
    "INTO",
    "LOCK",
}


# Reject table features not used by the current generator. Alias is permitted.
FORBIDDEN_TABLE_ARGUMENTS = {
    "catalog",       # e.g. cross-catalog / database qualification
    "format",
    "laterals",
    "pivots",
    "sample",
    "system_time",
    "version",
}


def _invalid(reason: str) -> dict[str, Any]:
    return {"valid": False, "reason": reason}


def _function_name(function: exp.Func) -> str:
    """Return a stable function name across SQLGlot's named/anonymous nodes."""
    if isinstance(function, exp.Anonymous):
        return str(function.name).upper()

    # Built-in functions such as COUNT and UPPER expose sql_name().
    try:
        return str(function.sql_name()).upper()
    except (AttributeError, TypeError):
        return function.__class__.__name__.upper()


def validate_sql(sql: str) -> dict[str, Any]:
    """Validate one read-only SELECT against the approved Oracle views.

    Current policy:
      1. Exactly one parseable SQL statement.
      2. SELECT only; no SELECT INTO, FOR UPDATE, hints or CTEs.
      3. Every table reference must be explicitly schema-qualified and allowlisted.
      4. Only approved callable functions; CASE and boolean operators are
         permitted as SQL expressions, not treated as database functions.
      5. No table sampling, pivots, temporal clauses or catalog qualification.

    Bind variables are permitted. This function validates SQL structure; the
    executor must continue binding parameters separately and enforcing time
    and row limits.
    """
    if not isinstance(sql, str) or not sql.strip():
        return _invalid("SQL cannot be empty.")

    try:
        statements = sqlglot.parse(sql, read="oracle")

        # Reject empty input, trailing empty statements and multiple statements.
        if len(statements) != 1 or statements[0] is None:
            return _invalid("Exactly one SQL statement is required.")

        statement = statements[0]

        if not isinstance(statement, exp.Select):
            return _invalid("Only SELECT statements are allowed.")

        # CTEs are not used by the current generator. Disallow them until their
        # semantics and object references are explicitly supported and tested.
        if statement.args.get("with"):
            return _invalid("Common table expressions (WITH) are not currently allowed.")

        # Reject SELECT INTO, locking reads and optimizer hints.
        for argument in ("into", "locks", "hint"):
            if statement.args.get(argument):
                return _invalid(
                    "SELECT INTO, locking clauses and SQL hints are not allowed."
                )

        referenced_tables: set[tuple[str, str]] = set()
        for table in statement.find_all(exp.Table):
            owner = (table.db or "").upper()
            table_name = (table.name or "").upper()

            # Require explicit HR qualification. Do not accept synonyms or
            # rely on the session's current schema.
            object_name = (owner, table_name)
            if object_name not in APPROVED_TABLES:
                return _invalid(
                    f"Unapproved database object: {owner or '<unqualified>'}.{table_name or '<unknown>'}"
                )

            # Reject Oracle database-link/catalog qualification and other
            # table extensions not emitted by the current SQL generator.
            for argument in FORBIDDEN_TABLE_ARGUMENTS:
                if table.args.get(argument):
                    return _invalid(
                        f"Table feature '{argument}' is not allowed."
                    )

            referenced_tables.add(object_name)

        if not referenced_tables:
            return _invalid("SQL must reference an approved database view.")

        # Reject unknown or potentially side-effecting functions. SELECT alone
        # is not enough in Oracle because callable PL/SQL functions may have
        # side effects. Extend this allowlist only after reviewing a function.
        allowed_functions: set[str] = set()
        for function in statement.find_all(exp.Func):
            node_name = function.__class__.__name__.upper()

            # These nodes represent SQL boolean/conditional syntax rather
            # than calls to database functions. For example, CASE ... END
            # and predicates joined with AND are required by our generator.
            if node_name in NON_CALLABLE_FUNCTION_NODES:
                continue

            # SQLGlot represents each WHEN branch inside a CASE expression
            # using an exp.If node. It is SQL syntax, not a callable IF()
            # database function. Skip it only when it is directly owned by a
            # CASE expression; do not globally approve a function named IF.
            if node_name == "IF" and isinstance(function.parent, exp.Case):
                continue

            name = _function_name(function)
            if name not in APPROVED_FUNCTIONS:
                return _invalid(f"Function '{name}' is not approved.")
            allowed_functions.add(name)

        # Extra guard for AST constructs such as hints/locks that may be
        # represented below the SELECT node rather than in its root arguments.
        for node in statement.walk():
            node_name = node.__class__.__name__.upper()
            if node_name in FORBIDDEN_NODE_NAMES:
                return _invalid(f"SQL construct '{node_name}' is not allowed.")

        return {
            "valid": True,
            "statement_type": "SELECT",
            "referenced_tables": sorted(
                f"{owner}.{name}" for owner, name in referenced_tables
            ),
            "approved_functions": sorted(allowed_functions),
            "reason": "SQL validation successful.",
        }

    except SqlglotError:
        # Includes parser and tokenizer errors (for example malformed tokens).
        return _invalid("Invalid Oracle SQL syntax.")
