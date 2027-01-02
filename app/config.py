from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    app_name: str = "AI Customer Support Agent"
    app_env: str = "development"
    app_host: str = "127.0.0.1"
    app_port: int = 8000
    database_url: str = "sqlite:///./data/support.db"
    seed_demo_data: bool | None = None
    ollama_base_url: str = "http://localhost:11434"
    ollama_model: str = "llama3.2:3b"
    ollama_timeout_seconds: float = 120.0
    ollama_api_key: str | None = None
    embedding_model: str = "local-hash-384"
    chroma_persist_directory: str = "./data/chroma"
    knowledge_base_directory: str = "./knowledge_base"
    admin_username: str | None = None
    admin_password: str | None = None
    auth_token_secret: str | None = None
    conversation_history_limit: int = 12
    max_message_length: int = 4000
    max_upload_size_mb: int = 10

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    @property
    def project_root(self) -> Path:
        return Path(__file__).resolve().parent.parent

    @property
    def database_path(self) -> Path:
        return self.project_root / "data" / "support.db"

    @property
    def should_seed_demo_data(self) -> bool:
        if self.seed_demo_data is not None:
            return self.seed_demo_data
        return self.app_env.casefold() != "production"


settings = Settings()

