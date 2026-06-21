from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    database_url: str = "postgresql://docuser:docpass@localhost:5432/docdb"

    class Config:
        env_file = ".env"


settings = Settings()
