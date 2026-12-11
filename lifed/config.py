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
    sharing: bool = True  # False = only the owner can sign in; invites, guest views and the private link are off
    supabase_url: str = ""  # set this and the keys to use Supabase Auth and Storage
    supabase_anon_key: str = ""  # public key: sign-in only
    supabase_service_key: str = ""  # secret key: Storage only, never sent to a browser
    supabase_bucket: str = "lifed-media"

    @property
    def supabase(self) -> bool:
        return bool(self.supabase_url)

    @classmethod
    def from_env(cls) -> "Settings":
        return cls(
            database_url=os.environ.get("LIFED_DATABASE_URL", "sqlite:///./data/lifed.db"),
            media_dir=os.environ.get("LIFED_MEDIA_DIR", "./data/media"),
            # Render sets RENDER_EXTERNAL_URL to the service's own https address.
            base_url=(os.environ.get("LIFED_BASE_URL") or os.environ.get("RENDER_EXTERNAL_URL")
                      or "http://localhost:8000").rstrip("/"),
            secure_cookies=os.environ.get("LIFED_SECURE_COOKIES", "0") == "1",
            owner_email=os.environ.get("LIFED_OWNER_EMAIL", ""),
            sharing=os.environ.get("LIFED_SHARING", "off").lower() in ("on", "1", "true", "yes"),
            supabase_url=os.environ.get("SUPABASE_URL", "").rstrip("/"),
            supabase_anon_key=os.environ.get("SUPABASE_ANON_KEY", ""),
            supabase_service_key=os.environ.get("SUPABASE_SERVICE_ROLE_KEY", ""),
            supabase_bucket=os.environ.get("SUPABASE_BUCKET", "lifed-media"),
        )


def sqlalchemy_url(url: str) -> str:
    """Supabase gives postgresql://...; SQLAlchemy needs the driver named."""
    for prefix in ("postgres://", "postgresql://"):
        if url.startswith(prefix):
            return "postgresql+psycopg://" + url.removeprefix(prefix)
    return url


