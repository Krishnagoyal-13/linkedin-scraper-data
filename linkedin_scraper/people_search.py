"""Utilities for discovering potential buyer leads on LinkedIn.

This module contains a :class:`PeopleSearch` helper that mirrors the
behaviour of :class:`linkedin_scraper.job_search.JobSearch` but focuses on
LinkedIn's people search results.  It provides convenience helpers to build
boolean search strings that target specific goods and job titles as well as a
thin Selenium powered parser for the search result page.

The goal is to make it trivial to build search URLs that return procurement
decision makers for specific product categories (for example fasteners or
hardware) in the United States.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Iterable, List, Optional
import urllib.parse

from selenium.common.exceptions import (
    ElementClickInterceptedException,
    NoSuchElementException,
    TimeoutException,
)
from selenium.webdriver.common.by import By
from selenium.webdriver.support import expected_conditions as EC
from selenium.webdriver.support.wait import WebDriverWait

from .objects import Scraper


UNITED_STATES_GEO_URN = "103644278"


@dataclass
class PeopleSearchResult:
    """Simple container representing a LinkedIn people search hit."""

    name: str
    profile_url: str
    headline: str = ""
    location: str = ""


class PeopleSearch(Scraper):
    """Perform LinkedIn people searches for potential buyers.

    The class offers two convenience helpers:

    * :meth:`build_boolean_query` – constructs the keyword string that LinkedIn
      understands.  This makes it easy to mix product related keywords with job
      titles while automatically adding the OR/AND logic and quoting multi word
      phrases.
    * :meth:`search_potential_buyers` – opens the LinkedIn search results page
      and parses the visible cards into :class:`PeopleSearchResult` instances.

    The scraper expects an authenticated Selenium driver (the caller can rely
    on :func:`linkedin_scraper.actions.login`).  Only publicly available DOM
    information is collected; no additional requests are performed.
    """

    BASE_URL = "https://www.linkedin.com/search/results/people/"

    GEO_URN_BY_LOCATION = {
        "united states": UNITED_STATES_GEO_URN,
        "us": UNITED_STATES_GEO_URN,
        "u.s.": UNITED_STATES_GEO_URN,
    }

    def __init__(self, driver):
        super().__init__()
        self.driver = driver

    @staticmethod
    def build_boolean_query(goods: Iterable[str], titles: Iterable[str]) -> str:
        """Create a boolean keyword string from goods and titles.

        The helper quotes multi word phrases, removes empty entries and
        combines both sets of keywords with an AND clause.  The resulting query
        can be used directly inside LinkedIn's global search bar.
        """

        def _prepare_clause(values: Iterable[str]) -> List[str]:
            cleaned: List[str] = []
            for value in values:
                if not value:
                    continue
                term = value.strip()
                if not term:
                    continue
                if " " in term and not term.startswith("\""):
                    term = f'"{term}"'
                cleaned.append(term)
            return cleaned

        goods_clause = _prepare_clause(goods)
        titles_clause = _prepare_clause(titles)

        if not goods_clause and not titles_clause:
            raise ValueError("At least one good or title must be supplied")

        if goods_clause and titles_clause:
            return f"({' OR '.join(goods_clause)}) AND ({' OR '.join(titles_clause)})"
        if goods_clause:
            return " OR ".join(goods_clause)
        return " OR ".join(titles_clause)

    def build_search_url(self, query: str, location: str = "United States") -> str:
        """Return a fully encoded LinkedIn search URL for *query* and location."""

        params = {"keywords": query, "origin": "GLOBAL_SEARCH_HEADER"}
        geo_urn = self.GEO_URN_BY_LOCATION.get(location.lower())
        if geo_urn:
            params["geoUrn"] = f'["{geo_urn}"]'

        encoded = []
        for key, value in params.items():
            safe_chars = '[]"' if key == "geoUrn" else ""
            encoded.append(f"{key}={urllib.parse.quote(value, safe=safe_chars)}")
        return f"{self.BASE_URL}?{'&'.join(encoded)}"

    def search_potential_buyers(
        self,
        goods: Iterable[str],
        titles: Iterable[str],
        location: str = "United States",
        page_limit: int = 1,
    ) -> List[PeopleSearchResult]:
        """Search LinkedIn for potential buyers and return parsed cards.

        Parameters
        ----------
        goods:
            Iterable of product keywords (e.g. ``["fastener products"]``).
        titles:
            Iterable of job titles to match.
        location:
            Human readable location that is mapped to a geo URN.  Defaults to
            ``"United States"``.
        page_limit:
            Number of result pages to process.  LinkedIn paginates results; the
            scraper follows the "Next" button up to this limit.
        """

        query = self.build_boolean_query(goods, titles)
        search_url = self.build_search_url(query, location=location)
        self.driver.get(search_url)

        aggregated_results: List[PeopleSearchResult] = []
        for _ in range(max(page_limit, 1)):
            aggregated_results.extend(self._collect_page_results(location))
            if not self._go_to_next_page():
                break
        return aggregated_results

    def _collect_page_results(self, location_filter: str) -> List[PeopleSearchResult]:
        try:
            WebDriverWait(self.driver, self.WAIT_FOR_ELEMENT_TIMEOUT).until(
                EC.presence_of_all_elements_located(
                    (By.CLASS_NAME, "reusable-search__result-container")
                )
            )
        except TimeoutException:
            return []

        # Ensure lazy loaded cards are present before parsing.
        self.scroll_to_half()
        self.scroll_to_bottom()

        cards = self.driver.find_elements(
            By.CLASS_NAME, "reusable-search__result-container"
        )

        parsed_results: List[PeopleSearchResult] = []
        for card in cards:
            parsed = self._parse_result_card(card)
            if not parsed:
                continue
            if location_filter.lower() not in parsed.location.lower():
                # LinkedIn occasionally surfaces remote profiles; ignore them to
                # keep the output focused on the requested geography.
                continue
            parsed_results.append(parsed)
        return parsed_results

    def _parse_result_card(self, card) -> Optional[PeopleSearchResult]:
        try:
            title_anchor = card.find_element(
                By.CSS_SELECTOR, "span.entity-result__title-text a"
            )
        except NoSuchElementException:
            return None

        name = title_anchor.text.strip()
        profile_url = title_anchor.get_attribute("href") or ""
        if "?" in profile_url:
            profile_url = profile_url.split("?", 1)[0]

        headline = self._safe_text(card, ".entity-result__primary-subtitle")
        location = self._safe_text(card, ".entity-result__secondary-subtitle")

        return PeopleSearchResult(
            name=name,
            profile_url=profile_url,
            headline=headline,
            location=location,
        )

    @staticmethod
    def _safe_text(card, selector: str) -> str:
        try:
            element = card.find_element(By.CSS_SELECTOR, selector)
            return element.text.strip()
        except NoSuchElementException:
            return ""

    def _go_to_next_page(self) -> bool:
        try:
            next_button = self.driver.find_element(By.XPATH, "//button[@aria-label='Next']")
        except NoSuchElementException:
            return False

        if not next_button.is_enabled():
            return False

        try:
            self.driver.execute_script("arguments[0].click();", next_button)
        except ElementClickInterceptedException:
            next_button.click()

        try:
            WebDriverWait(self.driver, self.WAIT_FOR_ELEMENT_TIMEOUT).until(
                EC.presence_of_element_located(
                    (By.CLASS_NAME, "reusable-search__result-container")
                )
            )
        except TimeoutException:
            return False
        return True
