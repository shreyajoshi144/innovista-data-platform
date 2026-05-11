import os
import functools
from dataclasses import dataclass
from dotenv import load_dotenv
load_dotenv()

@dataclass(frozen=True)
class AppConfig:
    app_env:               str
    app_name:              str
    log_level:             str
    poll_interval_seconds: int

@dataclass(frozen=True)
class S3Config:
    aws_access_key_id:     str
    aws_secret_access_key: str
    aws_default_region:    str
    s3_bucket_name:        str

    def is_configured(self) -> bool:
        """Returns True only if all S3 settings required for runtime are present."""
        return all([
            self.aws_access_key_id,
            self.aws_secret_access_key,
            self.s3_bucket_name,
        ])

    def is_partially_configured(self) -> bool:
        """Returns True if some but not all S3 settings are present."""
        values = [
            self.aws_access_key_id,
            self.aws_secret_access_key,
            self.s3_bucket_name,
        ]
        return any(values) and not all(values)

@dataclass(frozen=True)
class MySQLConfig:
    host:     str
    port:     int
    database: str
    user:     str
    password: str

@dataclass(frozen=True)
class APIConfig:
    open_meteo_base_url: str

@dataclass(frozen=True)
class Settings:
    app:   AppConfig
    s3:    S3Config
    mysql: MySQLConfig
    api:   APIConfig

def _get_env(name: str, default: str | None = None, required: bool = False) -> str:
    value = os.getenv(name, default)
    if required and (value is None or str(value).strip() == ""):
        raise ValueError(
            f"Missing required environment variable: {name}\n"
            f"Add it to your .env file before running the pipeline."
        )
    return value or ""

@functools.lru_cache(maxsize=1)
def get_settings() -> Settings:

    return Settings(
        app=AppConfig(
            app_env               = _get_env("APP_ENV",               "development"),
            app_name              = _get_env("APP_NAME",              "InnoVista"),
            log_level             = _get_env("LOG_LEVEL",             "INFO"),
            poll_interval_seconds = int(_get_env("POLL_INTERVAL_SECONDS", "300")),
        ),
        s3=S3Config(
            aws_access_key_id     = _get_env("AWS_ACCESS_KEY_ID",     ""),
            aws_secret_access_key = _get_env("AWS_SECRET_ACCESS_KEY", ""),
            aws_default_region    = _get_env("AWS_DEFAULT_REGION",    "ap-south-1"),
            s3_bucket_name        = _get_env("S3_BUCKET_NAME",        ""),
        ),
        mysql=MySQLConfig(
            host     = _get_env("MYSQL_HOST",     "localhost"),
            port     = int(_get_env("MYSQL_PORT", "3306")),
            database = _get_env("MYSQL_DATABASE", "pulseguard"),   # must match schema.sql
            user     = _get_env("MYSQL_USER",     required=True),
            password = _get_env("MYSQL_PASSWORD", required=True),
        ),
        api=APIConfig(
            open_meteo_base_url = _get_env(
                "OPEN_METEO_BASE_URL",
                "https://api.open-meteo.com/v1/forecast",
            ),
        ),
    )