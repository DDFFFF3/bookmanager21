"""SQLite storage backend for Book Manager API.

Uses SQLite for local/testing deployments. No DATABASE_URL, Neon, or email
provider is required. Set BOOKMANAGER_DB_PATH to choose a persistent path.
"""
import os
import sqlite3
from contextlib import contextmanager
import secrets
from datetime import datetime, timedelta, timezone

from auth_service import _hash_password, _verify_password, AuthResult, EMAIL_RE

_DEFAULT_DB = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data", "cloud_books.db")
DB_PATH = os.environ.get("BOOKMANAGER_DB_PATH", _DEFAULT_DB)


@contextmanager
def _connect():
    os.makedirs(os.path.dirname(os.path.abspath(DB_PATH)), exist_ok=True)
    conn = sqlite3.connect(DB_PATH, timeout=20)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    conn.execute("PRAGMA busy_timeout = 20000")
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def init_db():
    with _connect() as c:
        c.execute("""CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            email TEXT UNIQUE NOT NULL COLLATE NOCASE,
            username TEXT NOT NULL,
            password_hash TEXT NOT NULL,
            is_verified INTEGER NOT NULL DEFAULT 1,
            created_at TEXT NOT NULL
        )""")
        c.execute("""CREATE TABLE IF NOT EXISTS sessions (
            token TEXT PRIMARY KEY,
            email TEXT NOT NULL REFERENCES users(email) ON DELETE CASCADE,
            created_at TEXT NOT NULL,
            expires_at TEXT NOT NULL
        )""")
        c.execute("""CREATE TABLE IF NOT EXISTS books (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            owner_email TEXT NOT NULL REFERENCES users(email) ON DELETE CASCADE,
            title TEXT NOT NULL DEFAULT '',
            author TEXT NOT NULL DEFAULT '',
            pages INTEGER DEFAULT 0,
            status TEXT DEFAULT '',
            rating REAL DEFAULT 0,
            category TEXT DEFAULT '',
            progress INTEGER DEFAULT 0,
            start_date TEXT DEFAULT '',
            end_date TEXT DEFAULT '',
            notes TEXT DEFAULT '',
            cover_path TEXT DEFAULT '',
            translator TEXT DEFAULT '',
            publisher TEXT DEFAULT '',
            publish_date TEXT DEFAULT '',
            print_edition TEXT DEFAULT '',
            is_public INTEGER NOT NULL DEFAULT 0,
            created_at TEXT NOT NULL
        )""")
        c.execute("CREATE INDEX IF NOT EXISTS idx_books_owner ON books(owner_email)")
        c.execute("CREATE INDEX IF NOT EXISTS idx_books_public ON books(is_public)")
        c.execute("CREATE INDEX IF NOT EXISTS idx_sessions_email ON sessions(email)")


def signup(email, username, password, confirm):
    email = (email or "").strip().lower()
    username = (username or "").strip()
    if not EMAIL_RE.match(email):
        return AuthResult(False, "لطفاً یک ایمیل معتبر وارد کنید")
    if not username:
        return AuthResult(False, "لطفاً نام کاربری خود را وارد کنید")
    if len(password or "") < 8:
        return AuthResult(False, "رمز عبور باید حداقل ۸ کاراکتر باشد")
    if password != confirm:
        return AuthResult(False, "رمز عبور و تکرار آن با هم مطابقت ندارند")
    try:
        with _connect() as c:
            c.execute(
                "INSERT INTO users(email,username,password_hash,is_verified,created_at) VALUES(?,?,?,?,?)",
                (email, username, _hash_password(password), 1, datetime.now(timezone.utc).isoformat()),
            )
    except sqlite3.IntegrityError:
        return AuthResult(False, "این ایمیل قبلاً حساب کاربری دارد. وارد شوید.")
    return AuthResult(True, "حساب ساخته شد. اکنون وارد شوید.", user={"email": email, "username": username})


def verify_email(email, code):
    return AuthResult(False, "تایید ایمیل در این نسخه غیرفعال است")


def resend(email):
    return AuthResult(False, "ارسال ایمیل در این نسخه غیرفعال است")


