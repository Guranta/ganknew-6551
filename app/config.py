import os


class Settings:
    database_url: str = os.environ.get(
        "DATABASE_URL",
        "postgresql+asyncpg://postgres:changeme@localhost:5432/ganknews",
    )


settings = Settings()
