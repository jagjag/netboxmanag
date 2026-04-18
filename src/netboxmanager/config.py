"""Configuration management using pydantic-settings."""

from pydantic import Field, HttpUrl
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Application settings loaded from environment variables or .env file."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # SmartX
    smartx_url: HttpUrl | None = Field(default=None, description="SmartX CloudTower base URL")
    smartx_username: str | None = Field(default=None, description="SmartX login username")
    smartx_password: str | None = Field(default=None, description="SmartX login password")

    # NetBox
    netbox_url: HttpUrl | None = Field(default=None, description="NetBox base URL")
    netbox_token: str | None = Field(default=None, description="NetBox REST API token")
    netbox_verify_ssl: bool = Field(default=True, description="Verify NetBox SSL certificate")

    # Sync behavior
    dry_run: bool = Field(default=False, description="Preview changes without applying")
    cleanup: bool = Field(default=False, description="Delete NetBox objects no longer in SmartX")
    verbose: bool = Field(default=False, description="Enable verbose logging")

    def smartx_base_url(self) -> str:
        if self.smartx_url is None:
            raise ValueError("SMARTX_URL is required")
        return str(self.smartx_url).rstrip("/")

    def netbox_base_url(self) -> str:
        if self.netbox_url is None:
            raise ValueError("NETBOX_URL is required")
        return str(self.netbox_url).rstrip("/")

    def validate(self) -> None:
        """Ensure all required fields are populated."""
        missing = []
        if self.smartx_url is None:
            missing.append("SMARTX_URL")
        if not self.smartx_username:
            missing.append("SMARTX_USERNAME")
        if not self.smartx_password:
            missing.append("SMARTX_PASSWORD")
        if self.netbox_url is None:
            missing.append("NETBOX_URL")
        if not self.netbox_token:
            missing.append("NETBOX_TOKEN")
        if missing:
            raise ValueError(f"Missing required configuration: {', '.join(missing)}")
