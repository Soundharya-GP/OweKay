from datetime import timedelta
import os
from dotenv import load_dotenv
from sqlalchemy.engine import URL

load_dotenv()


class Config:
    DB_USER = os.getenv("DB_USER", "root")
    DB_PASSWORD = os.getenv("DB_PASSWORD", "")
    DB_HOST = os.getenv("DB_HOST", "localhost")
    DB_PORT = int(os.getenv("DB_PORT", "3306"))
    DB_NAME = os.getenv("DB_NAME", "settleup")

    SQLALCHEMY_DATABASE_URI = URL.create(
        drivername="mysql+pymysql",
        username=DB_USER,
        password=DB_PASSWORD,
        host=DB_HOST,
        port=DB_PORT,
        database=DB_NAME,
    )
    SQLALCHEMY_TRACK_MODIFICATIONS = False

    SQLALCHEMY_ENGINE_OPTIONS = {
        "pool_pre_ping": True,
        "pool_recycle": 280,
    }
    DB_SSL_CA = os.getenv("DB_SSL_CA")
    if DB_SSL_CA:
        SQLALCHEMY_ENGINE_OPTIONS["connect_args"] = {
            "ssl": {"ca": DB_SSL_CA}
        }

    JWT_SECRET_KEY = os.getenv("JWT_SECRET_KEY")
    if not JWT_SECRET_KEY:
        raise RuntimeError(
            "JWT_SECRET_KEY is missing. Please set JWT_SECRET_KEY in your .env file."
        )
    JWT_ACCESS_TOKEN_EXPIRES = timedelta(hours=1)

    SECRET_KEY = os.getenv("SECRET_KEY")
    if not SECRET_KEY:
        raise RuntimeError(
            "SECRET_KEY is missing. Please set SECRET_KEY in your .env file."
        )

    _raw_base_url = os.getenv("PUBLIC_BASE_URL")
    if not _raw_base_url or not _raw_base_url.strip():
        raise RuntimeError(
            "PUBLIC_BASE_URL is missing. Please set PUBLIC_BASE_URL in your .env file."
        )
    PUBLIC_BASE_URL = _raw_base_url.strip().rstrip("/")
    PAY_LINK_MAX_AGE = 7 * 24 * 60 * 60

    SESSION_COOKIE_HTTPONLY = True
    SESSION_COOKIE_SAMESITE = "Lax"
    SESSION_COOKIE_SECURE = os.getenv("SESSION_COOKIE_SECURE") == "1"
