import logging
import time
import uuid

from contextlib import asynccontextmanager
from typing import Any

from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware

from app.config import settings
from app.schemas import (
    ProspectDiscoveryRequest,
    ProspectDiscoveryResponse,
)

from app.services.discovery_service import DiscoveryService
from app.services.profile_validation_service import ProfileValidationService
from app.services.relevance_service import RelevanceService
from app.services.deduplication_service import DeduplicationService
from app.services.prospect_enrichment_service import ProspectEnrichmentService
from app.services.response_builder import ProspectResponseBuilder

from app.website_schemas import (
    WebsiteAnalysisRequest,
    WebsiteAnalysisResponse,
)
from app.services.analysis_service import (
    AnalysisService,
    WebsiteAnalysisError,
)

# ============================================================
# LOGGING CONFIGURATION
# ============================================================

logging.basicConfig(
    level=logging.INFO,
    format=(
        "%(asctime)s | %(levelname)s | "
        "%(name)s | %(message)s"
    ),
)

logger = logging.getLogger("prospect_discovery_api")


# ============================================================
# APPLICATION CONSTANTS
# ============================================================

API_TITLE = "AI-Powered Multi-Platform Prospect Discovery API"

API_DESCRIPTION = """
An AI-powered public prospect discovery API.

## Processing pipeline

1. Natural language query understanding.
2. Platform-specific search query generation.
3. Public search result discovery.
4. Social profile URL validation.
5. Individual prospect relevance classification.
6. Duplicate profile removal.
7. Evidence-supported identity enrichment.
8. Contact extraction and validation.
9. Structured response construction.
10. Pydantic response validation.

## Supported platforms

- Google
- LinkedIn
- X
- YouTube
- Instagram
- WhatsApp
- Facebook
- Email
- Threads

## Privacy and accuracy

Only publicly accessible information is considered.

The API does not bypass authentication or access private profiles.

Profile URL validation verifies URL structure, not account ownership.

Extracted contact details are not automatically proof of identity
or proof that a contact method belongs to a particular person.

The API does not intentionally generate fictional prospects,
profile links, email addresses, or telephone numbers.
"""


# ============================================================
# CUSTOM PIPELINE ERROR
# ============================================================

class PipelineStageError(Exception):
    """
    Represents a failure inside a specific pipeline stage.
    """

    def __init__(self, stage: str):
        self.stage = stage
        super().__init__(f"Pipeline failed during {stage}.")


# ============================================================
# LOGGING HELPERS
# ============================================================

def log_stage(
    stage: str,
    started_at: float,
    count: int | None = None,
):
    """
    Log stage execution time and optional result count.
    """

    duration_ms = (time.perf_counter() - started_at) * 1000

    if count is None:
        logger.info(
            "stage=%s duration_ms=%.2f",
            stage,
            duration_ms,
        )
    else:
        logger.info(
            "stage=%s duration_ms=%.2f result_count=%d",
            stage,
            duration_ms,
            count,
        )


def validate_dictionary_list(
    data: Any,
    stage: str,
) -> list[dict]:
    """
    Validate that a pipeline stage returned a list of dictionaries.
    """

    if not isinstance(data, list):
        raise PipelineStageError(stage)

    if not all(isinstance(item, dict) for item in data):
        raise PipelineStageError(stage)

    return data


# ============================================================
# APPLICATION LIFECYCLE
# ============================================================

@asynccontextmanager
async def lifespan(app: FastAPI):

    logger.info("Starting %s", API_TITLE)

    yield

    logger.info("Shutting down %s", API_TITLE)


# ============================================================
# FASTAPI APPLICATION
# ============================================================

app = FastAPI(
    title=API_TITLE,
    description=API_DESCRIPTION,
    version=settings.app_version,
    lifespan=lifespan,
    docs_url="/docs",
    redoc_url="/redoc",
    openapi_url="/openapi.json",
    contact={
        "name": "Prospect Discovery API",
    },
)


# ============================================================
# CORS CONFIGURATION
# ============================================================

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=False,
    allow_methods=["GET", "POST"],
    allow_headers=[
        "Content-Type",
        "Accept",
        "X-Request-ID",
    ],
    expose_headers=[
        "X-Request-ID",
        "X-Process-Time-Ms",
    ],
)


# ============================================================
# REQUEST MONITORING MIDDLEWARE
# ============================================================