def login(email, password):
    email = (email or "").strip().lower()
    if not email or not password:
        return AuthResult(False, "ایمیل و رمز عبور را وارد کنید")
    with _connect() as c:
        row = c.execute("SELECT username,password_hash FROM users WHERE email=?", (email,)).fetchone()
        if not row or not _verify_password(password, row["password_hash"]):
            return AuthResult(False, "ایمیل یا رمز عبور اشتباه است")
        token = secrets.token_urlsafe(40)
        now = datetime.now(timezone.utc)
        c.execute(
            "INSERT INTO sessions(token,email,created_at,expires_at) VALUES(?,?,?,?)",
            (token, email, now.isoformat(), (now + timedelta(days=30)).isoformat()),
        )
    return AuthResult(True, "ورود موفقیت‌آمیز بود", user={"email": email, "username": row["username"]}, session_token=token)


def session_user(token):
    if not token:
        return None
    now = datetime.now(timezone.utc).isoformat()
    with _connect() as c:
        row = c.execute(
            """SELECT u.email,u.username FROM sessions s
               JOIN users u ON u.email=s.email
               WHERE s.token=? AND s.expires_at>? AND u.is_verified=1""",
            (token, now),
        ).fetchone()
        return dict(row) if row else None


def logout(token):
    with _connect() as c:
        c.execute("DELETE FROM sessions WHERE token=?", (token or "",))


def change_password(email, current, new):
    email = (email or "").strip().lower()
    if len(new or "") < 8:
        return AuthResult(False, "رمز عبور جدید باید حداقل ۸ کاراکتر باشد")
    with _connect() as c:
        row = c.execute("SELECT password_hash FROM users WHERE email=?", (email,)).fetchone()
        if not row or not _verify_password(current or "", row["password_hash"]):
            return AuthResult(False, "رمز عبور فعلی اشتباه است")
        c.execute("UPDATE users SET password_hash=? WHERE email=?", (_hash_password(new), email))
    return AuthResult(True, "رمز عبور با موفقیت تغییر کرد")


def forgot_password(email):
    return AuthResult(False, "بازیابی ایمیلی غیرفعال است. برای تغییر رمز وارد حساب شوید.")


def reset_password(email, code, new):
    return AuthResult(False, "بازیابی ایمیلی غیرفعال است. برای تغییر رمز وارد حساب شوید.")


BOOK_FIELDS = ["title", "author", "pages", "status", "rating", "category", "progress",
               "start_date", "end_date", "notes", "cover_path", "translator", "publisher",
               "publish_date", "print_edition"]


def _book(row):
    d = dict(row)
    d.pop("owner_email", None)
    d.pop("created_at", None)
    d["is_public"] = bool(d.get("is_public", 0))
    return d


def get_books(email):
    with _connect() as c:
        rows = c.execute("SELECT * FROM books WHERE owner_email=? ORDER BY id", (email,)).fetchall()
    return [_book(r) for r in rows]


def search_books(email, q):
    pattern = f"%{q}%"
    with _connect() as c:
        rows = c.execute(
            "SELECT * FROM books WHERE owner_email=? AND (title LIKE ? COLLATE NOCASE OR author LIKE ? COLLATE NOCASE) ORDER BY id",
            (email, pattern, pattern),
        ).fetchall()
    return [_book(r) for r in rows]


def add_book(email, b):
    vals = [b.get(k) for k in BOOK_FIELDS]
    public = int(bool(b.get("is_public", False)))
    columns = ",".join(BOOK_FIELDS)
    marks = ",".join(["?"] * len(BOOK_FIELDS))
    with _connect() as c:
        cur = c.execute(
            f"INSERT INTO books(owner_email,{columns},is_public,created_at) VALUES(?,{marks},?,?)",
            [email, *vals, public, datetime.now(timezone.utc).isoformat()],
        )
        return cur.lastrowid


def update_book(email, bid, b):
    fields = [k for k in BOOK_FIELDS if k in b]
    fields.append("is_public")
    assignments = ",".join(f"{k}=?" for k in fields)
    vals = [b.get(k) for k in fields[:-1]] + [int(bool(b.get("is_public", False))), email, bid]
    with _connect() as c:
        cur = c.execute(f"UPDATE books SET {assignments} WHERE owner_email=? AND id=?", vals)
        return cur.rowcount > 0


def delete_book(email, bid):
    with _connect() as c:
        cur = c.execute("DELETE FROM books WHERE owner_email=? AND id=?", (email, bid))
        return cur.rowcount > 0


