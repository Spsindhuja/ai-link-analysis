import logging
import time

from urllib.parse import urlsplit, urlunsplit

from tavily import TavilyClient

from app.config import settings


logger = logging.getLogger(__name__)


class SearchService:
    """
    Tavily-powered public web search service.

    Responsibilities:
        1. Validate search requests.
        2. Execute Tavily searches.
        3. Validate API responses.
        4. Normalize search results.
        5. Remove duplicate URLs.
        6. Track search performance.
        7. Handle API failures safely.

    Search results are unverified evidence.
    They must not be treated as verified personal information.
    """

    # --------------------------------------------------------
    # CONFIGURATION
    # --------------------------------------------------------

    DEFAULT_SEARCH_DEPTH = "basic"

    ALLOWED_SEARCH_DEPTHS = {
        "basic",
        "advanced",
    }

    DEFAULT_MAX_RESULTS = 5

    MAX_RESULTS = 10

    MAX_QUERY_LENGTH = 400

    MAX_TITLE_LENGTH = 500

    MAX_CONTENT_LENGTH = 6000

    MAX_URL_LENGTH = 2048

    # --------------------------------------------------------
    # INITIALIZATION
    # --------------------------------------------------------

    def __init__(self):

        if not settings.tavily_api_key:
            raise RuntimeError(
                "Tavily API key is not configured."
            )

        self.client = TavilyClient(
            api_key=settings.tavily_api_key
        )

        logger.info("Tavily SearchService initialized.")

    # --------------------------------------------------------
    # QUERY VALIDATION
    # --------------------------------------------------------

    @staticmethod
    def _validate_query(query: str) -> str:

        if not isinstance(query, str):
            raise ValueError(
                "Search query must be a string."
            )

        query = " ".join(query.split())

        if not query:
            raise ValueError(
                "Search query cannot be empty."
            )

        if len(query) > SearchService.MAX_QUERY_LENGTH:
            raise ValueError(
                "Search query exceeds the maximum allowed length."
            )

        if not any(character.isalpha() for character in query):
            raise ValueError(
                "Search query must contain alphabetic characters."
            )

        if any(ord(character) < 32 for character in query):
            raise ValueError(
                "Search query contains invalid characters."
            )

        return query

    # --------------------------------------------------------
    # RESULT LIMIT VALIDATION
    # --------------------------------------------------------

    @staticmethod
    def _validate_max_results(max_results: int) -> int:

        if isinstance(max_results, bool):
            raise ValueError(
                "Maximum results must be an integer."
            )

        if not isinstance(max_results, int):
            raise ValueError(
                "Maximum results must be an integer."
            )

        if not 1 <= max_results <= SearchService.MAX_RESULTS:
            raise ValueError(
                f"Maximum results must be between 1 and "
                f"{SearchService.MAX_RESULTS}."
            )

        return max_results

    # --------------------------------------------------------
    # SEARCH DEPTH VALIDATION
    # --------------------------------------------------------

    @staticmethod
    def _validate_search_depth(search_depth: str) -> str:

        if not isinstance(search_depth, str):
            raise ValueError(
                "Search depth must be a string."
            )

        search_depth = search_depth.strip().lower()

        if search_depth not in SearchService.ALLOWED_SEARCH_DEPTHS:
            raise ValueError(
                "Search depth must be basic or advanced."
            )

        return search_depth

    # --------------------------------------------------------
    # URL NORMALIZATION
    # --------------------------------------------------------

    @staticmethod
    def _normalize_url(url: str):

        if not isinstance(url, str):
            return None

        url = url.strip()

        if not url or len(url) > SearchService.MAX_URL_LENGTH:
            return None

        if "\\" in url:
            return None

        if any(ord(character) < 32 for character in url):
            return None

        try:

            parsed = urlsplit(url)

            if parsed.scheme.lower() != "https":
                return None

            if not parsed.hostname:
                return None

            if parsed.username or parsed.password:
                return None

            if parsed.port not in (None, 443):
                return None

            hostname = (
                parsed.hostname.encode("idna")
                .decode("ascii")
                .lower()
            )

            if not hostname or "." not in hostname:
                return None

            if hostname.startswith("www."):
                hostname = hostname[4:]

            return urlunsplit((
                "https",
                hostname,
                parsed.path.rstrip("/") or "/",
                parsed.query,
                "",
            ))

        except (ValueError, UnicodeError):

            return None

    # --------------------------------------------------------
    # SCORE NORMALIZATION
    # --------------------------------------------------------

    @staticmethod
    def _normalize_score(score):

        if isinstance(score, bool):
            return None

        if not isinstance(score, (int, float)):
            return None

        if not 0 <= score <= 1:
            return None

        return float(score)

    # --------------------------------------------------------
    # SEARCH RESULT NORMALIZATION
    # --------------------------------------------------------

    def _normalize_result(self, item):

        if not isinstance(item, dict):
            return None

        title = item.get("title")

        url = item.get("url")

        content = item.get("content")

        if not isinstance(title, str):
            return None

        if not isinstance(url, str):
            return None

        if not isinstance(content, str):
            return None

        title = title.strip()

        content = content.strip()

        normalized_url = self._normalize_url(url)

        if not title or not content or not normalized_url:
            return None

        return {
            "title": title[:self.MAX_TITLE_LENGTH],
            "url": normalized_url,
            "content": content[:self.MAX_CONTENT_LENGTH],
            "score": self._normalize_score(
                item.get("score")
            ),
        }

    # --------------------------------------------------------
    # TAVILY RESPONSE VALIDATION
    # --------------------------------------------------------

    @staticmethod
    def _extract_results(response):

        if not isinstance(response, dict):
            raise RuntimeError(
                "Tavily returned an invalid response."
            )

        results = response.get("results")

        if not isinstance(results, list):
            raise RuntimeError(
                "Tavily response does not contain valid results."
            )

        return results

    # --------------------------------------------------------
    # MAIN SEARCH METHOD
    # --------------------------------------------------------

    def search(
        self,
        query: str,
        max_results: int = DEFAULT_MAX_RESULTS,
        search_depth: str = DEFAULT_SEARCH_DEPTH,
    ):

        # Validate inputs before making an API request.
        query = self._validate_query(query)

        max_results = self._validate_max_results(
            max_results
        )

        search_depth = self._validate_search_depth(
            search_depth
        )

        started_at = time.perf_counter()

        logger.info(
            "Starting Tavily search: "
            "depth=%s max_results=%d",
            search_depth,
            max_results,
        )

        # ----------------------------------------------------
        # EXECUTE TAVILY SEARCH
        # ----------------------------------------------------

        try:

            response = self.client.search(
                query=query,
                search_depth=search_depth,
                max_results=max_results,
                include_answer=False,
                include_raw_content=False,
                include_images=False,
            )

            raw_results = self._extract_results(
                response
            )

        except Exception as exc:

            duration_ms = (
                time.perf_counter() - started_at
            ) * 1000

            logger.error(
                "Tavily search failed: "
                "error_type=%s duration_ms=%.2f",
                type(exc).__name__,
                duration_ms,
            )

            # Do not expose the original exception message,
            # which could contain sensitive request details.
            raise RuntimeError(
                "Tavily search request failed."
            ) from exc

        # ----------------------------------------------------
        # NORMALIZE AND DEDUPLICATE RESULTS
        # ----------------------------------------------------

        normalized_results = []

        seen_urls = set()

        invalid_results = 0

        duplicate_results = 0

        for item in raw_results:

            normalized_result = self._normalize_result(
                item
            )

            if normalized_result is None:

                invalid_results += 1

                continue

            result_url = normalized_result["url"]

            if result_url in seen_urls:

                duplicate_results += 1

                continue

            seen_urls.add(result_url)

            normalized_results.append(
                normalized_result
            )

            if len(normalized_results) >= max_results:
                break

        # ----------------------------------------------------
        # PERFORMANCE METRICS
        # ----------------------------------------------------

        duration_ms = (
            time.perf_counter() - started_at
        ) * 1000

        logger.info(
            "Tavily search completed: "
            "results=%d invalid=%d duplicates=%d "
            "duration_ms=%.2f",
            len(normalized_results),
            invalid_results,
            duplicate_results,
            duration_ms,
        )

        return normalized_results