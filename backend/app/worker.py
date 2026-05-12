from __future__ import annotations

import json
import logging
import time

from redis import Redis

from app.config import get_settings
from app.database import SessionLocal
from app.services.sender import QUEUE_NAME, process_email_job


logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")


def main() -> None:
    settings = get_settings()
    redis = Redis.from_url(settings.redis_url, decode_responses=True)
    logging.info("Email worker started")
    while True:
        item = redis.blpop(QUEUE_NAME, timeout=5)
        if not item:
            continue
        _, raw = item
        db = SessionLocal()
        try:
            process_email_job(db, json.loads(raw))
        except Exception:
            logging.exception("Email job failed")
            time.sleep(2)
        finally:
            db.close()


if __name__ == "__main__":
    main()