def clear_books(email):
    with _connect() as c:
        cur = c.execute("DELETE FROM books WHERE owner_email=?", (email,))
        return cur.rowcount


def filter_books(email, filters):
    clauses = ["owner_email=?"]
    vals = [email]
    q = (filters.get("query") or "").strip()
    if q:
        clauses.append("(" + " OR ".join(f"{f} LIKE ? COLLATE NOCASE" for f in
            ("title", "author", "translator", "publisher", "category", "notes")) + ")")
        vals.extend([f"%{q}%"] * 6)
    for field in ("status", "category"):
        items = filters.get(field)
        if items:
            if isinstance(items, str):
                items = [items]
            clauses.append(field + " IN (" + ",".join(["?"] * len(items)) + ")")
            vals.extend(items)
    for field in ("author", "translator", "publisher"):
        if filters.get(field):
            clauses.append(field + " LIKE ? COLLATE NOCASE")
            vals.append("%" + filters[field] + "%")
    for field, op in (("min_rating", ">="), ("max_rating", "<="), ("min_pages", ">="), ("max_pages", "<=")):
        if filters.get(field) is not None:
            clauses.append(("rating" if "rating" in field else "pages") + op + "?")
            vals.append(filters[field])
    for field, op in (("start_date_from", ">="), ("start_date_to", "<="), ("end_date_from", ">="), ("end_date_to", "<=")):
        if filters.get(field):
            clauses.append(("start_date" if field.startswith("start") else "end_date") + op + "?")
            vals.append(filters[field])
    allowed = {"id", "title", "author", "pages", "rating", "progress", "start_date", "end_date", "category"}
    sort = filters.get("sort_by", "id")
    sort = sort if sort in allowed else "id"
    with _connect() as c:
        rows = c.execute(
            "SELECT * FROM books WHERE " + " AND ".join(clauses) +
            f" ORDER BY {sort} {'DESC' if filters.get('sort_desc') else 'ASC'}", vals
        ).fetchall()
    return [_book(r) for r in rows]


def facets(email):
    with _connect() as c:
        cats = c.execute("SELECT DISTINCT category FROM books WHERE owner_email=? AND category<>'' ORDER BY category", (email,)).fetchall()
        stats = c.execute("SELECT DISTINCT status FROM books WHERE owner_email=? AND status<>'' ORDER BY status", (email,)).fetchall()
    return {"categories": [r["category"] for r in cats], "statuses": [r["status"] for r in stats]}


def duplicates(email):
    books = get_books(email)
    groups = {}
    for b in books:
        key = ((b.get("title") or "").strip().lower(), (b.get("author") or "").strip().lower())
        if key[0]:
            groups.setdefault(key, []).append(b)
    return [v for v in groups.values() if len(v) > 1]


def public_books(q="", limit=100):
    pattern = f"%{q}%"
    with _connect() as c:
        rows = c.execute(
            """SELECT b.id,b.title,b.author,b.pages,b.category,b.translator,b.publisher,
                      b.publish_date,b.print_edition,u.username AS shared_by
               FROM books b JOIN users u ON u.email=b.owner_email
               WHERE b.is_public=1 AND (b.title LIKE ? COLLATE NOCASE OR b.author LIKE ? COLLATE NOCASE)
               ORDER BY b.created_at DESC LIMIT ?""",
            (pattern, pattern, limit),
        ).fetchall()
    return [dict(r) for r in rows]


def copy_public_book(email, bid):
    public_fields = ["title", "author", "pages", "category", "translator", "publisher", "publish_date", "print_edition"]
    with _connect() as c:
        row = c.execute("SELECT * FROM books WHERE id=? AND is_public=1", (bid,)).fetchone()
        if not row:
            return False
        data = dict(row)
        cols = ",".join(public_fields)
        marks = ",".join(["?"] * len(public_fields))
        vals = [data.get(k) for k in public_fields]
        c.execute(
            f"INSERT INTO books(owner_email,{cols},is_public,created_at) VALUES(?,{marks},0,?)",
            [email, *vals, datetime.now(timezone.utc).isoformat()],
        )
        return True


def set_public_visibility(email, book_id, is_public):
    with _connect() as c:
        cur = c.execute(
            "UPDATE books SET is_public=? WHERE owner_email=? AND id=?",
            (int(bool(is_public)), email, book_id),
        )
        return cur.rowcount > 0
