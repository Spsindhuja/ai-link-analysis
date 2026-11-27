import httpx

from app.utils.validators import validate_url


class WebsiteFetchError(Exception):
    """Raised when website extraction fails."""


class WebsiteExtractor:
    MAX_CONTENT_SIZE = 2 * 1024 * 1024
    MAX_REDIRECTS = 5

    def __init__(self):
        self.timeout = httpx.Timeout(15.0)

    async def extract(self, url: str) -> dict:
        """Fetch website HTML safely and return its content."""

        try:
            current_url = validate_url(url)

            async with httpx.AsyncClient(
                timeout=self.timeout,
                follow_redirects=False,
                trust_env=False,
                headers={
                    "User-Agent": "Mozilla/5.0 (compatible; WebsiteAnalysisBot/1.0)"
                },
            ) as client:

                for _ in range(self.MAX_REDIRECTS + 1):
                    response = await client.get(current_url)

                    if response.status_code in {301, 302, 303, 307, 308}:
                        location = response.headers.get("location")

                        if not location:
                            raise WebsiteFetchError(
                                "Redirect response has no destination."
                            )

                        current_url = validate_url(
                            str(response.url.join(location))
                        )
                        continue

                    response.raise_for_status()

                    content_type = response.headers.get(
                        "content-type", ""
                    ).lower()

                    if "text/html" not in content_type:
                        raise WebsiteFetchError(
                            "The provided URL does not return an HTML page."
                        )

                    if len(response.content) > self.MAX_CONTENT_SIZE:
                        raise WebsiteFetchError(
                            "Website content exceeds the allowed size."
                        )

                    return {
                        "requested_url": url,
                        "final_url": str(response.url),
                        "status_code": response.status_code,
                        "html": response.text,
                    }

                raise WebsiteFetchError("Too many redirects.")

        except httpx.TimeoutException as exc:
            raise WebsiteFetchError("Website request timed out.") from exc

        except httpx.HTTPStatusError as exc:
            raise WebsiteFetchError(
                f"Website returned HTTP {exc.response.status_code}."
            ) from exc

        except httpx.RequestError as exc:
            raise WebsiteFetchError(
                "Unable to connect to the website."
            ) from exc