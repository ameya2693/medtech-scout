"""Target geography for the AI scout: UK, EU (plus associated CH/NO) and India.

Used by sources that report country codes (OpenAlex) or free-text locations
(GitHub org profiles, raw paper affiliations).
"""
from __future__ import annotations

import re
from typing import Optional

UK = {"GB"}
EU = {
    "AT", "BE", "BG", "HR", "CY", "CZ", "DK", "EE", "FI", "FR", "DE", "GR", "IE", "IT",
    "LV", "LT", "LU", "MT", "NL", "PL", "PT", "RO", "SK", "SI", "ES", "SE",
    "CH", "NO",  # Horizon Europe associated countries, kept as "EU" for this scout
}
INDIA = {"IN"}
TARGET_COUNTRIES = UK | EU | INDIA


def region_of(cc: str) -> str:
    cc = (cc or "").upper()
    if cc in UK:
        return "UK"
    if cc in INDIA:
        return "India"
    if cc in EU:
        return "EU"
    return "other"


# Country names / unambiguous cities -> ISO code. Lower-case, matched as whole words.
_PLACE_TO_CC: dict[str, str] = {
    # UK
    "united kingdom": "GB", "uk": "GB", "england": "GB", "scotland": "GB", "wales": "GB",
    "northern ireland": "GB", "great britain": "GB", "london": "GB", "oxford": "GB",
    "edinburgh": "GB", "glasgow": "GB", "bristol": "GB", "leeds": "GB", "sheffield": "GB",
    "nottingham": "GB", "liverpool": "GB", "newcastle upon tyne": "GB", "belfast": "GB",
    "cardiff": "GB", "southampton": "GB", "dundee": "GB", "york, uk": "GB", "reading, uk": "GB",
    # India
    "india": "IN", "bengaluru": "IN", "bangalore": "IN", "mumbai": "IN", "bombay": "IN",
    "new delhi": "IN", "delhi": "IN", "hyderabad": "IN", "pune": "IN", "chennai": "IN",
    "gurgaon": "IN", "gurugram": "IN", "noida": "IN", "kolkata": "IN", "ahmedabad": "IN",
    "kochi": "IN", "thiruvananthapuram": "IN", "jaipur": "IN", "chandigarh": "IN",
    "bhubaneswar": "IN", "indore": "IN", "coimbatore": "IN", "kanpur": "IN", "kharagpur": "IN",
    # EU / associated: countries
    "austria": "AT", "belgium": "BE", "bulgaria": "BG", "croatia": "HR", "cyprus": "CY",
    "czech republic": "CZ", "czechia": "CZ", "denmark": "DK", "estonia": "EE", "finland": "FI",
    "france": "FR", "germany": "DE", "deutschland": "DE", "greece": "GR", "ireland": "IE",
    "italy": "IT", "italia": "IT", "latvia": "LV", "lithuania": "LT", "luxembourg": "LU",
    "malta": "MT", "netherlands": "NL", "the netherlands": "NL", "holland": "NL",
    "poland": "PL", "portugal": "PT", "romania": "RO", "slovakia": "SK", "slovenia": "SI",
    "spain": "ES", "españa": "ES", "sweden": "SE", "switzerland": "CH", "schweiz": "CH",
    "suisse": "CH", "norway": "NO",
    # EU / associated: major cities
    "berlin": "DE", "munich": "DE", "münchen": "DE", "hamburg": "DE", "frankfurt": "DE",
    "cologne": "DE", "köln": "DE", "stuttgart": "DE", "heidelberg": "DE", "darmstadt": "DE",
    "karlsruhe": "DE", "tübingen": "DE", "aachen": "DE", "dresden": "DE", "leipzig": "DE",
    "paris": "FR", "lyon": "FR", "grenoble": "FR", "toulouse": "FR", "marseille": "FR",
    "nice": "FR", "sophia antipolis": "FR", "amsterdam": "NL", "rotterdam": "NL",
    "delft": "NL", "eindhoven": "NL", "utrecht": "NL", "leiden": "NL", "zurich": "CH",
    "zürich": "CH", "lausanne": "CH", "geneva": "CH", "basel": "CH", "bern": "CH",
    "madrid": "ES", "barcelona": "ES", "valencia": "ES", "milan": "IT", "milano": "IT",
    "rome": "IT", "roma": "IT", "turin": "IT", "torino": "IT", "bologna": "IT",
    "stockholm": "SE", "gothenburg": "SE", "göteborg": "SE", "lund": "SE",
    "copenhagen": "DK", "aarhus": "DK", "helsinki": "FI", "espoo": "FI", "oslo": "NO",
    "trondheim": "NO", "dublin": "IE", "cork": "IE", "vienna": "AT", "wien": "AT",
    "brussels": "BE", "leuven": "BE", "ghent": "BE", "warsaw": "PL", "kraków": "PL",
    "krakow": "PL", "wroclaw": "PL", "lisbon": "PT", "lisboa": "PT", "porto": "PT",
    "prague": "CZ", "praha": "CZ", "tallinn": "EE", "vilnius": "LT", "riga": "LV",
    "athens": "GR", "budapest": "HU", "bucharest": "RO", "sofia": "BG", "ljubljana": "SI",
    "zagreb": "HR", "bratislava": "SK",
}
_PLACE_TO_CC["hungary"] = "HU"
EU.add("HU")
TARGET_COUNTRIES.add("HU")

# Cities that exist in several countries: count as UK only when nothing else in
# the location string points elsewhere.
_AMBIGUOUS_UK = {"cambridge", "manchester", "birmingham", "cambridge, uk"}

# Tokens that clearly place a location outside the target set.
_ELSEWHERE = re.compile(
    r"\b(usa|u\.s\.a?|united states|america|california|massachusetts|\bma\b|new york|ny|"
    r"texas|washington|seattle|boston|san francisco|bay area|palo alto|canada|ontario|"
    r"toronto|montreal|vancouver|australia|singapore|china|beijing|shanghai|shenzhen|hong kong|"
    r"japan|tokyo|korea|seoul|taiwan|israel|tel aviv|uae|dubai|abu dhabi|brazil|nigeria|"
    r"kenya|south africa|pakistan|bangladesh|sri lanka|nepal|indonesia|vietnam|"
    r"new hampshire|connecticut|alabama|indiana)\b",
    re.I,
)

_PLACE_RE = re.compile(
    r"\b(" + "|".join(re.escape(p) for p in sorted(_PLACE_TO_CC, key=len, reverse=True)) + r")\b",
    re.I,
)
_AMBIG_RE = re.compile(r"\b(" + "|".join(re.escape(p) for p in _AMBIGUOUS_UK) + r")\b", re.I)


def country_from_location(text: str) -> Optional[str]:
    """Best-effort ISO code for a free-text location, restricted to the target
    set. Returns None when the location is unknown, elsewhere, or ambiguous."""
    if not text:
        return None
    t = text.strip()
    m = _PLACE_RE.search(t)
    if m:
        # "London, Ontario" / "Paris, Texas" style collisions
        if _ELSEWHERE.search(t):
            return None
        return _PLACE_TO_CC[m.group(1).lower()]
    if _AMBIG_RE.search(t) and not _ELSEWHERE.search(t):
        return "GB"
    return None


def tag(name: str, cc: str) -> str:
    """Display form shared with CORDIS: 'Name (CC)'. The existing clustering and
    Companies House code strip and read this tag."""
    return f"{name} ({cc})" if cc else name