@app.middleware("http")
async def monitor_requests(request: Request, call_next):

    request_id = str(uuid.uuid4())

    request.state.request_id = request_id

    started_at = time.perf_counter()

    try:

        response = await call_next(request)

        duration_ms = (
            time.perf_counter() - started_at
        ) * 1000

        response.headers["X-Request-ID"] = request_id

        response.headers["X-Process-Time-Ms"] = (
            f"{duration_ms:.2f}"
        )

        logger.info(
            "request_id=%s method=%s path=%s status=%s duration_ms=%.2f",
            request_id,
            request.method,
            request.url.path,
            response.status_code,
            duration_ms,
        )

        return response

    except Exception:

        duration_ms = (
            time.perf_counter() - started_at
        ) * 1000

        logger.exception(
            "request_id=%s method=%s path=%s duration_ms=%.2f",
            request_id,
            request.method,
            request.url.path,
            duration_ms,
        )

        raise


# ============================================================
# ROOT ENDPOINT
# ============================================================

@app.get(
    "/",
    tags=["System"],
    summary="API information",
)
async def root():

    return {
        "success": True,
        "message": "AI Prospect Discovery API is running.",
        "version": settings.app_version,
        "endpoint": "/prospect-discovery",
        "documentation": "/docs",
        "health": "/health",
    }


# ============================================================
# HEALTH CHECK
# ============================================================

@app.get(
    "/health",
    tags=["System"],
    summary="Check API health",
)
async def health_check():

    return {
        "status": "healthy",
        "service": API_TITLE,
        "version": settings.app_version,
    }


# ============================================================
# PIPELINE ORCHESTRATION
# ============================================================

def run_discovery_pipeline(query: str) -> dict[str, Any]:

    pipeline_started_at = time.perf_counter()

    logger.info("Starting prospect discovery pipeline.")

    # --------------------------------------------------------
    # STAGE 1: PUBLIC SEARCH DISCOVERY
    # --------------------------------------------------------

    stage_started_at = time.perf_counter()

    try:

        discovery = DiscoveryService()

        discovery_data = discovery.discover(query)

        if not isinstance(discovery_data, dict):
            raise PipelineStageError("discovery")

        raw_results = validate_dictionary_list(
            discovery_data.get("discovery_results", []),
            "discovery",
        )

        log_stage(
            "public_search_discovery",
            stage_started_at,
            len(raw_results),
        )

    except Exception as exc:

        logger.exception("Discovery stage failed.")

        raise PipelineStageError("discovery") from exc

    # --------------------------------------------------------
    # STAGE 2: PROFILE VALIDATION
    # --------------------------------------------------------

    stage_started_at = time.perf_counter()

    try:

        validator = ProfileValidationService()

        validated_profiles = validator.validate_results(
            raw_results
        )

        validated_profiles = validate_dictionary_list(
            validated_profiles,
            "profile_validation",
        )

        log_stage(
            "profile_validation",
            stage_started_at,
            len(validated_profiles),
        )

    except Exception as exc:

        logger.exception("Profile validation stage failed.")

        raise PipelineStageError(
            "profile_validation"
        ) from exc

    # --------------------------------------------------------
    # STAGE 3: RELEVANCE CLASSIFICATION
    # --------------------------------------------------------

    stage_started_at = time.perf_counter()

    try:

        relevance = RelevanceService()

        classified_candidates = relevance.classify(
            query,
            validated_profiles,
        )

        classified_candidates = validate_dictionary_list(
            classified_candidates,
            "relevance_classification",
        )

        relevant_candidates = [
            candidate
            for candidate in classified_candidates
            if candidate.get("is_relevant") is True
        ]

        log_stage(
            "relevance_classification",
            stage_started_at,
            len(relevant_candidates),
        )

    except Exception as exc:

        logger.exception("Relevance classification stage failed.")

        raise PipelineStageError(
            "relevance_classification"
        ) from exc

    # --------------------------------------------------------
    # STAGE 4: DEDUPLICATION
    # --------------------------------------------------------

    stage_started_at = time.perf_counter()

    try:

        deduplicator = DeduplicationService()

        unique_candidates = deduplicator.deduplicate(
            relevant_candidates
        )

        unique_candidates = validate_dictionary_list(
            unique_candidates,
            "deduplication",
        )

        log_stage(
            "deduplication",
            stage_started_at,
            len(unique_candidates),
        )

    except Exception as exc:

        logger.exception("Deduplication stage failed.")

        raise PipelineStageError("deduplication") from exc

    # --------------------------------------------------------
    # STAGE 5: PROSPECT ENRICHMENT
    # --------------------------------------------------------

    stage_started_at = time.perf_counter()

    try:

        enrichment = ProspectEnrichmentService()

        enriched_candidates = enrichment.enrich(
            unique_candidates
        )

        enriched_candidates = validate_dictionary_list(
            enriched_candidates,
            "prospect_enrichment",
        )

        log_stage(
            "prospect_enrichment",
            stage_started_at,
            len(enriched_candidates),
        )

    except Exception as exc:

        logger.exception("Prospect enrichment stage failed.")

        raise PipelineStageError(
            "prospect_enrichment"
        ) from exc

    # --------------------------------------------------------
    # STAGE 6: RESPONSE CONSTRUCTION
    # --------------------------------------------------------

    stage_started_at = time.perf_counter()

    try:

        builder = ProspectResponseBuilder()

        final_response = builder.build(
            query,
            enriched_candidates,
        )

        if not isinstance(final_response, dict):
            raise PipelineStageError("response_construction")

        log_stage(
            "response_construction",
            stage_started_at,
            len(final_response.get("prospects", [])),
        )

    except Exception as exc:

        logger.exception("Response construction stage failed.")

        raise PipelineStageError(
            "response_construction"
        ) from exc

    # --------------------------------------------------------
    # STAGE 7: FINAL SCHEMA VALIDATION
    # --------------------------------------------------------

    stage_started_at = time.perf_counter()

    try:

        validated_response = (
            ProspectDiscoveryResponse.model_validate(
                final_response
            )
        )

        response_data = validated_response.model_dump()

        log_stage(
            "response_schema_validation",
            stage_started_at,
            validated_response.total_prospects,
        )

    except Exception as exc:

        logger.exception("Final response validation failed.")

        raise PipelineStageError(
            "response_schema_validation"
        ) from exc

    # --------------------------------------------------------
    # PIPELINE COMPLETION
    # --------------------------------------------------------

    total_duration_ms = (
        time.perf_counter() - pipeline_started_at
    ) * 1000

    logger.info(
        "Pipeline completed successfully. "
        "raw=%d validated=%d classified=%d relevant=%d "
        "unique=%d enriched=%d final=%d total_ms=%.2f",

        len(raw_results),
        len(validated_profiles),
        len(classified_candidates),
        len(relevant_candidates),
        len(unique_candidates),
        len(enriched_candidates),
        validated_response.total_prospects,
        total_duration_ms,
    )

    return response_data


