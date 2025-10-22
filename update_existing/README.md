# Crowdin Glossary Auto-Updater

This script automatically updates a Crowdin glossary by finding and reusing existing translations from within the same project.

## How it Works

The script connects to the Crowdin API and performs the following steps:

1.  Fetches all terms from the specified glossary.
2.  Identifies terms that have an English source but are missing translations in other project languages.
3.  For each missing translation, it searches the project's existing translations to find a match.
4.  If a matching translation is found, it adds it to the glossary under the correct concept.

This helps ensure terminology consistency across languages without requiring manual updates.

## Setup and Usage

### 1. Dependencies

Install the required Python packages:

```bash
pip install -r requirements.txt
```

### 2. Configuration

This script is configured using environment variables. Create a `.env` file or export the following variables in your shell:

```bash
# Your personal access token for the Crowdin API
export CROWDIN_TOKEN="your-access-token"

# The numeric ID of your Crowdin project
export CROWDIN_PROJECT_ID="123456"

# The numeric ID of the glossary to be updated
export CROWDIN_GLOSSARY_ID="78910"

# The base URL for the Crowdin API (defaults to https://api.crowdin.com)
# For Enterprise, use your organization-specific URL (e.g., https://<org>.api.crowdin.com)
export CROWDIN_BASE_URL="https://api.crowdin.com"
```

**Note:** The access token must have `Manage glossaries` and `View translations` permissions.

### 3. Running the Script

#### Basic Usage

Execute the script from your terminal:

```bash
python3 update_glossary_from_translations.py
```

The script will:
1. Download all source strings and translations from Crowdin (cached locally in `.cache/` for faster subsequent runs)
2. Search for missing glossary translations
3. Add any found translations to the glossary

#### Command-Line Options

```bash
# Load glossary from a local JSON file instead of the API
python3 update_glossary_from_translations.py --file glossary.json

# Dry run mode - simulate without making changes
python3 update_glossary_from_translations.py --dry-run

# Save modified glossary to a file in dry-run mode
python3 update_glossary_from_translations.py --dry-run --output-file modified-glossary.json

# Process only specific languages (much faster)
python3 update_glossary_from_translations.py --languages fr,es-ES,de

# Force refresh cache (ignore existing cached translations)
python3 update_glossary_from_translations.py --no-cache

# Use LLM to extract translations from longer phrases (requires OpenAI-compatible API)
python3 update_glossary_from_translations.py --use-llm --languages fr
```

#### LLM-Based Extraction (Advanced)

By default, the script only finds **exact matches** of glossary terms in source strings. If a term like "Bible" only appears in longer phrases like "Bible module..." or "Study Bible tools", it won't be found.

The `--use-llm` flag enables AI-powered extraction that can identify how a term is translated within longer phrases:

```bash
# Enable LLM extraction
python3 update_glossary_from_translations.py --use-llm --languages fr
```

**How it works:**
1. Finds source strings containing the glossary term (e.g., "disable" appears in "Disable ALL Internet use")
2. Gets the translations of those strings
3. Uses an LLM to:
   - Extract the translation from the phrase pairs
   - Suggest the correct standalone form (preserving part of speech)
   - Choose the best option
4. Example: From "Bible module..." → "module biblique", the LLM recognizes:
   - Extracted: "biblique" (adjective)
   - Suggested: "Bible" (noun - correct part of speech)
   - Uses: "Bible"

**Requirements:**
- OpenAI-compatible API endpoint
- Set environment variables in `.env`:
  ```bash
  OPENAI_API_KEY="your-api-key"
  OPENAI_API_BASE_URL="https://api.openai.com/v1"  # or your custom endpoint
  OPENAI_MODEL="gpt-4o-mini"  # or your preferred model
  ```

**Example results with LLM:**
- "disable" → "désactiver" ✓ (extracted from "Disable ALL Internet use")
- "Bible" → "Bible" ✓ (extracted from "Bible module...")
- "computer" → "ordinateur" ✓ (extracted from "Other computer name")
```

#### Caching

The script caches all downloaded translations in the `.cache/` directory. This makes subsequent runs nearly instant (milliseconds instead of minutes). The cache files are:
- `source_strings_{PROJECT_ID}.json` - All source strings from the project
- `translations_{PROJECT_ID}_{LANG}.json` - All translations for each language

To refresh the cache, use `--no-cache` or delete the `.cache/` directory.

## How Matching Works

The script searches for **exact matches** of glossary terms in the project's source strings. The matching process:

1. **Normalizes both the glossary term and source strings** by:
   - Decoding HTML entities (`&amp;` → `&`, `&gt;` → `>`, etc.)
   - Removing underscores (`_`)
   - Removing ampersands (`&`)
   - Converting to lowercase
   - Trimming whitespace

2. **Requires exact matches** - the glossary term must match a complete source string after normalization. For example:
   - ✓ Glossary term "Concordance" matches source string "Concordance"
   - ✗ Glossary term "Bible" does NOT match source string "Bible module..." (not exact)
   - ✗ Glossary term "disable" does NOT match source string "Disable ALL Internet use" (not exact)

**Note**: If a glossary term doesn't exist as a standalone translatable string in your Crowdin project, the script won't find a translation for it. This is by design to avoid incorrect matches from partial strings.
