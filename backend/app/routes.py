import json
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel
from app.database import get_conn, init_db
from app.filter import evaluate_round1, evaluate_round2, classify_level, save_screened_creator
from app.strategy import (
    get_strategy, get_pending_review, approve_creator, reject_creator,
    get_approved_for_outreach, mark_contacted, check_pending_invites,
    check_sample_delivery
)
from app.ai import detect_intent, match_template

router = APIRouter()


# ── Health ─────────────────────────────────────────

@router.get("/health")
def health():
    return {"status": "ok"}


# ── Screening ──────────────────────────────────────

class ScreeningData(BaseModel):
    username: str
    profile_url: str = ""
    monthly_gmv: float
    daily_gmv: list[float]
    follower_trend: list[int]
    daily_plays: list[int]
    video_20_plays: list[int] | None = None
    raw_shop_data: dict | None = None


@router.post("/api/evaluate-round1")
def api_evaluate_round1(data: ScreeningData):
    passed, reason = evaluate_round1(data.daily_gmv, data.follower_trend, data.daily_plays)
    if not passed:
        return {"passed": False, "reason": reason}

    level = classify_level(data.monthly_gmv)
    if data.video_20_plays and len(data.video_20_plays) >= 20:
        passed2, reason2 = evaluate_round2(data.video_20_plays)
        if not passed2:
            return {"passed": False, "reason": f"第一轮通过({level}级)，第二轮未通过: {reason2}"}
        final = "passed"
    else:
        final = "pending_round2"

    creator_id = save_screened_creator(
        data.username, data.profile_url, data.monthly_gmv, level,
        data.daily_gmv, data.follower_trend, data.daily_plays,
        video_avg=(sum(data.video_20_plays)/len(data.video_20_plays) if data.video_20_plays else None),
        video_20_data=data.video_20_plays,
        raw_shop=data.raw_shop_data,
    )

    return {
        "passed": True,
        "level": level,
        "status": final,
        "creator_id": creator_id,
        "reason": f"通过，等级{level}" if final == "passed" else f"第一轮通过({level}级)，等待第二轮数据",
    }


class Round2Data(BaseModel):
    creator_id: int
    video_20_plays: list[int]


@router.post("/api/evaluate-round2")
def api_evaluate_round2(data: Round2Data):
    passed, reason = evaluate_round2(data.video_20_plays)
    conn = get_conn()
    if passed:
        avg = sum(data.video_20_plays) / len(data.video_20_plays)
        conn.execute(
            "UPDATE creators SET video_avg_play=?, video_20_data=?, updated_at=datetime('now') WHERE id=?",
            (avg, json.dumps(data.video_20_plays), data.creator_id),
        )
    else:
        conn.execute(
            "UPDATE creators SET status='rejected', video_20_data=?, notes=?, updated_at=datetime('now') WHERE id=?",
            (json.dumps(data.video_20_plays), reason, data.creator_id),
        )
    conn.commit()
    conn.close()
    return {"passed": passed, "reason": reason}


# ── Review ─────────────────────────────────────────

@router.get("/api/creators/pending-review")
def list_pending_review():
    return get_pending_review()


@router.post("/api/creators/{creator_id}/approve")
def approve(creator_id: int):
    approve_creator(creator_id)
    return {"ok": True}


class RejectBody(BaseModel):
    reason: str = ""


@router.post("/api/creators/{creator_id}/reject")
def reject(creator_id: int, body: RejectBody = RejectBody()):
    reject_creator(creator_id, body.reason)
    return {"ok": True}


# ── Outreach ───────────────────────────────────────

@router.get("/api/creators/approved")
def list_approved():
    return get_approved_for_outreach()


@router.post("/api/creators/{creator_id}/mark-contacted")
def mark_as_contacted(creator_id: int):
    mark_contacted(creator_id)
    return {"ok": True}


# ── Messages ───────────────────────────────────────

class MessageReceived(BaseModel):
    creator_id: int
    content: str


