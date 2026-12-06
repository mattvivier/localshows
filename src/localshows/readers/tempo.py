"""Tempo Performing Arts Center's upcoming-events page (WordPress)."""

from datetime import date

from bs4 import BeautifulSoup

from localshows.config import Venue
from localshows.models import Listing
from localshows.readers.common import clock, text_of
from localshows.web import ReadError, Web


def extract(page: str, venue: Venue) -> list[Listing]:
    soup = BeautifulSoup(page, "html.parser")
    cards = soup.select(".vc-card[data-date]")
    if not cards:
        raise ReadError("no event cards found on Tempo's page")
    listings = []
    for card in cards:
        try:
            day = date.fromisoformat(card["data-date"])
        except ValueError as error:
            raise ReadError("a Tempo card has an unreadable date") from error
        link = card.select_one("a[href]")
        listings.append(
            Listing(
                venue=venue.id,
                day=day,
                start=clock(text_of(card.select_one(".vc-date"))),
                title=text_of(card.select_one(".vc-title")),
                url=link["href"] if link else venue.url,
            )
        )
    return listings


def read(venue: Venue, web: Web, today: date) -> list[Listing]:
    return extract(web.get(venue.url), venue)
