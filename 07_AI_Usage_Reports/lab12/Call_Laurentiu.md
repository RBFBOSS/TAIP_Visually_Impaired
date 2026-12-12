# AI Usage Report – Lab 12

**Author:** Call Laurentiu  
**AI Tool:** Gemini
**Scope:** Flashcard regeneration (>50% invalidated) and functional test classes for the Validator & Materials components.

## How AI Was Used

I used the AI assistant as a supporting tool while designing and implementing the features, mainly for checking edge cases, debugging, and speeding up repetitive test scaffolding:

- **Design & edge-case checks:** Discussed how to integrate flashcard regeneration with the existing ARQ worker (`generate_study_material_task`) without altering the database schema or breaking the initial PDF generation flow.
- **Debugging assistance:** Used it to trace a PostgreSQL `ForeignKeyViolation` on `review_logs` (`ON DELETE RESTRICT`) when replacing rejected flashcards, as well as stale Redis cache keys (`materials:doc:*`) after background regeneration.
- **Test scaffolding:** Asked for suggestions on structuring functional test classes (`pytest`) and boundary cases (e.g., exact 50% vs. >50% threshold, role authorization, and preserving approved cards) to reach >80% coverage on `app.modules.validator` and `app.modules.materials`.

## Prompts Used (Summary)

- *"How can I trigger flashcard regeneration through the existing ARQ task when >50% of cards are rejected, while keeping already-approved cards untouched and without changing the DB schema?"*
- *"Why does deleting old flashcards fail when a student already reviewed them, and how should Redis cache invalidation be handled in the worker?"*
- *"Suggest functional test cases and pytest class structure to cover the validator and materials modules above 80% coverage."*

## How Results Were Adapted & Human Contribution

I defined the feature behavior, chose manual validator-triggered regeneration with a loading state instead of interrupting the review flow automatically, decided to preserve already-approved flashcards, adjusted the validator progress bar to reflect actual generated cards, resolved merge conflicts on `main`, and verified all 101 tests (95% combined coverage, 100% on `validator`) and end-to-end UI behavior locally.
