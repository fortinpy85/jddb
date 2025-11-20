#!/usr/bin/env python3
"""
Comprehensive database setup script for JDDB.
This script handles:
1. PostgreSQL user/role creation
2. Database creation
3. Required extensions (pgvector, pg_trgm)
4. Table creation via SQLAlchemy
5. Alembic migrations
6. Health checks
"""

import asyncio
import sys
import getpass
from pathlib import Path
from typing import Optional

# Add src to path
sys.path.insert(0, str(Path(__file__).parent.parent / "src"))

from sqlalchemy import create_engine, text
from sqlalchemy.exc import SQLAlchemyError
import psycopg2
from psycopg2 import sql
from psycopg2.extensions import ISOLATION_LEVEL_AUTOCOMMIT

from jd_ingestion.config import settings
from jd_ingestion.utils.logging import configure_logging, get_logger

configure_logging()
logger = get_logger(__name__)


def get_db_config_from_url(url: str) -> dict:
    """Extract database configuration from connection URL."""
    # Format: postgresql://user:password@host:port/database
    try:
        parts = url.replace("postgresql://", "").replace("postgresql+asyncpg://", "")
        auth, location = parts.split("@")
        username, password = auth.split(":")
        host_port, database = location.split("/")
        host, port = host_port.split(":")

        return {
            "user": username,
            "password": password,
            "host": host,
            "port": int(port),
            "database": database,
        }
    except Exception as e:
        logger.error(f"Failed to parse database URL: {e}")
        raise ValueError(f"Invalid database URL format: {url}")


def create_user_and_database(
    admin_user: str = "postgres",
    admin_password: Optional[str] = None,
) -> None:
    """
    Create PostgreSQL user and database.

    Args:
        admin_user: PostgreSQL admin username (default: postgres)
        admin_password: PostgreSQL admin password (will prompt if not provided)
    """
    config = get_db_config_from_url(settings.database_sync_url)

    if not admin_password:
        admin_password = getpass.getpass(
            f"Enter password for PostgreSQL admin user '{admin_user}': "
        )

    try:
        # Connect to postgres database as admin
        conn = psycopg2.connect(
            host=config["host"],
            port=config["port"],
            database="postgres",
            user=admin_user,
            password=admin_password,
        )
        conn.set_isolation_level(ISOLATION_LEVEL_AUTOCOMMIT)
        cursor = conn.cursor()

        # Check if user exists
        cursor.execute("SELECT 1 FROM pg_roles WHERE rolname = %s", (config["user"],))
        user_exists = cursor.fetchone()

        if not user_exists:
            logger.info(f"Creating PostgreSQL user '{config['user']}'...")
            cursor.execute(
                sql.SQL("CREATE ROLE {} WITH LOGIN PASSWORD %s").format(
                    sql.Identifier(config["user"])
                ),
                (config["password"],),
            )
            logger.info(f"✓ User '{config['user']}' created successfully")
        else:
            logger.info(f"✓ User '{config['user']}' already exists")

        # Check if database exists
        cursor.execute(
            "SELECT 1 FROM pg_database WHERE datname = %s", (config["database"],)
        )
        db_exists = cursor.fetchone()

        if not db_exists:
            logger.info(f"Creating database '{config['database']}'...")
            cursor.execute(
                sql.SQL("CREATE DATABASE {} OWNER {}").format(
                    sql.Identifier(config["database"]),
                    sql.Identifier(config["user"]),
                )
            )
            logger.info(f"✓ Database '{config['database']}' created successfully")
        else:
            logger.info(f"✓ Database '{config['database']}' already exists")

        # Grant privileges
        cursor.execute(
            sql.SQL("GRANT ALL PRIVILEGES ON DATABASE {} TO {}").format(
                sql.Identifier(config["database"]),
                sql.Identifier(config["user"]),
            )
        )
        logger.info(f"✓ Privileges granted to '{config['user']}'")

        cursor.close()
        conn.close()

    except psycopg2.Error as e:
        logger.error(f"Failed to create user/database: {e}")
        logger.error(
            f"\nMake sure PostgreSQL is running and '{admin_user}' user has admin privileges"
        )
        raise
    except Exception as e:
        logger.error(f"Unexpected error: {e}")
        raise


