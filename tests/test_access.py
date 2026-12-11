"""Access rules for private stories. Run: python -m pytest -q"""
import io
import re
import shutil
import subprocess
from datetime import timedelta

import pytest
from fastapi.testclient import TestClient
from PIL import Image

from lifed.app import create_app
from lifed.config import Settings

from . import pg

OWNER = "owner@example.com"
FRIEND = "friend@example.com"
STRANGER = "stranger@example.com"


@pytest.fixture
def env(tmp_path):
    # SQLite by default; set LIFED_TEST_POSTGRES to run every test on Postgres with the Supabase migration applied.
    db = pg.fresh_database() if pg.ADMIN else f"sqlite:///{tmp_path}/t.db"
    s = Settings(database_url=db, media_dir=str(tmp_path / "media"), print_emails=False, owner_email=OWNER)
    return create_app(s), s


def client(app):
    return TestClient(app, follow_redirects=False)


def last_link(s, to):
    mails = [m for m in s.outbox if m["to"] == to and "/auth/" in m["body"]]
    assert mails, f"no sign-in link sent to {to}"
    return re.search(r"/auth/(\S+)", mails[-1]["body"]).group(1)


def sign_in(app, s, email):
    c = client(app)
    c.post("/login", data={"email": email})
    assert c.post(f"/auth/{last_link(s, email)}").status_code == 303
    return c


def csrf(c):
    # owner lands on /me; an invited guest is sent on to the story page
    m = re.search(r'name="csrf" value="([^"]+)"', c.get("/me", follow_redirects=True).text)
    return (m or re.search(r'name="csrf" value="([^"]+)"', c.get("/me/settings").text)).group(1)


def jpeg_with_gps(color="red"):
    img = Image.new("RGB", (8, 8), color)
    exif = Image.Exif()
    exif[0x8825] = {2: (13.0, 4.0, 5.0)}  # GPSInfo
    exif[0x010F] = "PhoneMaker"           # Make
    buf = io.BytesIO()
    img.save(buf, format="JPEG", exif=exif.tobytes())
    return buf.getvalue()


def add_moment(c, caption="Sunrise from the terrace", photos=1, visibility="shared", chapter="Mornings"):
    files = [("photos", (f"p{i}.jpg", jpeg_with_gps(), "image/jpeg")) for i in range(photos)]
    r = c.post("/me/moments", data={"csrf": csrf(c), "caption": caption, "chapter": chapter,
                                    "visibility": visibility}, files=files or None)
    assert r.status_code == 303, r.text


def ids(c, path="/me"):
    html = c.get(path).text
    return re.findall(r'id="m-([^"]+)"', html), re.findall(r'<img src="[^"]*/([^/"]+)"', html)


def invite(c, emails):
    return c.post("/me/people/invite", data={"csrf": csrf(c), "emails": emails})


def guest_story_url(app, s, email):
    c = sign_in(app, s, email)
    loc = c.get("/").headers.get("location", "")
    return c, [loc] if loc.startswith("/s/") else []


def outsider(app, s, owner):
    """Someone with a live session but no access: invited, signed in, then removed."""
    invite(owner, STRANGER)
    c = sign_in(app, s, STRANGER)
    tok = csrf(c)
    owner.post("/me/people/remove", data={"csrf": csrf(owner), "email": STRANGER})
    return c, tok


# ------------------------------------------------------------------ setup helper
@pytest.fixture
def shared_story(env):
    """Owner with one shared moment (with photo) and one just-me moment; FRIEND invited."""
    app, s = env
    owner = sign_in(app, s, OWNER)
    add_moment(owner, "Shared sunrise")
    add_moment(owner, "Secret draft", visibility="me")
    invite(owner, FRIEND)
    friend, links = guest_story_url(app, s, FRIEND)
    assert len(links) == 1
    return app, s, owner, friend, links[0]


