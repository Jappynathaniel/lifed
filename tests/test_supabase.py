"""Supabase pieces: sign-in through Supabase Auth, media in a private bucket, sharing off by
default, and row level security on Postgres (that last one runs when LIFED_TEST_POSTGRES is set)."""
import json
import re

import httpx
import psycopg
import pytest

from lifed.app import create_app
from lifed.config import Settings, sqlalchemy_url
from lifed.storage import SupabaseStore

from . import pg
from .test_access import FRIEND, OWNER, STRANGER, add_moment, client, csrf, env, invite, sign_in  # noqa: F401

SUPA = "https://abc.supabase.co"


class FakeAuth:
    """Stands in for Supabase Auth: records who was sent a link, and confirms links it issued."""
    def __init__(self):
        self.sent, self.links = [], {}

    def send_link(self, email, redirect_to):
        self.sent.append((email, redirect_to))
        self.links[f"hash-{len(self.sent)}"] = email

    def verify(self, token_hash, kind):
        return self.links.pop(token_hash, None) if kind == "email" else None

    def user_email(self, access_token):  # Supabase's default link: it checked the link and handed back a token
        return self.links.get(access_token)


def supa_env(tmp_path, sharing=True):
    db = pg.fresh_database() if pg.ADMIN else f"sqlite:///{tmp_path}/t.db"
    s = Settings(database_url=db, media_dir=str(tmp_path / "media"), print_emails=False, owner_email=OWNER,
                 sharing=sharing, supabase_url=SUPA, supabase_anon_key="anon", supabase_service_key="service")
    app = create_app(s)
    app.state.supa = FakeAuth()
    app.state.store.http = httpx.Client(transport=httpx.MockTransport(
        lambda req: httpx.Response(200, json={"signedURL": "/object/sign/lifed-media/x?token=t"})))
    return app, s


def supa_sign_in(app, email):
    c = client(app)
    c.post("/login", data={"email": email})
    token_hash = [h for h, e in app.state.supa.links.items() if e == email][-1]
    page = c.get(f"/auth/confirm?token_hash={token_hash}&type=email")
    assert page.status_code == 200 and "Continue" in page.text  # opening the link alone signs nobody in
    assert c.post("/auth/confirm", data={"token_hash": token_hash, "kind": "email"}).status_code == 303
    return c


def test_supabase_sign_in_only_for_allowed_emails(tmp_path):
    app, s = supa_env(tmp_path)
    owner = supa_sign_in(app, OWNER)
    assert owner.get("/me").status_code == 200
    assert app.state.supa.sent[0] == (OWNER, "http://localhost:8000/auth/confirm")
    client(app).post("/login", data={"email": STRANGER})
    assert all(e != STRANGER for e, _ in app.state.supa.sent)  # a stranger never gets an email
    invite(owner, FRIEND)
    friend = supa_sign_in(app, FRIEND)
    assert friend.get("/").headers["location"].startswith("/s/")
    # a used or made-up link does nothing
    c = client(app)
    assert c.post("/auth/confirm", data={"token_hash": "hash-1", "kind": "email"}).status_code == 400
    assert c.post("/auth/confirm", data={"token_hash": "nope", "kind": "email"}).status_code == 400
    assert s.outbox == []  # Supabase sends sign-in emails, not the app


def test_supabase_default_link_signs_in_through_the_page(tmp_path):
    app, s = supa_env(tmp_path)
    c = client(app)
    c.post("/login", data={"email": OWNER})
    token = [h for h, e in app.state.supa.links.items() if e == OWNER][-1]
    page = c.get("/auth/confirm")  # the #access_token=... fragment stays in the browser
    assert page.status_code == 200 and 'name="access_token"' in page.text and "/static/signin.js" in page.text
    assert c.get("/static/signin.js").status_code == 200
    assert "script-src 'self'" in page.headers["content-security-policy"]
    assert client(app).post("/auth/confirm", data={"access_token": "made-up"}).status_code == 400
    assert c.post("/auth/confirm", data={"access_token": token}).status_code == 303
    assert c.get("/me").status_code == 200
    app.state.supa.links["tok-stranger"] = STRANGER  # Supabase vouches for someone the owner never invited
    assert client(app).post("/auth/confirm", data={"access_token": "tok-stranger"}).status_code == 400


def test_sharing_off_means_only_the_owner_gets_in(tmp_path):
    app, s = supa_env(tmp_path, sharing=False)
    owner = supa_sign_in(app, OWNER)
    add_moment(owner, "Just for me for now")
    settings = owner.get("/me/settings").text
    assert "Sharing is off" in settings and 'action="/me/people/invite"' not in settings
    assert invite(owner, FRIEND).status_code == 404
    assert owner.post("/me/link", data={"csrf": csrf(owner), "action": "new"}).status_code == 404
    client(app).post("/login", data={"email": FRIEND})
    assert all(e != FRIEND for e, _ in app.state.supa.sent)


