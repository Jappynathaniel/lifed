"""Data model. One owner, one story; invited people are rows in Grant, never accounts."""
from __future__ import annotations

from datetime import datetime

from sqlalchemy import Boolean, DateTime, ForeignKey, Integer, String, Text
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

from lifed.util import new_id, now


class Base(DeclarativeBase):
    pass


class Story(Base):
    """One per person: their own version of the app."""
    __tablename__ = "stories"
    id: Mapped[str] = mapped_column(String, primary_key=True, default=new_id)
    owner_email: Mapped[str] = mapped_column(String, unique=True)
    title: Mapped[str] = mapped_column(String(120), default="My story")
    intro: Mapped[str] = mapped_column(Text, default="")
    byline: Mapped[str] = mapped_column(String(80), default="")
    link_token: Mapped[str | None] = mapped_column(String, nullable=True, unique=True)  # None = link off
    songs_inline: Mapped[bool] = mapped_column(Boolean, default=False)  # True = embed Spotify's player


class Moment(Base):
    __tablename__ = "moments"
    id: Mapped[str] = mapped_column(String, primary_key=True, default=new_id)
    story_id: Mapped[str] = mapped_column(ForeignKey("stories.id"), index=True)
    chapter: Mapped[str] = mapped_column(String(80), default="")
    caption: Mapped[str] = mapped_column(Text, default="")
    link_url: Mapped[str | None] = mapped_column(String(2000), nullable=True)
    shared: Mapped[bool] = mapped_column(Boolean, default=True)  # False = just me
    source: Mapped[str | None] = mapped_column(String(40), nullable=True)  # e.g. "Letterboxd" when imported
    song_track: Mapped[str | None] = mapped_column(String(22), nullable=True)  # Spotify track id
    song_title: Mapped[str | None] = mapped_column(String(200), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=now)


class Photo(Base):
    __tablename__ = "photos"
    id: Mapped[str] = mapped_column(String, primary_key=True, default=new_id)
    moment_id: Mapped[str] = mapped_column(ForeignKey("moments.id"), index=True)
    filename: Mapped[str] = mapped_column(String)
    content_type: Mapped[str] = mapped_column(String)
    position: Mapped[int] = mapped_column(Integer, default=0)
    role: Mapped[str] = mapped_column(String(10), default="media")  # "media" or "cover" (a song's cover art)


class Grant(Base):
    """One row = one named person may see one story. Delete the row to revoke."""
    __tablename__ = "grants"
    story_id: Mapped[str] = mapped_column(ForeignKey("stories.id"), primary_key=True)
    email: Mapped[str] = mapped_column(String, primary_key=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=now)


class Note(Base):
    """A quiet note from an invited person to the owner. No replies, never counted, never shown to others."""
    __tablename__ = "notes"
    moment_id: Mapped[str] = mapped_column(ForeignKey("moments.id"), primary_key=True)
    email: Mapped[str] = mapped_column(String, primary_key=True)
    text: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=now)


class Feed(Base):
    """An activity feed the owner connected (Letterboxd or Goodreads RSS)."""
    __tablename__ = "feeds"
    id: Mapped[str] = mapped_column(String, primary_key=True, default=new_id)
    story_id: Mapped[str] = mapped_column(ForeignKey("stories.id"), index=True)
    url: Mapped[str] = mapped_column(String(2000))
    source: Mapped[str] = mapped_column(String(40))
    last_pulled: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)


class Imported(Base):
    """Remembers which feed items already became moments, so pulling twice adds nothing."""
    __tablename__ = "imported"
    story_id: Mapped[str] = mapped_column(ForeignKey("stories.id"), primary_key=True)
    guid: Mapped[str] = mapped_column(String(500), primary_key=True)


class LoginToken(Base):
    __tablename__ = "login_tokens"
    token_hash: Mapped[str] = mapped_column(String, primary_key=True)
    email: Mapped[str] = mapped_column(String, index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=now)
    expires_at: Mapped[datetime] = mapped_column(DateTime)
    used: Mapped[bool] = mapped_column(Boolean, default=False)


class UserSession(Base):
    __tablename__ = "sessions"
    token_hash: Mapped[str] = mapped_column(String, primary_key=True)
    email: Mapped[str] = mapped_column(String, index=True)
    csrf: Mapped[str] = mapped_column(String)
    expires_at: Mapped[datetime] = mapped_column(DateTime)

