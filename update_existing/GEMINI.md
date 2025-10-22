# GEMINI.md - Crowdin Glossary Auto-Updater

## Project Overview

This project contains a Python script designed to automatically update a Crowdin glossary. It identifies glossary terms that have a source entry (e.g., in English) but are missing translations in other project languages. It then searches the existing Crowdin project translations for that term and, if a translation is found, adds it to the glossary.

The primary goal is to ensure consistent terminology across all languages by reusing existing translation work, thereby reducing manual effort.

**Key Technologies:**
*   Python 3
*   Crowdin API v2

**Architecture:**
*   A single Python script (`update_glossary_from_translations.py`)
*   Uses `requests` for API communication and `tqdm` for progress indication.
*   Configuration is managed through environment variables.

## Building and Running

### 1. Environment Setup

**Dependencies:**

The project requires `requests` and `tqdm`. Install them using pip:
```bash
pip install requests tqdm
```

**Environment Variables:**

The script requires the following environment variables to be set. You can place these in a `.env` file and source it, or set them directly in your shell.

```bash
# Your personal access token for the Crowdin API
export CROWDIN_TOKEN="your-access-token"

# The numeric ID of your Crowdin project
export CROWDIN_PROJECT_ID="123456"

# The numeric ID of the glossary to be updated
export CROWDIN_GLOSSARY_ID="78910"

# The base URL for the Crowdin API. Defaults to https://api.crowdin.com
# For Enterprise, use your organization-specific URL (e.g., https://<org>.api.crowdin.com)
export CROWDIN_BASE_URL="https://api.crowdin.com"
```
**Note:** The `CROWDIN_TOKEN` requires `Manage glossaries` and `View translations` permissions.

### 2. Running the Script

Once the dependencies are installed and environment variables are set, you can run the script:

```bash
python3 update_glossary_from_translations.py
```

The script will display a progress bar and log the translations it adds to the glossary.

## Development Conventions

### Proposed Project Structure

The specification document suggests the following structure:

```
crowdin-glossary-auto-update/
├── update_glossary_from_translations.py
├── requirements.txt
└── README.md
```

### Testing Strategy

*   **Dry Run:** Before running with write permissions, consider modifying the `add_glossary_term()` function to only print what *would* be added, without making the actual API call.
*   **Limited Scope:** Test on a dedicated test glossary or by filtering the script to run on a small subset of concept IDs to validate the logic.
*   **Rate Limiting:** The Crowdin API has rate limits. If you encounter throttling errors, consider adding a `time.sleep()` call within the loops that make API requests.
