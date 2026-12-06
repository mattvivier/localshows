"""Spotify on the user's behalf, for their playlists. Needs the refresh token from `login`."""

import time

from localshows.api import Api, ApiError
from localshows.spotify import ACCOUNTS, API

SCOPES = "playlist-modify-public playlist-modify-private playlist-read-private"
CHUNK = 100  # the most items one request can add


class SpotifyUser:
    def __init__(self, client_id: str, client_secret: str, refresh_token: str, session=None):
        self._api = Api(session, spacing=0.2)
        self._auth = (client_id, client_secret)
        self._refresh = refresh_token
        self._token, self._expires = "", 0.0
        # Spotify may hand back a new refresh token; if so, the old one stops working later.
        self.rotated_refresh_token = ""

    def _authorize(self) -> None:
        response = self._api.request(
            "POST",
            ACCOUNTS,
            data={"grant_type": "refresh_token", "refresh_token": self._refresh},
            auth=self._auth,
        )
        if response.status_code != 200:
            raise ApiError(f"Spotify login refresh failed: HTTP {response.status_code}")
        data = response.json()
        self._token = data["access_token"]
        self._expires = time.monotonic() + data.get("expires_in", 3600) - 60
        if data.get("refresh_token") and data["refresh_token"] != self._refresh:
            self.rotated_refresh_token = self._refresh = data["refresh_token"]

    def call(self, method: str, path: str, ok=(200, 201), **kwargs):
        for _ in range(2):
            if time.monotonic() >= self._expires:
                self._authorize()
            response = self._api.request(
                method, f"{API}{path}", headers={"Authorization": f"Bearer {self._token}"}, **kwargs
            )
            if response.status_code == 401:
                self._expires = 0.0
                continue
            if response.status_code == 404:
                return None
            if response.status_code not in ok:
                raise ApiError(f"Spotify {method} {path}: HTTP {response.status_code}")
            return response.json() if response.content else {}
        raise ApiError(f"Spotify {method} {path}: not authorized")

    def create_playlist(self, name: str, description: str) -> str:
        data = self.call(
            "POST", "/me/playlists", json={"name": name, "description": description, "public": True}
        )
        return data["id"]

    def playlist_exists(self, playlist_id: str) -> bool:
        return self.call("GET", f"/playlists/{playlist_id}", params={"fields": "id"}) is not None

    def set_details(self, playlist_id: str, name: str, description: str) -> None:
        self.call(
            "PUT",
            f"/playlists/{playlist_id}",
            json={"name": name, "description": description, "public": True},
        )

    def replace_tracks(self, playlist_id: str, track_ids: list[str]) -> None:
        uris = [f"spotify:track:{track_id}" for track_id in track_ids]
        self.call("PUT", f"/playlists/{playlist_id}/items", json={"uris": uris[:CHUNK]})
        for start in range(CHUNK, len(uris), CHUNK):
            self.call(
                "POST",
                f"/playlists/{playlist_id}/items",
                json={"uris": uris[start : start + CHUNK]},
            )
