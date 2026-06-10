from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    DATABASE_URL: str
    SECRET_KEY: str
    ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 15
    REFRESH_TOKEN_EXPIRE_DAYS: int = 7
    MODEL_PATH: str = "app/ml/heart_disease_multiclass_model.pkl"
    # Cardiac-free model for anonymous self-checkups (15 features, no ECG/angiogram).
    PUBLIC_MODEL_PATH: str = "app/ml/heart_disease_public_model.pkl"

    # CORS: comma-separated origins. Defaults to the local Vite dev server; set
    # ALLOWED_ORIGINS in the environment for deployed frontends.
    ALLOWED_ORIGINS: str = "http://localhost:3000"

    DEPT_NAME: str = "Cardiology Department"
    DEPT_PHONE: str = ""
    DEPT_EMERGENCY: str = ""
    DEPT_EMAIL: str = ""
    DEPT_ADDRESS: str = ""

    # Rate limiting for the unauthenticated public endpoints (disabled in tests).
    RATE_LIMIT_ENABLED: bool = True

    @property
    def allowed_origins_list(self) -> list[str]:
        return [o.strip() for o in self.ALLOWED_ORIGINS.split(",") if o.strip()]

    class Config:
        env_file = ".env"


settings = Settings()
