# AI-Powered Multi-Platform Prospect Discovery API

An AI-powered prospect discovery system that searches publicly accessible sources, identifies relevant individuals, validates social profile URLs, removes duplicate profiles, extracts publicly available contact information, and returns structured JSON responses through a REST API.

## Overview

Finding relevant prospects across multiple online platforms can require significant manual research.

This project automates the prospect discovery workflow using natural language processing, public search, AI-assisted classification, profile validation, and evidence-based information extraction.

The system is designed to prioritize accuracy, relevance, and responsible handling of publicly accessible information.

## Key Features

- Natural language query understanding.
- Platform-specific search query generation.
- Public search result discovery.
- Social profile URL validation.
- AI-assisted prospect relevance classification.
- Evidence-based person and location extraction.
- Duplicate profile detection and removal.
- Public email and WhatsApp link extraction.
- Structured JSON responses using Pydantic.
- Independent platform failure handling.
- Request IDs and execution-time monitoring.
- Automatic API documentation through Swagger UI.

## Technology Stack

| Component | Technology |
|---|---|
| Backend | Python |
| API Framework | FastAPI |
| API Validation | Pydantic |
| LLM Integration | Google Gemini |
| Search Integration | Tavily |
| HTTP Client | HTTPX |
| Environment Configuration | Pydantic Settings |
| Testing | Pytest |
| API Documentation | Swagger UI / OpenAPI |

## System Architecture

The application follows a modular processing pipeline.

```text
                  USER QUERY
                      |
                      v
             QUERY UNDERSTANDING
                      |
                      v
          PLATFORM QUERY GENERATION
                      |
                      v
             PUBLIC SEARCH
                      |
                      v
             PROFILE VALIDATION
                      |
                      v
           RELEVANCE CLASSIFICATION
                      |
                      v
                DEDUPLICATION
                      |
                      v
             PROSPECT ENRICHMENT
                      |
                      v
            CONTACT EXTRACTION
                      |
                      v
            RESPONSE CONSTRUCTION
                      |
                      v
             PYDANTIC VALIDATION
                      |
                      v
                JSON RESPONSE
```

### Processing Components

| Component | Responsibility |
|---|---|
| QueryService | Validates and interprets natural language queries. |
| PlatformQueryService | Generates platform-specific search queries. |
| SearchService | Retrieves and validates public search results. |
| DiscoveryService | Coordinates multi-platform discovery. |
| ProfileValidationService | Validates individual social profile URL structures. |
| RelevanceService | Determines whether candidates match the requested audience or business role. |
| DeduplicationService | Removes duplicate profiles using normalized URLs. |
| ProspectEnrichmentService | Extracts and verifies identity information against source evidence. |
| ContactExtractionService | Extracts publicly available email addresses, WhatsApp links, and social links. |
| ProspectResponseBuilder | Constructs the final structured response. |

## Supported Platforms

### Search Sources

- Google
- LinkedIn
- X
- YouTube
- Instagram
- Facebook
- Threads

### Contact Platforms

- LinkedIn
- X
- YouTube
- Instagram
- Facebook
- Threads
- Email
- WhatsApp

Google is used as a search source rather than an individual contact profile.

## Installation

### Prerequisites

- Python 3.12 or later.
- Google Gemini API key.
- Tavily API key.
- Git.

### 1. Clone the repository

```bash
git clone https://github.com/Spsindhuja/ai-link-analysis.git
cd ai-link-analysis
```

### 2. Create a virtual environment

Windows:

```cmd
python -m venv .venv
.venv\Scripts\activate
```

### 3. Install dependencies

```cmd
python -m pip install --upgrade pip
pip install -r requirements.txt
```

### 4. Configure environment variables

Create a `.env` file in the project root.

```dotenv
GOOGLE_API_KEY=your_google_api_key
GEMINI_MODEL=gemini-3.5-flash-lite
TAVILY_API_KEY=your_tavily_api_key
```

Never commit `.env` or expose API credentials publicly.

### 5. Start the application

```cmd
python -m uvicorn app.main:app --host 0.0.0.0 --port 4000 --reload
```

The API will be available at:

`http://127.0.0.1:4000`

## API Documentation

Interactive Swagger documentation:

`http://127.0.0.1:4000/docs`

ReDoc documentation:

`http://127.0.0.1:4000/redoc`

OpenAPI specification:

`http://127.0.0.1:4000/openapi.json`

## API Endpoints

### 1. Root Endpoint

