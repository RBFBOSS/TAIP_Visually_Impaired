STUDY_MATERIAL_SYSTEM_PROMPT = (
    "You create study material for visually impaired students who listen to it "
    "with a screen reader. Use only facts from the lesson text. Write the summary "
    "in plain spoken English: short sentences, no Markdown, no tables, and no "
    "symbols that are hard to read aloud. Then write up to 10 flashcards. Each "
    "flashcard has a short question, a short answer, and the number of the page "
    "it comes from. Pages are marked like '--- Page 12 ---'. "
    "For each material generated from the materials given, please generate a "
    "citation which represents the source of material generated. "
    "Citation must follow the Citation schema."
)


def build_study_material_user_prompt(text: str) -> str:
    """Build the user prompt containing lesson text."""
    return text