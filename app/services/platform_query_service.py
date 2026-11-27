
import logging
import re
import unicodedata


logger = logging.getLogger(__name__)


class PlatformQueryService:

    # ---------------------------------------------------------
    # CONFIGURATION
    # ---------------------------------------------------------

    PLATFORMS = [
        "Google",
        "LinkedIn",
        "X",
        "YouTube",
        "Instagram",
        "Facebook",
        "Threads"
    ]

    PLATFORM_DOMAINS = {
        "LinkedIn": "site:linkedin.com/in/",
        "X": "site:x.com",
        "YouTube": "site:youtube.com/@",
        "Instagram": "site:instagram.com",
        "Facebook": "site:facebook.com/people/",
        "Threads": "site:threads.net"
    }

    SPORT_KEYWORDS = {
        "american_football": "American football NFL",
        "soccer": "soccer association football",
        "cricket": "cricket"
    }

    PERSONAL_INTEREST_QUERIES = {

        "american_football": [
            '("football fan" OR "NFL fan" OR "football lover" OR "diehard football fan")',
            '("I love watching the NFL" OR "lifelong football fan" OR "NFL enthusiast")'
        ],

        "soccer": [
            '("soccer fan" OR "soccer lover" OR "football fan" OR "soccer enthusiast")',
            '("I love watching soccer" OR "lifelong soccer fan" OR "soccer supporter")'
        ],

        "cricket": [
            '("cricket fan" OR "cricket lover" OR "cricket enthusiast" OR "diehard cricket fan")',
            '("I love watching cricket" OR "lifelong cricket fan" OR "cricket supporter")'
        ]
    }

    BUSINESS_ROLE_QUERIES = [
        '("owner" OR "founder" OR "co-founder")',
        '("CEO" OR "managing director" OR "business owner" OR "company founder")'
    ]

    MAX_QUERY_LENGTH = 1000
    MAX_SEARCH_TERMS = 8

    # ---------------------------------------------------------
    # 1. TEXT NORMALIZATION
    # ---------------------------------------------------------

    @staticmethod
    def _clean(value):

        if not isinstance(value, str):
            return ""

        value = unicodedata.normalize("NFKC", value)
        value = " ".join(value.split())

        return value.strip()

    # ---------------------------------------------------------
    # 2. LOCATION EXTRACTION
    # ---------------------------------------------------------

    def _get_location(self, query_data):

        parts = []
        seen = set()

        for field in ["city", "state", "country"]:

            value = self._clean(query_data.get(field))

            key = value.casefold()

            if value and key not in seen:

                seen.add(key)
                parts.append(value)

        return " ".join(parts)

    # ---------------------------------------------------------
    # 3. INTEREST EXTRACTION
    # ---------------------------------------------------------

    def _get_interest(self, query_data):

        return (
            self._clean(query_data.get("interest"))
            or self._clean(query_data.get("audience"))
        )

    # ---------------------------------------------------------
    # 4. SEARCH TERM VALIDATION
    # ---------------------------------------------------------

    def _get_search_terms(self, query_data):

        terms = query_data.get("search_terms", [])

        if not isinstance(terms, list):
            raise ValueError("search_terms must be a list.")

        cleaned = []
        seen = set()

        for term in terms:

            if not isinstance(term, str):
                continue

            term = self._clean(term)

            if not term or len(term) > 200:
                continue

            if any(
                unicodedata.category(char).startswith("C")
                for char in term
            ):
                continue

            key = term.casefold()

            if key not in seen:

                seen.add(key)
                cleaned.append(term)

        return cleaned[:self.MAX_SEARCH_TERMS]

    # ---------------------------------------------------------
    # 5. TARGET TYPE VALIDATION
    # ---------------------------------------------------------

    @staticmethod
    def _validate_target_type(target_type):

        if target_type not in ["individual", "business"]:

            raise ValueError("Invalid target_type.")

        return target_type

    # ---------------------------------------------------------
    # 6. SPORT CONTEXT
    # ---------------------------------------------------------

    def _get_sport_context(self, query_data):

        sport_type = query_data.get("sport_type")

        if sport_type is None:
            return "", None

        if sport_type not in [
            "american_football",
            "soccer",
            "cricket",
            "other"
        ]:

            raise ValueError("Invalid sport_type.")

        return (
            self.SPORT_KEYWORDS.get(sport_type, ""),
            sport_type
        )

    # ---------------------------------------------------------
    # 7. SEARCH STRATEGY
    # ---------------------------------------------------------

    def _get_search_strategy(
        self,
        query_data,
        target_type,
        search_terms,
        sport_type
    ):

        # Sports enthusiasts: prioritize explicit personal-interest
        # expressions rather than professional sports employment.

        if (
            target_type == "individual"
            and sport_type in self.PERSONAL_INTEREST_QUERIES
        ):

            return self.PERSONAL_INTEREST_QUERIES[sport_type]

        # Business owners: explicitly search for ownership roles.

        if target_type == "business":

            interest = self._get_interest(query_data)

            return [
                f'"{interest}" {self.BUSINESS_ROLE_QUERIES[0]}',
                f'"{interest}" {self.BUSINESS_ROLE_QUERIES[1]}'
            ]

        # General individual discovery.

        if search_terms:

            return search_terms[:2]

        interest = self._get_interest(query_data)

        return [
            f'"{interest}" professional',
            f'"{interest}" enthusiast'
        ]

    # ---------------------------------------------------------
    # 8. QUERY CONSTRUCTION
    # ---------------------------------------------------------

    def _build_query(
        self,
        platform,
        term,
        location,
        sport_context,
        target_type
    ):

        parts = []

        domain = self.PLATFORM_DOMAINS.get(platform)

        if domain:
            parts.append(domain)

        if sport_context:
            parts.append(sport_context)

        parts.append(term)

        if location:
            parts.append(f'"{location}"')

        query = " ".join(parts)

        if len(query) > self.MAX_QUERY_LENGTH:

            raise ValueError("Generated search query is too long.")

        return query

    # ---------------------------------------------------------
    # 9. MAIN QUERY GENERATION
    # ---------------------------------------------------------

    def generate_queries(self, query_data):

        if not isinstance(query_data, dict):

            raise ValueError(
                "Query understanding data must be a dictionary."
            )

        target_type = self._validate_target_type(
            query_data.get("target_type", "individual")
        )

        interest = self._get_interest(query_data)

        if not interest:

            raise ValueError("Interest is missing.")

        search_terms = self._get_search_terms(query_data)

        sport_context, sport_type = self._get_sport_context(
            query_data
        )

        location = self._get_location(query_data)

        search_strategy = self._get_search_strategy(
            query_data=query_data,
            target_type=target_type,
            search_terms=search_terms,
            sport_type=sport_type
        )

        platform_queries = {}

        for platform in self.PLATFORMS:

            queries = []

            for term in search_strategy[:2]:

                generated_query = self._build_query(
                    platform=platform,
                    term=term,
                    location=location,
                    sport_context=sport_context,
                    target_type=target_type
                )

                if generated_query not in queries:
                    queries.append(generated_query)

            platform_queries[platform] = queries

        logger.info(
            "Platform queries generated. "
            "Target: %s | Platforms: %s | Location provided: %s",
            target_type,
            len(platform_queries),
            bool(location)
        )

        return platform_queries
