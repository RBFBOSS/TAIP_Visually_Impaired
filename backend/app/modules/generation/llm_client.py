from typing import List, Protocol
from pydantic import BaseModel, ConfigDict


class Citation(BaseModel):
    model_config = ConfigDict(extra="forbid")
    page_number: int
    source_excerpt: str


class GeneratedFlashcard(BaseModel):
    model_config = ConfigDict(extra="forbid", from_attributes=True)
    question: str
    answer: str
    citations: List[Citation]


class GeneratedStudyMaterial(BaseModel):
    model_config = ConfigDict(extra="forbid")
    summary: str
    summary_citation: Citation
    flashcards: list[GeneratedFlashcard]


class StudyMaterialGenerator(Protocol):
    """Protocol for generating structured study material from lesson text."""

    def generate_study_material(self, text: str) -> GeneratedStudyMaterial:
        ...