import re
import unicodedata

from copy import deepcopy
from urllib.parse import (
    urlparse,
    urlunparse,
    parse_qsl,
    urlencode,
)


class DeduplicationService:
    """
    Safely removes duplicate prospect profiles.

    Deduplication is based on normalized profile URLs.

    Names are normalized for comparison or analysis but are
    never used alone to merge two different individuals.
    """

    TRACKING_PARAMETERS = {
        "fbclid",
        "gclid",
        "dclid",
        "msclkid",
        "mc_cid",
        "mc_eid",
        "ref_src",
        "ref_url",
    }

    def normalize_url(self, url: str) -> str:
        """
        Normalize a URL without removing meaningful profile
        identifiers or query parameters.

        Returns an empty string for invalid or unsupported URLs.
        """

        if not isinstance(url, str):
            return ""

        url = url.strip()

        if not url or len(url) > 2048:
            return ""

        try:
            parsed = urlparse(url)

            # Only web URLs are accepted.
            if parsed.scheme.lower() not in {"http", "https"}:
                return ""

            if not parsed.hostname:
                return ""

            # Reject embedded credentials.
            if parsed.username or parsed.password:
                return ""

            hostname = parsed.hostname.lower()

            # Normalize internationalized domain names.
            try:
                hostname = hostname.encode("idna").decode("ascii")
            except UnicodeError:
                return ""

            # Remove the common www prefix.
            if hostname.startswith("www."):
                hostname = hostname[4:]

            # Validate port.
            try:
                port = parsed.port
            except ValueError:
                return ""

            # Remove standard ports.
            if port == 80 and parsed.scheme.lower() == "http":
                port = None

            if port == 443 and parsed.scheme.lower() == "https":
                port = None

            netloc = hostname

            if port is not None:
                netloc = f"{hostname}:{port}"

            # Normalize duplicate and trailing slashes.
            path = re.sub(r"/+", "/", parsed.path)

            if path != "/":
                path = path.rstrip("/")

            # Preserve meaningful query parameters such as
            # Facebook profile.php?id=123456.
            query_parameters = []

            for key, value in parse_qsl(
                parsed.query,
                keep_blank_values=True,
            ):
                key_lower = key.lower()

                is_tracking = (
                    key_lower in self.TRACKING_PARAMETERS
                    or key_lower.startswith("utm_")
                )

                if not is_tracking:
                    query_parameters.append((key, value))

            # Stable ordering makes equivalent URLs identical.
            query_parameters.sort(key=lambda item: (item[0], item[1]))

            normalized_query = urlencode(query_parameters)

            # Fragments do not identify a different profile.
            normalized_url = urlunparse((
                parsed.scheme.lower(),
                netloc,
                path,
                "",
                normalized_query,
                "",
            ))

            return normalized_url

        except (ValueError, TypeError, UnicodeError):
            return ""

    def normalize_name(self, name: str) -> str:
        """
        Normalize a person's name for comparison.

        This method is not used as the sole deduplication key.
        """

        if not isinstance(name, str):
            return ""

        name = unicodedata.normalize("NFKC", name)

        name = name.casefold().strip()

        name = re.sub(r"\s+", " ", name)

        # Preserve Unicode letters and numbers.
        characters = []

        for character in name:
            category = unicodedata.category(character)

            if category.startswith(("L", "N")) or character.isspace():
                characters.append(character)

        return "".join(characters).strip()

    def deduplicate(self, candidates: list) -> list:
        """
        Remove duplicate candidates using normalized profile URLs.

        Invalid candidates and invalid profile URLs are skipped.

        Original candidate dictionaries are not modified.
        """

        if not isinstance(candidates, list):
            return []

        unique_candidates = []
        seen_urls = set()

        for candidate in candidates:

            if not isinstance(candidate, dict):
                continue

            url = candidate.get("url", "")

            normalized_url = self.normalize_url(url)

            # A candidate without a valid URL cannot be safely
            # identified as a unique public profile.
            if not normalized_url:
                continue

            if normalized_url in seen_urls:
                continue

            seen_urls.add(normalized_url)

            # Avoid modifying the original search-result object.
            cleaned_candidate = deepcopy(candidate)

            cleaned_candidate["url"] = normalized_url

            unique_candidates.append(cleaned_candidate)

        return unique_candidates

    def get_deduplication_stats(
        self,
        original_candidates: list,
        unique_candidates: list,
    ) -> dict:
        """
        Return basic deduplication statistics.
        """

        original_count = (
            len(original_candidates)
            if isinstance(original_candidates, list)
            else 0
        )

        unique_count = (
            len(unique_candidates)
            if isinstance(unique_candidates, list)
            else 0
        )

        return {
            "original_count": original_count,
            "unique_count": unique_count,
            "duplicates_removed": max(
                0,
                original_count - unique_count,
            ),
        }