def create_extensions() -> None:
    """Create required PostgreSQL extensions."""
    try:
        engine = create_engine(settings.database_sync_url)
        with engine.connect() as conn:
            with conn.begin():
                # pgvector for embeddings
                logger.info("Creating pgvector extension...")
                conn.execute(text("CREATE EXTENSION IF NOT EXISTS vector"))
                logger.info("✓ pgvector extension ready")

                # pg_trgm for fuzzy text search
                logger.info("Creating pg_trgm extension...")
                conn.execute(text("CREATE EXTENSION IF NOT EXISTS pg_trgm"))
                logger.info("✓ pg_trgm extension ready")

        engine.dispose()
    except SQLAlchemyError as e:
        logger.error(f"Failed to create extensions: {e}")
        logger.error("You may need superuser privileges to create extensions")
        raise


def create_tables() -> None:
    """Create all database tables using SQLAlchemy."""
    try:
        from jd_ingestion.database.connection import Base, sync_engine

        logger.info("Creating database tables...")
        Base.metadata.create_all(sync_engine)
        logger.info("✓ Database tables created successfully")

        sync_engine.dispose()
    except Exception as e:
        logger.error(f"Failed to create tables: {e}")
        raise


def run_migrations() -> None:
    """Run Alembic migrations."""
    try:
        import subprocess

        logger.info("Running Alembic migrations...")
        result = subprocess.run(
            ["poetry", "run", "alembic", "upgrade", "head"],
            cwd=Path(__file__).parent.parent,
            capture_output=True,
            text=True,
        )

        if result.returncode == 0:
            logger.info("✓ Migrations completed successfully")
        else:
            logger.warning(f"Migration output: {result.stdout}")
            if result.stderr:
                logger.warning(f"Migration errors: {result.stderr}")
    except Exception as e:
        logger.warning(f"Migrations may have failed: {e}")
        logger.info(
            "You can run migrations manually: cd backend && poetry run alembic upgrade head"
        )


def check_database_health() -> bool:
    """Verify database is accessible and functional."""
    try:
        engine = create_engine(settings.database_sync_url)
        with engine.connect() as conn:
            result = conn.execute(text("SELECT 1"))
            assert result.fetchone()[0] == 1

        engine.dispose()
        logger.info("✓ Database health check passed")
        return True
    except Exception as e:
        logger.error(f"Database health check failed: {e}")
        return False


async def main() -> None:
    """Main setup function."""
    print("\n" + "=" * 70)
    print("JDDB Database Setup")
    print("=" * 70 + "\n")

    try:
        # Step 1: Create user and database
        print("Step 1: Creating PostgreSQL user and database...")
        print(
            f"Database: {get_db_config_from_url(settings.database_sync_url)['database']}"
        )
        print(f"User: {get_db_config_from_url(settings.database_sync_url)['user']}\n")

        create_user_and_database()
        print()

        # Step 2: Create extensions
        print("Step 2: Creating PostgreSQL extensions...")
        create_extensions()
        print()

        # Step 3: Create tables
        print("Step 3: Creating database tables...")
        create_tables()
        print()

        # Step 4: Run migrations
        print("Step 4: Running Alembic migrations...")
        run_migrations()
        print()

        # Step 5: Health check
        print("Step 5: Verifying database health...")
        if check_database_health():
            print("\n" + "=" * 70)
            print("✓ Database setup completed successfully!")
            print("=" * 70 + "\n")
            print("You can now start the application:")
            print("  cd backend && poetry run python scripts/dev_server.py")
            print()
        else:
            print("\n⚠ Database setup completed with warnings")
            print("Please check the logs above for details\n")
            sys.exit(1)

    except Exception as e:
        print(f"\n✗ Database setup failed: {e}\n")
        print("Troubleshooting:")
        print("1. Ensure PostgreSQL is running: pg_ctl status")
        print("2. Check PostgreSQL connection: psql -U postgres -c 'SELECT 1'")
        print("3. Verify .env file has correct database credentials")
        print("4. Check PostgreSQL logs for detailed error messages\n")
        sys.exit(1)


if __name__ == "__main__":
    asyncio.run(main())
