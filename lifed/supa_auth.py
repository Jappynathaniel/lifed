"""Sign-in through Supabase Auth (magic links).

The app still decides who may sign in: it asks Supabase to email a link only to the owner and,
when sharing is on, to people the owner invited. Supabase sends the email and later confirms the
link; the app then starts its own session. Two kinds of link come back to /auth/confirm:
- a custom email template's ?token_hash=... link, which does nothing until the person presses Continue;
- Supabase's default link (free plans can't edit templates), which Supabase checks itself and then sends
  to /auth/confirm#access_token=...; a small script copies that token into the Continue form, and the
  app asks Supabase whose token it is.
"""
from __future__ import annotations

import httpx

from lifed.storage import key_headers

TYPES = {"email", "magiclink", "signup"}


class SupabaseAuth:
    def __init__(self, url: str, anon_key: str, client: httpx.Client | None = None):
        self.base = url.rstrip("/") + "/auth/v1"
        self.http = client or httpx.Client(timeout=20)
        self.headers = key_headers(anon_key)

    def send_link(self, email: str, redirect_to: str) -> None:
        # create_user: the app has already checked this email is allowed, so a first sign-in may create the user.
        r = self.http.post(f"{self.base}/otp", params={"redirect_to": redirect_to},
                           json={"email": email, "create_user": True}, headers=self.headers)
        r.raise_for_status()

    def verify(self, token_hash: str, kind: str) -> str | None:
        """Returns the confirmed email, or None if the link is wrong, used or expired."""
        if kind not in TYPES or not token_hash:
            return None
        r = self.http.post(f"{self.base}/verify", json={"type": kind, "token_hash": token_hash}, headers=self.headers)
        if r.status_code != 200:
            return None
        user = r.json().get("user") or {}
        return user.get("email")

    def user_email(self, access_token: str) -> str | None:
        """Returns the email behind a session token from Supabase's default link, or None."""
        if not access_token:
            return None
        r = self.http.get(f"{self.base}/user", headers={**self.headers, "Authorization": f"Bearer {access_token}"})
        if r.status_code != 200:
            return None
        return r.json().get("email")
