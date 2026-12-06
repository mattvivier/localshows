import json
from datetime import date, time

import pytest

from localshows import listings
from localshows.config import Venue
from localshows.models import Listing
from localshows.readers import (
    READERS,
    bardavon,
    bearsville,
    colony,
    dice,
    keegan,
    pearl_moon,
    rough_draft,
    squarespace,
    tempo,
    unicorn,
)
from localshows.readers.common import clock, date_without_year
from localshows.web import ReadError

VENUE = Venue("v", "Venue", "Town", "r", "https://example.com/shows")
TODAY = date(2026, 11, 22)


def test_clock():
    assert clock("Show: 8:00 PM") == time(20)
    assert clock("12:30pm-3:00pm") == time(12, 30)
    assert clock("soon") is None


def test_year_comes_from_the_weekday():
    assert date_without_year("Monday", "Nov 30", TODAY) == date(2026, 11, 30)
    assert date_without_year("Sunday", "Jun 20", TODAY) == date(2027, 6, 20)
    with pytest.raises(ReadError):
        date_without_year("Friday", "Nov 30", TODAY)


BEARSVILLE_CARD = """
<div class="bv-event-wrapper bv-default-list">
  <span class="bv-event-weekday">Tuesday</span><span class="bv-event-monthday">Dec 8</span>
  <div class="bv-event-title"><a href="https://example.com/e">The Wood Brothers</a></div>
  <div class="bv-event-description">with Tyler Ramsey</div>
  <span class="bv-event-show">Show: 7:00 PM</span>
</div>"""


def test_bearsville_ignores_the_slideshow_copy():
    page = f'<div class="bv-events-slide">{BEARSVILLE_CARD}</div>{BEARSVILLE_CARD}'
    [found] = bearsville.extract(page, VENUE, TODAY)
    assert (found.day, found.start, found.title) == (
        date(2026, 12, 8),
        time(19),
        "The Wood Brothers",
    )
    assert found.support == "with Tyler Ramsey"


def test_pearl_moon():
    page = """<div class="event-calendar-card" data-event-start-time="9:30"
      data-event-start-date="2026-11-25T00:00:00.000+00:00">
      <h2>Molly &amp; Pep</h2><div class="event-info-text">Duo</div></div>"""
    [found] = pearl_moon.extract(page, VENUE)
    assert (found.day, found.start, found.title) == (date(2026, 11, 25), time(9, 30), "Molly & Pep")


def test_colony():
    page = """<div class="cl-event-card"><div class="cl-event-card__title">Regina Bonelli</div>
      <div class="cl-event__field--date">
        <span class="cl-event__field__value">Thursday, December 10, 2026</span></div>
      <div class="cl-event__field--time">7:00pm-10:00pm</div>
      <div class="cl-event-card__description">Blues</div>
      <a href="https://www.eventbrite.com/e/1">Buy Tickets</a></div>"""
    [found] = colony.extract(page, VENUE)
    assert (found.day, found.start, found.description) == (date(2026, 12, 10), time(19), "Blues")
    assert found.url == "https://www.eventbrite.com/e/1"


def test_dice_past_shows_may_run_to_more_pages():
    profile = {
        "profile_has_events": True,
        "sections": [
            {"key": "upcoming", "events": [{"id": "1"}]},
            {"key": "past", "load_more": True, "events": [{"id": "0"}]},
        ],
    }
    data = json.dumps({"props": {"pageProps": {"profile": profile}}})
    page = f'<script id="__NEXT_DATA__">{data}</script>'
    assert dice.extract_events(page) == ([{"id": "1"}], False)


def dice_page(**section):
    profile = {"profile_has_events": True, "sections": [section]}
    data = {"props": {"pageProps": {"profile": profile}}}
    return f'<script id="__NEXT_DATA__">{json.dumps(data)}</script>'


def test_dice_says_when_it_holds_only_the_soonest_events():
    assert dice.extract_events(dice_page(load_more=True, events=[{"id": "1"}])) == (
        [{"id": "1"}],
        True,
    )


