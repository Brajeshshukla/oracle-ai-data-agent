from pydantic import BaseModel, Field
from services.agent import ask_agent
from metadata.context import get_agent_context
from metadata.glossary import get_business_glossary
from metadata.context import get_schema_context
from metadata.relationships import get_approved_relationships
from metadata.catalog import get_approved_view_metadata
import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException

from database import init_pool, close_pool, check_database


logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

class AskRequest(BaseModel):
    question: str = Field(
        min_length=3,
        max_length=1000
    )
@asynccontextmanager
async def lifespan(app: FastAPI):
    """Manage Oracle connection pool lifecycle."""

    logger.info("Initializing Oracle connection pool")

    init_pool()

    yield

    logger.info("Closing Oracle connection pool")
    close_pool()


app = FastAPI(
    title="Oracle AI Data Agent",
    description="Natural Language to SQL Data Agent",
    version="0.2.0",
    lifespan=lifespan
)


@app.get("/")
def root():
    return {
        "message": "Welcome to Oracle AI Data Agent",
        "status": "running"
    }


@app.get("/health")
def health_check():
    return {
        "status": "healthy",
        "application": "Oracle AI Data Agent"
    }


@app.get("/health/db")
def database_health_check():

    try:
        details = check_database()

        return {
            "status": "healthy",
            "database": "connected",
            **details
        }

    except Exception as error:
        logger.exception("Oracle database health check failed")

        raise HTTPException(
            status_code=503,
            detail="Oracle database is unavailable"
        ) from error


@app.get("/metadata/views", tags=["Metadata"])
def metadata_views():
    """Return metadata for approved Oracle views."""

    try:
        return get_approved_view_metadata()

    except Exception as error:
        logger.exception("Metadata discovery failed")

        raise HTTPException(
            status_code=503,
            detail="Unable to retrieve database metadata"
        ) from error


@app.get("/metadata/relationships", tags=["Metadata"])
def metadata_relationships():
    """Return approved relationships between database views."""

    return get_approved_relationships()

@app.get("/metadata/schema", tags=["Metadata"])
def metadata_schema():
    """Return the complete approved database schema context."""

    try:
        return get_schema_context()

    except Exception as error:
        logger.exception("Schema context retrieval failed")

        raise HTTPException(
            status_code=503,
            detail="Unable to retrieve schema context"
        ) from error

@app.get("/metadata/glossary", tags=["Metadata"])
def metadata_glossary():
    """Return approved business terminology and mappings."""

    return get_business_glossary()


@app.get("/agent/context", tags=["Agent"])
def agent_context():
    """Return the complete knowledge context for the AI Data Agent."""

    try:
        return get_agent_context()

    except Exception:
        logger.exception("Agent context retrieval failed")

        raise HTTPException(
            status_code=503,
            detail="Unable to retrieve agent context"
        )


@app.post("/agent/ask", tags=["Agent"])
def agent_ask(request: AskRequest):
    """Process a business question and return Oracle results."""

    try:
        return ask_agent(request.question)

    except ValueError as error:
        raise HTTPException(
            status_code=400,
            detail=str(error)
        ) from error

    except Exception:
        logger.exception("Agent request failed")

        raise HTTPException(
            status_code=503,
            detail="Unable to process the database request"
        )
