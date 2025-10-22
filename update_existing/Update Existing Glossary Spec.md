Here’s a **complete, implementation-ready `Spec.md`** for your “auto-populate glossary” project.
It’s written in the structured style you normally use for Claude Code or Gemini Vibe-Coding bots — ready to feed directly into their build-plan loop.

---

# **Spec.md – Crowdin Glossary Auto-Updater from Existing Translations**

## 🧭 Goal

Automatically fill in missing translations in a Crowdin glossary by harvesting **existing translations** from the same project.
The script connects to Crowdin’s REST API, checks for glossary terms that exist in English (or any defined source language) but lack target equivalents, searches the project’s translations, and adds the found translations back to the glossary.

This ensures consistent terminology coverage across all project languages without manual glossary editing.

---

## ⚙️ Requirements

### Inputs

* **Crowdin API v2 access token** (Personal Access Token)
* **Crowdin project ID**
* **Crowdin glossary ID**
* **Crowdin base URL**

  * Defaults to `https://api.crowdin.com`
  * For Enterprise, use your org-specific URL, e.g. `https://<org>.api.crowdin.com`

### Outputs

* Updated glossary entries with newly added term translations
* CLI progress feedback
* Optional log of added translations

---

## 🧩 Environment Setup

### Dependencies

```bash
pip install requests tqdm
```

### Environment Variables

```bash
export CROWDIN_TOKEN="your-access-token"
export CROWDIN_PROJECT_ID="123456"
export CROWDIN_GLOSSARY_ID="78910"
export CROWDIN_BASE_URL="https://api.crowdin.com"
```

### Permissions

The access token must have:

* `Manage glossaries`
* `View translations`

---

## 🧱 Project Structure

```
crowdin-glossary-auto-update/
├── update_glossary_from_translations.py
├── requirements.txt
└── README.md
```

`requirements.txt`

```
requests
tqdm
```

---

## 🧠 Core Algorithm

1. **Fetch glossary entries**

   * Use `GET /api/v2/glossaries/{id}/terms` with pagination.
   * Group terms by `conceptId` so each term set can hold multiple language entries.

2. **Determine project languages**

   * `GET /api/v2/projects/{projectId}` → extract all `targetLanguages`.

3. **Check for missing translations**

   * For each concept:

     * Identify the source term (e.g., `"en"` text).
     * For every target language missing that term:

       * Search project translations via `GET /api/v2/projects/{projectId}/translations?languageId=<lang>&search=<term>`
       * If a translation is found → move to step 4.

4. **Add translation to glossary**

   * `POST /api/v2/glossaries/{id}/terms`

     ```json
     {
       "text": "translated term",
       "languageId": "fr",
       "conceptId": 123456
     }
     ```

5. **Feedback**

   * Use `tqdm` for progress bar.
   * Print ✅ / ❌ for success or failure.

---

## 🐍 Full Script

