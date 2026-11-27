from google import genai

from app.config import settings


class GeminiService:

    def __init__(self):
        if not settings.google_api_key:
            raise RuntimeError("Google API key is not configured.")

        self.client = genai.Client(
            api_key=settings.google_api_key
        )

        self.model = settings.gemini_model

    def generate(self, prompt: str) -> str:

        response = self.client.models.generate_content(
            model=self.model,
            contents=prompt
        )

        if not response.text:
            raise RuntimeError("Gemini returned an empty response.")

        return response.text