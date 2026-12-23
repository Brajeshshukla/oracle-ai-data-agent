from metadata.glossary import get_business_glossary
from metadata.catalog import get_approved_view_metadata
from metadata.relationships import get_approved_relationships


def get_schema_context():
    """
    Combine approved database views, columns
    and relationships into one schema context.
    """

    view_metadata = get_approved_view_metadata()
    relationship_metadata = get_approved_relationships()

    return {
        "schema_name": "HR_APPROVED_SCHEMA",
        "views": view_metadata["views"],
        "relationships": relationship_metadata["relationships"]
    }
def get_agent_context():
    """
    Build the complete knowledge context for the Data Agent.
    """

    schema = get_schema_context()
    glossary = get_business_glossary()

    return {
        "schema_name": schema["schema_name"],
        "views": schema["views"],
        "relationships": schema["relationships"],
        "business_glossary": glossary["terms"]
    }