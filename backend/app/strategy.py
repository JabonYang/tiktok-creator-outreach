from datetime import datetime, timedelta
from app.database import get_conn


def get_strategy(level: str) -> dict:
    if level in ("A", "B"):
        return {"auto_invite_on_reply": True, "auto_invite_on_no_reply": True, "no_reply_delay_hours": 72}
    elif level in ("C", "D"):
        return {"auto_invite_on_reply": True, "auto_invite_on_no_reply": False, "no_reply_delay_hours": None}
    return {"auto_invite_on_reply": False, "auto_invite_on_no_reply": False}


def get_pending_review():
    conn = get_conn()
    rows = conn.execute("""
        SELECT * FROM creators WHERE status = 'pending_review' ORDER BY screened_at DESC
    """).fetchall()
    conn.close()
    return [dict(r) for r in rows]


def approve_creator(creator_id: int):
    conn = get_conn()
    conn.execute("UPDATE creators SET status='approved', reviewed_at=datetime('now'), updated_at=datetime('now') WHERE id=?", (creator_id,))
    conn.commit()
    conn.close()


def reject_creator(creator_id: int, reason: str = ""):
    conn = get_conn()
    c = conn.execute("SELECT username, profile_url FROM creators WHERE id=?", (creator_id,)).fetchone()
    if c:
        conn.execute("INSERT OR IGNORE INTO blacklist (username, profile_url, reason) VALUES (?, ?, ?)",
                     (c["username"], c["profile_url"], reason))
        conn.execute("UPDATE creators SET status='blacklisted', notes=?, updated_at=datetime('now') WHERE id=?",
                     (reason, creator_id))
    conn.commit()
    conn.close()


def get_approved_for_outreach():
    conn = get_conn()
    rows = conn.execute("SELECT * FROM creators WHERE status='approved' ORDER BY reviewed_at ASC").fetchall()
    conn.close()
    return [dict(r) for r in rows]


def mark_contacted(creator_id: int):
    conn = get_conn()
    conn.execute("UPDATE creators SET status='contacted', contacted_at=datetime('now'), updated_at=datetime('now') WHERE id=?", (creator_id,))
    conn.commit()
    conn.close()


def check_pending_invites():
    """定时任务：检查哪些 A/B 级达人私信后3天未回复"""
    conn = get_conn()
    delay = int(conn.execute("SELECT value FROM config WHERE key='auto_invite_delay_hours'").fetchone()["value"])
    cutoff = (datetime.utcnow() - timedelta(hours=delay)).isoformat()
    rows = conn.execute("""
        SELECT c.* FROM creators c
        WHERE c.status = 'contacted' AND c.level IN ('A', 'B')
          AND c.contacted_at <= ?
          AND NOT EXISTS (
              SELECT 1 FROM messages m
              WHERE m.creator_id = c.id AND m.direction = 'received'
                AND m.created_at > c.contacted_at
          )
    """, (cutoff,)).fetchall()
    conn.close()
    return [dict(r) for r in rows]


def check_sample_delivery():
    """定时任务：样品6天后检查物流"""
    conn = get_conn()
    delay = int(conn.execute("SELECT value FROM config WHERE key='sample_check_delay_days'").fetchone()["value"])
    cutoff = (datetime.utcnow() - timedelta(days=delay)).isoformat()
    rows = conn.execute("""
        SELECT s.*, c.username FROM samples s
        JOIN creators c ON c.id = s.creator_id
        WHERE s.status = 'approved' AND s.check_due_at <= ?
    """, (cutoff.isoformat(),)).fetchall()
    conn.close()
    return [dict(r) for r in rows]
