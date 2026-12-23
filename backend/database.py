from contextlib import contextmanager
import oracledb

from config import settings


# Global connection pool
_pool = None


def init_pool():
    """Initialize the Oracle connection pool."""
    global _pool

    if _pool is not None:
        return

    _pool = oracledb.create_pool(
        user=settings.oracle_user,
        password=settings.oracle_password,
        dsn=settings.oracle_dsn,
        min=1,
        max=5,
        increment=1
    )


def close_pool():
    """Close the Oracle connection pool."""
    global _pool

    if _pool is not None:
        _pool.close()
        _pool = None


def check_database():
    """Verify Oracle connectivity and return connection details."""

    if _pool is None:
        raise RuntimeError("Oracle connection pool is not initialized")

    with _pool.acquire() as connection:
        with connection.cursor() as cursor:
            cursor.execute("""
                SELECT
                    SYS_CONTEXT('USERENV', 'SERVICE_NAME'),
                    USER
                FROM DUAL
            """)

            service_name, connected_user = cursor.fetchone()

            return {
                "service": service_name,
                "connected_user": connected_user
            }
@contextmanager
def get_connection():
    """Provide a reusable Oracle database connection."""

    if _pool is None:
        raise RuntimeError("Oracle connection pool is not initialized")

    with _pool.acquire() as connection:
        yield connection