# ------------------------------------------------------------------ tests
def test_only_the_owner_posts_and_strangers_never_get_a_link(env, tmp_path):
    app, s = env
    owner = sign_in(app, s, OWNER)
    add_moment(owner, "Owner's moment")
    client(app).post("/login", data={"email": STRANGER})
    assert not [m for m in s.outbox if m["to"] == STRANGER]  # no email at all for people not on the list
    invite(owner, FRIEND)
    friend, links = guest_story_url(app, s, FRIEND)
    assert friend.get("/me").headers["location"] == links[0]  # guests have no story of their own
    files = [("photos", ("p.jpg", jpeg_with_gps(), "image/jpeg"))]
    r = friend.post("/me/moments", data={"csrf": csrf(friend), "caption": "x", "visibility": "shared"}, files=files)
    assert r.status_code == 404
    with pytest.raises(ValueError):
        create_app(Settings(database_url=f"sqlite:///{tmp_path}/x.db", media_dir=str(tmp_path / "m2"),
                            print_emails=False))


def test_invited_friend_sees_shared_moments_only(shared_story):
    app, s, owner, friend, url = shared_story
    page = friend.get(url)
    assert page.status_code == 200
    assert "Shared sunrise" in page.text and "Secret draft" not in page.text
    photo = re.search(r'<img src="([^"]+)"', page.text).group(1)
    r = friend.get(photo)
    assert r.status_code == 200 and r.headers["content-type"] == "image/jpeg"


def test_just_me_moment_and_its_photos_stay_hidden(env):
    app, s = env
    owner = sign_in(app, s, OWNER)
    add_moment(owner, "Secret draft", visibility="me")
    invite(owner, FRIEND)
    friend, links = guest_story_url(app, s, FRIEND)
    _, owner_photos = ids(owner)
    sid = links[0].split("/s/")[1]
    assert friend.get(f"/s/{sid}/ph/{owner_photos[0]}").status_code == 404


def test_signed_out_and_strangers_get_identical_404(shared_story):
    app, s, owner, friend, url = shared_story
    photo = re.search(r'<img src="([^"]+)"', friend.get(url).text).group(1)
    anon = client(app)
    stranger, _ = outsider(app, s, owner)
    missing = anon.get("/s/does-not-exist")
    for c in (anon, stranger):
        r = c.get(url)
        assert r.status_code == 404 and r.text == missing.text and "Shared sunrise" not in r.text
        assert c.get(photo).status_code == 404
    # the owner-only photo route never serves someone else's photo
    pid = photo.rsplit("/", 1)[1]
    assert stranger.get(f"/ph/{pid}").status_code == 404


def test_remove_takes_effect_immediately(shared_story):
    app, s, owner, friend, url = shared_story
    owner.post("/me/people/remove", data={"csrf": csrf(owner), "email": FRIEND})
    assert friend.get(url).status_code == 404
    assert "Shared sunrise" not in friend.get("/shared").text


def test_secret_link_works_rotates_and_turns_off(env):
    app, s = env
    owner = sign_in(app, s, OWNER)
    add_moment(owner, "Shared sunrise")
    add_moment(owner, "Secret draft", visibility="me")
    owner.post("/me/link", data={"csrf": csrf(owner), "action": "new"})
    link1 = re.search(r"/v/([\w-]+)", owner.get("/me/settings").text).group(0)
    anon = client(app)
    page = anon.get(link1)
    assert page.status_code == 200 and "Shared sunrise" in page.text and "Secret draft" not in page.text
    photo = re.search(r'<img src="([^"]+)"', page.text).group(1)
    assert anon.get(photo).status_code == 200
    assert "Leave" not in page.text  # link visitors can't leave notes
    owner.post("/me/link", data={"csrf": csrf(owner), "action": "new"})
    assert anon.get(link1).status_code == 404 and anon.get(photo).status_code == 404
    link2 = re.search(r"/v/([\w-]+)", owner.get("/me/settings").text).group(0)
    assert anon.get(link2).status_code == 200
    owner.post("/me/link", data={"csrf": csrf(owner), "action": "off"})
    assert anon.get(link2).status_code == 404


def test_notes_are_private_to_owner_and_uncounted(shared_story):
    app, s, owner, friend, url = shared_story
    page = friend.get(url).text
    mid = re.search(r'id="m-([^"]+)"', page).group(1)
    token = re.search(r'name="csrf" value="([^"]+)"', page).group(1)
    r = friend.post(f"{url}/m/{mid}/note", data={"csrf": token, "text": "Made my day"})
    assert r.status_code == 303
    assert "Made my day" in owner.get("/me").text
    # a second invited person can't see the first person's note
    owner_c = csrf(owner)
    owner.post("/me/people/invite", data={"csrf": owner_c, "emails": STRANGER})
    other, links = guest_story_url(app, s, STRANGER)
    assert "Made my day" not in other.get(links[0]).text
    # no counts anywhere
    assert not re.search(r"\b\d+ (notes?|likes?|views?|followers?)\b", friend.get(url).text, re.I)


