from datetime import date, time

from localshows.models import Act, Listing, Show
from localshows.playlists import check_change, track_list

TODAY = date(2026, 12, 6)


def show(day, title, acts, start=time(20), skipped=""):
    listing = Listing("v", date(2026, 12, day), start, title, "")
    return Show(listing, [Act(name, role) for name, role in acts], skipped)


def test_show_order_then_headliner_first_without_repeats():
    shows = [
        show(9, "Later", [("B", "headliner")]),
        show(8, "Early late", [("A", "headliner"), ("O", "opener")], start=time(21)),
        show(8, "Early early", [("E", "headliner")], start=time(18)),
        show(10, "Repeat night", [("A", "headliner")]),
        show(11, "Open mic", [("Z", "headliner")], skipped="open mic"),
    ]
    songs = {"A": ["a1", "a2"], "O": ["o1"], "B": ["b1", "a1"], "E": ["e1"], "Z": ["z1"]}
    tracks = track_list(shows, lambda name, role: songs[name])
    assert [t for _, t in tracks] == ["e1", "a1", "a2", "o1", "b1"]
    assert tracks[0] == ("2026-12-08", "e1")


def test_passed_shows_dont_count_toward_a_hold():
    old = [["2026-12-01", f"p{i}"] for i in range(20)] + [["2026-12-20", "keep"]]
    assert check_change(old, [("2026-12-20", "keep")], TODAY).apply


def test_dropping_many_upcoming_songs_is_held():
    old = [["2026-12-20", f"t{i}"] for i in range(20)]
    new = [("2026-12-20", f"t{i}") for i in range(12)]
    verdict = check_change(old, new, TODAY)
    assert not verdict.apply and verdict.removed == 8 and verdict.upcoming == 20


def test_emptying_is_held_but_small_swings_are_fine():
    old = [["2026-12-20", "a"], ["2026-12-21", "b"]]
    assert not check_change(old, [], TODAY).apply
    assert check_change(old, [("2026-12-22", "c")], TODAY).apply
    assert check_change([], [], TODAY).apply