```python
#!/usr/bin/env python3
"""
update_glossary_from_translations.py
------------------------------------
Fills missing glossary translations by reusing existing project translations.

Logic:
 1. Fetch all glossary concepts + terms.
 2. For each English term missing a translation in target languages:
      - Search Crowdin project translations for that term.
      - If found, add the translation to the glossary.
"""

import os
import requests
from tqdm import tqdm

TOKEN = os.getenv("CROWDIN_TOKEN")
PROJECT_ID = os.getenv("CROWDIN_PROJECT_ID")
GLOSSARY_ID = os.getenv("CROWDIN_GLOSSARY_ID")
BASE_URL = os.getenv("CROWDIN_BASE_URL", "https://api.crowdin.com")

if not all([TOKEN, PROJECT_ID, GLOSSARY_ID]):
    raise SystemExit("Missing environment variables: CROWDIN_TOKEN, PROJECT_ID, or GLOSSARY_ID")

HEADERS = {"Authorization": f"Bearer {TOKEN}"}


def get_glossary_terms():
    """Fetch all glossary terms grouped by concept ID."""
    terms = []
    url = f"{BASE_URL}/api/v2/glossaries/{GLOSSARY_ID}/terms"
    params = {"limit": 500}
    while url:
        r = requests.get(url, headers=HEADERS, params=params)
        r.raise_for_status()
        data = r.json()
        terms.extend(data["data"])
        url = data["pagination"].get("next")
    return terms


def get_project_languages():
    """Return all target language IDs for the project."""
    r = requests.get(f"{BASE_URL}/api/v2/projects/{PROJECT_ID}", headers=HEADERS)
    r.raise_for_status()
    data = r.json()["data"]
    return [lang["id"] for lang in data["targetLanguages"]]


def find_translation(term_text, target_lang):
    """Search project translations for this term in a given target language."""
    endpoint = f"{BASE_URL}/api/v2/projects/{PROJECT_ID}/translations"
    params = {"languageId": target_lang, "limit": 5, "search": term_text}
    r = requests.get(endpoint, headers=HEADERS, params=params)
    if r.status_code != 200:
        return None
    results = r.json().get("data", [])
    if not results:
        return None
    # Take the first translation found
    return results[0]["data"]["text"]


def add_glossary_term(concept_id, target_lang, translation_text):
    """Add a translation to an existing glossary concept."""
    payload = {
        "text": translation_text,
        "languageId": target_lang,
        "conceptId": concept_id,
    }
    r = requests.post(
        f"{BASE_URL}/api/v2/glossaries/{GLOSSARY_ID}/terms",
        headers=HEADERS,
        json=payload,
    )
    if r.status_code not in (200, 201):
        print(f"❌ Failed to add {target_lang}: {r.text}")
    else:
        print(f"✅ Added {target_lang} → {translation_text}")


def main():
    glossary_terms = get_glossary_terms()
    project_langs = get_project_languages()

    # Group by concept
    concepts = {}
    for t in glossary_terms:
        c_id = t["data"]["conceptId"]
        lang = t["data"]["languageId"]
        txt = t["data"]["text"]
        concepts.setdefault(c_id, {}).setdefault("langs", {})[lang] = txt

    for cid, info in tqdm(concepts.items(), desc="Updating glossary"):
        langs = info["langs"]
        if "en" not in langs:
            continue
        source_term = langs["en"]

        for lang in project_langs:
            if lang in langs:
                continue  # already exists
            translation = find_translation(source_term, lang)
            if translation:
                add_glossary_term(cid, lang, translation)


if __name__ == "__main__":
    main()
```

---

## 🚀 Usage

```bash
python3 update_glossary_from_translations.py
```

* Displays progress bar and logs additions.
* Skips any language entries that already exist.

---

## 🧪 Testing Strategy

1. **Dry run mode (optional)**
   Before enabling writes, wrap `add_glossary_term()` with a `dry_run` flag and only print what would be added.

2. **Limited subset**
   Use a test glossary or filter by concept IDs to validate correctness.

3. **Rate-limit handling**
   If throttling occurs, insert `time.sleep(0.6)` inside `find_translation()` to keep under 100 req/min.

4. **Permission test**
   Ensure the access token user has Manager rights on the glossary.

---

## 🔁 Future Enhancements

| Feature                      | Description                                                   |
| ---------------------------- | ------------------------------------------------------------- |
| Machine Translation fallback | Use DeepL/Google when no project translation is found         |
| Confidence scoring           | Prioritize approved or high-vote translations                 |
| n8n automation               | Convert script into an n8n HTTP Request flow with a scheduler |
| Logging                      | Store `added_terms.log` with timestamp and language info      |
| Dockerization                | Simple cron-run container for CI/CD pipelines                 |

---

## ✅ Success Criteria

* The script correctly detects glossary terms missing translations.
* Finds existing project translations (or leaves blank if none).
* Adds translations to the correct `conceptId` entries in the glossary.
* Runs cleanly under API limits without manual intervention.
* Can be run repeatedly without duplicating entries.

