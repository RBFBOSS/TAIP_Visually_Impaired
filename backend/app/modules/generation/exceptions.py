class DocumentNotFoundError(Exception):
    """Raised when a requested document is not found."""
    pass


class PageSelectionError(Exception):
    """Raised when the requested pages cannot be sent for generation."""
    pass


class AiGenerationError(Exception):
    """Raised when the AI provider cannot generate valid study material."""
    pass
