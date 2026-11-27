import pytest

from app.services.query_service import QueryService
from app.services.profile_validation_service import ProfileValidationService
from app.services.deduplication_service import DeduplicationService
from app.services.contact_extraction_service import ContactExtractionService
from app.services.response_builder import ProspectResponseBuilder


# --------------------------------------------------
# 1. QUERY VALIDATION
# --------------------------------------------------

def test_valid_query():
    result = QueryService.validate_query(
        "Football lovers in Washington DC"
    )
    assert result == "Football lovers in Washington DC"


@pytest.mark.parametrize(
    "query",
    ["", "abc", None, "123456789", "     "]
)
def test_invalid_queries(query):
    with pytest.raises((ValueError, TypeError)):
        QueryService.validate_query(query)


# --------------------------------------------------
# 2. PROFILE VALIDATION
# --------------------------------------------------

def test_valid_linkedin_profile():
    service = ProfileValidationService()

    result = service.validate_profile(
        "https://www.linkedin.com/in/john-smith/"
    )

    assert result["valid"] is True
    assert result["platform"] == "LinkedIn"


def test_reject_linkedin_company_page():
    service = ProfileValidationService()

    result = service.validate_profile(
        "https://www.linkedin.com/company/google/"
    )

    assert result["valid"] is False


def test_reject_invalid_profile_url():
    service = ProfileValidationService()

    result = service.validate_profile(
        "javascript:alert(1)"
    )

    assert result["valid"] is False


# --------------------------------------------------
# 3. DEDUPLICATION
# --------------------------------------------------

def test_duplicate_urls_are_removed():
    service = DeduplicationService()

    candidates = [
        {"name": "John Smith", "url": "https://linkedin.com/in/john-smith/"},
        {"name": "John Smith", "url": "https://www.linkedin.com/in/john-smith"},
        {"name": "Jane Doe", "url": "https://linkedin.com/in/jane-doe"}
    ]

    result = service.deduplicate(candidates)

    assert len(result) == 2


def test_same_name_different_profiles_are_preserved():
    service = DeduplicationService()

    candidates = [
        {"name": "John Smith", "url": "https://linkedin.com/in/john-smith"},
        {"name": "John Smith", "url": "https://linkedin.com/in/john-smith-2"}
    ]

    result = service.deduplicate(candidates)

    assert len(result) == 2


# --------------------------------------------------
# 4. CONTACT VALIDATION
# --------------------------------------------------

def test_valid_email():
    assert ContactExtractionService._valid_email(
        "john@gmail.com"
    ) is True


def test_reject_placeholder_email():
    assert ContactExtractionService._valid_email(
        "john@example.com"
    ) is False


def test_valid_whatsapp_number():
    assert ContactExtractionService._valid_phone_number(
        "919876543210"
    ) is True


# --------------------------------------------------
# 5. RESPONSE BUILDER
# --------------------------------------------------

def test_valid_person_name():
    assert ProspectResponseBuilder._valid_person_name(
        "John Smith"
    ) is True


def test_reject_organization_name():
    assert ProspectResponseBuilder._valid_person_name(
        "Google LLC"
    ) is False


def test_empty_response_structure():
    builder = ProspectResponseBuilder()

    result = builder.build(
        "Football lovers in Washington DC",
        []
    )

    assert result["success"] is True
    assert result["total_prospects"] == 0
    assert result["prospects"] == []


# --------------------------------------------------
# 6. FINAL RESPONSE VALIDATION
# --------------------------------------------------

def test_response_count_matches_prospects():
    builder = ProspectResponseBuilder()

    result = builder.build(
        "Football lovers in Washington DC",
        []
    )

    assert result["total_prospects"] == len(
        result["prospects"]
    )