from functools import lru_cache

from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    aws_region: str = "eu-central-1"
    dynamodb_endpoint: str = ""  # only for local development and tests
    notification_table: str = "gise-notification"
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
