import json
from app.database import get_conn


def evaluate_round1(daily_gmv: list[float], follower_trend: list[int], daily_plays: list[int]) -> tuple[bool, str]:
    """第一轮筛选：Shop 数据"""
    if not daily_gmv or len(daily_gmv) < 30:
        return False, "GMV数据不足30天"
    if not follower_trend or len(follower_trend) < 30:
        return False, "粉丝数据不足30天"
    if not daily_plays or len(daily_plays) < 30:
        return False, "播放数据不足30天"

    conn = get_conn()
    gmv_min = float(conn.execute("SELECT value FROM config WHERE key='daily_gmv_min'").fetchone()["value"])
    play_min = int(conn.execute("SELECT value FROM config WHERE key='daily_play_min'").fetchone()["value"])
    fan_tolerance = int(conn.execute("SELECT value FROM config WHERE key='fan_drop_tolerance'").fetchone()["value"])
    conn.close()

    # GMV每天 > 0
    zero_days = [i+1 for i, v in enumerate(daily_gmv) if v <= gmv_min]
    if zero_days:
        return False, f"有{len(zero_days)}天GMV为0或低于阈值 (第{zero_days[:3]}...天)"

    # 粉丝不跌
    for i in range(1, len(follower_trend)):
        drop = follower_trend[i-1] - follower_trend[i]
        if drop > fan_tolerance:
            return False, f"第{i+1}天粉丝下跌({drop})"

    # 每日播放 > 阈值
    low_days = [i+1 for i, v in enumerate(daily_plays) if v < play_min]
    if low_days:
        return False, f"有{len(low_days)}天播放量低于{play_min} (第{low_days[:3]}...天)"

    return True, "通过"


def evaluate_round2(video_plays: list[int]) -> tuple[bool, str]:
    """第二轮筛选：近20视频平均播放量"""
    if not video_plays or len(video_plays) < 20:
        return False, "视频数据不足20个"

    conn = get_conn()
    threshold = int(conn.execute("SELECT value FROM config WHERE key='video_avg_play_min'").fetchone()["value"])
    conn.close()

    avg = sum(video_plays) / len(video_plays)
    if avg < threshold:
        return False, f"近20视频平均播放量{avg:.0f} < 阈值{threshold}"

    return True, f"平均播放量{avg:.0f}，通过"


def classify_level(monthly_gmv: float) -> str:
    if monthly_gmv >= 50000:
        return "A"
    elif monthly_gmv >= 10000:
        return "B"
    elif monthly_gmv >= 5000:
        return "C"
    elif monthly_gmv >= 1000:
        return "D"
    return "D"


def save_screened_creator(username: str, profile_url: str, monthly_gmv: float,
                          level: str, gmv_data: list, follower_data: list,
                          play_data: list, video_avg: float | None = None,
                          video_20_data: list | None = None,
                          raw_shop: dict | None = None) -> int:
    conn = get_conn()
    cur = conn.execute("""
        INSERT INTO creators (username, profile_url, monthly_gmv, level, status,
                              gmv_daily_data, follower_trend, play_daily_data,
                              video_avg_play, video_20_data, raw_shop_data, screened_at)
        VALUES (?, ?, ?, ?, 'pending_review', ?, ?, ?, ?, ?, ?, datetime('now'))
    """, (username, profile_url, monthly_gmv, level,
          json.dumps(gmv_data), json.dumps(follower_data), json.dumps(play_data),
          video_avg, json.dumps(video_20_data) if video_20_data else None,
          json.dumps(raw_shop) if raw_shop else None))
    conn.commit()
    cid = cur.lastrowid
    conn.close()
    return cid
