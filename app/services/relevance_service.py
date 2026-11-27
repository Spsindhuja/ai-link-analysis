
import json
import re
from typing import Any, Optional

from app.services.llm_service import GeminiService


class RelevanceService:
    """
    Evidence-based prospect relevance classification.

    Responsibilities:
    1. Identify the requested prospect category.
    2. Detect personal sports interest or business ownership.
    3. Ask Gemini to classify candidates.
    4. Verify Gemini's evidence against the supplied source.
    5. Reject organizations and unsupported claims.
    6. Return structured classification results.

    Important:
    This service verifies evidence contained in supplied search results.
    It does not independently prove that a profile or person exists.
    """

    def __init__(self):
        self.llm = GeminiService()

    # =========================================================
    # 1. SEARCH CATEGORY
    # =========================================================

    def _get_target_category(self, query: str) -> str:
        query_lower = str(query or "").lower()

        business_terms = [
            "owner",
            "owners",
            "founder",
            "founders",
            "co-founder",
            "cofounder",
            "proprietor",
            "agency owner",
            "restaurant owner",
            "business owner",
            "startup founder",
        ]

        if any(term in query_lower for term in business_terms):
            return "business"

        sports_terms = [
            "football",
            "soccer",
            "cricket",
        ]

        if any(term in query_lower for term in sports_terms):
            return "sports"

        return "unknown"

    def _get_sport(self, query: str) -> Optional[str]:
        query_lower = str(query or "").lower()

        if "cricket" in query_lower:
            return "cricket"

        if "soccer" in query_lower:
            return "soccer"

        if "football" in query_lower:
            return "football"

        return None

    def _get_sport_aliases(self, query: str) -> list:
        sport = self._get_sport(query)

        if sport == "cricket":
            return ["cricket"]

        if sport == "soccer":
            return ["soccer"]

        if sport == "football":
            query_lower = query.lower()

            if (
                "usa" in query_lower
                or "united states" in query_lower
                or "washington dc" in query_lower
            ):
                return [
                    "football",
                    "american football",
                    "nfl",
                ]

            return [
                "football",
                "american football",
            ]

        return []

    # =========================================================
    # 2. TEXT NORMALIZATION
    # =========================================================

    def _normalize_text(self, text: str) -> str:
        if not text:
            return ""

        text = str(text).lower()
        text = text.replace("\u2019", "'")
        text = text.replace("\u2018", "'")
        text = text.replace("\u201c", '"')
        text = text.replace("\u201d", '"')

        return re.sub(r"\s+", " ", text).strip()

    def _split_sentences(self, text: str) -> list:
        if not text:
            return []

        return [
            sentence.strip()
            for sentence in re.split(
                r"(?<=[.!?])\s+|\n+",
                str(text)
            )
            if sentence.strip()
        ]

    def _is_third_party_statement(self, sentence: str) -> bool:
        sentence_lower = self._normalize_text(sentence)

        rejected_prefixes = [
            "liked by",
            "reposted",
            "commented on",
            "recommended by",
            "shared by",
            "posted by",
            "quoted by",
            "followed by",
        ]

        return any(
            sentence_lower.startswith(prefix)
            for prefix in rejected_prefixes
        )

    # =========================================================
    # 3. SPORTS INTEREST DETECTION
    # =========================================================

    def _supports_personal_interest(
        self,
        evidence: str,
        query: str
    ) -> bool:

        if not evidence or not query:
            return False

        text = self._normalize_text(evidence)

        aliases = self._get_sport_aliases(query)

        if not aliases:
            return False

        sport_found = any(
            re.search(
                rf"\b{re.escape(alias)}\b",
                text
            )
            for alias in aliases
        )

        if not sport_found:
            return False

        sport_pattern = (
            r"(?:american football|football|nfl|soccer|cricket)"
        )

        # Explicit first-person statements.
        first_person_patterns = [
            rf"\bi am\b.{{0,80}}\b(?:huge |big |diehard |lifelong |passionate )?{sport_pattern}\s+(?:fan|lover|enthusiast)\b",

            rf"\bi'm\b.{{0,80}}\b(?:huge |big |diehard |lifelong |passionate )?{sport_pattern}\s+(?:fan|lover|enthusiast)\b",

            rf"\bi love\b.{{0,50}}\b(?:watching|playing|following)?\s*{sport_pattern}\b",

            rf"\bi enjoy\b.{{0,50}}\b(?:watching|playing|following)?\s*{sport_pattern}\b",

            rf"\bi like\b.{{0,50}}\b(?:watching|playing|following)?\s*{sport_pattern}\b",

            rf"\bi watch\b.{{0,40}}\b{sport_pattern}\b",

            rf"\bi play\b.{{0,40}}\b{sport_pattern}\b",

            rf"\bi follow\b.{{0,40}}\b{sport_pattern}\b",

            rf"\bi am passionate about\b.{{0,40}}\b{sport_pattern}\b",

            rf"\bmy\b.{{0,40}}\b{sport_pattern}\b.{{0,40}}\b(?:passion|interest)\b",

            rf"\b{sport_pattern}\b.{{0,40}}\bhas always been my passion\b",

            rf"\bi grew up\b.{{0,100}}\b{sport_pattern}\b",

            rf"\bgrowing up\b.{{0,100}}\b{sport_pattern}\s+(?:fan|lover|enthusiast)\b",

            rf"\bi have always loved\b.{{0,40}}\b{sport_pattern}\b",
        ]

        if any(
            re.search(pattern, text)
            for pattern in first_person_patterns
        ):
            return True

        # Profile-bio descriptions are acceptable when the
        # description itself starts with the interest.
        #
        # Examples:
        # "Diehard football fan"
        # "Lifelong cricket enthusiast"
        # "Huge NFL fan | Entrepreneur"
        #
        # Do not accept:
        # "John is a football fan."

        bio_patterns = [
            rf"^(?:huge |big |diehard |lifelong |passionate )?{sport_pattern}\s+(?:fan|lover|enthusiast)\b",

            rf"^[|•,;]\s*(?:huge |big |diehard |lifelong |passionate )?{sport_pattern}\s+(?:fan|lover|enthusiast)\b",

        ]

        if any(
            re.search(pattern, text)
            for pattern in bio_patterns
        ):
            return True

        return False

    def _find_personal_interest_evidence(
        self,
        text: str,
        query: str
    ) -> Optional[str]:

        for sentence in self._split_sentences(text):

            if self._is_third_party_statement(sentence):
                continue

            if self._supports_personal_interest(
                sentence,
                query
            ):
                return sentence

        return None

    # =========================================================
    # 4. BUSINESS ROLE VALIDATION
    # =========================================================

    def _supports_business_role(
        self,
        evidence: str,
        query: str
    ) -> bool:

        if not evidence or not query:
            return False

        text = self._normalize_text(evidence)
        query_lower = self._normalize_text(query)

        # Reject non-business communities.
        rejected_patterns = [
            r"\bfan\s+club\b",
            r"\bfan\s+community\b",
            r"\bfan\s+group\b",
            r"\bsupporters?\s+club\b",
            r"\bsupporters?\s+group\b",
            r"\bcommunity\s+group\b",
        ]

        if any(
            re.search(pattern, text)
            for pattern in rejected_patterns
        ):
            return False

        # Require an explicit role-to-business relationship.
        role_patterns = [
            r"\bowner\s+of\b",
            r"\bco-owner\s+of\b",
            r"\bfounder\s+of\b",
            r"\bco-founder\s+of\b",
            r"\bcofounder\s+of\b",
            r"\bproprietor\s+of\b",
            r"\bowns\s+and\s+operates\b",
            r"\bowns\s+the\b",
            r"\bowns\s+an\b",
            r"\bowns\s+a\b",
            r"\bfounded\s+and\s+leads\b",
            r"\bfounded\s+and\s+runs\b",
            r"\bi\s+founded\b",
            r"\bi\s+own\b",
            r"\bi\s+co-founded\b",
            r"\bi\s+co-founded\b",
        ]

        has_role = any(
            re.search(pattern, text)
            for pattern in role_patterns
        )

        # Common professional profile formats.
        profile_role_patterns = [
            r"^(?:co-)?founder\s*(?:and|&)\s*ceo\b",
            r"^(?:co-)?founder\s+at\b",
            r"^(?:co-)?founder\s+of\b",
            r"^owner\s+at\b",
            r"^owner\s+of\b",
            r"^co-owner\s+at\b",
            r"^proprietor\s+of\b",
        ]

        profile_role = any(
            re.search(pattern, text)
            for pattern in profile_role_patterns
        )

        if not has_role and not profile_role:
            return False

        # Match the requested business category.
        if "digital marketing" in query_lower:

            category_patterns = [
                r"\bdigital marketing\b",
                r"\bmarketing agency\b",
                r"\bmarketing firm\b",
                r"\bgrowth marketing\b",
                r"\badvertising agency\b",
                r"\bdigital agency\b",
            ]

        elif "startup" in query_lower:

            category_patterns = [
                r"\bstartup\b",
                r"\bstart-up\b",
                r"\btechnology company\b",
                r"\btech company\b",
                r"\bventure-backed\b",
                r"\bventure backed\b",
            ]

        elif "restaurant" in query_lower:

            category_patterns = [
                r"\brestaurant\b",
                r"\bcafe\b",
                r"\bcafé\b",
                r"\bhospitality business\b",
                r"\bfood and beverage business\b",
                r"\bfood business\b",
            ]

        else:
            return False

        category_found = any(
            re.search(pattern, text)
            for pattern in category_patterns
        )

        return category_found

    def _find_business_role_evidence(
        self,
        text: str,
        query: str
    ) -> Optional[str]:

        for sentence in self._split_sentences(text):

            if self._is_third_party_statement(sentence):
                continue

            if self._supports_business_role(
                sentence,
                query
            ):
                return sentence

        return None

    # =========================================================
    # 5. EXACT EVIDENCE VALIDATION
    # =========================================================

    def _evidence_exists(
        self,
        evidence: str,
        source_text: str
    ) -> bool:

        if not evidence or not source_text:
            return False

        normalized_evidence = self._normalize_text(evidence)
        normalized_source = self._normalize_text(source_text)

        return normalized_evidence in normalized_source

    # =========================================================
    # 6. ENTITY TYPE NORMALIZATION
    # =========================================================

    def _normalize_entity_type(
        self,
        entity_type: str
    ) -> str:

        value = str(entity_type or "").lower().strip()

        individual_types = [
            "individual",
            "person",
            "human",
        ]

        organization_types = [
            "organization",
            "company",
            "business",
            "community",
            "group",
            "fan club",
            "team",
            "brand",
            "news page",
        ]

        if value in individual_types:
            return "individual"

        if value in organization_types:
            return "organization"

        return "unknown"

    # =========================================================
    # 7. SAFE GEMINI JSON PARSING
    # =========================================================

    def _parse_llm_response(
        self,
        response_text: str
    ) -> dict:

        if not response_text:
            raise ValueError("Gemini returned an empty response.")

        cleaned = str(response_text).strip()

        # Remove Markdown code fences.
        cleaned = re.sub(
            r"^```(?:json)?\s*",
            "",
            cleaned,
            flags=re.IGNORECASE
        )

        cleaned = re.sub(
            r"\s*```$",
            "",
            cleaned
        )

        try:
            parsed = json.loads(cleaned)

        except json.JSONDecodeError:

            # Recover a JSON object if the model added
            # explanatory text outside the JSON.
            start = cleaned.find("{")
            end = cleaned.rfind("}")

            if start == -1 or end == -1 or end <= start:
                raise ValueError(
                    "Gemini response did not contain valid JSON."
                )

            parsed = json.loads(cleaned[start:end + 1])

        if not isinstance(parsed, dict):
            raise ValueError("Gemini JSON must be an object.")

        if not isinstance(parsed.get("results"), list):
            raise ValueError(
                "Gemini response must contain a results list."
            )

        return parsed

    # =========================================================
    # 8. CLASSIFICATION PROMPT
    # =========================================================

    def _build_prompt(
        self,
        query: str,
        target_category: str,
        candidates: list
    ) -> str:

        return f"""
You are an evidence-based prospect qualification system.

USER SEARCH:
{query}

TARGET CATEGORY:
{target_category}

CANDIDATES:
{json.dumps(candidates, ensure_ascii=False)}

Evaluate every candidate independently.

Return ONLY valid JSON in this format:

{{
    "results": [
        {{
            "candidate_id": 0,
            "entity_type": "individual",
            "interest_match": true,
            "location_match": true,
            "interest_evidence": "Exact quotation from source",
            "location_evidence": "Exact quotation from source",
            "reason": "Short explanation"
        }}
    ]
}}

STRICT RULES:

1. ENTITY IDENTIFICATION

Only identifiable individual people qualify.

Reject companies, organizations, sports teams, fan clubs,
communities, news pages, brands and anonymous accounts.

2. SPORTS INTEREST

Require explicit evidence of the individual's personal
interest in the requested sport.

Accept first-person statements and clear profile
descriptions such as "lifelong cricket fan".

Do not treat employment, journalism, coaching,
marketing or professional sports activity as personal fandom.

Do not attribute another person's statement to the
candidate.

3. BUSINESS OWNERSHIP

Require explicit evidence that the individual is an
owner, founder, co-founder or proprietor of the requested
type of business.

Employment, management and executive titles alone
do not prove ownership.

4. LOCATION

Require explicit evidence that the individual is located
in the requested city or region.

Do not infer location from an employer's headquarters,
an event, a search query, or another person's information.

5. EXACT EVIDENCE

Copy evidence exactly from the candidate title or content.

Do not paraphrase, invent, or combine unrelated statements.

If the source does not contain evidence, use an empty
string and set the corresponding match field to false.

6. INDEPENDENCE

Evaluate each candidate independently.

Do not transfer evidence between different candidates.

7. OUTPUT

Return exactly one result for each candidate ID.

Do not include Markdown fences or explanations outside JSON.
"""

    # =========================================================
    # 9. CLASSIFY CANDIDATES
    # =========================================================

    def classify(
        self,
        query: str,
        candidates: list
    ) -> list:

        if not candidates:
            return []

        if not isinstance(query, str) or not query.strip():
            raise ValueError("A valid search query is required.")

        if not isinstance(candidates, list):
            raise ValueError("Candidates must be supplied as a list.")

        target_category = self._get_target_category(query)

        classified_results = []

        batch_size = 10

        for start in range(0, len(candidates), batch_size):

            batch = candidates[start:start + batch_size]

            compact_candidates = []

            for index, candidate in enumerate(batch):

                if not isinstance(candidate, dict):
                    continue

                compact_candidates.append({
                    "candidate_id": index,
                    "title": str(candidate.get("title", "")),
                    "url": str(candidate.get("url", "")),
                    "platform": str(candidate.get("platform", "")),
                    "content": str(
                        candidate.get("content", "")
                    )[:1500],
                })

            if not compact_candidates:
                continue

            prompt = self._build_prompt(
                query=query,
                target_category=target_category,
                candidates=compact_candidates
            )

            try:

                response_text = self.llm.generate(prompt)

                parsed = self._parse_llm_response(response_text)

                llm_results = parsed.get("results", [])

                result_map = {}

                for item in llm_results:

                    if not isinstance(item, dict):
                        continue

                    candidate_id = item.get("candidate_id")

                    if (
                        isinstance(candidate_id, int)
                        and 0 <= candidate_id < len(batch)
                    ):
                        result_map[candidate_id] = item

            except Exception as exc:

                print(
                    f"Relevance classification failed "
                    f"for batch starting at {start}: {exc}"
                )

                result_map = {}

            # -------------------------------------------------
            # VERIFY EVERY CANDIDATE
            # -------------------------------------------------

            for index, candidate in enumerate(batch):

                if not isinstance(candidate, dict):
                    continue

                llm_data = result_map.get(index, {})

                source_text = (
                    str(candidate.get("title", ""))
                    + "\n"
                    + str(candidate.get("content", ""))
                )

                entity_type = self._normalize_entity_type(
                    llm_data.get("entity_type", "unknown")
                )

                interest_evidence = str(
                    llm_data.get("interest_evidence", "")
                ).strip()

                location_evidence = str(
                    llm_data.get("location_evidence", "")
                ).strip()

                # Verify that quoted evidence exists in
                # the actual supplied candidate source.
                valid_interest_quote = self._evidence_exists(
                    interest_evidence,
                    source_text
                )

                valid_location_quote = self._evidence_exists(
                    location_evidence,
                    source_text
                )

                # SPORTS INTEREST
                if target_category == "sports":

                    rule_based_evidence = (
                        self._find_personal_interest_evidence(
                            source_text,
                            query
                        )
                    )

                    interest_match = (
                        entity_type == "individual"
                        and llm_data.get("interest_match") is True
                        and valid_interest_quote
                        and rule_based_evidence is not None
                        and self._supports_personal_interest(
                            interest_evidence,
                            query
                        )
                    )

                # BUSINESS OWNERSHIP
                elif target_category == "business":

                    rule_based_evidence = (
                        self._find_business_role_evidence(
                            source_text,
                            query
                        )
                    )

                    interest_match = (
                        entity_type == "individual"
                        and llm_data.get("interest_match") is True
                        and valid_interest_quote
                        and rule_based_evidence is not None
                        and self._supports_business_role(
                            interest_evidence,
                            query
                        )
                    )

                else:

                    rule_based_evidence = None
                    interest_match = False

                # LOCATION EVIDENCE
                location_match = (
                    entity_type == "individual"
                    and llm_data.get("location_match") is True
                    and valid_location_quote
                )

                # FINAL DECISION
                is_relevant = (
                    entity_type == "individual"
                    and interest_match
                    and location_match
                )

                result = candidate.copy()

                result.update({
                    "entity_type": entity_type,
                    "interest_match": interest_match,
                    "location_match": location_match,
                    "interest_evidence": (
                        interest_evidence
                        if valid_interest_quote
                        else ""
                    ),
                    "location_evidence": (
                        location_evidence
                        if valid_location_quote
                        else ""
                    ),
                    "rule_based_evidence": (
                        rule_based_evidence or ""
                    ),
                    "reason": str(
                        llm_data.get(
                            "reason",
                            "Insufficient verified evidence."
                        )
                    ),
                    "is_relevant": is_relevant,
                })

                classified_results.append(result)

        return classified_results
