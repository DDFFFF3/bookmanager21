# Book Manager API — SQLite testing deployment

This testing build uses SQLite for accounts, sessions, and user-owned books.
It does not require Neon, PostgreSQL, `DATABASE_URL`, psycopg, Gmail, SMTP,
email verification, or email-based password recovery.

## Deploy to Render

1. Push the extracted project files to your GitHub repository.
2. In Render, create a Web Service from that repository.
3. Build command: `pip install -r requirements-server.txt`
4. Start command: `uvicorn server:app --host 0.0.0.0 --port $PORT`
5. No `DATABASE_URL` or Gmail variables are required.
6. Deploy, then open `/health`. Expected response: `{"status":"ok","db":true}`.

The included `render.yaml` configures the SQLite file as `/tmp/bookmanager_cloud.db`.

## Important data warning

Render's free service filesystem is ephemeral. The SQLite database can be
lost when the service is redeployed, restarted, or moved to another instance.
Use this deployment only for functional testing with test accounts and
non-important data. Do not use it for real customers or important libraries.
For production, migrate to a persistent database or attach supported persistent
storage and configure `BOOKMANAGER_DB_PATH`.

## Local API

Install server requirements and run:

    python -m pip install -r requirements-server.txt
    uvicorn server:app --reload --host 127.0.0.1 --port 8000

Then open `http://127.0.0.1:8000/health`.
