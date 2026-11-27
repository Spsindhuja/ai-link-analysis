import logging
import re

from copy import deepcopy
from urllib.parse import urlparse, parse_qs

from app.services.contact_extraction_service import ContactExtractionService
from app.services.profile_validation_service import ProfileValidationService


logger = logging.getLogger(__name__)


class ProspectResponseBuilder:
    """
    Builds the final evidence-supported prospect discovery response.

    Responsibilities:
    - Verify extracted name and location against source evidence.
    - Require a structurally valid individual-profile URL.
    - Match profile URLs to their declared social platforms.
    - Validate email and WhatsApp contact links.
    - Include only supported contact information.
    - Deduplicate profile URLs and contact links.
    - Avoid merging different people based on similar names.
    - Return the required API response structure.

    IMPORTANT:
    URL structure validation does not prove account ownership.
    Contact extraction does not independently prove that an
    email address or WhatsApp number belongs to the prospect.
    """

    ALLOWED_PLATFORMS = {
        "LinkedIn",
        "X",
        "YouTube",
        "Instagram",
        "WhatsApp",
        "Facebook",
        "Email",
        "Threads",
    }

    SOCIAL_PLATFORM_NAMES = {
        "linkedin": "LinkedIn",
        "x": "X",
        "twitter": "X",
        "youtube": "YouTube",
        "instagram": "Instagram",
        "facebook": "Facebook",
        "threads": "Threads",
        "whatsapp": "WhatsApp",
        "email": "Email",
    }

    EMAIL_PATTERN = re.compile(
        r"^[A-Za-z0-9.!#$%&'*+/=?^_`{|}~-]+"
        r"@[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?"
        r"(?:\.[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?)+$"
    )

    PLACEHOLDER_EMAIL_DOMAINS = {
        "example.com",
        "example.org",
        "example.net",
        "test.com",
        "invalid.com",
        "localhost",
    }

    def __init__(self):
        self.contact_service = ContactExtractionService()
        self.profile_service = ProfileValidationService()

    # ---------------------------------------------------------
    # 1. NORMALIZE TEXT
    # ---------------------------------------------------------

    @staticmethod
    def _normalize_text(value: str) -> str:

        if not isinstance(value, str):
            return ""

        value = value.casefold()
        value = value.replace("’", "'")

        value = re.sub(r"\s+", " ", value)
        value = re.sub(r"[^\w\s@.'-]", " ", value)
        value = re.sub(r"\s+", " ", value)

        return value.strip()

    # ---------------------------------------------------------
    # 2. VERIFY EXACT SOURCE EVIDENCE
    # ---------------------------------------------------------

    @classmethod
    def _evidence_exists(
        cls,
        evidence: str,
        source: str,
    ) -> bool:

        if not isinstance(evidence, str):
            return False

        if not isinstance(source, str):
            return False

        evidence = cls._normalize_text(evidence)
        source = cls._normalize_text(source)

        return bool(evidence and source and evidence in source)

    # ---------------------------------------------------------
    # 3. VERIFY THAT A VALUE IS SUPPORTED BY EVIDENCE
    # ---------------------------------------------------------

    @classmethod
    def _value_supported(
        cls,
        value: str,
        evidence: str,
    ) -> bool:

        if not isinstance(value, str):
            return False

        if not isinstance(evidence, str):
            return False

        value = cls._normalize_text(value)
        evidence = cls._normalize_text(evidence)

        return bool(value and evidence and value in evidence)

    # ---------------------------------------------------------
    # 4. VALIDATE PERSON NAME
    # ---------------------------------------------------------

    @staticmethod
    def _valid_person_name(name: str) -> bool:

        if not isinstance(name, str):
            return False

        name = name.strip()

        if len(name) < 2 or len(name) > 100:
            return False

        if any(ord(char) < 32 for char in name):
            return False

        if re.search(
            r"@|https?://|www\.|\d|\.com\b",
            name,
            re.IGNORECASE,
        ):
            return False

        if not re.search(r"[^\W\d_]", name, re.UNICODE):
            return False

        if len(name.split()) < 2:
            return False

        # Reject obvious organization and generic page names.
        organization_terms = {
            "llc",
            "inc",
            "ltd",
            "limited",
            "corporation",
            "company",
            "agency",
            "association",
            "club",
            "foundation",
            "organization",
            "official",
            "news",
            "media",
            "team",
        }

        name_words = {
            word.casefold().strip(".,")
            for word in name.split()
        }

        if name_words.intersection(organization_terms):
            return False

        return True

    # ---------------------------------------------------------
    # 5. VERIFY IDENTITY AND LOCATION EVIDENCE
    # ---------------------------------------------------------

    @classmethod
    def _has_verified_identity(cls, candidate: dict) -> bool:

        if not isinstance(candidate, dict):
            return False

        if candidate.get("name_verified") is not True:
            return False

        if candidate.get("location_verified") is not True:
            return False

        # Reject explicitly classified organizations.
        entity_type = candidate.get("entity_type")

        if isinstance(entity_type, str):
            if entity_type.strip().casefold() not in {
                "individual",
                "person",
                "human",
            }:
                return False

        name = candidate.get("person_name")
        location = candidate.get("location")

        name_evidence = candidate.get("name_evidence")
        location_evidence = candidate.get("location_evidence")

        if not all(
            isinstance(value, str) and value.strip()
            for value in (
                name,
                location,
                name_evidence,
                location_evidence,
            )
        ):
            return False

        name = name.strip()
        location = location.strip()

        if not cls._valid_person_name(name):
            return False

        if len(location) < 2 or len(location) > 150:
            return False

        if any(ord(char) < 32 for char in location):
            return False

        # Evidence must come from this candidate's own source.
        title = candidate.get("title", "")
        content = candidate.get("content", "")

        if not isinstance(title, str):
            title = ""

        if not isinstance(content, str):
            content = ""

        source = title + "\n" + content

        if not source.strip():
            return False

        if not cls._evidence_exists(name_evidence, source):
            return False

        if not cls._evidence_exists(location_evidence, source):
            return False

        if not cls._value_supported(name, name_evidence):
            return False

        if not cls._value_supported(location, location_evidence):
            return False

        return True

    # ---------------------------------------------------------
    # 6. VALIDATE PROFILE URL
    # ---------------------------------------------------------

    def _validate_profile_url(self, url: str) -> bool:

        if not isinstance(url, str) or not url.strip():
            return False

        validation = self.profile_service.validate_profile(url)

        return (
            isinstance(validation, dict)
            and validation.get("valid") is True
        )

    # ---------------------------------------------------------
    # 7. NORMALIZE PROFILE URL
    # ---------------------------------------------------------

    def _normalize_url(self, url: str) -> str:

        if not isinstance(url, str):
            return ""

        return self.profile_service.normalize_url(url) or ""

    # ---------------------------------------------------------
    # 8. VALIDATE PROFILE PLATFORM
    # ---------------------------------------------------------

    def _get_verified_platform(self, candidate: dict):

        if not isinstance(candidate, dict):
            return None

        url = candidate.get("url", "")

        if not self._validate_profile_url(url):
            return None

        actual_platform = self.profile_service.detect_platform(url)

        if not actual_platform:
            return None

        declared_platform = (
            candidate.get("actual_platform")
            or candidate.get("platform")
        )

        if declared_platform:
            if not isinstance(declared_platform, str):
                return None

            declared_platform = declared_platform.strip()

            normalized_declared = self.SOCIAL_PLATFORM_NAMES.get(
                declared_platform.casefold()
            )

            if normalized_declared != actual_platform:
                return None

        return actual_platform

    # ---------------------------------------------------------
    # 9. VALIDATE EMAIL
    # ---------------------------------------------------------

    @classmethod
    def _validate_email(cls, link: str):

        if not isinstance(link, str):
            return None

        link = link.strip()

        if len(link) > 320:
            return None

        if any(ord(char) < 32 for char in link):
            return None

        if not link.lower().startswith("mailto:"):
            return None

        email_part = link[7:]

        # Reject query strings and multiple addresses.
        if "?" in email_part or "#" in email_part:
            return None

        if "," in email_part or ";" in email_part:
            return None

        if not cls.EMAIL_PATTERN.fullmatch(email_part):
            return None

        local_part, domain = email_part.rsplit("@", 1)

        if len(local_part) > 64 or len(domain) > 253:
            return None

        if ".." in local_part or ".." in domain:
            return None

        if domain.casefold() in cls.PLACEHOLDER_EMAIL_DOMAINS:
            return None

        return {
            "platform": "Email",
            "link": "mailto:" + email_part,
        }

    # ---------------------------------------------------------
    # 10. VALIDATE WHATSAPP
    # ---------------------------------------------------------

    @staticmethod
    def _validate_whatsapp(link: str):

        if not isinstance(link, str):
            return None

        link = link.strip()

        if len(link) > 2048:
            return None

        try:
            parsed = urlparse(link)

            if parsed.scheme.lower() != "https":
                return None

            if parsed.username or parsed.password:
                return None

            if parsed.port not in (None, 443):
                return None

            hostname = (parsed.hostname or "").lower()

            if hostname not in {
                "wa.me",
                "api.whatsapp.com",
                "web.whatsapp.com",
            }:
                return None

            if hostname == "wa.me":

                phone = parsed.path.strip("/")

                if not phone.isdigit():
                    return None

                if not 7 <= len(phone) <= 15:
                    return None

            elif hostname == "api.whatsapp.com":

                if parsed.path.rstrip("/") != "/send":
                    return None

                phone_values = parse_qs(parsed.query).get("phone", [])

                if len(phone_values) != 1:
                    return None

                phone = phone_values[0]

                if not phone.isdigit() or not 7 <= len(phone) <= 15:
                    return None

            else:
                # Do not accept generic WhatsApp homepage links
                # as an individual's contact method.
                return None

            return {
                "platform": "WhatsApp",
                "link": link,
            }

        except (ValueError, TypeError):
            return None

    # ---------------------------------------------------------
    # 11. VALIDATE SOCIAL PROFILE CONTACT LINKS
    # ---------------------------------------------------------

    def _validate_social_link(self, platform: str, link: str):

        if not isinstance(platform, str) or not isinstance(link, str):
            return None

        platform = platform.strip()
        link = link.strip()

        if platform not in self.ALLOWED_PLATFORMS:
            return None

        if not link or len(link) > 2048:
            return None

        if any(ord(char) < 32 for char in link):
            return None

        if platform == "Email":
            return self._validate_email(link)

        if platform == "WhatsApp":
            return self._validate_whatsapp(link)

        # Google is deliberately excluded because a Google
        # search result is not an individual's social profile.
        validation = self.profile_service.validate_profile(link)

        if not validation.get("valid"):
            return None

        if validation.get("platform") != platform:
            return None

        return {
            "platform": platform,
            "link": validation["normalized_url"],
        }

    # ---------------------------------------------------------
    # 12. VALIDATE ANY CONTACT LINK
    # ---------------------------------------------------------

    def _validate_contact_link(self, item: dict):

        if not isinstance(item, dict):
            return None

        return self._validate_social_link(
            item.get("platform"),
            item.get("link"),
        )

    # ---------------------------------------------------------
    # 13. CHECK CONTACT EVIDENCE
    # ---------------------------------------------------------

    @staticmethod
    def _get_candidate_source(candidate: dict) -> str:

        title = candidate.get("title", "")
        content = candidate.get("content", "")

        if not isinstance(title, str):
            title = ""

        if not isinstance(content, str):
            content = ""

        return title + "\n" + content

    @classmethod
    def _contact_supported_by_source(
        cls,
        contact: dict,
        candidate: dict,
    ) -> bool:
        """
        Require extracted contact details to appear in the
        candidate's own source text.

        This does not independently prove account ownership.
        """

        if not isinstance(contact, dict):
            return False

        link = contact.get("link")

        if not isinstance(link, str):
            return False

        source = cls._get_candidate_source(candidate)

        if not source.strip():
            return False

        if contact.get("platform") == "Email":
            evidence_value = link.removeprefix("mailto:")

        elif contact.get("platform") == "WhatsApp":
            parsed = urlparse(link)

            if parsed.hostname == "wa.me":
                evidence_value = parsed.path.strip("/")

            else:
                phone_values = parse_qs(parsed.query).get("phone", [])

                evidence_value = phone_values[0] if phone_values else ""

        else:
            # The social profile URL itself is already validated
            # as the candidate's primary profile.
            return True

        return cls._evidence_exists(evidence_value, source)

    # ---------------------------------------------------------
    # 14. EXTRACT AND VALIDATE CONTACT INFORMATION
    # ---------------------------------------------------------

    def _get_valid_contacts(self, candidate: dict) -> list:

        if not isinstance(candidate, dict):
            return []

        contacts = []

        try:
            extracted = self.contact_service.extract(candidate)

            if not isinstance(extracted, list):
                extracted = []

        except Exception:
            logger.exception("Contact extraction failed.")
            extracted = []

        for item in extracted:

            validated = self._validate_contact_link(item)

            if not validated:
                continue

            if not self._contact_supported_by_source(
                validated,
                candidate,
            ):
                continue

            contacts.append(validated)

        # Include the verified primary social profile.
        profile_platform = self._get_verified_platform(candidate)

        profile_url = candidate.get("url", "")

        if profile_platform and profile_url:

            normalized_url = self._normalize_url(profile_url)

            if normalized_url:
                contacts.append({
                    "platform": profile_platform,
                    "link": normalized_url,
                })

        # Remove duplicate contacts.
        unique_contacts = []
        seen_contacts = set()

        for contact in contacts:

            key = (
                contact["platform"].casefold(),
                contact["link"].casefold(),
            )

            if key in seen_contacts:
                continue

            seen_contacts.add(key)
            unique_contacts.append(contact)

        return unique_contacts

    # ---------------------------------------------------------
    # 15. BUILD FINAL API RESPONSE
    # ---------------------------------------------------------

    def build(self, query: str, candidates: list) -> dict:
        """
        Construct the final response in the required API format.

        Returns only:
        success, query, total_prospects, prospects.
        """

        if not isinstance(query, str):
            query = ""

        query = query.strip()

        if not isinstance(candidates, list):
            candidates = []

        prospects = []
        seen_profiles = set()

        for candidate in candidates:

            if not isinstance(candidate, dict):
                continue

            try:
                # Require evidence-backed person and location.
                if not self._has_verified_identity(candidate):
                    continue

                # Require structurally valid profile and matching
                # platform metadata.
                platform = self._get_verified_platform(candidate)

                if not platform:
                    continue

                profile_url = candidate.get("url", "")

                normalized_url = self._normalize_url(profile_url)

                if not normalized_url:
                    continue

                # Deduplicate only by profile URL.
                # Never merge people based on names alone.
                if normalized_url in seen_profiles:
                    continue

                name = candidate["person_name"].strip()
                location = candidate["location"].strip()

                contacts = self._get_valid_contacts(candidate)

                # Require at least the primary profile link.
                if not contacts:
                    continue

                # Mark as seen only after all checks succeed.
                seen_profiles.add(normalized_url)

                prospects.append({
                    "name": name,
                    "location": location,
                    "social_link": contacts,
                })

            except Exception:
                # A malformed candidate must not crash the
                # entire discovery response.
                logger.exception(
                    "Skipping malformed prospect candidate."
                )
                continue

        return {
            "success": True,
            "query": query,
            "total_prospects": len(prospects),
            "prospects": prospects,
        }