import json
import re
from typing import Any, Optional

from app.services.llm_service import GeminiService


class ProspectEnrichmentService:
    """
    Extracts and verifies a prospect's public name and location.

    Important:
    - Gemini is used for extraction, not as the final authority.
    - Every accepted name and location must have evidence in the
      candidate's own title or content.
    - Evidence from different profiles is never combined.
    - No names, locations, or identities are invented.
    """

    BATCH_SIZE = 10
    MAX_CONTENT_LENGTH = 2000

    ORGANIZATION_INDICATORS = {
        "official",
        "company",
        "corporation",
        "inc",
        "llc",
        "ltd",
        "limited",
        "club",
        "team",
        "foundation",
        "association",
        "organization",
        "organisation",
        "agency",
        "media",
        "news",
        "community",
        "group",
        "podcast",
        "network",
    }

    def __init__(self):
        self.llm = GeminiService()

    # ---------------------------------------------------------
    # 1. NORMALIZE TEXT FOR EVIDENCE COMPARISON
    # ---------------------------------------------------------

    @staticmethod
    def _normalize_text(value: str) -> str:
        if not isinstance(value, str):
            return ""

        value = value.lower()
        value = value.replace("’", "'").replace("“", '"').replace("”", '"')
        value = re.sub(r"\s+", " ", value)
        value = re.sub(r"[^\w\s@.'-]", " ", value)
        value = re.sub(r"\s+", " ", value)

        return value.strip()

    # ---------------------------------------------------------
    # 2. SAFELY EXTRACT JSON FROM THE MODEL RESPONSE
    # ---------------------------------------------------------

    @staticmethod
    def _parse_json_array(response: str) -> list:
        if not isinstance(response, str) or not response.strip():
            raise ValueError("The AI returned an empty response.")

        cleaned = response.strip()

        cleaned = re.sub(
            r"^```(?:json)?\s*",
            "",
            cleaned,
            flags=re.IGNORECASE,
        )

        cleaned = re.sub(r"\s*```$", "", cleaned)

        try:
            parsed = json.loads(cleaned)

            if isinstance(parsed, list):
                return parsed

            if isinstance(parsed, dict):
                results = parsed.get("results")

                if isinstance(results, list):
                    return results

        except json.JSONDecodeError:
            pass

        # Recover a JSON array if extra text surrounds it.
        start = cleaned.find("[")
        end = cleaned.rfind("]")

        if start == -1 or end <= start:
            raise ValueError("No valid JSON array found.")

        parsed = json.loads(cleaned[start:end + 1])

        if not isinstance(parsed, list):
            raise ValueError("The model response is not a JSON array.")

        return parsed

    # ---------------------------------------------------------
    # 3. CHECK WHETHER EVIDENCE EXISTS IN THE SOURCE
    # ---------------------------------------------------------

    @classmethod
    def _evidence_exists(
        cls,
        evidence: str,
        source_text: str,
    ) -> bool:

        if not isinstance(evidence, str) or not evidence.strip():
            return False

        normalized_evidence = cls._normalize_text(evidence)
        normalized_source = cls._normalize_text(source_text)

        if not normalized_evidence or not normalized_source:
            return False

        return normalized_evidence in normalized_source

    # ---------------------------------------------------------
    # 4. CHECK WHETHER THE EXTRACTED VALUE IS IN ITS EVIDENCE
    # ---------------------------------------------------------

    @classmethod
    def _value_supported_by_evidence(
        cls,
        value: str,
        evidence: str,
    ) -> bool:

        if not isinstance(value, str) or not isinstance(evidence, str):
            return False

        normalized_value = cls._normalize_text(value)
        normalized_evidence = cls._normalize_text(evidence)

        if not normalized_value or not normalized_evidence:
            return False

        return normalized_value in normalized_evidence

    # ---------------------------------------------------------
    # 5. REJECT LIKELY ORGANIZATION NAMES
    # ---------------------------------------------------------

    @classmethod
    def _looks_like_organization(cls, name: str) -> bool:

        if not isinstance(name, str) or not name.strip():
            return True

        words = set(cls._normalize_text(name).split())

        if words.intersection(cls.ORGANIZATION_INDICATORS):
            return True

        if name.startswith("@"):
            return True

        if re.search(r"https?://|www\.|\.com\b|\.org\b", name, re.I):
            return True

        return False

    # ---------------------------------------------------------
    # 6. BASIC PERSON-NAME VALIDATION
    # ---------------------------------------------------------

    @classmethod
    def _valid_person_name(cls, name: str) -> bool:

        if not isinstance(name, str):
            return False

        name = name.strip()

        if not name or len(name) < 2 or len(name) > 100:
            return False

        if cls._looks_like_organization(name):
            return False

        # Names should not contain URLs, email addresses or handles.
        if re.search(r"https?://|www\.|@", name, re.I):
            return False

        # Reject names containing digits.
        if re.search(r"\d", name):
            return False

        # Avoid accepting sentences as names.
        if len(name.split()) > 6:
            return False

        return True

    # ---------------------------------------------------------
    # 7. BUILD SOURCE TEXT FOR ONE CANDIDATE
    # ---------------------------------------------------------

    @classmethod
    def _get_source_text(cls, candidate: dict) -> str:

        title = candidate.get("title", "")
        content = candidate.get("content", "")

        if not isinstance(title, str):
            title = ""

        if not isinstance(content, str):
            content = ""

        return f"{title}\n{content[:cls.MAX_CONTENT_LENGTH]}".strip()

    # ---------------------------------------------------------
    # 8. BUILD STRICT EXTRACTION PROMPT
    # ---------------------------------------------------------

    def _build_prompt(self, profiles: list) -> str:

        return f"""
You are a strict public prospect identity and information extraction system.

Your task is to extract a person's publicly displayed name and location.

PROFILES:
{json.dumps(profiles, ensure_ascii=False)}

Return a JSON array containing exactly one object for each supplied profile.

Required structure:

[
    {{
        "index": 0,
        "person_name": "",
        "location": "",
        "name_verified": false,
        "location_verified": false,
        "name_evidence": "",
        "location_evidence": ""
    }}
]

STRICT EXTRACTION RULES:

1. Extract an individual human person's name only when explicitly
   supported by the supplied title or content.

2. Do not mistake a company, team, fan club, organisation, news
   publication, community, brand, or group for an individual.

3. Do not use a username, social media handle, URL, email address,
   job title, or organisation name as a person's name.

4. Extract location only when the supplied title or content explicitly
   identifies the person's location.

5. Do not infer a person's location from the search query, platform,
   URL, employer, sports team, or surrounding context.

6. Do not invent missing names, cities, states, or countries.

7. name_evidence must be an exact sentence or exact passage copied
   from the supplied title or content that supports person_name.

8. location_evidence must be an exact sentence or exact passage copied
   from the supplied title or content that supports location.

9. Do not paraphrase evidence.

10. If a name is uncertain, return an empty person_name and false.

11. If a location is uncertain, return an empty location and false.

12. A profile may have a verified name but an unverified location,
    or vice versa.

13. Do not combine evidence from different profiles.

14. Do not assume that a profile belongs to a person merely because
    its URL contains a person's name.

15. Return exactly one result per supplied profile. Preserve the
    original index.

16. Return valid JSON only. Do not include Markdown or explanations.
"""

    # ---------------------------------------------------------
    # 9. VERIFY THE MODEL'S EXTRACTION INDEPENDENTLY
    # ---------------------------------------------------------

    def _verify_extraction(
        self,
        candidate: dict,
        item: dict,
    ) -> dict:

        enriched = candidate.copy()

        source_text = self._get_source_text(candidate)

        person_name = item.get("person_name", "")
        location = item.get("location", "")

        name_evidence = item.get("name_evidence", "")
        location_evidence = item.get("location_evidence", "")

        if not isinstance(person_name, str):
            person_name = ""

        if not isinstance(location, str):
            location = ""

        if not isinstance(name_evidence, str):
            name_evidence = ""

        if not isinstance(location_evidence, str):
            location_evidence = ""

        person_name = person_name.strip()
        location = location.strip()
        name_evidence = name_evidence.strip()
        location_evidence = location_evidence.strip()

        # Name verification requires:
        # - The model's positive flag.
        # - A plausible individual name.
        # - Evidence that exists in this candidate's source.
        # - The extracted name appearing in that evidence.

        name_verified = (
            item.get("name_verified") is True
            and self._valid_person_name(person_name)
            and self._evidence_exists(name_evidence, source_text)
            and self._value_supported_by_evidence(
                person_name,
                name_evidence,
            )
        )

        # Location verification requires:
        # - The model's positive flag.
        # - A nonempty location.
        # - Evidence that exists in this candidate's source.
        # - The extracted location appearing in that evidence.

        location_verified = (
            item.get("location_verified") is True
            and bool(location)
            and len(location) <= 150
            and self._evidence_exists(location_evidence, source_text)
            and self._value_supported_by_evidence(
                location,
                location_evidence,
            )
        )

        enriched["person_name"] = person_name if name_verified else ""
        enriched["location"] = location if location_verified else ""

        enriched["name_evidence"] = (
            name_evidence if name_verified else ""
        )

        enriched["location_evidence"] = (
            location_evidence if location_verified else ""
        )

        enriched["name_verified"] = name_verified
        enriched["location_verified"] = location_verified

        enriched["identity_verification"] = (
            "evidence_supported"
            if name_verified and location_verified
            else "incomplete_evidence"
        )

        return enriched

    # ---------------------------------------------------------
    # 10. ENRICH CANDIDATES IN BATCHES
    # ---------------------------------------------------------

    def enrich(self, candidates: list) -> list:

        if not isinstance(candidates, list) or not candidates:
            return []

        enriched = []

        for start in range(0, len(candidates), self.BATCH_SIZE):

            batch = candidates[start:start + self.BATCH_SIZE]

            profiles = []

            for index, candidate in enumerate(batch):

                if not isinstance(candidate, dict):
                    continue

                profiles.append({
                    "index": index,
                    "title": candidate.get("title", ""),
                    "content": str(
                        candidate.get("content", "")
                    )[:self.MAX_CONTENT_LENGTH],
                    "url": candidate.get("url", ""),
                    "platform": (
                        candidate.get("actual_platform")
                        or candidate.get("platform", "")
                    ),
                })

            if not profiles:
                continue

            try:
                prompt = self._build_prompt(profiles)

                response = self.llm.generate(prompt)

                results = self._parse_json_array(response)

                # Keep only one response per valid profile index.
                indexed_results = {}

                for item in results:

                    if not isinstance(item, dict):
                        continue

                    index = item.get("index")

                    if not isinstance(index, int) or isinstance(index, bool):
                        continue

                    if index < 0 or index >= len(batch):
                        continue

                    if index in indexed_results:
                        continue

                    indexed_results[index] = item

                # Preserve original candidate ordering.
                for index, candidate in enumerate(batch):

                    if not isinstance(candidate, dict):
                        continue

                    item = indexed_results.get(index)

                    if item is None:
                        continue

                    verified_candidate = self._verify_extraction(
                        candidate,
                        item,
                    )

                    enriched.append(verified_candidate)

            except Exception as exc:

                # Do not fabricate data when AI extraction fails.
                # Log the error and continue with the next batch.
                print(
                    "Prospect enrichment batch failed "
                    f"(starting index {start}): {exc}"
                )

        return enriched