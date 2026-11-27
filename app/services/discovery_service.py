import logging
import time

from urllib.parse import urlsplit, urlunsplit

from app.services.query_service import QueryService
from app.services.platform_query_service import PlatformQueryService
from app.services.search_service import SearchService


logger = logging.getLogger(__name__)


class DiscoveryService:
    """
    Multi-platform public prospect discovery orchestration.

    Pipeline:
        1. Validate user query.
        2. Understand query intent.
        3. Generate platform-specific queries.
        4. Search platforms independently.
        5. Validate and normalize search results.
        6. Remove duplicate URLs across platforms.
        7. Return results and execution metrics.

    Search results are unverified evidence.
    Identity and relevance verification happen downstream.
    """

    # --------------------------------------------------------
    # CONFIGURATION
    # --------------------------------------------------------

    MAX_QUERIES_PER_PLATFORM = 3
    MAX_RESULTS_PER_QUERY = 5

    MAX_TITLE_LENGTH = 500
    MAX_CONTENT_LENGTH = 6000
    MAX_URL_LENGTH = 2048

    SUPPORTED_PLATFORMS = {
        "Google",
        "LinkedIn",
        "X",
        "YouTube",
        "Instagram",
        "Facebook",
        "Threads",
    }

    # --------------------------------------------------------
    # INITIALIZATION
    # --------------------------------------------------------

    def __init__(self):
        self.query_service = QueryService()
        self.platform_service = PlatformQueryService()
        self.search_service = SearchService()

    # --------------------------------------------------------
    # QUERY VALIDATION
    # --------------------------------------------------------

    @staticmethod
    def _validate_user_query(user_query: str) -> str:

        if not isinstance(user_query, str):
            raise ValueError("Query must be a string.")

        query = user_query.strip()

        if len(query) < 5:
            raise ValueError(
                "Query must contain at least 5 characters."
            )

        if len(query) > 500:
            raise ValueError(
                "Query cannot exceed 500 characters."
            )

        if not any(character.isalpha() for character in query):
            raise ValueError(
                "Query must contain alphabetic characters."
            )

        if any(ord(character) < 32 for character in query):
            raise ValueError(
                "Query contains invalid control characters."
            )

        return query

    # --------------------------------------------------------
    # URL NORMALIZATION
    # --------------------------------------------------------

    @staticmethod
    def _normalize_result_url(url: str):

        if not isinstance(url, str):
            return None

        url = url.strip()

        if not url or len(url) > DiscoveryService.MAX_URL_LENGTH:
            return None

        if any(ord(character) < 32 for character in url):
            return None

        if "\\" in url:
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

            if hostname.startswith("www."):
                hostname = hostname[4:]

            if not hostname or "." not in hostname:
                return None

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
    # SEARCH RESULT VALIDATION
    # --------------------------------------------------------

    def _normalize_search_result(
        self,
        result,
        platform: str,
        search_query: str,
    ):

        if not isinstance(result, dict):
            return None

        title = result.get("title")
        url = result.get("url")
        content = result.get("content")

        if not isinstance(title, str):
            return None

        if not isinstance(url, str):
            return None

        if not isinstance(content, str):
            return None

        title = title.strip()
        content = content.strip()

        normalized_url = self._normalize_result_url(url)

        if not title or not content or not normalized_url:
            return None

        title = title[:self.MAX_TITLE_LENGTH]
        content = content[:self.MAX_CONTENT_LENGTH]

        score = result.get("score")

        if (
            isinstance(score, bool)
            or not isinstance(score, (int, float))
            or not 0 <= score <= 1
        ):
            score = None

        else:
            score = float(score)

        return {
            "platform": platform,
            "search_query": search_query,
            "title": title,
            "url": normalized_url,
            "content": content,
            "search_score": score,
        }

    # --------------------------------------------------------
    # PLATFORM QUERY VALIDATION
    # --------------------------------------------------------

    def _normalize_platform_queries(self, platform_queries):

        if not isinstance(platform_queries, dict):
            raise RuntimeError(
                "Platform query generation returned invalid data."
            )

        normalized = {}

        for platform, queries in platform_queries.items():

            if not isinstance(platform, str):
                continue

            platform = platform.strip()

            if platform not in self.SUPPORTED_PLATFORMS:
                logger.warning(
                    "Unsupported platform skipped: %s",
                    platform,
                )
                continue

            if isinstance(queries, str):
                queries = [queries]

            if not isinstance(queries, (list, tuple)):
                continue

            clean_queries = []
            seen_queries = set()

            for query in queries:

                if not isinstance(query, str):
                    continue

                query = query.strip()

                if not query or len(query) > 500:
                    continue

                query_key = query.casefold()

                if query_key in seen_queries:
                    continue

                seen_queries.add(query_key)
                clean_queries.append(query)

                if len(clean_queries) >= self.MAX_QUERIES_PER_PLATFORM:
                    break

            if clean_queries:
                normalized[platform] = clean_queries

        return normalized

    # --------------------------------------------------------
    # PLATFORM SEARCH
    # --------------------------------------------------------

    def _search_platform(
        self,
        platform: str,
        queries: list[str],
    ):

        started_at = time.perf_counter()

        results = []
        errors = []
        seen_urls = set()

        successful_queries = 0
        failed_queries = 0

        for search_query in queries:

            try:
                search_results = self.search_service.search(
                    search_query,
                    max_results=self.MAX_RESULTS_PER_QUERY,
                )

                if not isinstance(search_results, list):
                    raise RuntimeError(
                        "Invalid search result collection."
                    )

                successful_queries += 1

                for raw_result in search_results:

                    normalized_result = (
                        self._normalize_search_result(
                            raw_result,
                            platform,
                            search_query,
                        )
                    )

                    if normalized_result is None:
                        continue

                    result_url = normalized_result["url"]

                    if result_url in seen_urls:
                        continue

                    seen_urls.add(result_url)
                    results.append(normalized_result)

            except Exception as exc:

                failed_queries += 1

                errors.append({
                    "query": search_query,
                    "error_type": type(exc).__name__,
                })

                logger.warning(
                    "Platform search failed: "
                    "platform=%s error_type=%s",
                    platform,
                    type(exc).__name__,
                )

        duration_ms = (
            time.perf_counter() - started_at
        ) * 1000

        if results and errors:
            status = "partial_success"

        elif results:
            status = "success"

        elif errors and successful_queries:
            status = "partial_failure"

        elif errors:
            status = "failed"

        else:
            status = "no_results"

        platform_status = {
            "status": status,
            "results_found": len(results),
            "queries_attempted": len(queries),
            "queries_succeeded": successful_queries,
            "queries_failed": failed_queries,
            "duration_ms": round(duration_ms, 2),
            "duplicates_removed": 0,
            "errors": errors,
        }

        logger.info(
            "Platform search completed: "
            "platform=%s status=%s results=%d "
            "successful_queries=%d failed_queries=%d "
            "duration_ms=%.2f",
            platform,
            status,
            len(results),
            successful_queries,
            failed_queries,
            duration_ms,
        )

        return results, platform_status

    # --------------------------------------------------------
    # MAIN DISCOVERY METHOD
    # --------------------------------------------------------

    def discover(self, user_query: str):

        pipeline_started_at = time.perf_counter()

        query = self._validate_user_query(user_query)

        logger.info("Starting multi-platform discovery.")

        # ----------------------------------------------------
        # STAGE 1: QUERY UNDERSTANDING
        # ----------------------------------------------------

        stage_started_at = time.perf_counter()

        query_data = self.query_service.understand_query(query)

        if not isinstance(query_data, dict):
            raise RuntimeError(
                "Query understanding returned invalid data."
            )

        logger.info(
            "Query understanding completed in %.2f ms",
            (time.perf_counter() - stage_started_at) * 1000,
        )

        # ----------------------------------------------------
        # STAGE 2: PLATFORM QUERY GENERATION
        # ----------------------------------------------------

        stage_started_at = time.perf_counter()

        generated_queries = (
            self.platform_service.generate_queries(query_data)
        )

        platform_queries = self._normalize_platform_queries(
            generated_queries
        )

        logger.info(
            "Platform query generation completed: "
            "platforms=%d queries=%d duration_ms=%.2f",
            len(platform_queries),
            sum(len(items) for items in platform_queries.values()),
            (time.perf_counter() - stage_started_at) * 1000,
        )

        # ----------------------------------------------------
        # STAGE 3: INDEPENDENT PLATFORM SEARCH
        # ----------------------------------------------------

        discovery_results = []
        platform_status = {}

        # Global URL deduplication across platforms.
        globally_seen_urls = set()

        for platform, queries in platform_queries.items():

            platform_results, status = self._search_platform(
                platform,
                queries,
            )

            unique_platform_results = []
            duplicates_removed = 0

            for result in platform_results:

                result_url = result["url"]

                if result_url in globally_seen_urls:
                    duplicates_removed += 1
                    continue

                globally_seen_urls.add(result_url)

                unique_platform_results.append(result)

            status["results_found"] = len(unique_platform_results)

            status["duplicates_removed"] = duplicates_removed

            discovery_results.extend(unique_platform_results)

            platform_status[platform] = status

        # ----------------------------------------------------
        # STAGE 4: FINAL STATISTICS
        # ----------------------------------------------------

        total_duration_ms = (
            time.perf_counter() - pipeline_started_at
        ) * 1000

        total_queries = sum(
            item["queries_attempted"]
            for item in platform_status.values()
        )

        successful_queries = sum(
            item["queries_succeeded"]
            for item in platform_status.values()
        )

        failed_queries = sum(
            item["queries_failed"]
            for item in platform_status.values()
        )

        successful_platforms = sum(
            item["status"] in (
                "success",
                "partial_success",
            )
            for item in platform_status.values()
        )

        logger.info(
            "Discovery completed: "
            "platforms=%d successful_platforms=%d "
            "queries=%d successful_queries=%d "
            "failed_queries=%d results=%d duration_ms=%.2f",
            len(platform_status),
            successful_platforms,
            total_queries,
            successful_queries,
            failed_queries,
            len(discovery_results),
            total_duration_ms,
        )

        # ----------------------------------------------------
        # FINAL RESPONSE
        # ----------------------------------------------------

        return {
            "query": query,
            "query_understanding": query_data,
            "platform_queries": platform_queries,
            "total_search_results": len(discovery_results),
            "platform_status": platform_status,
            "discovery_results": discovery_results,

            "discovery_metrics": {
                "platforms_searched": len(platform_status),
                "successful_platforms": successful_platforms,
                "total_queries": total_queries,
                "successful_queries": successful_queries,
                "failed_queries": failed_queries,
                "total_results": len(discovery_results),
                "duration_ms": round(total_duration_ms, 2),
            },
        }