def test_link_visitors_and_strangers_cannot_leave_notes(shared_story):
    app, s, owner, friend, url = shared_story
    mid = re.search(r'id="m-([^"]+)"', friend.get(url).text).group(1)
    stranger, tok = outsider(app, s, owner)
    assert stranger.post(f"{url}/m/{mid}/note", data={"csrf": tok, "text": "hi"}).status_code == 404
    assert client(app).post(f"{url}/m/{mid}/note", data={"text": "hi"}).status_code == 404


def test_guests_cannot_change_the_story(shared_story):
    app, s, owner, friend, url = shared_story
    mid = re.search(r'id="m-([^"]+)"', friend.get(url).text).group(1)
    tok = csrf(friend)  # friend's own session token
    assert friend.post(f"/me/moments/{mid}/delete", data={"csrf": tok}).status_code == 404
    assert friend.post(f"/me/moments/{mid}/visibility", data={"csrf": tok}).status_code == 404
    assert "Shared sunrise" in owner.get("/me").text


def test_owner_forms_need_csrf_token(env):
    app, s = env
    owner = sign_in(app, s, OWNER)
    assert owner.post("/me/people/invite", data={"csrf": "wrong", "emails": FRIEND}).status_code == 403
    assert owner.post("/me/moments", data={"caption": "x"}).status_code == 403


def test_login_answer_is_the_same_for_every_email(env):
    app, s = env
    c = client(app)
    a = c.post("/login", data={"email": STRANGER})
    b = c.post("/login", data={"email": "not-an-email"})
    o = c.post("/login", data={"email": OWNER})
    assert a.status_code == b.status_code == o.status_code == 200 and a.text == b.text == o.text


def test_sign_in_link_single_use_and_get_does_not_consume(env, monkeypatch):
    app, s = env
    c = client(app)
    c.post("/login", data={"email": OWNER})
    token = last_link(s, OWNER)
    assert c.get(f"/auth/{token}").status_code == 200 and "lifed_session" not in c.cookies
    assert c.post(f"/auth/{token}").status_code == 303
    assert client(app).post(f"/auth/{token}").status_code == 400
    import lifed.app as m
    c.post("/login", data={"email": OWNER})
    t2 = last_link(s, OWNER)
    later = m.now() + m.LOGIN_TTL + timedelta(seconds=1)
    monkeypatch.setattr(m, "now", lambda: later)
    assert client(app).post(f"/auth/{t2}").status_code == 400


def test_invite_email_leaks_nothing_about_the_story(env):
    app, s = env
    owner = sign_in(app, s, OWNER)
    owner.post("/me/story", data={"csrf": csrf(owner), "title": "Very private title", "byline": "N", "intro": ""})
    invite(owner, FRIEND)
    mail = [m for m in s.outbox if m["to"] == FRIEND][-1]
    assert "Very private title" not in mail["subject"] + mail["body"] and "/s/" not in mail["body"]


def test_no_search_no_usernames_no_indexing(env):
    app, s = env
    c = client(app)
    assert c.get("/robots.txt").text.strip().endswith("Disallow: /")
    for path in ["/", "/s/nope", "/robots.txt"]:
        r = c.get(path)
        assert "noindex" in r.headers["x-robots-tag"] and r.headers["referrer-policy"] == "no-referrer"
    for path in ["/search", "/search?q=owner", "/users", "/u/owner", "/@owner", "/owner", "/followers",
                 "/explore", "/docs", "/openapi.json", "/feed.xml", "/chat", "/messages"]:
        assert c.get(path).status_code == 404, path


def test_photos_lose_location_and_device_data(env):
    app, s = env
    owner = sign_in(app, s, OWNER)
    add_moment(owner, photos=2)
    _, photos = ids(owner)
    assert len(photos) == 2
    for pid in photos:
        exif = Image.open(io.BytesIO(owner.get(f"/ph/{pid}").content)).getexif()
        assert 0x8825 not in exif and 0x010F not in exif


