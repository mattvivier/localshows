from datetime import date

import pytest

from localshows import listings, pipeline, state
from localshows.alerts import Alerts
from localshows.config import Venue
from localshows.fuzzy import Candidate
from localshows.models import Listing
from localshows.readers import READERS
from localshows.spotify import Catalog
from localshows.web import ReadError

TODAY = date(2026, 12, 6)
VENUE = Venue("hall", "The Hall", "Kingston", "fake", "https://example.com")


class FakeSpotify:
    def __init__(self):
        self.searches = 0

    def search_artists(self, name, page=0):
        self.searches += 1
        return [Candidate(f"id-{name}", name)] if page == 0 else []

    def catalog(self, artist_id):
        return Catalog()

    def artist_name(self, artist_id):
        return artist_id[3:]

    def artist_tracks(self, artist_id, name):
        return [
            {"id": f"{artist_id}-{n}", "name": f"Song {n}", "artists": [{"id": artist_id}]}
            for n in range(3)
        ]

    def releases(self, artist_id):
        return []

    def release_tracks(self, release_id):
        return []


class FakeUser:
    rotated_refresh_token = ""

    def __init__(self):
        self.playlists, self.created = {}, 0

    def playlist_exists(self, playlist_id):
        return playlist_id in self.playlists

    def create_playlist(self, name, description):
        self.created += 1
        self.playlists[f"pl{self.created}"] = []
        return f"pl{self.created}"

    def replace_tracks(self, playlist_id, track_ids):
        self.playlists[playlist_id] = list(track_ids)


@pytest.fixture
def repo(tmp_path, monkeypatch):
    monkeypatch.setattr(listings, "RETRY_AFTER", 0)
    (tmp_path / "config").mkdir()
    lineup = {"now": ["Big Band Theory w/ Small Fry"]}

    def reader(venue, web, today):
        if lineup["now"] is None:
            raise ReadError("site down")
        return [Listing(venue.id, date(2026, 12, 20), None, title, "") for title in lineup["now"]]

    monkeypatch.setitem(READERS, "fake", reader)
    return tmp_path, lineup


def test_first_run_builds_the_playlist_and_saves_ids_only(repo):
    root, _ = repo
    user, spotify = FakeUser(), FakeSpotify()
    lines = pipeline.run(root, [VENUE], TODAY, None, spotify, user, Alerts())
    assert "The Hall: 1 shows, 5 songs: created" in lines
    headliner = [f"id-Big Band Theory-{n}" for n in range(3)]
    assert user.playlists["pl1"] == headliner + ["id-Small Fry-0", "id-Small Fry-1"]
    saved = state.load(root / "state" / "playlists.json", {})
    assert saved["hall"]["playlist"] == "pl1"
    assert state.load(root / "state" / "matches.json", {})["big band theory"]["artist"]

    # The next night reuses the weekly caches and leaves an unchanged playlist alone.
    before = spotify.searches
    lines = pipeline.run(root, [VENUE], TODAY, None, spotify, user, Alerts())
    assert "The Hall: 1 shows, 5 songs: unchanged" in lines and spotify.searches == before


def test_unreadable_site_keeps_last_good_shows_and_alerts(repo):
    root, lineup = repo
    user = FakeUser()
    pipeline.run(root, [VENUE], TODAY, None, FakeSpotify(), user, Alerts())
    lineup["now"] = None
    alerts = Alerts()
    lines = pipeline.run(root, [VENUE], TODAY, None, FakeSpotify(), user, alerts)
    assert "ALERT: Can't read The Hall" in alerts.log
    assert "not read: The Hall: site down" in lines
    assert "The Hall: 1 shows, 5 songs: unchanged" in lines


def test_big_drop_is_held(repo):
    root, lineup = repo
    lineup["now"] = [f"Band Number {n}" for n in range(6)]
    user = FakeUser()
    pipeline.run(root, [VENUE], TODAY, None, FakeSpotify(), user, Alerts())
    lineup["now"] = ["Band Number 0"]
    alerts = Alerts()
    lines = pipeline.run(root, [VENUE], TODAY, None, FakeSpotify(), user, alerts)
    assert any("HELD" in line for line in lines)
    assert len(user.playlists["pl1"]) == 18


def test_without_a_login_it_still_runs_and_asks_for_one(repo):
    root, _ = repo
    alerts = Alerts()
    lines = pipeline.run(root, [VENUE], TODAY, None, FakeSpotify(), None, alerts)
    assert "The Hall: 1 shows, 5 songs: not synced (no Spotify login yet)" in lines
    assert "ALERT: Finish setup: log in to Spotify" in alerts.log
    assert state.load(root / "state" / "playlists.json", {}) == {}


def test_login_reminder_after_five_months(repo):
    root, _ = repo
    state.save(root / "state" / "auth.json", {"spotify_login": "2026-06-01"})
    alerts = Alerts()
    pipeline.run(root, [VENUE], TODAY, None, FakeSpotify(), FakeUser(), alerts)
    assert "ALERT: Spotify login expires soon" in alerts.log


class FakeGitHub:
    def __init__(self, issues):
        self.issues, self.calls = issues, []

    def request(self, method, url, **kwargs):
        self.calls.append((method, url.split("/repos/o/r")[1], kwargs.get("json")))
        body = self.issues if method == "GET" else {"number": 9, "title": "x"}
        return type("R", (), {"raise_for_status": lambda s: None, "content": b"1",
                              "json": lambda s: body})()  # fmt: skip


def test_alerts_open_once_resolve_and_read_approval():
    held = {"number": 3, "title": "Hold: X", "labels": [{"name": "approved"}]}
    github = FakeGitHub([held, {"number": 4, "title": "Can't read Y", "labels": []}])
    alerts = Alerts("t", "o/r", github)
    assert alerts.approved("Hold: X") and not alerts.approved("Can't read Y")
    alerts.raise_("Can't read Y", "again")  # already open: no new issue
    alerts.raise_("Can't read Z", "new")
    alerts.resolve("Can't read Y", "back")
    posts = [(m, path) for m, path, _ in github.calls if m != "GET"]
    assert posts == [("POST", "/issues"), ("POST", "/issues/4/comments"), ("PATCH", "/issues/4")]
