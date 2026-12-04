from groq import Groq

from app.core.config import settings
from app.modules.generation.llm_client import (
    GeneratedStudyMaterial,
    StudyMaterialGenerator,
)
from app.modules.generation.prompts import (
    STUDY_MATERIAL_SYSTEM_PROMPT,
    build_study_material_user_prompt,
)


class GroqStudyMaterialClient(StudyMaterialGenerator):
    """Groq-backed implementation of StudyMaterialGenerator."""

    def __init__(
        self,
        api_key: str | None = None,
        model: str | None = None,
        timeout: float | None = None,
        max_completion_tokens: int = 2000,
        reasoning_effort: str = "low",
    ) -> None:
        resolved_key = api_key or (
            settings.GROQ_KEY.get_secret_value() if settings.GROQ_KEY is not None else None
        )
        self._client = Groq(
            api_key=resolved_key,
            timeout=timeout if timeout is not None else settings.GROQ_TIMEOUT_SECONDS,
        )
        self._model = model or settings.GROQ_MODEL
        self._max_completion_tokens = max_completion_tokens
        self._reasoning_effort = reasoning_effort

    def generate_study_material(self, text: str) -> GeneratedStudyMaterial:
        """Generate a summary and page-cited flashcards from selected lesson text."""
        completion = self._client.chat.completions.create(
            model=self._model,
            messages=[
                {"role": "system", "content": STUDY_MATERIAL_SYSTEM_PROMPT},
                {"role": "user", "content": build_study_material_user_prompt(text)},
            ],
            response_format={
                "type": "json_schema",
                "json_schema": {
                    "name": "study_material",
                    "strict": True,
                    "schema": GeneratedStudyMaterial.model_json_schema(),
                },
            },
            reasoning_effort=self._reasoning_effort,
            max_completion_tokens=self._max_completion_tokens,
        )
        content = completion.choices[0].message.content
        if content is None:
            raise ValueError("Groq returned an empty response content.")
        return GeneratedStudyMaterial.model_validate_json(content)