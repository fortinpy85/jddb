# Job Description Database (JDDB)

**Job Description Database (JDDB)** is an AI-powered, full-stack web application for managing and analyzing government job descriptions. It features a modern system with a FastAPI backend and a React frontend, designed for government organizations to provide intelligent document processing, semantic search, and collaborative editing capabilities.

## 🚀 Quick Start

Get up and running with JDDB in under 10 minutes!

### Prerequisites

- **Python 3.11+** with Poetry
- **Node.js 18+** with npm
- **PostgreSQL 15+** with pgvector extension
- **Git**

### 5-Minute Setup

1.  **Clone & Install**
    ```bash
    # Clone repository
    git clone https://github.com/your-org/jddb.git
    cd jddb

    # Backend setup
    cd backend
    poetry install
    cd ..

    # Frontend setup
    npm install
    ```

2.  **⚡ Database Setup (REQUIRED)**

    **Option A: Automated Setup (Recommended)**
    ```bash
    cd backend
    poetry run python scripts/setup_database.py
    cd ..
    ```
    This script will:
    - ✓ Create PostgreSQL user and database
    - ✓ Install required extensions (pgvector, pg_trgm)
    - ✓ Create all tables
    - ✓ Run migrations
    - ✓ Verify database health

    **Option B: Manual Setup**
    ```sql
    -- Connect to PostgreSQL as admin
    psql -U postgres

    -- Create user and database (use your credentials from .env)
    CREATE ROLE your_user WITH LOGIN PASSWORD 'your_password';
    CREATE DATABASE jddb OWNER your_user;
    GRANT ALL PRIVILEGES ON DATABASE jddb TO your_user;

    -- Install extensions
    \c jddb
    CREATE EXTENSION IF NOT EXISTS vector;
    CREATE EXTENSION IF NOT EXISTS pg_trgm;
    ```

    Then run migrations:
    ```bash
    cd backend
    poetry run python scripts/init_db.py
    cd ..
    ```

3.  **Environment Configuration**
    ```bash
    # Backend .env (update with your PostgreSQL credentials)
    cat > backend/.env << EOF
    DATABASE_URL=postgresql+asyncpg://your_user:your_password@localhost:5432/jddb
    DATABASE_SYNC_URL=postgresql://your_user:your_password@localhost:5432/jddb
    REDIS_URL=redis://localhost:6379/0
    OPENAI_API_KEY=your-openai-key-here
    DATA_DIR=./data
    DEBUG=True
    EOF

    # Frontend .env.local
    cat > .env.local << EOF
    NEXT_PUBLIC_API_URL=http://localhost:8000/api
    EOF
    ```

4.  **Start Development Servers**
    ```bash
    # Terminal 1: Backend
    cd backend && poetry run python scripts/dev_server.py

    # Terminal 2: Frontend
    npm run dev
    ```

5.  **Open Application**
    ```
    Frontend: http://localhost:3006
    Backend API: http://localhost:8000
    API Docs: http://localhost:8000/api/docs
    ```

    **Note:** Vite will automatically use the next available port (3007, 3008, etc.) if 3006 is busy.

## 🪟 Windows Quick Start

For Windows users, we provide convenient batch scripts:

```bash
# Start both backend and frontend
start-all.bat

# Or start individually
server.bat      # Backend only
frontend.bat    # Frontend only

# Clean up processes if needed
cleanup.bat
```

See [STARTUP-GUIDE.md](STARTUP-GUIDE.md) for detailed information about startup scripts.

## 🔧 Troubleshooting

### Common Issues

#### Database Connection Failed

**Error:** `role "your_user" does not exist` or `database "jddb" does not exist`

**Solution:**
```bash
# Run the automated database setup script
cd backend
poetry run python scripts/setup_database.py
```

**Manual fix:**
```sql
-- Connect as PostgreSQL admin
psql -U postgres

-- Check if user exists
SELECT rolname FROM pg_roles WHERE rolname = 'your_user';

-- Create user if missing
CREATE ROLE your_user WITH LOGIN PASSWORD 'your_password';

-- Check if database exists
SELECT datname FROM pg_database WHERE datname = 'jddb';

-- Create database if missing
CREATE DATABASE jddb OWNER your_user;
```

#### PostgreSQL Not Running

**Symptoms:** `could not connect to server`

**Windows:**
```bash
# Check service status
sc query postgresql-x64-15

# Start service
net start postgresql-x64-15
```

**Mac/Linux:**
```bash
# Check status
pg_ctl status

# Start PostgreSQL
brew services start postgresql@15  # Mac
sudo systemctl start postgresql    # Linux
```

#### Port Already in Use

**Backend (port 8000):**
```bash
# Windows
netstat -ano | findstr :8000
taskkill /PID <process_id> /F

# Mac/Linux
lsof -ti:8000 | xargs kill -9
```

**Frontend (port 3006):**
Vite automatically uses the next available port (3007, 3008, etc.)

#### Redis Connection Failed

**Error:** `Error connecting to Redis`

**Solution:**
```bash
# Install Redis (if not installed)
# Windows: Use WSL or download from https://redis.io/download
# Mac: brew install redis
# Linux: sudo apt-get install redis-server

# Start Redis
redis-server

# Verify Redis is running
redis-cli ping
# Should return: PONG
```

#### Missing Python Dependencies

**Error:** `ModuleNotFoundError`

**Solution:**
```bash
cd backend
poetry install
```

#### Missing npm Packages

**Error:** `Cannot find module`

**Solution:**
```bash
npm install
```

### Getting Help

If you encounter issues not covered here:

1. Check the [server logs](#logs-location) for detailed error messages
2. Review the [Development Guide](DEVELOPMENT-GUIDE.md)
3. Search [existing issues](https://github.com/fortinpy85/jddb/issues)
4. Open a [new issue](https://github.com/fortinpy85/jddb/issues/new) with:
   - Error message and stack trace
   - Steps to reproduce
   - Environment details (OS, Python version, Node version, PostgreSQL version)

#### Logs Location

- **Backend logs:** Console output where `dev_server.py` is running
- **Frontend logs:** Browser console (F12 → Console tab)
- **PostgreSQL logs:**
  - Windows: `C:\Program Files\PostgreSQL\15\data\log`
  - Mac: `/usr/local/var/postgres/server.log`
  - Linux: `/var/log/postgresql/postgresql-15-main.log`

## 📂 Documentation

**📑 [Complete Documentation Index](DOCUMENTATION.md)** - Master index of all documentation resources

### Quick Links
- [Startup Guide](STARTUP-GUIDE.md) - Detailed setup and troubleshooting
- [Development Guide](DEVELOPMENT-GUIDE.md) - Development workflow and commands
- [API Documentation](docs/api/) - REST API reference
- [Contributing Guide](docs/CONTRIBUTING.md) - How to contribute
- [Architecture Overview](docs/README.md) - System design and patterns

For comprehensive documentation navigation, see **[DOCUMENTATION.md](DOCUMENTATION.md)**.
