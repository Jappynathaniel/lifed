"""Lifed: one person's story of photos, videos and songs, told in chapters and shown only
to the few people they invite (or to whoever holds a secret link they can turn off).

No chat, no search, no usernames, no followers, no counts. Anything a visitor may not see
returns the same "Not found" page as an address that never existed.
"""
from __future__ import annotations

import re
import secrets
import subprocess
import tempfile
from datetime import datetime
from pathlib import Path

from fastapi import FastAPI, Form, Request
from fastapi.responses import HTMLResponse, PlainTextResponse, RedirectResponse, Response
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from PIL import UnidentifiedImageError
from sqlalchemy import create_engine, delete, inspect, select
from sqlalchemy.orm import sessionmaker
from starlette.concurrency import run_in_threadpool
from starlette.datastructures import UploadFile
from starlette.exceptions import HTTPException as StarletteHTTPException

from lifed import feeds as feedlib
from lifed import songs as songlib
from lifed.config import (
    LOGIN_RATE,
    LOGIN_TTL,
    MAX_IMAGE_BYTES,
    MAX_MEDIA,
    MAX_VIDEO_BYTES,
    MAX_VIDEOS,
    SESSION_TTL,
    Settings,
    sqlalchemy_url,
)
from lifed.media import NotAVideo, clean_image, clean_video, looks_like_video
from lifed.models import Base, Feed, Grant, Imported, LoginToken, Moment, Note, Photo, Story, UserSession
from lifed.storage import LocalStore, SupabaseStore
from lifed.supa_auth import SupabaseAuth
from lifed.util import EMAIL_RE, new_id, norm_email, now, sha

HERE = Path(__file__).parent
TEMPLATES = Jinja2Templates(directory=str(HERE / "templates"))


