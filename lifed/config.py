"""Settings and limits. Every limit lives here so product decisions are in one place."""
from __future__ import annotations

import os
from dataclasses import dataclass, field
from datetime import timedelta

LOGIN_TTL = timedelta(minutes=15)
SESSION_TTL = timedelta(days=30)
LOGIN_RATE = 5  # sign-in links per email per 15 minutes
MAX_IMAGE_BYTES = 15 * 1024 * 1024
MAX_SIDE = 2400  # px; larger photos are scaled down
MAX_MEDIA = 6  # photos and videos together, per moment
MAX_VIDEOS = 2  # per moment
MAX_VIDEO_BYTES = 200 * 1024 * 1024
MAX_VIDEO_SECONDS = 180


@dataclass
class Settings:
    database_url: str = "sqlite:///./data/lifed.db"
    media_dir: str = "./data/media"
    base_url: str = "http://localhost:8000"
    secure_cookies: bool = False
    owner_email: str = ""  # the one person who posts; everyone else can only be invited
    print_emails: bool = True
    outbox: list = field(default_factory=list)  # every email the app would send

    @classmethod
    def from_env(cls) -> "Settings":
        return cls(
            database_url=os.environ.get("LIFED_DATABASE_URL", "sqlite:///./data/lifed.db"),
            media_dir=os.environ.get("LIFED_MEDIA_DIR", "./data/media"),
            base_url=os.environ.get("LIFED_BASE_URL", "http://localhost:8000").rstrip("/"),
            secure_cookies=os.environ.get("LIFED_SECURE_COOKIES", "0") == "1",
            owner_email=os.environ.get("LIFED_OWNER_EMAIL", ""),
        )


