import re
from typing import List, Optional, Literal, ClassVar
from urllib.parse import urlparse, unquote

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    field_validator,
    model_validator,
)


# ============================================================
# COMMON CONFIGURATION
# ============================================================

class StrictBaseModel(BaseModel):
    model_config = ConfigDict(
        extra="forbid",
        str_strip_whitespace=True,
        validate_assignment=True,
    )


# ============================================================
# WEBSITE ANALYSIS SCHEMAS
# Preserved to avoid breaking existing functionality.
# ============================================================

class WebsiteAnalysisRequest(StrictBaseModel):
    url: str = Field(..., description="Website URL")

    @field_validator("url")
    @classmethod
    def validate_website_url(cls, value):
        parsed = urlparse(value)

        if parsed.scheme not in ("http", "https"):
            raise ValueError("Website URL must use HTTP or HTTPS.")

        if not parsed.hostname or "." not in parsed.hostname:
            raise ValueError("A valid website hostname is required.")

        if parsed.username or parsed.password:
            raise ValueError("Website URL cannot contain credentials.")

        return value


class BusinessOverview(StrictBaseModel):
    business_name: str = Field(..., min_length=1, max_length=200)
    business_description: str = Field(..., min_length=1, max_length=2000)
    industry: str = Field(..., min_length=1, max_length=150)
    business_model: str = Field(..., min_length=1, max_length=500)


class Competitor(StrictBaseModel):
    name: str = Field(..., min_length=1, max_length=200)
    website: Optional[str] = None
    description: str = Field(..., min_length=1, max_length=2000)
    competitive_advantage: str = Field(..., min_length=1, max_length=1000)


class SEORecommendation(StrictBaseModel):
    category: str = Field(..., min_length=1, max_length=100)
    issue: str = Field(..., min_length=1, max_length=1000)
    recommendation: str = Field(..., min_length=1, max_length=2000)
    priority: Literal["low", "medium", "high", "critical"]


class TargetAudience(StrictBaseModel):
    primary_customers: List[str] = Field(..., min_length=1)
    customer_needs: List[str] = Field(..., min_length=1)
    geographic_focus: List[str] = Field(..., min_length=1)


class Service(StrictBaseModel):
    name: str = Field(..., min_length=1, max_length=200)
    description: str = Field(..., min_length=1, max_length=2000)


class WebsiteAnalysisResponse(StrictBaseModel):
    success: bool = True
    website_url: str
    business_overview: BusinessOverview
    target_audience: TargetAudience
    services: List[Service]
    competitors: List[Competitor]
    seo_recommendations: List[SEORecommendation]
    suggested_search_queries: List[str]
    analysis_summary: str = Field(..., min_length=1)
    confidence_score: float = Field(..., ge=0, le=1)


# ============================================================
# PROSPECT DISCOVERY REQUEST
# ============================================================

class ProspectDiscoveryRequest(StrictBaseModel):
    query: str = Field(
        ...,
        min_length=5,
        max_length=500,
        description="Natural language prospect discovery query",
        examples=[
            "Football lovers in Washington DC in USA",
            "Digital marketing agency owners in New York USA",
            "Startup founders in London UK",
        ],
    )

    @field_validator("query")
    @classmethod
    def validate_query(cls, value):
        if not value.strip():
            raise ValueError("Query cannot be empty.")

        if not re.search(r"[a-zA-Z]", value):
            raise ValueError("Query must contain meaningful text.")

        return value


# ============================================================
# SUPPORTED PLATFORMS
# ============================================================

SupportedPlatform = Literal[
    "Google",
    "LinkedIn",
    "X",
    "YouTube",
    "Instagram",
    "WhatsApp",
    "Facebook",
    "Email",
    "Threads",
]


# ============================================================
# SOCIAL LINK VALIDATION
# ============================================================

