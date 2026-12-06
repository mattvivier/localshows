"""Keegan Ales' events page (WordPress)."""

from datetime import date

from bs4 import BeautifulSoup

from localshows.config import Venue
from localshows.models import Listing
from localshows.readers.common import clock, nearest_date, text_of
from localshows.web import ReadError, Web


def extract(page: str, venue: Venue, today: date) -> list[Listing]:
    soup = BeautifulSoup(page, "html.parser")
    if soup.select_one(".events-listing") is None:
        raise ReadError("no events list on Keegan Ales' page")
    listings = []
    for item in soup.select(".event-item"):
        month, number = text_of(item.select_one(".month")), text_of(item.select_one(".number"))
        link = item.select_one("footer a[href]")
        listings.append(
            Listing(
                venue=venue.id,
                day=nearest_date(f"{month} {number}", today),
                start=clock(text_of(item.select_one(".time"))),
                title=text_of(item.select_one(".heading h1")),
                url=link["href"] if link else venue.url,
                description=text_of(item.select_one(".extra-info-wrapper p")),
            )
        )
    return listings


def read(venue: Venue, web: Web, today: date) -> list[Listing]:
    return extract(web.get(venue.url), venue, today)
