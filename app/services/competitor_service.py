
import asyncio
import logging
from urllib.parse import urlparse

from app.services.search_service import SearchService

logger = logging.getLogger(__name__)


class CompetitorService:

    def __init__(self):
        self.search = SearchService()

    async def research(
        self,
        business_name: str,
        industry: str,
        website_url: str,
    ) -> list[dict]:

        if not business_name or not industry:
            return []

        domain = urlparse(website_url).hostname or ""
        domain = domain.lower().removeprefix("www.")

        # Keep the search query within the allowed length.
        short_industry = " ".join(industry.split()[:8])[:100]
        short_business = " ".join(business_name.split()[:5])[:60]

        query = (
            f"{short_industry} competitors alternatives to "
            f"{short_business}"
        )[:150]

        try:
            results = await asyncio.to_thread(
                self.search.search,
                query,
                max_results=5,
                search_depth="basic",
            )

        except Exception:
            logger.exception("Competitor research failed.")
            return []

        if not isinstance(results, list):
            return []

        evidence = []

        for item in results:

            if not isinstance(item, dict):
                continue

            result_url = item.get("url", "")

            result_domain = (
                urlparse(result_url).hostname or ""
            ).lower().removeprefix("www.")

            # Exclude the submitted website itself.
            if result_domain == domain:
                continue

            evidence.append({
                "title": item.get("title", ""),
                "url": result_url,
                "content": item.get("content", "")[:2000],
            })

        return evidence
