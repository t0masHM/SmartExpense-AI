from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    database_url: str = "postgresql+psycopg2://smartexpense:smartexpense@localhost:5432/smartexpense"
    jwt_secret: str = "cambia-este-secreto-en-produccion"
    jwt_expire_minutes: int = 60 * 12
    upload_dir: str = "data/uploads"
    model_path: str = "data/models/digit_mlp.npz"
    demo_email: str = "demo@smartexpense.local"
    demo_password: str = "Demo1234!"
    demo_name: str = "Auditor demo"


settings = Settings()
