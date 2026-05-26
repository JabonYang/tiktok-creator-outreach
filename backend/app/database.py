import sqlite3
import os
from app.config import settings


def get_db_path() -> str:
    os.makedirs(os.path.dirname(settings.db_path), exist_ok=True)
    return settings.db_path


def get_conn() -> sqlite3.Connection:
    conn = sqlite3.connect(get_db_path())
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA foreign_keys=ON")
    return conn


def init_db():
    conn = get_conn()
    conn.executescript("""
        -- 达人主表
        CREATE TABLE IF NOT EXISTS creators (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT NOT NULL,
            profile_url TEXT,
            level TEXT,                -- A/B/C/D
            monthly_gmv REAL,
            status TEXT DEFAULT 'screened',  -- screened / pending_review / approved / rejected / contacted / invited / sampled / blacklisted
            gmv_daily_data TEXT,       -- JSON: 30天GMV数组
            follower_trend TEXT,       -- JSON: 30天粉丝数组
            play_daily_data TEXT,      -- JSON: 30天播放量数组
            video_avg_play REAL,       -- 近20视频平均播放量
            video_20_data TEXT,        -- JSON: 20个视频各自的播放量
            screened_at TEXT,
            reviewed_at TEXT,
            contacted_at TEXT,
            invited_at TEXT,
            sampled_at TEXT,
            raw_shop_data TEXT,        -- JSON: Shop页面完整数据快照
            notes TEXT,
            created_at TEXT DEFAULT (datetime('now')),
            updated_at TEXT DEFAULT (datetime('now'))
        );

        -- 淘汰库（黑名单）
        CREATE TABLE IF NOT EXISTS blacklist (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT NOT NULL UNIQUE,
            profile_url TEXT,
            reason TEXT,
            rejected_at TEXT DEFAULT (datetime('now'))
        );

        -- 私信记录
        CREATE TABLE IF NOT EXISTS messages (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            creator_id INTEGER REFERENCES creators(id),
            direction TEXT NOT NULL,   -- sent / received
            content TEXT NOT NULL,
            intent TEXT,               -- AI 判定意图: positive / neutral / negative / question
            auto_replied INTEGER DEFAULT 0,
            template_used TEXT,
            created_at TEXT DEFAULT (datetime('now'))
        );

        -- 定向计划
        CREATE TABLE IF NOT EXISTS campaigns (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            creator_id INTEGER REFERENCES creators(id),
            template_name TEXT,
            campaign_content TEXT,
            status TEXT DEFAULT 'sent',  -- sent / accepted / rejected
            created_at TEXT DEFAULT (datetime('now'))
        );

        -- 样品记录
        CREATE TABLE IF NOT EXISTS samples (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            creator_id INTEGER REFERENCES creators(id),
            product_name TEXT,
            tracking_number TEXT,
            status TEXT DEFAULT 'requested',  -- requested / approved / shipping / delivered / filming / completed
            shipped_at TEXT,
            delivered_at TEXT,
            check_due_at TEXT,         -- 6天后检查时间
            check_result TEXT,         -- delivered / still_shipping
            followup_sent INTEGER DEFAULT 0,
            problem_reported TEXT,
            resolved INTEGER DEFAULT 0,
            created_at TEXT DEFAULT (datetime('now'))
        );

        -- 话术库
        CREATE TABLE IF NOT EXISTS templates (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            scene TEXT NOT NULL UNIQUE, -- initial_contact / invite / sample_approved / sample_followup / follow_up
            content TEXT NOT NULL,
            tone TEXT DEFAULT 'casual_friendly',
            is_active INTEGER DEFAULT 1,
            created_at TEXT DEFAULT (datetime('now'))
        );

        -- 配置（阈值等）
        CREATE TABLE IF NOT EXISTS config (
            key TEXT PRIMARY KEY,
            value TEXT NOT NULL,
            updated_at TEXT DEFAULT (datetime('now'))
        );

        -- 默认话术
        INSERT OR IGNORE INTO templates (scene, content, tone) VALUES
        ('initial_contact', 'Hey {username}! Love your content on TikTok. We are a UK-based brand and think you would be a perfect fit for our products. Would you be interested in collaborating? Let me know! xx', 'casual_friendly'),
        ('invite', 'Hey {username}! We just sent you a collaboration invite through TikTok Shop - you can check it in your creator dashboard. Would love to work with you on this!', 'casual_friendly'),
        ('sample_approved', 'Hey {username}! Your sample request has been approved. Really excited to see what you create with it. Tag us when you post!', 'casual_friendly'),
        ('sample_followup', 'Hey {username}! Just checking in - saw your sample was delivered. Everything okay with it? Let us know if you need anything or have any questions!', 'casual_friendly'),
        ('follow_up', 'Hey {username}! Just following up on my last message. Would love to hear your thoughts when you get a chance!', 'casual_friendly');

        -- 默认配置
        INSERT OR IGNORE INTO config (key, value) VALUES
        ('daily_gmv_min', '0'),
        ('daily_play_min', '3000'),
        ('video_avg_play_min', '5000'),
        ('fan_drop_tolerance', '0'),
        ('auto_invite_delay_hours', '72'),
        ('sample_check_delay_days', '6');
    """)
    conn.commit()
    conn.close()
