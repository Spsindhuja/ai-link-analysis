from typing import Literal, Optional

from pydantic import BaseModel, ConfigDict, Field


class StrictWebsiteModel(BaseModel):
    model_config = ConfigDict(
        extra="forbid",
        str_strip_whitespace=True,
    )


class WebsiteAnalysisRequest(StrictWebsiteModel):
    url: str = Field(..., min_length=4, max_length=2048)


class BusinessOverview(StrictWebsiteModel):
    business_name: str
    business_description: str
    industry: str
    business_model: str
    products_services: list[str] = Field(default_factory=list)


class Competitor(StrictWebsiteModel):
    name: str
    website: Optional[str] = None
    description: str
    strengths: list[str] = Field(default_factory=list)
    weaknesses: list[str] = Field(default_factory=list)
    competitive_advantage: str
    evidence_sources: list[str] = Field(default_factory=list)
    verification_status: Literal[
        "verified",
        "unverified_suggestion",
    ]


class SearchQuery(StrictWebsiteModel):
    platform: Literal[
        "Google",
        "Facebook",
        "Instagram",
        "LinkedIn",
        "X",
    ]
    query: str
    intent: str
    business_relevance: str
    target_audience: str


class SEOAnalysis(StrictWebsiteModel):
    primary_keywords: list[str]
    secondary_keywords: list[str]
    long_tail_keywords: list[str]
    recommended_seo_title: str
    recommended_meta_description: str
    supporting_content: list[str]
    recommendations: list[str]


class Service(StrictWebsiteModel):
    name: str
    description: str
    target_industry: str
    target_customer: str
    benefit: str
    source_type: Literal["website_observed", "ai_inferred"]


class TargetAudience(StrictWebsiteModel):
    primary_audience: list[str]
    secondary_audience: list[str]
    industries: list[str]
    business_types: list[str]
    customer_profiles: list[str]
    geographic_focus: list[str]
    customer_needs: list[str]
    interests: list[str]
    marketing_segments: list[str]


class WebsiteAnalysisResponse(StrictWebsiteModel):
    success: bool = True
    website_url: str

    business_overview: BusinessOverview

    competitors: list[Competitor]

    search_queries: list[SearchQuery]

    seo_analysis: SEOAnalysis

    services: list[Service]

    target_audience: TargetAudience

    analysis_summary: str

    confidence_score: float = Field(
        ge=0,
        le=1,
    )

    limitations: list[str] = Field(default_factory=list)