def test_dice_refuses_a_false_empty():
    with pytest.raises(ReadError):
        dice.extract_events(dice_page(load_more=False, events=[]))


def test_dice_listing_uses_local_date():
    event = {
        "id": "1",
        "name": " Late  Show ",
        "dates": {"event_start_date": "2026-12-04T01:00:00+00:00"},
    }
    found = dice.to_listing(event, {"performer": [{"name": " Duchess "}]}, VENUE)
    assert (found.day, found.start, found.title) == (date(2026, 12, 3), time(20), "Late Show")
    assert found.lineup == ("Duchess",)


@pytest.mark.parametrize(
    "read",
    [
        lambda page: bearsville.extract(page, VENUE, TODAY),
        lambda page: pearl_moon.extract(page, VENUE),
        lambda page: colony.extract(page, VENUE),
        lambda page: squarespace.extract(page, VENUE),
        lambda page: bardavon.extract(page, VENUE, TODAY),
        lambda page: keegan.extract(page, VENUE, TODAY),
        lambda page: tempo.extract(page, VENUE),
        lambda page: unicorn.extract(page, VENUE, TODAY),
        lambda page: rough_draft.extract(page, VENUE),
        dice.extract_events,
    ],
)
def test_a_changed_page_is_an_error_not_an_empty_calendar(read):
    with pytest.raises(ReadError):
        read("<html><body>redesigned</body></html>")


def test_one_broken_venue_does_not_stop_the_rest(monkeypatch):
    def broken(venue, web, today):
        raise KeyError("gone")

    def works(venue, web, today):
        days = [date(2026, 11, 21), today, date(2027, 11, 22), date(2027, 11, 23)]
        return [Listing(venue.id, day, None, f"Band {day}", "") for day in days]

    monkeypatch.setitem(READERS, "broken", broken)
    monkeypatch.setitem(READERS, "works", works)
    venues = [Venue("a", "A", "T", "broken", ""), Venue("b", "B", "T", "works", "")]
    result = listings.collect(venues, None, TODAY)
    assert list(result.failures) == ["a"]
    assert result.counts == {"b": 2}


def test_write_up_is_only_the_write_up_block():
    from localshows.details import write_up

    page = (
        '<div class="et_pb_post_content"><p>Featuring  Jane Doe.</p></div>'
        '<div class="upcoming">Another Band</div>'
    )
    assert write_up(page, ".et_pb_post_content") == "Featuring Jane Doe."


def test_a_partial_calendar_is_reported_with_its_cutoff(monkeypatch):
    from localshows import report
    from localshows.readers.common import Partial

    def first_page(venue, web, today):
        return Partial([Listing(venue.id, date(2027, 4, 25), None, "Band", "")], date(2027, 4, 25))

    monkeypatch.setitem(READERS, "first_page", first_page)
    venues = [Venue("c", "C", "T", "first_page", "")]
    result = listings.collect(venues, None, TODAY)
    assert result.through == {"c": date(2027, 4, 25)}
    assert "only through Apr 25 2027" in report.render(result, venues)


def test_squarespace_reads_only_upcoming_events():
    page = """
    <div class="eventlist eventlist--upcoming">
      <article class="eventlist-event"><h1 class="eventlist-title">
        <a class="eventlist-title-link" href="/events/low-cut-connie">Low Cut Connie</a></h1>
        <time class="event-date" datetime="2026-12-29">Tue</time>
        <time class="event-time-24hr">20:00</time>
        <div class="eventlist-description">Doors 7pm</div></article>
    </div>
    <div class="eventlist eventlist--past">
      <article class="eventlist-event"><h1 class="eventlist-title">Old Show</h1>
        <time class="event-date" datetime="2026-01-01">Thu</time></article>
    </div>"""
    [found] = squarespace.extract(page, VENUE)
    assert (found.title, found.day, found.start) == ("Low Cut Connie", date(2026, 12, 29), time(20))
    assert found.url == "https://example.com/events/low-cut-connie"
    assert squarespace.extract('<div class="eventlist--upcoming"></div>', VENUE) == []


