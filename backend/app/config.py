from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8")

    # Server
    host: str = "127.0.0.1"
    port: int = 8741

    # DeepSeek
    deepseek_api_key: str = ""
    deepseek_base_url: str = "https://api.deepseek.com"

    # Database
    db_path: str = "data/daren.db"

    # Default filter thresholds (all customizable via API)
    daily_gmv_min: float = 0
    daily_play_min: int = 3000
    video_avg_play_min: int = 5000
    fan_drop_tolerance: int = 0

    # Timers
    auto_invite_delay_hours: int = 72  # A/B级 3天未回复发邀约
    sample_check_delay_days: int = 6   # 样品后6天查物流

    # TikTok selectors config file
    selectors_file: str = "selectors.yaml"


settings = Settings()
