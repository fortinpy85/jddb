# JDDB Quick Start Guide

## Prerequisites Checklist

- [ ] PostgreSQL 15+ installed and running
- [ ] Python 3.11+ installed
- [ ] Poetry installed (`pip install poetry`)
- [ ] Node.js 18+ and npm installed
- [ ] Redis installed and running (optional, for Celery tasks)

## First-Time Setup (5 minutes)

### 1. Clone and Install Dependencies

```bash
git clone https://github.com/fortinpy85/jddb.git
cd jddb
poetry install --directory backend
npm install
```

### 2. Configure Environment

Copy and edit the backend environment file:
```bash
cp backend/.env.example backend/.env
```

Update `backend/.env` with your PostgreSQL credentials:
```ini
DATABASE_URL=postgresql+asyncpg://YOUR_USER:YOUR_PASSWORD@localhost:5432/JDDB
DATABASE_SYNC_URL=postgresql://YOUR_USER:YOUR_PASSWORD@localhost:5432/JDDB
```

### 3. Setup Database (REQUIRED)

**Windows:**
```bash
setup-database.bat
```

**Mac/Linux:**
```bash
cd backend
poetry run python scripts/setup_database.py
cd ..
```

This creates:
- PostgreSQL user and database
- Required extensions (pgvector, pg_trgm)
- All database tables
- Runs migrations

### 4. Start the Application

**Windows:**
```bash
start-all.bat
```

**Mac/Linux:**
```bash
# Terminal 1 - Backend
cd backend && poetry run python scripts/dev_server.py

# Terminal 2 - Frontend
npm run dev
```

### 5. Access the Application

- **Frontend:** http://localhost:3006
- **Backend API:** http://localhost:8000
- **API Docs:** http://localhost:8000/api/docs

## Common Commands

### Development

```bash
# Start both services (Windows)
start-all.bat

# Start backend only
cd backend && poetry run python scripts/dev_server.py

# Start frontend only
npm run dev

# Run tests
npm run test:e2e           # Playwright tests
cd backend && poetry run pytest  # Backend tests
```

### Database Management

```bash
# Reset database
cd backend
poetry run python scripts/setup_database.py

# Run migrations
poetry run alembic upgrade head

# Create migration
poetry run alembic revision --autogenerate -m "description"

# Seed sample data
poetry run python scripts/sample_data.py
```

### Code Quality

```bash
# Frontend
npm run lint
npm run type-check
npm run format

# Backend
cd backend
poetry run black src tests
poetry run flake8 src
poetry run mypy src
```

## Troubleshooting Quick Fixes

### Database Connection Error

```bash
# Check PostgreSQL is running
# Windows: sc query postgresql-x64-15
# Mac: brew services list
# Linux: systemctl status postgresql

# Re-run database setup
setup-database.bat  # Windows
cd backend && poetry run python scripts/setup_database.py  # Mac/Linux
```

### Port Already in Use

```bash
# Kill process on port 8000 (backend)
# Windows: netstat -ano | findstr :8000 && taskkill /PID <PID> /F
# Mac/Linux: lsof -ti:8000 | xargs kill -9

# Frontend auto-selects next available port (3007, 3008, etc.)
```

### Redis Not Running

```bash
# Start Redis
redis-server

# Verify
redis-cli ping  # Should return PONG
```

### Missing Dependencies

```bash
# Backend
cd backend && poetry install

# Frontend
npm install
```

## Directory Structure

```
jddb/
├── backend/
│   ├── src/jd_ingestion/      # Main application code
│   ├── scripts/               # Utility scripts
│   ├── tests/                 # Backend tests
│   └── .env                   # Configuration (create from .env.example)
├── src/                       # Frontend React code
├── tests/                     # E2E Playwright tests
├── .env.local                 # Frontend config (optional)
└── start-all.bat             # Windows startup script
```

## Next Steps

1. **Read the documentation:** [DOCUMENTATION.md](DOCUMENTATION.md)
2. **Explore API docs:** http://localhost:8000/api/docs
3. **Run tests:** `npm run test:e2e`
4. **Configure OpenAI:** Add `OPENAI_API_KEY` to `backend/.env` for AI features
5. **Learn the architecture:** [docs/README.md](docs/README.md)

## Getting Help

- **Issues:** https://github.com/fortinpy85/jddb/issues
- **Full Documentation:** [README.md](README.md)
- **Troubleshooting:** [README.md#troubleshooting](README.md#troubleshooting)