def test_delete_moment_removes_files(env, tmp_path):
    app, s = env
    owner = sign_in(app, s, OWNER)
    add_moment(owner)
    (mid,), (pid,) = ids(owner)
    owner.post(f"/me/moments/{mid}/delete", data={"csrf": csrf(owner)})
    assert owner.get(f"/ph/{pid}").status_code == 404
    assert not list((tmp_path / "media").iterdir())


def test_story_reads_in_order_with_chapters(env):
    app, s = env
    owner = sign_in(app, s, OWNER)
    add_moment(owner, "first", photos=0, chapter="One")
    add_moment(owner, "second", photos=0, chapter="One")
    add_moment(owner, "third", photos=0, chapter="Two")
    html = owner.get("/me").text
    assert html.index("first") < html.index("second") < html.index("third")
    assert html.index(">One<") < html.index(">Two<")


# ------------------------------------------------------------------ activity feeds
LETTERBOXD_RSS = b"""<?xml version="1.0"?><rss version="2.0"><channel><title>Letterboxd</title>
<item><title>Past Lives, 2023 - \xe2\x98\x85\xe2\x98\x85\xe2\x98\x85\xe2\x98\x85\xc2\xbd</title><link>https://letterboxd.com/me/film/past-lives/</link>
<guid isPermaLink="false">letterboxd-review-1</guid><pubDate>Sat, 5 Dec 2026 20:10:00 +0530</pubDate>
<description><![CDATA[<p><img src="https://example.com/poster.jpg"/></p><p>Quietly devastating.</p>]]></description></item>
<item><title>Perfect Days, 2023</title><link>https://letterboxd.com/me/film/perfect-days/</link>
<guid isPermaLink="false">letterboxd-watch-2</guid><pubDate>Sun, 6 Dec 2026 10:00:00 +0530</pubDate></item>
</channel></rss>"""


def connect_feed(app, owner, url="https://letterboxd.com/me/rss/"):
    app.state.fetch_feed = lambda u: LETTERBOXD_RSS
    assert owner.post("/me/feeds", data={"csrf": csrf(owner), "url": url}).status_code == 303
    fid = re.search(r"/me/feeds/([^/]+)/pull", owner.get("/me/settings").text).group(1)
    return fid


def test_feed_import_arrives_as_just_me_and_dedupes(env):
    app, s = env
    owner = sign_in(app, s, OWNER)
    fid = connect_feed(app, owner)
    owner.post(f"/me/feeds/{fid}/pull", data={"csrf": csrf(owner)})
    owner.post(f"/me/feeds/{fid}/pull", data={"csrf": csrf(owner)})
    html = owner.get("/me").text
    assert html.count("Past Lives") == 1 and "Quietly devastating" in html and "via Letterboxd" in html
    assert html.count("Only you</span>") == 2
    invite(owner, FRIEND)
    friend, links = guest_story_url(app, s, FRIEND)
    assert "Past Lives" not in friend.get(links[0]).text  # nothing shared until the owner chooses


def test_feed_only_accepts_allowed_https_hosts(env):
    app, s = env
    owner = sign_in(app, s, OWNER)
    for bad in ["http://letterboxd.com/me/rss/", "https://evil.example/rss", "https://169.254.169.254/latest",
                "https://letterboxd.com.evil.example/rss", "https://user@letterboxd.com/rss/",
                "https://letterboxd.com:8443/rss/", "file:///etc/passwd"]:
        assert owner.post("/me/feeds", data={"csrf": csrf(owner), "url": bad}).status_code == 400, bad


def test_other_people_cannot_pull_or_remove_your_feed(env):
    app, s = env
    owner = sign_in(app, s, OWNER)
    fid = connect_feed(app, owner)
    stranger, tok = outsider(app, s, owner)
    assert stranger.post(f"/me/feeds/{fid}/pull", data={"csrf": tok}).status_code == 404
    assert stranger.post(f"/me/feeds/{fid}/remove", data={"csrf": tok}).status_code == 404


# ------------------------------------------------------------------ your year
def test_your_year_follows_the_same_access_rules(shared_story):
    app, s, owner, friend, url = shared_story
    year = __import__("datetime").datetime.now().year
    mine = owner.get(f"/me/year/{year}")
    assert mine.status_code == 200 and "Secret draft" in mine.text  # owner sees everything
    theirs = friend.get(f"{url}/year/{year}")
    assert theirs.status_code == 200 and "Shared sunrise" in theirs.text and "Secret draft" not in theirs.text
    stranger, _ = outsider(app, s, owner)
    assert stranger.get(f"{url}/year/{year}").status_code == 404
    assert client(app).get(f"{url}/year/{year}").status_code == 404
    assert friend.get(f"{url}/year/1999").status_code == 404
    assert not re.search(r"\b(likes?|views?|followers?)\b", theirs.text, re.I)


