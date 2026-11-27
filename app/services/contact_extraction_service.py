import re
from urllib.parse import urlparse, parse_qs, unquote


class ContactExtractionService:
    """
    Extracts explicitly published public contact information.

    Supported contact types:
    - Public social profile URLs
    - Public email addresses
    - Explicit WhatsApp contact links

    This service never generates or guesses contact information.
    """

    EMAIL_PATTERN = re.compile(
        r"(?<![A-Za-z0-9._%+-])"
        r"[A-Za-z0-9._%+-]+"
        r"@[A-Za-z0-9.-]+\.[A-Za-z]{2,}"
        r"(?![A-Za-z0-9._%+-])"
    )

    WHATSAPP_PATTERN = re.compile(
        r"https?://(?:"
        r"wa\.me/\d+(?:\?[^\s<>\"']*)?"
        r"|api\.whatsapp\.com/send\?[^\s<>\"']+"
        r")",
        re.IGNORECASE,
    )

    # Only allow known domains for each social platform.
    PLATFORM_DOMAINS = {
        "LinkedIn": {
            "linkedin.com",
        },
        "X": {
            "x.com",
            "twitter.com",
        },
        "YouTube": {
            "youtube.com",
            "youtu.be",
        },
        "Instagram": {
            "instagram.com",
        },
        "Facebook": {
            "facebook.com",
            "fb.com",
        },
        "Threads": {
            "threads.net",
        },
    }

    PLACEHOLDER_EMAIL_DOMAINS = {
        "example.com",
        "example.org",
        "example.net",
        "test.com",
        "invalid.com",
    }

    # ---------------------------------------------------------
    # 1. SAFE TEXT EXTRACTION
    # ---------------------------------------------------------

    @staticmethod
    def _get_content(candidate: dict) -> str:

        content = candidate.get("content", "")

        if not isinstance(content, str):
            return ""

        return content[:10000]

    # ---------------------------------------------------------
    # 2. VALIDATE SOCIAL PROFILE DOMAINS
    # ---------------------------------------------------------

    @staticmethod
    def _is_allowed_domain(hostname: str, allowed_domains: set) -> bool:

        if not hostname:
            return False

        hostname = hostname.lower().rstrip(".")

        return any(
            hostname == domain or hostname.endswith("." + domain)
            for domain in allowed_domains
        )

    @classmethod
    def _valid_profile_url(
        cls,
        url: str,
        platform: str,
    ) -> bool:

        if not isinstance(url, str) or not url.strip():
            return False

        allowed_domains = cls.PLATFORM_DOMAINS.get(platform)

        if not allowed_domains:
            return False

        try:
            parsed = urlparse(url.strip())

            if parsed.scheme.lower() != "https":
                return False

            if not parsed.hostname:
                return False

            if parsed.username or parsed.password:
                return False

            if parsed.port not in (None, 443):
                return False

            hostname = parsed.hostname.lower()

            if not cls._is_allowed_domain(hostname, allowed_domains):
                return False

            if any(ord(char) < 32 for char in url):
                return False

            if not parsed.path or parsed.path == "/":
                return False

            return True

        except (ValueError, TypeError):
            return False

    # ---------------------------------------------------------
    # 3. VALIDATE PUBLIC EMAIL ADDRESSES
    # ---------------------------------------------------------

    @classmethod
    def _valid_email(cls, email: str) -> bool:

        if not isinstance(email, str):
            return False

        email = email.strip().lower()

        if len(email) > 254:
            return False

        if not cls.EMAIL_PATTERN.fullmatch(email):
            return False

        if ".." in email:
            return False

        if email.startswith(".") or email.endswith("."):
            return False

        if email.count("@") != 1:
            return False

        local_part, domain = email.rsplit("@", 1)

        if len(local_part) > 64:
            return False

        if not local_part or not domain:
            return False

        if domain in cls.PLACEHOLDER_EMAIL_DOMAINS:
            return False

        if domain.startswith(".") or domain.endswith("."):
            return False

        domain_parts = domain.split(".")

        if len(domain_parts) < 2:
            return False

        if any(
            not part
            or len(part) > 63
            or part.startswith("-")
            or part.endswith("-")
            for part in domain_parts
        ):
            return False

        return True

    # ---------------------------------------------------------
    # 4. VALIDATE WHATSAPP LINKS
    # ---------------------------------------------------------

    @staticmethod
    def _valid_phone_number(phone: str) -> bool:

        if not isinstance(phone, str):
            return False

        # International number: 7 to 15 digits.
        # Do not invent or normalize missing digits.
        return bool(re.fullmatch(r"\d{7,15}", phone))

    @classmethod
    def _valid_whatsapp(cls, link: str) -> bool:

        if not isinstance(link, str) or not link.strip():
            return False

        try:
            parsed = urlparse(link.strip())

            if parsed.scheme.lower() != "https":
                return False

            if parsed.username or parsed.password:
                return False

            if parsed.port not in (None, 443):
                return False

            hostname = (parsed.hostname or "").lower()

            if hostname == "wa.me":

                phone = parsed.path.strip("/")

                if not cls._valid_phone_number(phone):
                    return False

                return True

            if hostname == "api.whatsapp.com":

                if parsed.path.rstrip("/") != "/send":
                    return False

                params = parse_qs(parsed.query)

                phone_values = params.get("phone", [])

                if len(phone_values) != 1:
                    return False

                return cls._valid_phone_number(phone_values[0])

            return False

        except (ValueError, TypeError):
            return False

    # ---------------------------------------------------------
    # 5. EXTRACT SOCIAL PROFILE URL
    # ---------------------------------------------------------

    def _extract_profile_link(self, candidate: dict) -> list:

        profile_url = candidate.get("url", "")

        platform = (
            candidate.get("actual_platform")
            or candidate.get("platform")
            or ""
        )

        if not isinstance(platform, str):
            return []

        platform = platform.strip()

        if not self._valid_profile_url(profile_url, platform):
            return []

        return [{
            "platform": platform,
            "link": profile_url.strip(),
        }]

    # ---------------------------------------------------------
    # 6. EXTRACT PUBLIC EMAIL ADDRESSES
    # ---------------------------------------------------------

    def _extract_emails(self, content: str) -> list:

        contacts = []

        if not content:
            return contacts

        matches = self.EMAIL_PATTERN.findall(content)

        for email in matches:

            email = email.lower().strip()

            if not self._valid_email(email):
                continue

            contacts.append({
                "platform": "Email",
                "link": f"mailto:{email}",
            })

        return contacts

    # ---------------------------------------------------------
    # 7. EXTRACT EXPLICIT WHATSAPP CONTACT LINKS
    # ---------------------------------------------------------

    def _extract_whatsapp_links(self, content: str) -> list:

        contacts = []

        if not content:
            return contacts

        matches = self.WHATSAPP_PATTERN.findall(content)

        for link in matches:

            link = link.rstrip(".,;:!?)\u005d}")

            if not self._valid_whatsapp(link):
                continue

            contacts.append({
                "platform": "WhatsApp",
                "link": link,
            })

        return contacts

    # ---------------------------------------------------------
    # 8. REMOVE DUPLICATE CONTACT LINKS
    # ---------------------------------------------------------

    @staticmethod
    def _deduplicate(contacts: list) -> list:

        unique_contacts = []
        seen = set()

        for contact in contacts:

            if not isinstance(contact, dict):
                continue

            platform = contact.get("platform", "")
            link = contact.get("link", "")

            if not platform or not link:
                continue

            key = (
                platform.strip().lower(),
                link.strip().rstrip("/").lower(),
            )

            if key in seen:
                continue

            seen.add(key)

            unique_contacts.append({
                "platform": platform,
                "link": link,
            })

        return unique_contacts

    # ---------------------------------------------------------
    # 9. MAIN CONTACT EXTRACTION PIPELINE
    # ---------------------------------------------------------

    def extract(self, candidate: dict) -> list:
        """
        Extract contact links explicitly present in a candidate's
        public search-result information.

        A discovered email or WhatsApp link is not independently
        verified as belonging to the person. It must be treated
        as publicly found contact information, not verified ownership.
        """

        if not isinstance(candidate, dict):
            return []

        contacts = []

        # A social profile is included only when its domain matches
        # the identified platform.
        contacts.extend(
            self._extract_profile_link(candidate)
        )

        # Extract only information explicitly present in source text.
        content = self._get_content(candidate)

        contacts.extend(
            self._extract_emails(content)
        )

        contacts.extend(
            self._extract_whatsapp_links(content)
        )

        return self._deduplicate(contacts)