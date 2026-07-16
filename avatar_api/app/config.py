from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=None, extra="ignore")

    api_token: str = "sk-rohitsoni"
    tts_url: str = "http://duix-avatar-tts:8080"
    gen_url: str = "http://duix-avatar-gen-video:8383"
    public_base_url: str = "https://avatar.tunnel.exposed"
    data_dir: str = "/data"
    bizdb_path: str = "/biz.db"
    job_db_path: str = "/app/state/jobs.sqlite"
    max_sync_timeout: int = 900
    gen_timeout: int = 900


settings = Settings()