class SocialLink(StrictBaseModel):
    platform: SupportedPlatform
    link: str = Field(..., min_length=1, max_length=2048)

    PLATFORM_DOMAINS: ClassVar[dict[str, set[str]]] = {
        "Google": {"google.com"},
        "LinkedIn": {"linkedin.com"},
        "X": {"x.com", "twitter.com"},
        "YouTube": {"youtube.com", "youtu.be"},
        "Instagram": {"instagram.com"},
        "WhatsApp": {
            "wa.me",
            "api.whatsapp.com",
            "web.whatsapp.com",
        },
        "Facebook": {"facebook.com", "fb.com"},
        "Threads": {"threads.net"},
    }

    @field_validator("link")
    @classmethod
    def validate_link(cls, value, info):
        value = value.strip()
        platform = info.data.get("platform")

        if not platform:
            raise ValueError("A supported platform is required.")

        # ----------------------------------------------------
        # EMAIL
        # ----------------------------------------------------

        if platform == "Email":
            if not value.lower().startswith("mailto:"):
                raise ValueError("Email links must use mailto:.")

            email = unquote(value[7:])

            if "?" in email or "#" in email:
                raise ValueError("Email link cannot contain query parameters.")

            if len(email) > 254:
                raise ValueError("Email address is too long.")

            pattern = (
                r"^[A-Za-z0-9.!#$%&'*+/=?^_`{|}~-]+"
                r"@[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)+$"
            )

            if not re.fullmatch(pattern, email):
                raise ValueError("Invalid email address.")

            if ".." in email or email.startswith(".") or email.endswith("."):
                raise ValueError("Invalid email address.")

            return value

        # ----------------------------------------------------
        # HTTP/HTTPS URL VALIDATION
        # ----------------------------------------------------

        parsed = urlparse(value)

        if parsed.scheme != "https":
            raise ValueError("Profile and contact links must use HTTPS.")

        if not parsed.hostname:
            raise ValueError("A valid hostname is required.")

        if parsed.username or parsed.password:
            raise ValueError("URLs cannot contain credentials.")

        try:
            if parsed.port not in (None, 443):
                raise ValueError("Only the standard HTTPS port is allowed.")
        except ValueError:
            raise ValueError("Invalid URL port.")

        hostname = parsed.hostname.lower().removeprefix("www.")

        if platform not in ("Google", "WhatsApp"):
            if "." not in hostname:
                raise ValueError("Invalid platform hostname.")

        allowed_domains = cls.PLATFORM_DOMAINS.get(platform, set())

        if not any(
            hostname == domain or hostname.endswith("." + domain)
            for domain in allowed_domains
        ):
            raise ValueError(
                f"The URL domain does not match the {platform} platform."
            )

        if platform == "Google":
            if hostname != "google.com":
                raise ValueError("Unsupported Google domain.")

        if platform == "WhatsApp":
            if hostname == "wa.me":
                if not re.fullmatch(r"/\d{7,15}/?", parsed.path):
                    raise ValueError("Invalid WhatsApp phone number URL.")

            elif hostname in {
                "api.whatsapp.com",
                "web.whatsapp.com",
            }:
                if parsed.path.rstrip("/") != "/send":
                    raise ValueError("Invalid WhatsApp contact URL.")

                phone = None

                from urllib.parse import parse_qs
                phone = parse_qs(parsed.query).get("phone", [None])[0]

                if not phone or not re.fullmatch(r"\d{7,15}", phone):
                    raise ValueError("Invalid WhatsApp phone number.")

        elif not parsed.path or parsed.path == "/":
            raise ValueError("A profile or resource path is required.")

        return value


# ============================================================
# PROSPECT
# ============================================================

class Prospect(StrictBaseModel):
    name: str = Field(..., min_length=2, max_length=150)
    location: str = Field(..., min_length=2, max_length=200)
    social_link: List[SocialLink] = Field(
        default_factory=list,
        max_length=20,
        description="Verified public profile or contact links",
    )

    @field_validator("name")
    @classmethod
    def validate_name(cls, value):
        value = value.strip()

        if not re.search(r"[A-Za-z]", value):
            raise ValueError("Prospect name must contain letters.")

        if re.fullmatch(r"[\d\s\W_]+", value):
            raise ValueError("Prospect name cannot be numeric or symbolic.")

        return value

    @field_validator("location")
    @classmethod
    def validate_location(cls, value):
        value = value.strip()

        if not re.search(r"[A-Za-z]", value):
            raise ValueError("Location must contain meaningful text.")

        return value

    @model_validator(mode="after")
    def validate_unique_links(self):
        seen = set()

        for item in self.social_link:
            key = (item.platform, item.link.lower())

            if key in seen:
                raise ValueError("Duplicate social/contact link detected.")

            seen.add(key)

        return self


# ============================================================
# PROSPECT DISCOVERY RESPONSE
# ============================================================

class ProspectDiscoveryResponse(StrictBaseModel):
    success: bool
    query: str = Field(..., min_length=5, max_length=500)
    total_prospects: int = Field(..., ge=0)
    prospects: List[Prospect] = Field(..., max_length=500)

    @model_validator(mode="after")
    def validate_response_consistency(self):
        if self.total_prospects != len(self.prospects):
            raise ValueError(
                "total_prospects must match the number of prospects."
            )

        if self.success is False and self.prospects:
            raise ValueError(
                "A failed response cannot contain prospects."
            )

        return self