def create_app(settings: Settings | None = None) -> FastAPI:
    s = settings or Settings.from_env()
    s.owner_email = norm_email(s.owner_email)
    if not EMAIL_RE.match(s.owner_email):
        raise ValueError("Set LIFED_OWNER_EMAIL to your own email address: you are the only one who posts.")
    if s.database_url.startswith("sqlite:///./"):
        Path(s.database_url.removeprefix("sqlite:///")).parent.mkdir(parents=True, exist_ok=True)
    media_dir = Path(s.media_dir)
    media_dir.mkdir(parents=True, exist_ok=True)

    sqlite = s.database_url.startswith("sqlite")
    engine = create_engine(sqlalchemy_url(s.database_url), pool_pre_ping=True,
                           connect_args={"check_same_thread": False} if sqlite else {})
    if sqlite:
        Base.metadata.create_all(engine)
    elif not inspect(engine).has_table("stories"):
        # On Postgres the tables, row level security and the media bucket come from supabase/migrations.
        raise RuntimeError("The database has no Lifed tables. Run supabase/migrations/0001_lifed.sql in Supabase's SQL editor first.")
    if s.supabase and not (s.supabase_anon_key and s.supabase_service_key):
        raise ValueError("With SUPABASE_URL set, also set SUPABASE_ANON_KEY and SUPABASE_SERVICE_ROLE_KEY.")
    store = (SupabaseStore(s.supabase_url, s.supabase_service_key, s.supabase_bucket, media_dir) if s.supabase
             else LocalStore(media_dir))
    supa = SupabaseAuth(s.supabase_url, s.supabase_anon_key) if s.supabase else None
    media_origin = (" " + s.supabase_url) if s.supabase else ""
    DB = sessionmaker(engine, expire_on_commit=False)

    app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)  # no public API docs
    app.mount("/static", StaticFiles(directory=str(HERE / "static")), name="static")
    app.state.settings = s
    app.state.store, app.state.supa = store, supa  # tests swap in fakes

    def send_email(to: str, subject: str, body: str) -> None:
        """Prototype mailer: prints to the terminal. Swap for Resend, SES or SMTP in production."""
        s.outbox.append({"to": to, "subject": subject, "body": body})
        if s.print_emails:
            print(f"\n=== EMAIL to {to} ===\n{subject}\n\n{body}\n=====================\n", flush=True)

    # -------- helpers
    def not_found(request: Request) -> HTMLResponse:
        return TEMPLATES.TemplateResponse(request, "404.html", {"viewer": None, "csrf": ""}, status_code=404)

    def current(request: Request) -> UserSession | None:
        raw = request.cookies.get("lifed_session")
        if not raw:
            return None
        with DB() as db:
            sess = db.get(UserSession, sha(raw))
            return sess if sess and sess.expires_at > now() else None

    def csrf_ok(sess: UserSession | None, token: str) -> bool:
        return bool(sess) and secrets.compare_digest(sess.csrf, token or "")

    def own_story(email: str) -> Story | None:
        """The one story. Only the owner gets it; anyone else gets None."""
        if email != s.owner_email:
            return None
        with DB() as db:
            st = db.scalar(select(Story).where(Story.owner_email == email))
            if not st:
                st = Story(owner_email=email, byline=email.split("@")[0])
                db.add(st)
                db.commit()
            return st

    def role(sess: UserSession | None, story: Story) -> str | None:
        """'owner', 'guest' (invited by email) or None."""
        if not sess:
            return None
        if sess.email == story.owner_email:
            return "owner"
        if not s.sharing:
            return None
        with DB() as db:
            return "guest" if db.get(Grant, (story.id, sess.email)) else None

    def load_story(story: Story, owner: bool, viewer_email: str | None):
        """Moments in story order (oldest first), grouped into chapters."""
        with DB() as db:
            q = select(Moment).where(Moment.story_id == story.id)
            if not owner:
                q = q.where(Moment.shared.is_(True))
            moments = db.scalars(q.order_by(Moment.created_at)).all()
            photos, notes = {}, {}
            for m in moments:
                allp = db.scalars(select(Photo).where(Photo.moment_id == m.id).order_by(Photo.position)).all()
                photos[m.id] = [p for p in allp if p.role == "media"]
                m.cover_id = next((p.id for p in allp if p.role == "cover"), None)
                if owner:
                    notes[m.id] = db.scalars(select(Note).where(Note.moment_id == m.id).order_by(Note.created_at)).all()
                elif viewer_email:
                    mine = db.get(Note, (m.id, viewer_email))
                    notes[m.id] = [mine] if mine else []
        chapters: list[tuple[str, list]] = []
        for m in moments:
            if not chapters or chapters[-1][0] != m.chapter:
                chapters.append((m.chapter, []))
            chapters[-1][1].append(m)
        return chapters, photos, notes

    app.state.song_lookup = songlib.lookup  # tests swap this out too
    app.state.fetch_feed = feedlib.fetch  # tests swap this out; no network in tests

    def ctx(sess: UserSession | None, **extra) -> dict:
        return {"viewer": sess, "csrf": sess.csrf if sess else "",
                "is_owner": bool(sess) and sess.email == s.owner_email, "sharing": s.sharing, **extra}

    def the_story() -> Story | None:
        with DB() as db:
            return db.scalar(select(Story).where(Story.owner_email == s.owner_email))

    def landing(request: Request, sess: UserSession):
        if sess.email == s.owner_email:
            return back("/me")
        st = the_story()
        if st and role(sess, st) == "guest":
            return back(f"/s/{st.id}")
        return not_found(request)

    def back(path: str) -> RedirectResponse:
        return RedirectResponse(path, status_code=303)

    # -------- headers on every response, 404s included
    @app.middleware("http")
    async def privacy_headers(request: Request, call_next):
        resp: Response = await call_next(request)
        resp.headers["X-Robots-Tag"] = "noindex, nofollow, noarchive, nosnippet, noimageindex"
        resp.headers["Referrer-Policy"] = "no-referrer"
        resp.headers["X-Content-Type-Options"] = "nosniff"
        resp.headers["X-Frame-Options"] = "DENY"
        resp.headers["Content-Security-Policy"] = (
            f"default-src 'self'; img-src 'self'{media_origin}; media-src 'self'{media_origin}; style-src 'self'; script-src 'self'; "
            "form-action 'self'; frame-ancestors 'none'; base-uri 'none'; object-src 'none'"
            + ("; frame-src https://open.spotify.com" if getattr(request.state, "spotify_player", False) else "")
        )
        resp.headers["Cache-Control"] = "private, no-store"
        resp.headers["Permissions-Policy"] = "camera=(), microphone=(), geolocation=()"
        return resp

    @app.exception_handler(StarletteHTTPException)
    async def http_errors(request: Request, exc: StarletteHTTPException):
        if exc.status_code in (404, 405):
            return not_found(request)
        return PlainTextResponse(str(exc.detail), status_code=exc.status_code)

    @app.get("/robots.txt", response_class=PlainTextResponse)
    def robots():
        return "User-agent: *\nDisallow: /\n"

    # -------- sign-in by email link: only the owner and people they invited ever get one
    @app.get("/", response_class=HTMLResponse)
    def home(request: Request):
        sess = current(request)
        if sess:
            return landing(request, sess)
        return TEMPLATES.TemplateResponse(request, "login.html", ctx(None))

    @app.get("/login")
    def login_page():
        return back("/")

    @app.post("/login", response_class=HTMLResponse)
    def login_submit(request: Request, email: str = Form(...)):
        email = norm_email(email)
        with DB() as db:
            recent = db.scalars(select(LoginToken).where(LoginToken.email == email,
                                                         LoginToken.created_at > now() - LOGIN_TTL)).all()
            st = db.scalar(select(Story).where(Story.owner_email == s.owner_email))
            allowed = email == s.owner_email or (s.sharing and st is not None and db.get(Grant, (st.id, email)) is not None)
            # Same answer either way, so nobody can test which emails are on the list.
            if allowed and EMAIL_RE.match(email) and len(recent) < LOGIN_RATE:
                token = secrets.token_urlsafe(32)
                db.add(LoginToken(token_hash=sha(token), email=email, expires_at=now() + LOGIN_TTL, used=bool(supa)))
                db.commit()
                if app.state.supa:
                    try:  # Supabase sends the email; its link comes back to /auth/confirm
                        app.state.supa.send_link(email, f"{s.base_url}/auth/confirm")
                    except Exception:
                        pass  # same page either way; the owner can try again
                else:
                    send_email(email, "Your sign-in link",
                               f"Open this link within 15 minutes to sign in:\n{s.base_url}/auth/{token}\n\n"
                               "If you didn't ask for it, ignore this email.")
        return TEMPLATES.TemplateResponse(request, "check_email.html", ctx(None))

    def start_session(email: str) -> RedirectResponse:
        raw = secrets.token_urlsafe(32)
        with DB() as db:
            db.add(UserSession(token_hash=sha(raw), email=email, csrf=secrets.token_urlsafe(16),
                               expires_at=now() + SESSION_TTL))
            db.commit()
        resp = back("/")  # the landing sends the owner to /me and guests to the story
        resp.set_cookie("lifed_session", raw, httponly=True, secure=s.secure_cookies, samesite="lax",
                        max_age=int(SESSION_TTL.total_seconds()), path="/")
        return resp

    def may_sign_in(email: str) -> bool:
        if email == s.owner_email:
            return True
        st = the_story()
        with DB() as db:
            return s.sharing and st is not None and db.get(Grant, (st.id, email)) is not None

    # Supabase's email links land here: /auth/confirm?token_hash=...&type=email from a custom template,
    # or /auth/confirm#access_token=... from Supabase's default template.
    @app.get("/auth/confirm", response_class=HTMLResponse)
    def supa_confirm(request: Request, token_hash: str = "", type: str = "email"):
        if not app.state.supa:
            return not_found(request)
        if not token_hash:
            return TEMPLATES.TemplateResponse(request, "confirm.html", ctx(None, action="/auth/confirm",
                                                                           from_fragment=True))
        return TEMPLATES.TemplateResponse(request, "confirm.html", ctx(None, action="/auth/confirm",
                                                                       token_hash=token_hash, kind=type))

    @app.post("/auth/confirm")
    def supa_consume(request: Request, token_hash: str = Form(""), kind: str = Form("email"),
                     access_token: str = Form("")):
        if not app.state.supa:
            return not_found(request)
        if access_token:
            email = norm_email(app.state.supa.user_email(access_token) or "")
        else:
            email = norm_email(app.state.supa.verify(token_hash, kind) or "")
        if not email or not may_sign_in(email):
            return TEMPLATES.TemplateResponse(request, "link_expired.html", ctx(None), status_code=400)
        return start_session(email)

    @app.get("/auth/{token}", response_class=HTMLResponse)
    def auth_confirm(request: Request, token: str):
        # Opening the link does nothing: mail scanners that pre-open links can't use or burn it.
        return TEMPLATES.TemplateResponse(request, "confirm.html", ctx(None, action=f"/auth/{token}"))

    @app.post("/auth/{token}")
    def auth_consume(request: Request, token: str):
        with DB() as db:
            lt = db.get(LoginToken, sha(token))
            if not lt or lt.used or lt.expires_at < now():
                return TEMPLATES.TemplateResponse(request, "link_expired.html", ctx(None), status_code=400)
            lt.used = True
            db.commit()
            email = lt.email
        if not may_sign_in(email):
            return TEMPLATES.TemplateResponse(request, "link_expired.html", ctx(None), status_code=400)
        return start_session(email)

    @app.post("/logout")
    def logout(request: Request, csrf: str = Form("")):
        sess = current(request)
        if sess and csrf_ok(sess, csrf):
            with DB() as db:
                db.execute(delete(UserSession).where(UserSession.token_hash == sess.token_hash))
                db.commit()
        resp = back("/")
        resp.delete_cookie("lifed_session", path="/")
        return resp

    # -------- your own story (editor view)
    @app.get("/me", response_class=HTMLResponse)
    def me(request: Request):
        sess = current(request)
        if not sess:
            return back("/")
        st = own_story(sess.email)
        if st is None:
            return landing(request, sess)
        chapters, photos, notes = load_story(st, True, sess.email)
        request.state.spotify_player = bool(st.songs_inline)
        return TEMPLATES.TemplateResponse(request, "me.html", ctx(
            sess, story=st, chapters=chapters, photos=photos, notes=notes, mode="owner",
            years=years_of(st, True), year_base="/me/year", photo_base="/ph"))

    @app.get("/me/new", response_class=HTMLResponse)
    def me_new(request: Request):
        sess = current(request)
        st = own_story(sess.email) if sess else None
        if st is None:
            return not_found(request)
        chapters, _, _ = load_story(st, True, sess.email)
        return TEMPLATES.TemplateResponse(request, "new.html", ctx(
            sess, story=st, last_chapter=chapters[-1][0] if chapters else ""))

    @app.get("/me/settings", response_class=HTMLResponse)
    def me_settings(request: Request):
        sess = current(request)
        st = own_story(sess.email) if sess else None
        if st is None:
            return not_found(request)
        with DB() as db:
            grants = db.scalars(select(Grant).where(Grant.story_id == st.id).order_by(Grant.created_at)).all()
            my_feeds = db.scalars(select(Feed).where(Feed.story_id == st.id)).all()
        return TEMPLATES.TemplateResponse(request, "settings.html", ctx(
            sess, story=st, grants=grants, feeds=my_feeds,
            link_url=f"{s.base_url}/v/{st.link_token}" if st.link_token else None))

    @app.post("/me/story")
    def edit_story(request: Request, csrf: str = Form(""), title: str = Form(""), byline: str = Form(""),
                   intro: str = Form(""), songs_inline: str = Form("")):
        sess = current(request)
        if not csrf_ok(sess, csrf):
            return PlainTextResponse("Bad form token", status_code=403)
        st = own_story(sess.email)
        if st is None:
            return not_found(request)
        with DB() as db:
            st = db.get(Story, st.id)
            st.title, st.byline, st.intro = (title.strip()[:120] or "My story"), byline.strip()[:80], intro[:2000]
            st.songs_inline = songs_inline == "on"
            db.commit()
        return back("/me/settings")

    @app.post("/me/moments")
    async def add_moment(request: Request):
        sess = current(request)
        form = await request.form()
        if not csrf_ok(sess, str(form.get("csrf", ""))):
            return PlainTextResponse("Bad form token", status_code=403)
        files = [f for f in form.getlist("photos") if isinstance(f, UploadFile) and f.filename]
        caption = str(form.get("caption", ""))[:4000]
        link = str(form.get("link_url", "")).strip() or None
        if link and not link.startswith(("https://", "http://")):
            return PlainTextResponse("Links must start with http:// or https://", status_code=400)
        song_url = str(form.get("song_url", "")).strip()
        song = songlib.track_id(song_url) if song_url else None
        if song_url and not song:
            return PlainTextResponse("That isn't a Spotify song link. In Spotify: Share, then Copy song link.", status_code=400)
        if not files and not caption.strip() and not song:
            return PlainTextResponse("Add a photo, a song or a few words", status_code=400)
        if len(files) > MAX_MEDIA:
            return PlainTextResponse(f"Up to {MAX_MEDIA} photos and videos per moment", status_code=400)
        st = own_story(sess.email)
        if st is None:
            return not_found(request)
        saved: list[tuple[str, str]] = []  # (file name, content type), in upload order

        def fail(msg: str) -> PlainTextResponse:
            for name, _ in saved:
                store.delete(name)
            return PlainTextResponse(msg, status_code=400)

        videos = 0
        for f in files:
            head = await f.read(16)
            await f.seek(0)
            if looks_like_video(head):
                videos += 1
                if videos > MAX_VIDEOS:
                    return fail(f"Up to {MAX_VIDEOS} videos per moment")
                with tempfile.NamedTemporaryFile(dir=media_dir, suffix=".upload") as tmp:
                    size = 0
                    while chunk := await f.read(1024 * 1024):
                        size += len(chunk)
                        if size > MAX_VIDEO_BYTES:
                            return fail(f"Video too large ({MAX_VIDEO_BYTES // 1024 // 1024} MB max)")
                        tmp.write(chunk)
                    tmp.flush()
                    try:
                        name, ctype = await run_in_threadpool(clean_video, Path(tmp.name), media_dir)
                        await run_in_threadpool(store.put, name, media_dir / name, ctype)
                        saved.append((name, ctype))
                    except (NotAVideo, subprocess.TimeoutExpired) as e:
                        return fail(str(e) or "One of the files isn't a video we can read")
            else:
                data = await f.read(MAX_IMAGE_BYTES + 1)
                if len(data) > MAX_IMAGE_BYTES:
                    return fail("Photo too large (15 MB max)")
                try:
                    data, ext, ctype = clean_image(data)
                except (UnidentifiedImageError, OSError):
                    return fail("One of the files isn't a photo or video we can read")
                name = new_id() + ext
                (media_dir / name).write_bytes(data)
                await run_in_threadpool(store.put, name, media_dir / name, ctype)
                saved.append((name, ctype))
        song_title, cover = None, None
        if song:
            song_title, cover_bytes = await run_in_threadpool(app.state.song_lookup, song)
            if cover_bytes:
                try:
                    data, ext, ctype = clean_image(cover_bytes)
                    cover = (new_id() + ext, ctype)
                    (media_dir / cover[0]).write_bytes(data)
                    await run_in_threadpool(store.put, cover[0], media_dir / cover[0], ctype)
                except (UnidentifiedImageError, OSError):
                    cover = None
        with DB() as db:
            m = Moment(story_id=st.id, chapter=str(form.get("chapter", "")).strip()[:80], caption=caption,
                       link_url=link, shared=form.get("visibility", "shared") != "me",
                       song_track=song, song_title=song_title or ("A song on Spotify" if song else None))
            db.add(m)
            db.flush()
            for i, (name, ctype) in enumerate(saved):
                db.add(Photo(moment_id=m.id, filename=name, content_type=ctype, position=i))
            if cover:
                db.add(Photo(moment_id=m.id, filename=cover[0], content_type=cover[1], position=99, role="cover"))
            db.commit()
        return back("/me")

    def owned_moment(sess, moment_id) -> Moment | None:
        if not sess:
            return None
        with DB() as db:
            m = db.get(Moment, moment_id)
            st = db.get(Story, m.story_id) if m else None
            return m if st and st.owner_email == sess.email else None

    @app.post("/me/moments/{moment_id}/visibility")
    def toggle_visibility(request: Request, moment_id: str, csrf: str = Form("")):
        sess = current(request)
        if not owned_moment(sess, moment_id):
            return not_found(request)
        if not csrf_ok(sess, csrf):
            return PlainTextResponse("Bad form token", status_code=403)
        with DB() as db:
            m = db.get(Moment, moment_id)
            m.shared = not m.shared
            db.commit()
        return back("/me")

    @app.post("/me/moments/{moment_id}/delete")
    def delete_moment(request: Request, moment_id: str, csrf: str = Form("")):
        sess = current(request)
        if not owned_moment(sess, moment_id):
            return not_found(request)
        if not csrf_ok(sess, csrf):
            return PlainTextResponse("Bad form token", status_code=403)
        with DB() as db:
            for p in db.scalars(select(Photo).where(Photo.moment_id == moment_id)).all():
                store.delete(p.filename)
            db.execute(delete(Photo).where(Photo.moment_id == moment_id))
            db.execute(delete(Note).where(Note.moment_id == moment_id))
            db.execute(delete(Moment).where(Moment.id == moment_id))
            db.commit()
        return back("/me")

    # -------- who can see your story
    @app.post("/me/people/invite")
    def invite(request: Request, csrf: str = Form(""), emails: str = Form(...)):
        sess = current(request)
        if not s.sharing:
            return not_found(request)
        if not csrf_ok(sess, csrf):
            return PlainTextResponse("Bad form token", status_code=403)
        st = own_story(sess.email)
        if st is None:
            return not_found(request)
        wanted = {norm_email(e) for e in re.split(r"[,\s;]+", emails) if e.strip()}
        bad = sorted(e for e in wanted if not EMAIL_RE.match(e))
        if bad:
            return PlainTextResponse(f"Not an email address: {', '.join(bad)}", status_code=400)
        with DB() as db:
            new = [e for e in wanted if e != sess.email and db.get(Grant, (st.id, e)) is None]
            for e in new:
                db.add(Grant(story_id=st.id, email=e))
            db.commit()
        for e in new if not app.state.supa else []:  # on Supabase you tell them yourself; Supabase emails only sign-in links
            # Says nothing about the story: no title, no photos, no link to it.
            send_email(e, "Someone shared something with you",
                       f"You've been invited to a private story.\nSign in with this email address at:\n{s.base_url}/")
        return back("/me/settings")

    @app.post("/me/people/remove")
    def remove(request: Request, csrf: str = Form(""), email: str = Form(...)):
        sess = current(request)
        if not csrf_ok(sess, csrf):
            return PlainTextResponse("Bad form token", status_code=403)
        st = own_story(sess.email)
        if st is None:
            return not_found(request)
        with DB() as db:
            db.execute(delete(Grant).where(Grant.story_id == st.id, Grant.email == norm_email(email)))
            db.commit()
        return back("/me/settings")

    @app.post("/me/link")
    def set_link(request: Request, csrf: str = Form(""), action: str = Form("new")):
        """'new' makes a fresh secret link (the old one stops working); 'off' turns links off."""
        sess = current(request)
        if not s.sharing and action == "new":
            return not_found(request)
        if not csrf_ok(sess, csrf):
            return PlainTextResponse("Bad form token", status_code=403)
        st = own_story(sess.email)
        if st is None:
            return not_found(request)
        with DB() as db:
            st = db.get(Story, st.id)
            st.link_token = secrets.token_urlsafe(24) if action == "new" else None
            db.commit()
        return back("/me/settings")

    # -------- Your year: a yearly look back, built from the story itself
    KINDS = {"Letterboxd": "Films", "Goodreads": "Books"}

    def year_data(story: Story, owner: bool, year: int):
        chapters, photos, _ = load_story(story, owner, None)
        moments = [m for _, ms in chapters for m in ms if m.created_at.year == year]
        if not moments:
            return None
        own = [m for m in moments if not m.source]
        by_chapter: dict[str, list] = {}
        for m in own:
            by_chapter.setdefault(m.chapter or "Untitled", []).append(m)
        pics = {mid: [p for p in ps if p.content_type.startswith("image/")] for mid, ps in photos.items()}
        covers = {ch: next((pics[m.id][0] for m in ms if pics[m.id]), None) for ch, ms in by_chapter.items()}
        months: dict[int, int] = {}
        for m in own:
            months[m.created_at.month] = months.get(m.created_at.month, 0) + 1
        busiest = max(months, key=months.get) if months else None
        imported: dict[str, list] = {}
        for m in moments:
            if m.source:
                imported.setdefault(KINDS.get(m.source, m.source), []).append(m)
        all_photos = [p for m in own for p in pics[m.id]]
        soundtrack = [m for m in own if m.song_track]
        video_count = sum(1 for m in own for p in photos[m.id] if p.content_type.startswith("video/"))
        return {"year": year, "first": own[0] if own else None, "last": own[-1] if own else None,
                "by_chapter": by_chapter, "covers": covers, "photos": photos, "imported": imported,
                "moment_count": len(own), "photo_count": len(all_photos), "video_count": video_count, "soundtrack": soundtrack,
                "busiest": datetime(year, busiest, 1).strftime("%B") if busiest else None,
                "picks": all_photos[:6]}

    def years_of(story: Story, owner: bool) -> list[int]:
        chapters, _, _ = load_story(story, owner, None)
        return sorted({m.created_at.year for _, ms in chapters for m in ms}, reverse=True)

    app.state.years_of = years_of

    @app.get("/me/year/{year}", response_class=HTMLResponse)
    def my_year(request: Request, year: int):
        sess = current(request)
        if not sess:
            return not_found(request)
        st = own_story(sess.email)
        if st is None:
            return not_found(request)
        data = year_data(st, True, year)
        if not data:
            return not_found(request)
        return TEMPLATES.TemplateResponse(request, "year.html", ctx(sess, story=st, k=data, mode="owner",
                                                                         photo_base="/ph", back="/me"))

    @app.get("/s/{story_id}/year/{year}", response_class=HTMLResponse)
    def guest_year(request: Request, story_id: str, year: int):
        sess = current(request)
        with DB() as db:
            st = db.get(Story, story_id)
        if not st or role(sess, st) != "guest":
            return not_found(request)
        data = year_data(st, False, year)
        if not data:
            return not_found(request)
        return TEMPLATES.TemplateResponse(request, "year.html", ctx(sess, story=st, k=data, mode="guest",
                                                                         photo_base=f"/s/{st.id}/ph", back=f"/s/{st.id}"))

    @app.get("/v/{link_token}/year/{year}", response_class=HTMLResponse)
    def link_year(request: Request, link_token: str, year: int):
        with DB() as db:
            st = (db.scalar(select(Story).where(Story.link_token == link_token)) if s.sharing else None) if link_token else None
        data = year_data(st, False, year) if st else None
        if not data:
            return not_found(request)
        return TEMPLATES.TemplateResponse(request, "year.html", ctx(None, story=st, k=data, mode="link",
                                                                         photo_base=f"/v/{link_token}/ph", back=f"/v/{link_token}"))

    # -------- activity feeds (Letterboxd, Goodreads RSS)
    @app.post("/me/feeds")
    def add_feed(request: Request, csrf: str = Form(""), url: str = Form(...)):
        sess = current(request)
        if not csrf_ok(sess, csrf):
            return PlainTextResponse("Bad form token", status_code=403)
        source = feedlib.source_for(url)
        if not source:
            return PlainTextResponse("Paste an https Letterboxd or Goodreads RSS link", status_code=400)
        st = own_story(sess.email)
        if st is None:
            return not_found(request)
        with DB() as db:
            db.add(Feed(story_id=st.id, url=url.strip(), source=source))
            db.commit()
        return back("/me/settings#activity")

    def owned_feed(sess, feed_id) -> Feed | None:
        if not sess:
            return None
        with DB() as db:
            f = db.get(Feed, feed_id)
            st = db.get(Story, f.story_id) if f else None
            return f if st and st.owner_email == sess.email else None

    @app.post("/me/feeds/{feed_id}/remove")
    def remove_feed(request: Request, feed_id: str, csrf: str = Form("")):
        sess = current(request)
        if not owned_feed(sess, feed_id):
            return not_found(request)
        if not csrf_ok(sess, csrf):
            return PlainTextResponse("Bad form token", status_code=403)
        with DB() as db:
            db.execute(delete(Feed).where(Feed.id == feed_id))
            db.commit()
        return back("/me/settings#activity")

    @app.post("/me/feeds/{feed_id}/pull")
    def pull_feed(request: Request, feed_id: str, csrf: str = Form("")):
        sess = current(request)
        f = owned_feed(sess, feed_id)
        if not f:
            return not_found(request)
        if not csrf_ok(sess, csrf):
            return PlainTextResponse("Bad form token", status_code=403)
        try:
            items = feedlib.parse(app.state.fetch_feed(f.url))
        except Exception:  # network, bad XML, refused redirect
            return PlainTextResponse("Couldn't read that feed right now", status_code=502)
        with DB() as db:
            for it in items:
                if db.get(Imported, (f.story_id, it["guid"])):
                    continue
                db.add(Imported(story_id=f.story_id, guid=it["guid"]))
                caption = it["title"] + (f"\n{it['note']}" if it["note"] else "")
                db.add(Moment(story_id=f.story_id, chapter="", source=f.source, caption=caption,
                              link_url=it["link"], shared=False, created_at=it["when"] or now()))
            db.get(Feed, f.id).last_pulled = now()
            db.commit()
        return back("/me/settings#activity")

    # -------- visiting someone's story
    @app.get("/shared")
    def shared(request: Request):
        sess = current(request)
        return landing(request, sess) if sess else back("/")

    @app.get("/s/{story_id}", response_class=HTMLResponse)
    def view_story(request: Request, story_id: str):
        sess = current(request)
        with DB() as db:
            st = db.get(Story, story_id)
        r = role(sess, st) if st else None
        if r is None:
            return not_found(request)
        if r == "owner":
            return back("/me")
        chapters, photos, notes = load_story(st, False, sess.email)
        request.state.spotify_player = bool(st.songs_inline)
        return TEMPLATES.TemplateResponse(request, "story.html", ctx(
            sess, story=st, chapters=chapters, photos=photos, notes=notes, mode="guest",
            photo_base=f"/s/{st.id}/ph", years=years_of(st, False), year_base=f"/s/{st.id}/year"))

    @app.get("/v/{link_token}", response_class=HTMLResponse)
    def view_by_link(request: Request, link_token: str):
        with DB() as db:
            st = (db.scalar(select(Story).where(Story.link_token == link_token)) if s.sharing else None) if link_token else None
        if not st:
            return not_found(request)
        chapters, photos, notes = load_story(st, False, None)
        request.state.spotify_player = bool(st.songs_inline)
        return TEMPLATES.TemplateResponse(request, "story.html", ctx(
            None, story=st, chapters=chapters, photos=photos, notes={}, mode="link",
            photo_base=f"/v/{link_token}/ph", years=years_of(st, False), year_base=f"/v/{link_token}/year"))

    def serve_photo(request: Request, photo_id: str, story: Story | None, owner: bool):
        with DB() as db:
            p = db.get(Photo, photo_id)
            m = db.get(Moment, p.moment_id) if p else None
        if not p or not story or m.story_id != story.id or (not owner and not m.shared):
            return not_found(request)
        return store.response(p.filename, p.content_type)

    @app.get("/ph/{photo_id}")
    def own_photo(request: Request, photo_id: str):
        sess = current(request)
        if not sess:
            return not_found(request)
        with DB() as db:
            st = db.scalar(select(Story).where(Story.owner_email == sess.email))
        return serve_photo(request, photo_id, st, True)

    @app.get("/s/{story_id}/ph/{photo_id}")
    def guest_photo(request: Request, story_id: str, photo_id: str):
        sess = current(request)
        with DB() as db:
            st = db.get(Story, story_id)
        if not st or role(sess, st) != "guest":
            return not_found(request)
        return serve_photo(request, photo_id, st, False)

    @app.get("/v/{link_token}/ph/{photo_id}")
    def link_photo(request: Request, link_token: str, photo_id: str):
        with DB() as db:
            st = (db.scalar(select(Story).where(Story.link_token == link_token)) if s.sharing else None)
        return serve_photo(request, photo_id, st, False)

    @app.post("/s/{story_id}/m/{moment_id}/note")
    def leave_note(request: Request, story_id: str, moment_id: str, csrf: str = Form(""), text: str = Form("")):
        sess = current(request)
        with DB() as db:
            st = db.get(Story, story_id)
            m = db.get(Moment, moment_id)
        if not st or not m or m.story_id != st.id or not m.shared or role(sess, st) != "guest":
            return not_found(request)
        if not csrf_ok(sess, csrf):
            return PlainTextResponse("Bad form token", status_code=403)
        with DB() as db:
            existing = db.get(Note, (moment_id, sess.email))
            if text.strip():
                if existing:
                    existing.text, existing.created_at = text.strip()[:1000], now()
                else:
                    db.add(Note(moment_id=moment_id, email=sess.email, text=text.strip()[:1000]))
            elif existing:
                db.delete(existing)
            db.commit()
        return back(f"/s/{story_id}#m-{moment_id}")

    return app
