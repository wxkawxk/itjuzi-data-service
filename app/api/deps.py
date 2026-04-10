from fastapi import Header, HTTPException

from app.core.config import settings
from app.core.database import get_db


def db_session():
    yield from get_db()


def verify_crawler_token(
    x_crawler_token: str = Header(..., alias="X-Crawler-Token"),
) -> str:
    expected = settings.CRAWLER_API_TOKEN.strip()
    if not expected:
        raise HTTPException(status_code=500, detail="CRAWLER_API_TOKEN 未配置")
    if x_crawler_token != expected:
        raise HTTPException(status_code=401, detail="无效的爬虫 Token")
    return x_crawler_token
