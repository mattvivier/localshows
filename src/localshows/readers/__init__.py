"""One reader per way of listing shows."""

from collections.abc import Callable
from datetime import date

from localshows.config import Venue
from localshows.models import Listing
from localshows.readers import (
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
from localshows.web import Web

READERS: dict[str, Callable[[Venue, Web, date], list[Listing]]] = {
    "bearsville": bearsville.read,
    "colony": colony.read,
    "dice": dice.read,
    "pearl_moon": pearl_moon.read,
    "bardavon": bardavon.read,
    "keegan": keegan.read,
    "rough_draft": rough_draft.read,
    "squarespace": squarespace.read,
    "tempo": tempo.read,
    "unicorn": unicorn.read,
}
