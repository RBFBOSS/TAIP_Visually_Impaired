# Usage of AI Report

## How AI was used
The AI assistant helped add voice commands by:

- choosing the approach (the browser’s Web Speech API, with no backend changes);
- writing the speech recognition hook, the voice button and the command list;
- connecting commands to display settings, lessons, flashcards and the quiz;
- troubleshooting problems found during integration.

## Advantages
- **Speed:** working code for new commands was produced quickly.
- **Fits existing code:** after reading the project files, it could reuse existing functions and give targeted changes.
- **Guidance:** it explained where each change goes and what to install.
- **Accessibility hints:** it pointed out issues such as the microphone picking up spoken text and screen reader overlap.

## Disadvantages
- **Limited testing:** some files were type-checked, but nothing was tested by the AI with a real microphone or browser.
- **Not always right the first time:** for example, “stop reading” failed because the app’s own speech interfered with recognition.
- **Needs context:** accurate changes required sharing the relevant source files.
- **Manual integration:** snippets placed or skipped incorrectly can break a feature, such as the voice button not appearing.
- **Risk of weak understanding:** copying code without reviewing it makes maintenance harder.

Claude chat URL: https://claude.ai/chat/af1622db-f47c-3aa7-ab75-1469cdbcce90
