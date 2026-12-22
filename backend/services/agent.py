
from services.nlu import understand_question
from services.sql_generator import generate_sql
from services.sql_executor import execute_read_only_sql
from services.response_formatter import format_agent_answer


def ask_agent(question: str) -> dict:
    """
    Orchestrate the complete Natural Language to SQL workflow.
    """

    if not question or not question.strip():
        raise ValueError("Question cannot be empty.")

    # Step 1: Understand the business question
    interpretation = understand_question(question)

    if interpretation["status"] != "supported":
        return {
            "status": "unsupported",
            "question": question,
            "message": interpretation["message"]
        }

    # Step 2: Generate Oracle SQL
    generated = generate_sql(interpretation)

    if generated["status"] != "generated":
        return {
            "status": "unsupported",
            "question": question,
            "message": "Unable to generate SQL."
        }

    # Step 3: Validate and execute SQL
    result = execute_read_only_sql(
        generated["sql"],
        parameters=generated.get("parameters")
    )

    # Step 4: Handle unknown departments
    if (
        interpretation["intent"] == "employee_count_by_department"
        and result.get("status") == "success"
        and result.get("row_count") == 0
    ):
        department_name = interpretation.get(
            "department_filter", {}
        ).get("value", "Unknown")

        message = (
            f"No department named '{department_name}' was found."
        )

        return {
            "status": "not_found",
            "question": question,
            "intent": interpretation["intent"],
            "message": message,
            "answer": message,
            "sql": generated["sql"],
            "explanation": generated["explanation"],
            "result": result
        }

    # Step 5: Generate business-friendly answer
    answer = format_agent_answer(
        interpretation,
        result
    )

    # Step 6: Return complete response
    return {
        "status": "success",
        "question": question,
        "intent": interpretation["intent"],
        "answer": answer,
        "sql": generated["sql"],
        "explanation": generated["explanation"],
        "result": result
    }