# ------------------------------------------------------------------ videos

needs_ffmpeg = pytest.mark.skipif(not shutil.which("ffmpeg"), reason="ffmpeg not installed")
SECRETS = [b"13.0827", b"PhoneMaker", b"Secret beach"]


def phone_video(tmp_path, name="clip.mov"):
    """A 1-second MOV carrying the kind of metadata phones add: GPS location, device, title."""
    out = tmp_path / name
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "testsrc=duration=1:size=64x64:rate=10",
                    "-f", "lavfi", "-i", "sine=duration=1", "-c:v", "libx264", "-c:a", "aac",
                    "-metadata", "location=+13.0827+080.2707/", "-metadata", "make=PhoneMaker",
                    "-metadata", "title=Secret beach", str(out)], check=True)
    data = out.read_bytes()
    assert all(s in data for s in SECRETS)
    return data


def post_media(c, items, visibility="shared", caption="Beach day"):
    files = [("photos", (n, d, t)) for n, d, t in items]
    return c.post("/me/moments", data={"csrf": csrf(c), "caption": caption, "chapter": "Trips",
                                       "visibility": visibility}, files=files)


@needs_ffmpeg
def test_videos_play_for_invited_people_with_location_stripped(env, tmp_path):
    app, s = env
    owner = sign_in(app, s, OWNER)
    clip = phone_video(tmp_path)
    assert post_media(owner, [("clip.mov", clip, "video/quicktime"), ("p.jpg", jpeg_with_gps(), "image/jpeg")]).status_code == 303
    invite(owner, FRIEND)
    friend, links = guest_story_url(app, s, FRIEND)
    html = friend.get(links[0]).text
    src = re.search(r'<video src="([^"]+)"', html).group(1)
    r = friend.get(src)
    assert r.status_code == 200 and r.headers["content-type"] == "video/mp4"
    assert not any(x in r.content for x in SECRETS)  # no location, device or title left in the file
    part = friend.get(src, headers={"Range": "bytes=0-99"})  # seeking needs byte ranges
    assert part.status_code == 206 and len(part.content) == 100
    assert client(app).get(src).status_code == 404  # signed out: nothing
    removed, _ = outsider(app, s, owner)
    assert removed.get(src).status_code == 404


@needs_ffmpeg
def test_just_me_video_stays_hidden(env, tmp_path):
    app, s = env
    owner = sign_in(app, s, OWNER)
    post_media(owner, [("clip.mov", phone_video(tmp_path), "video/quicktime")], visibility="me", caption="Secret clip")
    vid = re.search(r'<video src="/ph/([^"]+)"', owner.get("/me").text).group(1)
    invite(owner, FRIEND)
    friend, links = guest_story_url(app, s, FRIEND)
    assert "Secret clip" not in friend.get(links[0]).text
    assert friend.get(f"{links[0]}/ph/{vid}").status_code == 404


@needs_ffmpeg
def test_bad_or_too_many_videos_are_refused_and_leave_nothing(env, tmp_path):
    app, s = env
    owner = sign_in(app, s, OWNER)
    media = tmp_path / "media"
    before = set(media.iterdir())
    fake = b"\x00\x00\x00\x18ftypisom" + b"not a real video" * 50
    assert post_media(owner, [("x.mp4", fake, "video/mp4")]).status_code == 400
    clip = phone_video(tmp_path)
    three = [(f"c{i}.mov", clip, "video/quicktime") for i in range(3)]
    assert post_media(owner, three).status_code == 400
    assert set(media.iterdir()) == before  # no half-saved files
    assert "Beach day" not in owner.get("/me").text


# ------------------------------------------------------------------ songs
TRACK = "4cOdK2wGLETKBW3PvgPWqT"


@pytest.fixture
def with_songs(env):
    app, s = env
    calls = []

    def fake_lookup(tid):
        calls.append(tid)
        buf = io.BytesIO()
        Image.new("RGB", (30, 30), "orange").save(buf, format="JPEG")
        return "Golden Hour", buf.getvalue()

    app.state.song_lookup = fake_lookup
    return app, s, calls


