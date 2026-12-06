from datetime import date

from localshows.songs import pick_songs, unwanted

TODAY = date(2026, 12, 6)
ME = {"id": "me"}


def track(track_id, name, artists=(ME,), playable=True):
    return {"id": track_id, "name": name, "artists": list(artists), "is_playable": playable}


class FakeSpotify:
    def __init__(self, popular=(), releases=()):
        self.popular = list(popular)
        self.release_list = [r for r, _ in releases]
        self.tracks = {r["id"]: tracks for r, tracks in releases}

    def artist_tracks(self, artist_id, name):
        return self.popular

    def releases(self, artist_id):
        return self.release_list

    def release_tracks(self, release_id):
        return self.tracks[release_id]


def release(release_id, day):
    return {"id": release_id, "release_date": day}


def test_headliner_gets_three_best_known_then_two_newest():
    popular = [track(f"p{i}", f"Hit Number {i}") for i in range(5)]
    releases = [
        (release("r1", "2026-09-01"), [track("n1", "Brand New Song")]),
        (release("r2", "2025"), [track("n2", "Last Year Song")]),
        (release("r3", "2024-02"), [track("n3", "Older Song")]),
    ]
    picks = pick_songs("me", "Me", "headliner", FakeSpotify(popular, releases), TODAY)
    assert [(p.track_id, p.why) for p in picks] == [
        ("p0", "top"), ("p1", "top"), ("p2", "top"), ("n1", "recent"), ("n2", "recent"),
    ]  # fmt: skip


def test_opener_gets_two_and_one():
    popular = [track(f"p{i}", f"Hit Number {i}") for i in range(5)]
    releases = [(release("r1", "2026-09-01"), [track("n1", "Brand New Song")])]
    picks = pick_songs("me", "Me", "opener", FakeSpotify(popular, releases), TODAY)
    assert [p.track_id for p in picks] == ["p0", "p1", "n1"]


def test_no_live_versions_duplicates_or_other_artists_songs():
    namesake = {"id": "someone-else"}
    popular = [
        track("a", "Ophelia (Live at the Fillmore)"),
        track("b", "Ophelia"),
        track("c", "Ophelia - 2000 Remaster"),
        track("d", "Their Song", artists=[namesake]),
        track("e", "Gone", playable=False),
        track("f", "Live Forever"),
    ]
    picks = pick_songs("me", "Me", "opener", FakeSpotify(popular), TODAY)
    assert [p.track_id for p in picks] == ["b", "f"]


def test_older_releases_stand_in_when_there_are_no_best_known_songs():
    releases = [
        (release("r1", "2019"), [track("o1", "Old One")]),
        (release("r2", "2015"), [track("o2", "Older One")]),
        (release("r3", "2012"), [track("o3", "Oldest One")]),
    ]
    picks = pick_songs("me", "Me", "opener", FakeSpotify((), releases), TODAY)
    assert [(p.track_id, p.why) for p in picks] == [("o1", "latest"), ("o2", "latest")]


def test_old_releases_dont_count_as_new_once_best_known_are_in():
    popular = [track("p0", "Hit One"), track("p1", "Hit Two")]
    releases = [(release("r1", "2015"), [track("o1", "Old One")])]
    picks = pick_songs("me", "Me", "opener", FakeSpotify(popular, releases), TODAY)
    assert [p.track_id for p in picks] == ["p0", "p1"]


def test_unwanted_versions():
    assert unwanted("Ophelia - Live") and unwanted("Song (Club Remix)")
    assert not unwanted("Live Forever") and not unwanted("Song - 2011 Remaster")