**GET /**

Returns basic API information.

### 2. Health Check

**GET /health**

Checks whether the API application is running.

### 3. Prospect Discovery

**POST /prospect-discovery**

Discovers relevant prospects based on a natural language query.

#### Example Request

```json
{
  "query": "Football lovers in Washington DC in USA"
}
```

#### Example Response Structure

The following is an illustrative response structure, not a claim of actual discovery:

```json
{
  "success": true,
  "query": "Football lovers in Washington DC in USA",
  "total_prospects": 1,
  "prospects": [
    {
      "name": "Example Person",
      "location": "Washington DC, USA",
      "social_link": [
        {
          "platform": "LinkedIn",
          "link": "https://linkedin.com/in/example-profile"
        }
      ]
    }
  ]
}
```

Actual prospects and links must come from validated public evidence. The application should not invent people or contact information.

## Example API Requests

### Using cURL

```cmd
curl -X POST "http://127.0.0.1:4000/prospect-discovery" -H "Content-Type: application/json" -d "{\"query\":\"Football lovers in Washington DC in USA\"}"
```

### Using Python

```python
import requests

url = "http://127.0.0.1:4000/prospect-discovery"

payload = {
    "query": "Football lovers in Washington DC in USA"
}

response = requests.post(url, json=payload)

print(response.status_code)
print(response.json())
```

## Mandatory Test Queries

The application is designed to handle the following discovery scenarios:

1. Football lovers in Washington DC in USA.
2. Digital marketing agency owners in New York USA.
3. Startup founders in London UK.
4. Cricket lovers in Ahmedabad India.
5. Restaurant owners in Dubai UAE.

These queries cover different audiences, industries, business roles, sports interests, and geographic locations.

## Testing

The project uses Pytest for automated testing.

Run the complete test suite:

```cmd
python -m pytest
```

Current verified test results:

| Metric | Result |
|---|---:|
| Total tests | 18 |
| Passed | 18 |
| Failed | 0 |
| Warnings | 0 |

Test coverage includes:

- Query validation.
- Invalid input handling.
- LinkedIn profile validation.
- Invalid URL rejection.
- Duplicate URL removal.
- Same-name, different-profile preservation.
- Email validation.
- Placeholder email rejection.
- WhatsApp number validation.
- Person name validation.
- Organization name rejection.
- Empty response construction.
- Response count consistency.

Run tests with detailed output:

```cmd
python -m pytest tests/test_link_analysis.py -v
```

## Monitoring and Error Handling

The API implements:

- Unique request IDs.
- Request execution-time measurement.
- Pipeline-stage execution logging.
- Result-count logging.
- Stage-specific exception handling.
- Generic client-facing error messages.
- Final response schema validation.

Response headers include:

- `X-Request-ID`
- `X-Process-Time-Ms`

Internal exception details are logged rather than exposed in API error responses.

## Security and Responsible Data Handling

The application is designed around publicly accessible information.

Important safeguards include:

- HTTPS-based profile URL validation.
- Rejection of unsupported profile URL structures.
- Validation of email and WhatsApp contact formats.
- Evidence-based identity extraction.
- Duplicate removal using normalized profile URLs.
- No intentional fabrication of prospects or contact details.
- No authentication bypass or private-profile access.

A structurally valid profile URL does not independently prove account ownership or identity. Similarly, an extracted contact method is not automatically proof that it belongs to the identified person.

## Project Structure

```text
ai-link-analysis/
│
├── app/
│   ├── main.py
│   ├── config.py
│   ├── schemas.py
│   │
│   ├── services/
│   │   ├── query_service.py
│   │   ├── platform_query_service.py
│   │   ├── search_service.py
│   │   ├── discovery_service.py
│   │   ├── profile_validation_service.py
│   │   ├── relevance_service.py
│   │   ├── deduplication_service.py
│   │   ├── prospect_enrichment_service.py
│   │   ├── contact_extraction_service.py
│   │   └── response_builder.py
│   │
│   └── utils/
│
├── tests/
│   └── test_link_analysis.py
│
├── .env.example
├── .gitignore
├── pytest.ini
├── requirements.txt
└── README.md
```

## Current Limitations

- Search coverage depends on the availability and quality of public search results.
- Some platforms may restrict indexing or public search visibility.
- AI classification and extraction depend on the quality of available source evidence.
- Contact extraction does not independently establish contact ownership.
- URL validation verifies profile structure rather than account authenticity.
- Live search and LLM integrations require valid API credentials.
- Search-provider quotas and rate limits can affect discovery.

## Future Improvements

- Expanded automated test coverage.
- Additional search-provider integrations.
- More robust source-evidence tracking.
- Improved confidence scoring and relevance evaluation.
- Production-specific CORS configuration.
- Deployment monitoring and performance benchmarking.
- Comparative evaluation of multiple LLM providers.

## License

Add an appropriate license before publicly distributing this project."# ai-link-analysis" 
