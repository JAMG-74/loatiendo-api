from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_name: str = "LoAtiendo API"
    environment: str = "development"
    api_v1_prefix: str = "/api/v1"

    # PostgreSQL (siempre usuario loatiendo_app con NOSBYPASSRLS)
    database_url: str = (
        "postgresql+psycopg://loatiendo_app:cambia_esta_clave_app@localhost:5432/loatiendo"
    )

    # Seguridad JWT
    jwt_secret_key: str = "cambia_este_secreto_jwt_en_produccion_min_32_chars"
    jwt_algorithm: str = "HS256"
    jwt_access_token_expire_minutes: int = 480

    # URL base del frontend para construir el enlace público /seguimiento/{token}
    frontend_base_url: str = "http://localhost:3000"
    cors_origins: list[str] = ["http://localhost:3000"]


settings = Settings()