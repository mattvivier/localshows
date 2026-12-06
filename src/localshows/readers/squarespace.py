"""Any Squarespace events page (Assembly, Tubby's): the standard upcoming-events list."""

import re
from datetime import date, time
from urllib.parse import urljoin

from bs4 import BeautifulSoup

from localshows.config import Venue
from localshows.models import Listing
from localshows.readers.common import text_of
from localshows.web import ReadError, Web


def extract(page: str, venue: Venue) -> list[Listing]:
    soup = BeautifulSoup(page, "html.parser")
    upcoming = soup.select_one(".eventlist--upcoming")
    if upcoming is None:
        # Squarespace always renders this list, even when it's empty.
        raise ReadError(f"no upcoming-events list on {venue.name}'s page")
    listings = []
    for event in upcoming.select("article.eventlist-event"):
        when = event.select_one("time.event-date")
        link = event.select_one("a.eventlist-title-link")
        try:
            day = date.fromisoformat(when["datetime"])
        except (TypeError, KeyError, ValueError) as error:
            raise ReadError(f"an event on {venue.name}'s page has no date") from error
        clock = re.search(r"\b(\d{1,2}):(\d\d)\b", text_of(event.select_one(".event-time-24hr")))
        listings.append(
            Listing(
                venue=venue.id,
                day=day,
                start=time(int(clock[1]), int(clock[2])) if clock else None,
                title=text_of(event.select_one(".eventlist-title")),
                url=urljoin(venue.url, link["href"]) if link else venue.url,
                description=text_of(event.select_one(".eventlist-description")),
            )
        )
    return listings


def read(venue: Venue, web: Web, today: date) -> list[Listing]:
    return extract(web.get(venue.url), venue)
