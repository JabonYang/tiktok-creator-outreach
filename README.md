# TikTok 达人建联自动化

TikTok Shop (英国站) 达人自动筛选、分级、建联、样品跟进系统。

## 功能

- **达人筛选**: 达人广场自动遍历，Shop 数据 + TikTok 前台视频数据两轮筛选
- **人工审核**: 筛选通过的达人人工审核视频质量，淘汰的进入黑名单
- **批量建联**: 一键发送初始私信，ABCD 分级策略
- **智能回复**: DeepSeek 意图识别 + 话术自动匹配
- **样品管理**: 自动通过样品申请，6天后物流跟踪

## 项目结构

```
daren-project/
├── backend/           # Python FastAPI 后端
│   ├── app/
│   │   ├── main.py        # 入口 + 定时任务
│   │   ├── config.py      # 配置管理
│   │   ├── database.py    # SQLite 数据库
│   │   ├── filter.py      # 筛选引擎
│   │   ├── strategy.py    # 分级建联策略
│   │   ├── ai.py          # DeepSeek 意图匹配
│   │   └── routes.py      # API 接口
│   ├── selectors.yaml     # TikTok CSS 选择器配置
│   └── .env.example
├── tampermonkey/      # 油猴脚本（紫鸟浏览器）
│   └── tiktok-outreach.user.js
├── playwright/        # 独立 Chrome 爬虫
│   └── tiktok_scraper.py  # tiktok.com 视频数据采集
└── project-plan.pdf   # 完整方案文档
```

## 快速开始

```bash
cd backend
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env   # 编辑 .env 填入 DeepSeek API key
python -m uvicorn app.main:app --host 127.0.0.1 --port 8741
```

## 达人分级

| 等级 | 月GMV | 建联策略 |
|------|------|------|
| A | > £50K | 私信 → 回复/3天 → 自动邀约 |
| B | £10K-50K | 私信 → 回复/3天 → 自动邀约 |
| C | £5K-10K | 私信 → 回复正向 → 邀约 |
| D | £1K-5K | 私信 → 回复正向 → 邀约 |

## 筛选规则

### 第一轮 (Shop数据)
- 近30天每日GMV > 0
- 近30天粉丝不跌
- 近30天每日视频播放量 > 阈值(可自定义)

### 第二轮 (TikTok前台)
- 最近20个视频平均播放量 > 阈值(可自定义)

## 技术栈

- 后端: Python FastAPI + SQLite + DeepSeek API
- 浏览器: Tampermonkey (紫鸟) + Playwright (独立Chrome+VPN)
- 目标平台: TikTok Shop 英国站
