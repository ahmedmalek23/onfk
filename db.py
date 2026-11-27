import sqlite3
from datetime import datetime
from config import DB_PATH

COLUMNS = ["id", "name", "phone", "username", "password", "level",
           "wilaya", "status", "folder", "form_no", "reg_no", "reg_date", "birth"]

STATUS_PENDING = "قيد الانتظار"
STATUS_DONE = "مكتمل"
STATUS_STOPPED = "متوقف"


def _conn():
    c = sqlite3.connect(DB_PATH)
    c.row_factory = sqlite3.Row
    return c


def init():
    with _conn() as c:
        c.execute("""CREATE TABLE IF NOT EXISTS students(
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT DEFAULT '', phone TEXT DEFAULT '',
            username TEXT DEFAULT '', password TEXT DEFAULT '',
            level TEXT DEFAULT '', wilaya TEXT DEFAULT '',
            status TEXT DEFAULT 'متوقف', folder TEXT DEFAULT '',
            form_no TEXT DEFAULT '', reg_no TEXT DEFAULT '',
            reg_date TEXT DEFAULT '', birth TEXT DEFAULT '')""")
        c.execute("""CREATE TABLE IF NOT EXISTS notifications(
            id INTEGER PRIMARY KEY AUTOINCREMENT, student_id INTEGER, kind TEXT DEFAULT '',
            title TEXT DEFAULT '', detail TEXT DEFAULT '', url TEXT DEFAULT '',
            created TEXT DEFAULT '', seen INTEGER DEFAULT 0)""")


def all_students(query=""):
    q = f"%{query.strip()}%"
    with _conn() as c:
        if query.strip():
            rows = c.execute(
                "SELECT * FROM students WHERE name LIKE ? OR phone LIKE ? OR username LIKE ? "
                "OR CAST(id AS TEXT) LIKE ? ORDER BY id", (q, q, q, q)).fetchall()
        else:
            rows = c.execute("SELECT * FROM students ORDER BY id").fetchall()
    return [dict(r) for r in rows]


def get(sid):
    with _conn() as c:
        r = c.execute("SELECT * FROM students WHERE id=?", (sid,)).fetchone()
    return dict(r) if r else None


def find_by_reg(reg_no):
    if not reg_no:
        return None
    with _conn() as c:
        r = c.execute("SELECT * FROM students WHERE reg_no=?", (reg_no,)).fetchone()
    return dict(r) if r else None


def add(**kw):
    keys = [k for k in kw if k in COLUMNS and k != "id"]
    with _conn() as c:
        cur = c.execute(
            f"INSERT INTO students({','.join(keys)}) VALUES({','.join('?' * len(keys))})",
            [kw[k] for k in keys])
        return cur.lastrowid


def update(sid, **kw):
    keys = [k for k in kw if k in COLUMNS and k != "id"]
    if not keys:
        return
    with _conn() as c:
        c.execute(f"UPDATE students SET {','.join(k + '=?' for k in keys)} WHERE id=?",
                  [kw[k] for k in keys] + [sid])


def delete(sid):
    with _conn() as c:
        c.execute("DELETE FROM students WHERE id=?", (sid,))


def stats():
    s = all_students()
    done = sum(1 for x in s if x["status"] == STATUS_DONE)
    return len(s), done, len(s) - done


def add_notification(student_id, kind, title, detail="", url=""):
    with _conn() as c:
        c.execute("INSERT INTO notifications(student_id, kind, title, detail, url, created) VALUES(?,?,?,?,?,?)",
                  (student_id, kind, title, detail, url, datetime.now().strftime("%Y-%m-%d %H:%M")))


def list_notifications(limit=60):
    with _conn() as c:
        rows = c.execute("SELECT * FROM notifications ORDER BY id DESC LIMIT ?", (limit,)).fetchall()
    return [dict(r) for r in rows]


def unseen_count():
    with _conn() as c:
        return c.execute("SELECT COUNT(*) FROM notifications WHERE seen=0").fetchone()[0]


def mark_all_seen():
    with _conn() as c:
        c.execute("UPDATE notifications SET seen=1 WHERE seen=0")
