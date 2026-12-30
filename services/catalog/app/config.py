from functools import lru_cache

from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    aws_region: str = "eu-central-1"
    # Endpoints are only set for local development and tests; empty means the real AWS services.
    dynamodb_endpoint: str = ""
    s3_endpoint: str = ""
    s3_public_endpoint: str = ""  # address of the local S3 emulator as the browser sees it
    catalog_table: str = "gise-catalog"
    media_bucket: str = "gise-media"
    media_base_url: str = ""

    redis_url: str = "redis://localhost:6379/0"
    cache_enabled: bool = True
    cache_ttl_seconds: int = 300

    meili_url: str = "http://localhost:7700"
    meili_key: str = ""
    search_index: str = "tickets"

    rabbitmq_url: str = "amqp://guest:guest@localhost:5672/%2F"

    cognito_region: str = "eu-central-1"
    cognito_user_pool_id: str = ""
    cognito_client_id: str = ""

    @property
    def issuer(self) -> str:
        return f"https://cognito-idp.{self.cognito_region}.amazonaws.com/{self.cognito_user_pool_id}"


@lru_cache
def get_settings() -> Settings:
    return Settings()
