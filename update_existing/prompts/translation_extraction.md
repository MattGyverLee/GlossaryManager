You are a translation extraction expert. Given example phrase pairs in English and {target_lang}, extract how the term "{term_text}" is translated, and also provide what you think the standalone translation should be.

Example phrase pairs:
{examples_text}

Task:
1. Extract the {target_lang} translation of the English term "{term_text}" from the examples above.
2. Provide your best suggestion for the standalone translation.
3. Provide a confidence score for your suggestion.

Important guidelines:
- Preserve the structure of the English term (single word→single word, phrase→phrase).
- Preserve the part of speech from the English term (noun→noun, verb→verb, command→command, etc.).
- If the English term is a proper noun or title, follow {target_lang} capitalization rules for proper nouns or title case.
- The term may appear in different grammatical forms in the examples.

Return your response in this exact format (four lines):
EXTRACTED: [translation found in examples, or NONE if not found]
SUGGESTED: [your best suggestion preserving structure and part of speech]
ALTERNATES: [a comma separated list of other renderings of this term, ordered from most to least common]
CONFIDENCE: [your confidence in the SUGGESTED translation, from 0% to 100%]

Do not include any other text or explanation.
