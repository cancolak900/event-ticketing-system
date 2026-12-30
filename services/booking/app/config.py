from functools import lru_cache

from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    database_url: str = "postgresql+psycopg://booking:booking@localhost:5432/booking"
    db_pool_size: int = 10
    db_max_overflow: int = 5

    cognito_region: str = "eu-central-1"
    cognito_user_pool_id: str = ""
    cognito_client_id: str = ""

    catalog_url: str = "http://catalog:8000"
    rabbitmq_url: str = "amqp://guest:guest@localhost:5672/%2F"

    @property
    def issuer(self) -> str:
        return f"https://cognito-idp.{self.cognito_region}.amazonaws.com/{self.cognito_user_pool_id}"


@lru_cache
def get_settings() -> Settings:
    return Settings()
