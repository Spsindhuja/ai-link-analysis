import re

from urllib.parse import (
    urlparse,
    urlunparse,
    parse_qsl,
    urlencode,
    unquote,
)


class ProfileValidationService:
    """
    Validates publicly accessible social profile URL structures.

    IMPORTANT:
    Structural validation does not prove:
    - That the profile currently exists.
    - That the profile belongs to the extracted person.
    - That the account is operated by an individual.
    - That the profile is publicly accessible at validation time.

    Those checks require additional evidence and, where available,
    authorized platform-level verification.
    """

    SUPPORTED_HOSTS = {
        "linkedin.com": "LinkedIn",
        "x.com": "X",
        "twitter.com": "X",
        "instagram.com": "Instagram",
        "facebook.com": "Facebook",
        "youtube.com": "YouTube",
        "threads.net": "Threads",
    }

    RESERVED_PATHS = {
        "x.com": {
            "home", "explore", "search", "i", "settings",
            "intent", "share", "login", "logout",
            "notifications", "messages", "compose",
            "hashtag", "tos", "privacy",
        },
        "twitter.com": {
            "home", "explore", "search", "i", "settings",
            "intent", "share", "login", "logout",
            "notifications", "messages", "compose",
            "hashtag", "tos", "privacy",
        },
        "instagram.com": {
            "p", "reel", "reels", "stories", "explore",
            "accounts", "direct", "about", "developer",
            "legal", "privacy", "terms", "challenge",
        },
        "threads.net": {
            "search", "login", "directory", "about",
            "privacy", "terms", "activity",
        },
        "facebook.com": {
            "watch", "groups", "events", "marketplace",
            "gaming", "pages", "help", "login", "share",
            "photo", "photos", "videos", "reel",
            "business", "privacy", "settings",
        },
        "youtube.com": {
            "watch", "shorts", "playlist", "results",
            "feed", "gaming", "live", "premium",
            "channel", "c", "user", "about",
            "account", "signin", "results",
        },
    }

    MAX_URL_LENGTH = 2048

    def _parse_url(self, url: str):
        """
        Parse and validate a supported HTTPS social platform URL.

        Returns:
            (parsed_url, canonical_host) when valid.
            None when invalid.
        """

        if not isinstance(url, str):
            return None

        url = url.strip()

        if not url or len(url) > self.MAX_URL_LENGTH:
            return None

        # Reject control characters and backslashes.
        if any(ord(char) < 32 or ord(char) == 127 for char in url):
            return None

        if "\\" in url:
            return None

        try:
            parsed = urlparse(url)

            if parsed.scheme.lower() != "https":
                return None

            if not parsed.netloc or not parsed.hostname:
                return None

            # Reject embedded credentials.
            if parsed.username is not None or parsed.password is not None:
                return None

            # Reject unusual ports.
            if parsed.port not in (None, 443):
                return None

            hostname = parsed.hostname.lower().rstrip(".")

            # Normalize internationalized hostnames.
            try:
                hostname = hostname.encode("idna").decode("ascii")
            except UnicodeError:
                return None

            if hostname.startswith("www."):
                hostname = hostname[4:]

            # Normalize supported mobile Facebook host.
            if hostname == "m.facebook.com":
                hostname = "facebook.com"

            if hostname not in self.SUPPORTED_HOSTS:
                return None

            # Reject encoded path separators to prevent ambiguous paths.
            if re.search(r"%(?:2f|5c)", parsed.path, re.IGNORECASE):
                return None

            return parsed, hostname

        except (ValueError, TypeError, UnicodeError):
            return None

    def detect_platform(self, url: str):
        """Return the platform name for a supported URL."""

        result = self._parse_url(url)

        if not result:
            return None

        _, host = result

        return self.SUPPORTED_HOSTS.get(host)

    def _get_path_parts(self, parsed):
        """Return safely decoded and normalized URL path components."""

        try:
            decoded_path = unquote(parsed.path)
        except (ValueError, UnicodeError):
            return []

        return [
            part.strip()
            for part in decoded_path.strip("/").split("/")
            if part.strip()
        ]

    def _is_valid_username(self, username: str, platform: str):
        """Validate platform-specific username formats."""

        if not isinstance(username, str) or not username:
            return False

        if platform == "X":
            return (
                len(username) <= 15
                and re.fullmatch(r"[A-Za-z0-9_]{1,15}", username)
                is not None
            )

        if platform == "Instagram":
            return (
                len(username) <= 30
                and re.fullmatch(r"[A-Za-z0-9._]{1,30}", username)
                is not None
                and not username.startswith(".")
                and not username.endswith(".")
                and ".." not in username
            )

        if platform == "Threads":
            return (
                len(username) <= 30
                and re.fullmatch(r"[A-Za-z0-9._]{1,30}", username)
                is not None
                and not username.startswith(".")
                and not username.endswith(".")
                and ".." not in username
            )

        return False

    def _is_individual_profile_structure(self, parsed, host: str):
        """
        Check whether the URL matches a supported individual-profile
        URL pattern.

        This is structural validation, not identity verification.
        """

        parts = self._get_path_parts(parsed)

        if not parts:
            return False

        platform = self.SUPPORTED_HOSTS[host]

        # LinkedIn individual profiles:
        # linkedin.com/in/username
        if platform == "LinkedIn":

            return (
                len(parts) == 2
                and parts[0].lower() == "in"
                and len(parts[1]) <= 100
                and re.fullmatch(
                    r"[A-Za-z0-9_-]+",
                    parts[1],
                ) is not None
            )

        # X / Twitter individual profiles:
        # x.com/username
        if platform == "X":

            username = parts[0]

            return (
                len(parts) == 1
                and username.lower() not in self.RESERVED_PATHS[host]
                and self._is_valid_username(username, "X")
            )

        # Instagram individual-profile URL structure:
        # instagram.com/username
        if platform == "Instagram":

            username = parts[0]

            return (
                len(parts) == 1
                and username.lower() not in self.RESERVED_PATHS[host]
                and self._is_valid_username(username, "Instagram")
            )

        # Threads individual-profile URL structure:
        # threads.net/@username
        if platform == "Threads":

            username = parts[0]

            if username.startswith("@"):
                username = username[1:]

            return (
                len(parts) == 1
                and username.lower() not in self.RESERVED_PATHS[host]
                and self._is_valid_username(username, "Threads")
            )

        # YouTube individual creator channel:
        # youtube.com/@username
        if platform == "YouTube":

            username = parts[0]

            return (
                len(parts) == 1
                and username.startswith("@")
                and len(username) > 1
                and len(username) <= 31
                and re.fullmatch(
                    r"@[A-Za-z0-9._-]+",
                    username,
                ) is not None
            )

        # Facebook:
        # facebook.com/people/Name/123456
        # facebook.com/profile.php?id=123456
        #
        # Generic username URLs are intentionally rejected because
        # they may represent a person, business, or public page.

        if platform == "Facebook":

            if (
                len(parts) == 3
                and parts[0].lower() == "people"
                and bool(parts[1])
                and len(parts[1]) <= 100
                and parts[2].isdigit()
            ):
                return True

            if (
                len(parts) == 1
                and parts[0].lower() == "profile.php"
            ):

                parameters = parse_qsl(
                    parsed.query,
                    keep_blank_values=True,
                )

                profile_ids = [
                    value
                    for key, value in parameters
                    if key.lower() == "id"
                ]

                return (
                    len(profile_ids) == 1
                    and profile_ids[0].isdigit()
                )

        return False

    def is_individual_profile(self, url: str):
        """
        Backward-compatible Boolean profile structure check.
        """

        result = self._parse_url(url)

        if not result:
            return False

        parsed, host = result

        return self._is_individual_profile_structure(
            parsed,
            host,
        )

    def normalize_url(self, url: str):
        """
        Return a canonical profile URL.

        Tracking parameters and fragments are removed.
        Facebook profile IDs are preserved.
        """

        result = self._parse_url(url)

        if not result:
            return None

        parsed, host = result

        if not self._is_individual_profile_structure(parsed, host):
            return None

        parts = self._get_path_parts(parsed)

        # Normalize path casing only where appropriate.
        path = "/" + "/".join(parts)

        platform = self.SUPPORTED_HOSTS[host]

        if platform == "LinkedIn":
            path = "/" + parts[0].lower() + "/" + parts[1]

        query = ""

        if platform == "Facebook" and parts[0].lower() == "profile.php":

            parameters = parse_qsl(
                parsed.query,
                keep_blank_values=True,
            )

            profile_ids = [
                value
                for key, value in parameters
                if key.lower() == "id"
            ]

            if len(profile_ids) != 1 or not profile_ids[0].isdigit():
                return None

            query = urlencode({"id": profile_ids[0]})

        return urlunparse((
            "https",
            host,
            path,
            "",
            query,
            "",
        ))

    def validate_profile(self, url: str):
        """
        Return detailed validation information for a profile URL.
        """

        result = self._parse_url(url)

        if not result:
            return {
                "valid": False,
                "platform": None,
                "normalized_url": None,
                "validation_level": "invalid",
                "reason": "Unsupported, malformed, or unsafe URL.",
            }

        parsed, host = result

        platform = self.SUPPORTED_HOSTS[host]

        if not self._is_individual_profile_structure(parsed, host):
            return {
                "valid": False,
                "platform": platform,
                "normalized_url": None,
                "validation_level": "invalid",
                "reason": "URL does not match a supported individual-profile structure.",
            }

        normalized_url = self.normalize_url(url)

        if not normalized_url:
            return {
                "valid": False,
                "platform": platform,
                "normalized_url": None,
                "validation_level": "invalid",
                "reason": "Profile URL normalization failed.",
            }

        return {
            "valid": True,
            "platform": platform,
            "normalized_url": normalized_url,
            "validation_level": "structural_only",
            "reason": (
                "URL structure is valid. Account ownership and "
                "individual identity have not been independently verified."
            ),
        }

    def validate_results(self, results: list):
        """
        Validate search results and remove duplicate profile URLs.

        Invalid results are excluded.
        Original input dictionaries are not modified.
        """

        validated = []
        seen_urls = set()

        if not isinstance(results, list):
            return validated

        for item in results:

            if not isinstance(item, dict):
                continue

            validation = self.validate_profile(
                item.get("url", "")
            )

            if not validation["valid"]:
                continue

            normalized_url = validation["normalized_url"]

            if normalized_url in seen_urls:
                continue

            seen_urls.add(normalized_url)

            validated.append({
                **item,
                "url": normalized_url,
                "actual_platform": validation["platform"],
                "profile_url_valid": True,
                "validation_level": validation["validation_level"],
                "validation_reason": validation["reason"],
            })

        return validated