def test_media_goes_to_a_private_bucket_and_is_served_by_signed_link(tmp_path):
    calls = []

    def handler(req: httpx.Request):
        calls.append((req.method, req.url.path, req.headers.get("apikey")))
        if req.url.path.startswith("/storage/v1/object/sign/"):
            return httpx.Response(200, json={"signedURL": "/object/sign/lifed-media/x.jpg?token=t"})
        return httpx.Response(200, json={})

    app, s = supa_env(tmp_path)
    app.state.store.http = httpx.Client(transport=httpx.MockTransport(handler))
    owner = supa_sign_in(app, OWNER)
    add_moment(owner, "Sunrise")
    up = [c for c in calls if c[0] == "POST" and c[1].startswith("/storage/v1/object/lifed-media/")]
    assert len(up) == 1 and up[0][2] == "service"
    assert not list((tmp_path / "media").glob("*.jpg"))  # nothing left on the server's disk
    html = owner.get("/me").text
    pid = re.search(r'<img src="/ph/([^"]+)"', html).group(1)
    r = owner.get(f"/ph/{pid}")
    assert r.status_code == 302 and r.headers["location"] == f"{SUPA}/storage/v1/object/sign/lifed-media/x.jpg?token=t"
    assert client(app).get(f"/ph/{pid}").status_code == 404  # no session, no signed link
    assert SUPA in owner.get("/me").headers["content-security-policy"]
    mid = re.search(r'id="m-([^"]+)"', html).group(1)
    owner.post(f"/me/moments/{mid}/delete", data={"csrf": csrf(owner)})
    assert any(c[0] == "DELETE" for c in calls)


def test_new_style_secret_keys_go_only_in_the_apikey_header():
    seen = {}

    def handler(req):
        seen.update(req.headers)
        return httpx.Response(200, json={})

    st = SupabaseStore(SUPA, "sb_secret_x", "b", None, httpx.Client(transport=httpx.MockTransport(handler)))
    st.delete("a.jpg")
    assert seen["apikey"] == "sb_secret_x" and "authorization" not in seen


def test_database_url_from_supabase_is_used_as_is():
    assert sqlalchemy_url("postgresql://u:p@h:5432/postgres") == "postgresql+psycopg://u:p@h:5432/postgres"
    assert sqlalchemy_url("sqlite:///x.db") == "sqlite:///x.db"


@pytest.mark.skipif(not pg.ADMIN, reason="set LIFED_TEST_POSTGRES to check row level security on Postgres")
def test_row_level_security_matches_the_app_rules(env):  # noqa: F811
    app, s = env
    owner = sign_in(app, s, OWNER)
    add_moment(owner, "Shared sunrise")
    add_moment(owner, "Secret draft", visibility="me")
    invite(owner, FRIEND)
    with psycopg.connect(s.database_url, autocommit=True) as c:
        def as_user(email, sql):
            with c.transaction():
                c.execute("set local role authenticated")
                c.execute("select set_config('request.jwt.claims', %s, true)", (json.dumps({"email": email}),))
                cur = c.execute(sql)
                return cur.fetchall() if cur.description else None

        def as_anon(sql):
            with c.transaction():
                c.execute("set local role anon")
                return c.execute(sql).fetchall()

        assert sorted(r[0] for r in as_user(OWNER, "select caption from moments")) == ["Secret draft", "Shared sunrise"]
        assert [r[0] for r in as_user(FRIEND, "select caption from moments")] == ["Shared sunrise"]
        assert as_user(STRANGER, "select caption from moments") == []
        assert as_user(STRANGER, "select id from stories") == []
        assert len(as_user(FRIEND, "select id from photos")) == 1
        for table in ("stories", "moments", "photos", "grants", "notes"):
            with pytest.raises(psycopg.errors.InsufficientPrivilege):
                as_anon(f"select * from {table}")
        for table in ("sessions", "login_tokens", "feeds", "imported"):
            with pytest.raises(psycopg.errors.InsufficientPrivilege):
                as_user(OWNER, f"select * from {table}")
        sid = as_user(OWNER, "select id from stories")[0][0]
        with pytest.raises(psycopg.errors.InsufficientPrivilege):  # row level security refuses the insert
            as_user(FRIEND, f"insert into moments (id, story_id, chapter, caption, shared, created_at) "
                            f"values ('x', '{sid}', '', 'not mine', true, now())")
        shared_id = as_user(FRIEND, "select id from moments")[0][0]
        as_user(FRIEND, f"insert into notes values ('{shared_id}', '{FRIEND}', 'Lovely', now())")
        assert as_user(OWNER, "select text from notes") == [("Lovely",)]
        with pytest.raises(psycopg.errors.InsufficientPrivilege):
            as_user(FRIEND, f"insert into notes values ('{shared_id}', '{STRANGER}', 'pretend', now())")
        assert c.execute("select public from storage.buckets where id = 'lifed-media'").fetchone() == (False,)