# ============================================================
# MAIN PROSPECT DISCOVERY ENDPOINT
# ============================================================

@app.post(
    "/prospect-discovery",
    response_model=ProspectDiscoveryResponse,
    tags=["Prospect Discovery"],
    summary="Discover relevant public prospects",
    description=(
        "Search public sources, validate profile URLs, "
        "classify relevant individuals, remove duplicates, "
        "and return evidence-supported prospect information."
    ),
    responses={
        400: {
            "description": "Invalid query."
        },
        422: {
            "description": "Request validation failed."
        },
        500: {
            "description": "Internal processing failure."
        },
    },
)
def prospect_discovery(
    request: ProspectDiscoveryRequest,
    http_request: Request,
):

    started_at = time.perf_counter()

    request_id = getattr(
        http_request.state,
        "request_id",
        "unknown",
    )

    try:

        query = request.query.strip()

        if not query:

            raise HTTPException(
                status_code=400,
                detail="Query cannot be empty.",
            )

        logger.info(
            "Discovery request started. request_id=%s",
            request_id,
        )

        response = run_discovery_pipeline(query)

        duration_ms = (
            time.perf_counter() - started_at
        ) * 1000

        logger.info(
            "Discovery request completed. "
            "request_id=%s prospects=%d duration_ms=%.2f",

            request_id,
            response["total_prospects"],
            duration_ms,
        )

        return response

    except HTTPException:

        raise

    except PipelineStageError as exc:

        logger.error(
            "Pipeline failure. request_id=%s stage=%s",
            request_id,
            exc.stage,
        )

        raise HTTPException(
            status_code=500,
            detail=(
                "Prospect discovery could not be completed. "
                "Please try again later."
            ),
        ) from exc

    except Exception:

        logger.exception(
            "Unexpected API failure. request_id=%s",
            request_id,
        )

        raise HTTPException(
            status_code=500,
            detail=(
                "An unexpected error occurred. "
                "Please try again later."
            ),
        )

# ============================================================
# WEBSITE LINK ANALYSIS ENDPOINT
# ============================================================

@app.post(
    "/link-analysis",
    response_model=WebsiteAnalysisResponse,
    tags=["Website Link Analysis"],
    summary="Analyze a business website using AI",
)
async def analyze_website(
    request: WebsiteAnalysisRequest,
):
    try:
        logger.info(
            "Website analysis started."
        )

        service = AnalysisService()

        result = await service.analyze(request.url)

        logger.info(
            "Website analysis completed."
        )

        return result

    except WebsiteAnalysisError as exc:

        logger.warning(
            "Website analysis could not be completed: %s",
            str(exc),
        )

        raise HTTPException(
            status_code=422,
            detail=str(exc),
        ) from exc

    except Exception as exc:

        logger.exception(
            "Unexpected website analysis failure."
        )

        raise HTTPException(
            status_code=500,
            detail="Website analysis failed. Please try again later.",
        ) from exc