@router.post("/api/messages/received")
async def handle_received_message(body: MessageReceived):
    intent = await detect_intent(body.content)

    conn = get_conn()
    conn.execute(
        "INSERT INTO messages (creator_id, direction, content, intent) VALUES (?, 'received', ?, ?)",
        (body.creator_id, body.content, intent.get("intent", "unknown")),
    )

    templates = [dict(r) for r in conn.execute(
        "SELECT scene, content FROM templates WHERE is_active=1"
    ).fetchall()]

    match = await match_template(body.content, intent.get("intent", "unknown"), templates)
    conn.commit()
    conn.close()

    return {"intent": intent, "match": match}


# ── Templates ──────────────────────────────────────

@router.get("/api/templates")
def list_templates():
    conn = get_conn()
    rows = conn.execute("SELECT * FROM templates WHERE is_active=1").fetchall()
    conn.close()
    return [dict(r) for r in rows]


class TemplateUpdate(BaseModel):
    scene: str
    content: str
    tone: str = "casual_friendly"


@router.post("/api/templates")
def upsert_template(t: TemplateUpdate):
    conn = get_conn()
    conn.execute(
        "INSERT INTO templates (scene, content, tone) VALUES (?, ?, ?) "
        "ON CONFLICT(scene) DO UPDATE SET content=excluded.content, tone=excluded.tone",
        (t.scene, t.content, t.tone),
    )
    conn.commit()
    conn.close()
    return {"ok": True}


# ── Config ─────────────────────────────────────────

@router.get("/api/config")
def get_config():
    conn = get_conn()
    rows = conn.execute("SELECT key, value FROM config").fetchall()
    conn.close()
    return {r["key"]: r["value"] for r in rows}


class ConfigUpdate(BaseModel):
    key: str
    value: str


@router.post("/api/config")
def set_config(c: ConfigUpdate):
    conn = get_conn()
    conn.execute(
        "INSERT INTO config (key, value) VALUES (?, ?) "
        "ON CONFLICT(key) DO UPDATE SET value=excluded.value, updated_at=datetime('now')",
        (c.key, c.value),
    )
    conn.commit()
    conn.close()
    return {"ok": True}


# ── Samples ────────────────────────────────────────

class SampleCreate(BaseModel):
    creator_id: int
    product_name: str
    tracking_number: str = ""


@router.post("/api/samples")
def create_sample(s: SampleCreate):
    from datetime import datetime, timedelta
    check_due = (datetime.utcnow() + timedelta(days=6)).isoformat()
    conn = get_conn()
    conn.execute(
        "INSERT INTO samples (creator_id, product_name, tracking_number, status, check_due_at) "
        "VALUES (?, ?, ?, 'approved', ?)",
        (s.creator_id, s.product_name, s.tracking_number, check_due),
    )
    conn.execute("UPDATE creators SET status='sampled', sampled_at=datetime('now'), updated_at=datetime('now') WHERE id=?",
                 (s.creator_id,))
    conn.commit()
    conn.close()
    return {"ok": True, "check_due_at": check_due}


@router.get("/api/samples/pending-check")
def list_pending_checks():
    return check_sample_delivery()


class SampleCheckResult(BaseModel):
    sample_id: int
    status: str  # delivered / still_shipping
    problem: str = ""


@router.post("/api/samples/{sample_id}/check-result")
def record_check_result(sample_id: int, result: SampleCheckResult):
    conn = get_conn()
    if result.status == "delivered":
        conn.execute(
            "UPDATE samples SET status='delivered', delivered_at=datetime('now'), check_result='delivered' WHERE id=?",
            (sample_id,),
        )
    else:
        conn.execute(
            "UPDATE samples SET check_result='still_shipping', problem_reported=? WHERE id=?",
            (result.problem, sample_id),
        )
    conn.commit()
    conn.close()
    return {"ok": True}


# ── Scheduler triggers ─────────────────────────────

@router.get("/api/scheduler/check-invites")
def trigger_check_invites():
    return check_pending_invites()


@router.get("/api/scheduler/check-samples")
def trigger_check_samples():
    return check_sample_delivery()


# ── Blacklist ──────────────────────────────────────

@router.get("/api/blacklist")
def list_blacklist():
    conn = get_conn()
    rows = conn.execute("SELECT * FROM blacklist ORDER BY rejected_at DESC").fetchall()
    conn.close()
    return [dict(r) for r in rows]
