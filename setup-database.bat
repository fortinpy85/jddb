@echo off
REM ============================================================
REM JDDB Database Setup Script
REM ============================================================
REM This script sets up the PostgreSQL database for JDDB
REM ============================================================

echo.
echo ============================================================
echo  JDDB Database Setup
echo ============================================================
echo.
echo This script will:
echo   1. Create PostgreSQL user and database
echo   2. Install required extensions (pgvector, pg_trgm)
echo   3. Create all tables
echo   4. Run migrations
echo   5. Verify database health
echo.
echo ============================================================
echo.

REM Check if in correct directory
if not exist "backend\pyproject.toml" (
    echo [ERROR] Must run from project root directory
    echo Current directory: %CD%
    pause
    exit /b 1
)

REM Check Poetry
where poetry >nul 2>&1
if %errorlevel% neq 0 (
    echo [ERROR] Poetry not found
    echo Please install Poetry: https://python-poetry.org/
    pause
    exit /b 1
)

echo [1/2] Checking PostgreSQL connection...
echo.

REM Run the Python setup script
cd backend
poetry run python scripts/setup_database.py
set SETUP_RESULT=%errorlevel%
cd ..

if %SETUP_RESULT% equ 0 (
    echo.
    echo ============================================================
    echo  Database setup completed successfully!
    echo ============================================================
    echo.
    echo You can now start the application:
    echo   start-all.bat
    echo.
    echo Or individually:
    echo   server.bat      - Backend only
    echo   frontend.bat    - Frontend only
    echo.
) else (
    echo.
    echo ============================================================
    echo  Database setup failed
    echo ============================================================
    echo.
    echo Please check:
    echo   1. PostgreSQL is running
    echo   2. PostgreSQL admin credentials are correct
    echo   3. backend\.env file has correct database settings
    echo.
)

pause
