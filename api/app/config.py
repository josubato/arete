from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    database_url: str = "postgresql+psycopg://arete:arete_dev_password@localhost:5432/arete"
    api_secret_key: str = "dev_only_change_me"
    anthropic_api_key: str = ""
    timezone: str = "Europe/Warsaw"

    class Config:
        env_file = ".env"
        extra = "ignore"


settings = Settings()
