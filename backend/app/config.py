from pathlib import Path
from pydantic import SecretStr, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=Path(__file__).resolve().parents[2] / ".env",
                                      extra="ignore", hide_input_in_errors=True)
    database_url: SecretStr
    redis_url: SecretStr
    jwt_secret: SecretStr
    storage_key: SecretStr
    web_endpoints: list[str] = []
    cg_direct_only: bool = False
    oidc_issuer: str = ""
    oidc_authorize_url: str = ""
    oidc_token_url: str = ""
    oidc_jwks_url: str = ""
    oidc_redirect_uri: str = ""
    oidc_client_id: str = ""
    oidc_client_secret: SecretStr = SecretStr("")

    @model_validator(mode="after")
    def validate_drivers(self):
        if len(bytes.fromhex(self.storage_key.get_secret_value())) != 32 or self.storage_key == self.jwt_secret:
            raise ValueError("Expected a separate 32-byte storage key")
        if len(self.jwt_secret.get_secret_value()) < 43:
            raise ValueError("Run scripts/init-key.py to generate a signing key")
        if not self.database_url.get_secret_value().startswith("postgresql+pg8000://"):
            raise ValueError("Expected PostgreSQL with pg8000")
        if not self.redis_url.get_secret_value().startswith(("redis://", "rediss://")):
            raise ValueError("Expected Redis URL")
        return self

