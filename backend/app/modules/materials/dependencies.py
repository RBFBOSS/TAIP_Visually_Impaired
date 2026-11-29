from dataclasses import asdict, is_dataclass


def _citation_to_dict(citation) -> dict:
    if citation is None:
        return {}
    if hasattr(citation, "model_dump"):
        return citation.model_dump()
    if is_dataclass(citation):
        return asdict(citation)
    return {
        "id": getattr(citation, "id", None),
        "section_id": getattr(citation, "section_id", None),
        "page_number": getattr(citation, "page_number", None),
        "source_excerpt": getattr(citation, "source_excerpt", None),
    }

