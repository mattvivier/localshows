"""One-time Spotify login: opens the browser, catches the redirect, saves the refresh token."""

import http.server
import secrets as random_tokens
import urllib.parse
import webbrowser
from datetime import date
from pathlib import Path

import requests

from localshows import state
from localshows.spotify import ACCOUNTS
from localshows.spotify_user import SCOPES

REDIRECT = "http://127.0.0.1:8888/callback"


def _catch_code(expected_state: str) -> str:
    caught: dict[str, str] = {}

    class Handler(http.server.BaseHTTPRequestHandler):
        def do_GET(self):  # noqa: N802 (the standard library's name)
            query = urllib.parse.parse_qs(urllib.parse.urlsplit(self.path).query)
            if query.get("state", [""])[0] == expected_state:
                caught["code"] = query.get("code", [""])[0]
                caught["error"] = query.get("error", [""])[0]
            self.send_response(200)
            self.send_header("Content-Type", "text/plain; charset=utf-8")
            self.end_headers()
            self.wfile.write(b"LocalShows: done. You can close this tab.")

        def log_message(self, *args):
            pass

    with http.server.HTTPServer(("127.0.0.1", 8888), Handler) as server:
        while "code" not in caught and "error" not in caught:
            server.handle_request()
    if caught.get("error") or not caught.get("code"):
        raise SystemExit(f"Spotify login refused: {caught.get('error') or 'no code'}")
    return caught["code"]


def save_env(path: Path, key: str, value: str) -> None:
    lines = path.read_text(encoding="utf-8").splitlines() if path.exists() else []
    lines = [line for line in lines if not line.startswith(f"{key}=")] + [f"{key}={value}"]
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def login(root: Path, client_id: str, client_secret: str) -> None:
    expected_state = random_tokens.token_urlsafe(16)
    url = "https://accounts.spotify.com/authorize?" + urllib.parse.urlencode(
        {
            "client_id": client_id,
            "response_type": "code",
            "redirect_uri": REDIRECT,
            "scope": SCOPES,
            "state": expected_state,
        }
    )
    print(f"Opening Spotify in your browser. If it doesn't open, visit:\n{url}")
    webbrowser.open(url)
    code = _catch_code(expected_state)
    response = requests.post(
        ACCOUNTS,
        data={"grant_type": "authorization_code", "code": code, "redirect_uri": REDIRECT},
        auth=(client_id, client_secret),
        timeout=30,
    )
    if response.status_code != 200:
        raise SystemExit(f"Spotify token exchange failed: HTTP {response.status_code}")
    save_env(root / ".env", "SPOTIFY_REFRESH_TOKEN", response.json()["refresh_token"])
    state.save(root / "state" / "auth.json", {"spotify_login": date.today().isoformat()})
    print("Saved SPOTIFY_REFRESH_TOKEN to .env. Next: gh secret set -f .env")