def test_bardavon_keeps_this_stage_once_and_marks_cancellations():
    def event(title, where, extra=""):
        return f"""<div class="bard-home-page__event">
          <h3 class="bard-home-page__event-title">{title}</h3>
          <h4 class="bard-home-page__event-subtitle">Bowery Presents</h4>
          <p class="bard-home-page__event-time-and-location">
            <span class="bard-home-page__event-time">Sunday, Mar 14 at 8:00 pm</span>
            <span class="bard-home-page__event-location"> @ {where} </span>{extra}</p></div>"""

    upac = Venue("upac", "UPAC", "Kingston", "bardavon", "https://www.bardavon.org/", "UPAC")
    page = (
        event("Lake Street Dive", "UPAC") * 2
        + event("Elsewhere", "Bardavon")
        + event("Gone", "UPAC", "Canceled due to unforeseen circumstances.")
    )
    found = bardavon.extract(page, upac, TODAY)
    assert [(f.title, f.day, f.support) for f in found] == [
        ("Lake Street Dive", date(2027, 3, 14), "Bowery Presents"),
        ("CANCELED - Gone", date(2027, 3, 14), "Bowery Presents"),
    ]


def test_keegan_tempo_unicorn_and_rough_draft_cards():
    keegan_page = """<div class="events-listing"><div class="event-item"><header>
      <div class="date"><span class="month">Dec</span><span class="number">5</span>
      <span class="time">8:00pm</span></div><div class="heading"><h1>Gratefully Yours</h1></div>
      </header><footer><a href="https://k/e/1">View</a></footer></div></div>"""
    [k] = keegan.extract(keegan_page, VENUE, TODAY)
    assert (k.title, k.day, k.start) == ("Gratefully Yours", date(2026, 12, 5), time(20))

    tempo_page = """<div class="vc-card" data-date="2027-01-20"><a href="https://t/e/1">x</a>
      <h3 class="vc-title">Ablaye Cissoko</h3>
      <h4 class="vc-date">Wednesday, January 20 | 7:30 PM</h4>
      </div>"""
    [t] = tempo.extract(tempo_page, VENUE)
    assert (t.title, t.day, t.start) == ("Ablaye Cissoko", date(2027, 1, 20), time(19, 30))

    unicorn_page = """<div class="calendar-month-group"><div class="calendar-item">
      <div class="calendar-item-panel"><div><h3>JONATHAN RICHMAN</h3>
      <p>Tuesday, Mar 2 | 8:00 PM</p></div><p>Legend. <a class="read-more" href="https://v/1">
      Read More</a></p></div></div></div>"""
    [u] = unicorn.extract(unicorn_page, VENUE, TODAY)
    assert (u.title, u.day, u.description) == ("JONATHAN RICHMAN", date(2027, 3, 2), "Legend.")

    rough_page = """<noscript><ul><li><h1><a href="/events/x">Perry Foster Music</a></h1>
      <div><img/></div><div>Friday, December 11, 2026, 5:30 PM – 7:30 PM</div>
      <div><ul><li>Rough Draft</li></ul></div><div><p>Blues.</p></div></li></ul></noscript>"""
    [r] = rough_draft.extract(rough_page, VENUE)
    assert (r.title, r.day, r.start, r.description) == (
        "Perry Foster Music",
        date(2026, 12, 11),
        time(17, 30),
        "Blues.",
    )


def test_a_site_error_gets_one_retry(monkeypatch):
    calls, waits = [], []

    def flaky(venue, web, today):
        calls.append(1)
        if len(calls) == 1:
            raise ReadError("HTTP 503")
        return [Listing(venue.id, TODAY, None, "Band", "")]

    monkeypatch.setitem(READERS, "flaky", flaky)
    result = listings.collect([Venue("f", "F", "T", "flaky", "")], None, TODAY, sleep=waits.append)
    assert result.counts == {"f": 1} and waits == [listings.RETRY_AFTER]
