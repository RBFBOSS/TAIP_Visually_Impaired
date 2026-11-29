class DocumentNotFoundError(Exception):
    """Raised when a requested document is not found."""
    pass


class PdfExtractionError(Exception):
    """Raised when no text can be loaded from a PDF."""
    pass


class PageSelectionError(Exception):
    """Raised when the requested pages cannot be sent for generation."""
    pass


class AiGenerationError(Exception):
    """Raised when the AI provider cannot generate valid study material."""
    pass


class FlashcardNotFoundError(Exception):
    """Raised when a requested flashcard is not found."""
    pass
