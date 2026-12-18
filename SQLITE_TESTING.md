# Local SQLite testing / Render testing

This build uses SQLite for the API database. It does not require Neon,
DATABASE_URL, psycopg, Gmail, or email verification.

## Render
- Build command: `pip install -r requirements-server.txt`
- Start command: `uvicorn server:app --host 0.0.0.0 --port $PORT`
- No DATABASE_URL environment variable is needed.
- The SQLite database is stored at `data/cloud_books.db` by default.

Render's free service filesystem is ephemeral. Accounts and books can be
lost on redeploy/restart. Use this only for testing; use persistent storage
or PostgreSQL before real customer use.

## Local API
Windows PowerShell:
    py -m venv .venv
    .\.venv\Scripts\Activate.ps1
    pip install -r requirements-server.txt
    uvicorn server:app --reload --host 127.0.0.1 --port 8000

Open http://127.0.0.1:8000/health