def post_song(c, url, visibility="shared", caption="Sunday drive"):
    return c.post("/me/moments", data={"csrf": csrf(c), "caption": caption, "visibility": visibility,
                                       "song_url": url})


def test_song_shows_as_cover_and_link_without_loading_spotify(with_songs):
    app, s, calls = with_songs
    owner = sign_in(app, s, OWNER)
    assert post_song(owner, f"https://open.spotify.com/intl-en/track/{TRACK}?si=abc123").status_code == 303
    assert calls == [TRACK]
    invite(owner, FRIEND)
    friend, links = guest_story_url(app, s, FRIEND)
    r = friend.get(links[0])
    assert "Golden Hour" in r.text and f'href="https://open.spotify.com/track/{TRACK}"' in r.text
    assert "<iframe" not in r.text and "frame-src" not in r.headers["content-security-policy"]
    cover = re.search(r'class="song"[^>]*>\s*<img src="([^"]+)"', r.text).group(1)
    assert friend.get(cover).status_code == 200
    assert client(app).get(cover).status_code == 404
    assert "Golden Hour" in friend.get(f"{links[0]}/year/{__import__('datetime').datetime.now().year}").text


def test_inline_player_only_when_owner_turns_it_on(with_songs):
    app, s, _ = with_songs
    owner = sign_in(app, s, OWNER)
    post_song(owner, f"https://open.spotify.com/track/{TRACK}")
    owner.post("/me/story", data={"csrf": csrf(owner), "title": "T", "byline": "N", "intro": "", "songs_inline": "on"})
    invite(owner, FRIEND)
    friend, links = guest_story_url(app, s, FRIEND)
    r = friend.get(links[0])
    assert f'src="https://open.spotify.com/embed/track/{TRACK}"' in r.text
    assert "frame-src https://open.spotify.com" in r.headers["content-security-policy"]
    assert "frame-src" not in friend.get("/robots.txt").headers["content-security-policy"]


def test_only_real_spotify_song_links_are_accepted(with_songs):
    app, s, calls = with_songs
    owner = sign_in(app, s, OWNER)
    for bad in [f"http://open.spotify.com/track/{TRACK}", f"https://open.spotify.com.evil.example/track/{TRACK}",
                f"https://evil.example/track/{TRACK}", f"https://open.spotify.com/album/{TRACK}",
                f"https://user@open.spotify.com/track/{TRACK}", "https://open.spotify.com/track/short",
                "javascript:alert(1)"]:
        assert post_song(owner, bad).status_code == 400, bad
    assert calls == []


def test_song_still_saves_when_spotify_does_not_answer(env):
    app, s = env
    app.state.song_lookup = lambda tid: (None, None)
    owner = sign_in(app, s, OWNER)
    assert post_song(owner, f"https://open.spotify.com/track/{TRACK}", caption="").status_code == 303
    html = owner.get("/me").text
    assert "A song on Spotify" in html and 'class="disc"' in html


def test_pages_use_the_stylesheet_and_allow_no_inline_style(env):
    app, s = env
    c = client(app)
    page = c.get("/")
    csp = page.headers["content-security-policy"]
    assert "unsafe-inline" not in csp and "style-src 'self'" in csp
    assert 'href="/static/lifed.css"' in page.text and "style=" not in page.text
    css = c.get("/static/lifed.css")
    assert css.status_code == 200 and "--ink" in css.text
    owner = sign_in(app, s, OWNER)
    add_moment(owner)
    for path in ("/me", "/me/new", "/me/settings"):
        assert "style=" not in owner.get(path).text


def test_new_and_settings_pages_are_the_owners_alone(env):
    app, s = env
    owner = sign_in(app, s, OWNER)
    assert 'action="/me/moments"' in owner.get("/me/new").text
    settings = owner.get("/me/settings").text
    assert 'action="/me/people/invite"' in settings and 'action="/me/feeds"' in settings
    home = owner.get("/me").text
    assert 'href="/me/new"' in home and 'action="/me/people/invite"' not in home
    stranger, _ = outsider(app, s, owner)
    for path in ("/me/new", "/me/settings"):
        assert stranger.get(path).status_code == 404
        assert client(app).get(path).status_code == 404
