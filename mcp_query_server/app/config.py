from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    # Read-only DB user (SELECT on the v_* views only). Port defaults to 3307
    # because File 1 publishes MySQL on host 3307; inside Docker it is mysql:3306.
    MCP_DB_HOST: str = "localhost"
    MCP_DB_PORT: int = 3307
    MCP_DB_NAME: str = "clinicdb"
    MCP_DB_USER: str = "clinic_readonly"
    MCP_DB_PASSWORD: str = "readonly_pass"

    # Must match File 1 so JWTs verify across services.
    SECRET_KEY: str
    ALGORITHM: str = "HS256"

    OPENAI_API_KEY: str = ""
    OPENAI_MODEL: str = "gpt-4o-mini"

    LANGCHAIN_TRACING_V2: str = "false"
    LANGCHAIN_API_KEY: str = ""
    LANGCHAIN_PROJECT: str = "clinic-mcp"

    AUDIT_LOG_FILE: str = "mcp_query_audit.log"
    MAX_ROWS: int = 200

    class Config:
        env_file = ".env"


settings = Settings()
