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
import argparse
import json
import copy
from pathlib import Path
import hashlib
import re
import html

TOKEN = os.getenv("CROWDIN_TOKEN")
PROJECT_ID = os.getenv("CROWDIN_PROJECT_ID")
GLOSSARY_ID = os.getenv("CROWDIN_GLOSSARY_ID")
BASE_URL = os.getenv("CROWDIN_BASE_URL", "https://api.crowdin.com")

# Only require GLOSSARY_ID if not reading from a file
if not all([TOKEN, PROJECT_ID]):
    raise SystemExit("Missing environment variables: CROWDIN_TOKEN or CROWDIN_PROJECT_ID")

HEADERS = {"Authorization": f"Bearer {TOKEN}"}

# LLM-specific cache directory
LLM_CACHE_DIR = Path(".cache")
LLM_CACHE_DIR.mkdir(exist_ok=True)

# Persistent cache for Crowdin project data (translations, strings)
CROWDIN_CACHE_DIR = Path("crowdin_cache")
CROWDIN_CACHE_DIR.mkdir(exist_ok=True)

# Cache for source term analysis (LLM)
ANALYSIS_CACHE_DIR = LLM_CACHE_DIR / "term_analysis"
ANALYSIS_CACHE_DIR.mkdir(exist_ok=True)

# Cache for POS analysis (LLM)
POS_CACHE_DIR = LLM_CACHE_DIR / "pos_analysis"
POS_CACHE_DIR.mkdir(exist_ok=True)

def normalize_text_for_matching(text):
    """
    Normalize text for matching by:
    - Decoding HTML entities (&amp; -> &, &gt; -> >, etc.)
    - Removing underscores
    - Removing ampersands
    - Converting to lowercase
    - Stripping whitespace
    """
    # Decode HTML entities
    text = html.unescape(text)
    # Remove underscores and ampersands
    text = text.replace('_', '').replace('&', '')
    # Lowercase and strip
    text = text.lower().strip()
    return text

def clean_term_text(text):
    """
    Cleans the glossary term text by removing UI accelerator ampersands.
    e.g., "&Layout" -> "Layout"
    """
    # First, unescape any potential HTML entities to handle "&amp;"
    text = html.unescape(text)
    # Then, remove the ampersand character used for mnemonics
    text = text.replace('&', '')
    return text.strip()


def get_glossary_terms(file_path=None):
    """Fetch all glossary terms, either from a local file or the API."""
    if file_path:
        print(f"-- Loading glossary from local file: {file_path} --")
        with open(file_path, 'r') as f:
            return json.load(f)["data"]

    if not GLOSSARY_ID:
        raise SystemExit("CROWDIN_GLOSSARY_ID must be set when not using a local file.")

    print("-- Fetching glossary from Crowdin API --")
    terms = []
    url = f"{BASE_URL}/api/v2/glossaries/{GLOSSARY_ID}/terms"
    params = {"limit": 500}
    while url:
        r = requests.get(url, headers=HEADERS, params=params)
        r.raise_for_status()
        data = r.json()
        terms.extend(data["data"])
        # Check if 'next' is in pagination and is not None
        if 'pagination' in data and data['pagination'] and 'next' in data['pagination']:
            url = data["pagination"].get("next")
        else:
            url = None
    return terms


def get_project_languages():
    """Return all target language IDs for the project."""
    r = requests.get(f"{BASE_URL}/api/v2/projects/{PROJECT_ID}", headers=HEADERS)
    r.raise_for_status()
    data = r.json()["data"]
    return [lang["id"] for lang in data["targetLanguages"]]


def fetch_all_translations_for_language(target_lang, use_cache=True):
    """
    Download all translations for a given language and build a lookup cache.
    Results are cached to disk for faster subsequent runs.
    """
    project_cache_dir = CROWDIN_CACHE_DIR / str(PROJECT_ID)
    project_cache_dir.mkdir(exist_ok=True)
    cache_file = project_cache_dir / f"translations_{target_lang}.json"

    # Try to load from cache
    if use_cache and cache_file.exists():
        print(f"  Loading {target_lang} translations from cache...")
        with open(cache_file, 'r', encoding='utf-8') as f:
            cache = json.load(f)
        print(f"  Loaded: {len(cache)} translations from cache for {target_lang}")
        return cache

    print(f"  Fetching all translations for {target_lang}...")
    cache = {}
    endpoint = f"{BASE_URL}/api/v2/projects/{PROJECT_ID}/languages/{target_lang}/translations"
    params = {"limit": 500, "offset": 0, "denormalizePlaceholders": 0}

    page = 1
    while True:
        r = requests.get(endpoint, headers=HEADERS, params=params)
        if r.status_code != 200:
            print(f"    Warning: Failed to fetch page {page}: {r.status_code}")
            break

        data = r.json()
        translations = data.get("data", [])

        if not translations:
            break

        # Add translations to cache
        for trans in translations:
            trans_data = trans["data"]
            string_id = trans_data.get("stringId")
            trans_text = trans_data.get("text", "")

            if string_id and trans_text:
                # Store by string_id (as string key for JSON)
                cache[str(string_id)] = trans_text

        print(f"    Page {page}: fetched {len(translations)} translations (total: {len(cache)})")

        # Check if there might be more pages
        if len(translations) < params["limit"]:
            break

        params["offset"] += params["limit"]
        page += 1

    print(f"  Completed: {len(cache)} translations fetched for {target_lang}")

    # Save to cache
    with open(cache_file, 'w', encoding='utf-8') as f:
        json.dump(cache, f, ensure_ascii=False, indent=2)
    print(f"  Saved to cache: {cache_file}")

    return cache


def fetch_source_strings(use_cache=True):
    """
    Fetch all source strings and build a mapping of string text -> string ID.
    Returns dict: {normalized_text: [{"id": string_id, "original_text": text}, ...]}
    Caches results to disk for faster subsequent runs.
    """
    project_cache_dir = CROWDIN_CACHE_DIR / str(PROJECT_ID)
    project_cache_dir.mkdir(exist_ok=True)
    cache_file = project_cache_dir / "source_strings.json"

    # Try to load from cache
    if use_cache and cache_file.exists():
        print(f"  Loading source strings from cache...")
        with open(cache_file, 'r', encoding='utf-8') as f:
            cache = json.load(f)
        print(f"  Loaded: {len(cache)} source strings from cache")
        return cache

    print(f"  Fetching all source strings...")
    cache = {}
    endpoint = f"{BASE_URL}/api/v2/projects/{PROJECT_ID}/strings"
    params = {"limit": 500, "offset": 0}

    page = 1
    while True:
        r = requests.get(endpoint, headers=HEADERS, params=params)
        if r.status_code != 200:
            print(f"    Warning: Failed to fetch page {page}: {r.status_code}")
            break

        data = r.json()
        strings = data.get("data", [])

        if not strings:
            break

        for string_entry in strings:
            string_data = string_entry["data"]
            string_id = string_data.get("id")
            text = string_data.get("text", "")

            if string_id and text:
                # Store with normalized text as key for matching
                normalized = normalize_text_for_matching(text)
                info = {"id": string_id, "original_text": text}
                if normalized not in cache:
                    cache[normalized] = []
                cache[normalized].append(info)

        print(f"    Page {page}: fetched {len(strings)} strings (total: {len(cache)})")

        if len(strings) < params["limit"]:
            break

        params["offset"] += params["limit"]
        page += 1

    print(f"  Completed: {len(cache)} source strings fetched")

    # Save to cache
    with open(cache_file, 'w', encoding='utf-8') as f:
        json.dump(cache, f, ensure_ascii=False, indent=2)
    print(f"  Saved to cache: {cache_file}")

    return cache


def find_strings_containing_term(term_text, source_cache, max_results=10):
    """
    Find source strings that contain the given term.
    Returns list of tuples: [(string_id, original_text), ...]
    """
    normalized_term = normalize_text_for_matching(term_text)
    results = []

    for normalized_source, info_list in source_cache.items():
        if normalized_term in normalized_source:
            for info in info_list:
                results.append((info["id"], info["original_text"]))
                if len(results) >= max_results:
                    break
            if len(results) >= max_results:
                break

    return results


def extract_translation_with_llm(term_text, source_examples, target_examples, target_lang):
    """
    Use an LLM to extract the translation of a term from example phrase pairs.

    Args:
        term_text: The English term to find translation for (e.g., "Bible")
        source_examples: List of English phrases containing the term
        target_examples: List of translated phrases (same order as source_examples)
        target_lang: Target language code (e.g., "fr")

    Returns:
        A tuple of (Extracted translation or None, confidence score or None)
    """
    try:
        from openai import OpenAI
    except ImportError:
        print("    Warning: openai package not installed. Install with: pip install openai")
        return None, None

    # Check for API key, base URL, and model
    api_key = os.getenv("OPENAI_API_KEY")
    base_url = os.getenv("OPENAI_API_BASE_URL", "https://api.openai.com/v1")
    model = os.getenv("OPENAI_MODEL", "gpt-4o-mini")

    if not api_key:
        print("    Warning: OPENAI_API_KEY not set. LLM extraction disabled.")
        return None, None

    client = OpenAI(api_key=api_key, base_url=base_url)

    # Build the prompt with normalized examples
    examples_text = ""
    for i, (src, tgt) in enumerate(zip(source_examples, target_examples), 1):
        # Normalize source and target for better LLM matching
        # Decode HTML entities and clean up, but keep the text readable
        normalized_src = html.unescape(src).replace('&amp;', '').replace('&', '').strip()
        normalized_tgt = html.unescape(tgt).replace('&amp;', '').replace('&', '').strip()
        examples_text += f"{i}. English: \"{normalized_src}\"\n   {target_lang}: \"{normalized_tgt}\"\n\n"

    prompt = f"""You are a translation extraction expert. Given example phrase pairs in English and {target_lang}, extract how the term "{term_text}" is translated, and also provide what you think the standalone translation should be.

Example phrase pairs:
{examples_text}

Task:
1. Extract the {target_lang} translation of the English term "{term_text}" from the examples above.
2. Provide your best suggestion for the standalone translation.
3. Provide a confidence score for your suggestion.

Important guidelines:
- Preserve the structure of the English term (single word→single word, phrase→phrase).
- Preserve the part of speech from the English term (noun→noun, verb→verb, command→command, etc.).
- If the English term is a proper noun or title, follow {target_lang} capitalization rules for proper nouns.
- The term may appear in different grammatical forms in the examples.

Return your response in this exact format (three lines):
EXTRACTED: [translation found in examples, or NONE if not found]
SUGGESTED: [your best suggestion preserving structure and part of speech]
CONFIDENCE: [your confidence in the SUGGESTED translation, from 0% to 100%]

Do not include any other text or explanation."""

    try:
        response = client.chat.completions.create(
            model=model,
            max_tokens=100,
            messages=[{"role": "user", "content": prompt}]
        )

        response_text = response.choices[0].message.content.strip()

        # Parse the response
        extracted = None
        suggested = None
        confidence = None

        for line in response_text.split('\n'):
            line = line.strip()
            if line.startswith('EXTRACTED:'):
                extracted = line.replace('EXTRACTED:', '').strip()
                if extracted.upper() in ['NONE', 'UNKNOWN']:
                    extracted = None
            elif line.startswith('SUGGESTED:'):
                suggested = line.replace('SUGGESTED:', '').strip()
                if suggested.upper() in ['NONE', 'UNKNOWN']:
                    suggested = None
            elif line.startswith('CONFIDENCE:'):
                confidence = line.replace('CONFIDENCE:', '').strip()

        # Prefer suggested over extracted, but show both
        result = suggested or extracted

        if not result:
            return None, None

        # Log what we found
        if extracted and suggested and extracted != suggested:
            print(f"      - Extracted from context: {extracted}")
            print(f"      - Suggested standalone: {suggested}")
            print(f"      - Using: {result}")

        # Clean up the result - remove quotes if LLM added them
        result = result.strip('"').strip("'")

        return result, confidence

    except Exception as e:
        print(f"    Warning: LLM extraction failed: {e}")
        return None, None

def get_source_term_analysis(source_term):
    """
    Analyzes a source term to determine its type (proper noun, acronym, etc.) using an LLM.
    Results are cached on disk.
    """
    # Create a hash for the cache filename
    term_hash = hashlib.md5(source_term.encode()).hexdigest()
    cache_file = ANALYSIS_CACHE_DIR / f"{term_hash}.json"

    # Try to load from cache
    if cache_file.exists():
        with open(cache_file, 'r') as f:
            return json.load(f)["analysis"]

    # If not in cache, call the LLM
    try:
        from openai import OpenAI
    except ImportError:
        return "unknown" # Can't do anything

    api_key = os.getenv("OPENAI_API_KEY")
    base_url = os.getenv("OPENAI_API_BASE_URL", "https://api.openai.com/v1")
    model = os.getenv("OPENAI_MODEL", "gpt-4o-mini")

    if not api_key:
        return "unknown"

    client = OpenAI(api_key=api_key, base_url=base_url)

    prompt = f'''Analyze the English term provided. Classify it into one of the following categories:
- Proper Noun (e.g., "Google", "Digital Bible Library")
- Acronym (e.g., "API", "DBL")
- UI Command (e.g., "Edit Profile", "Click here")
- Common Phrase (e.g., "user name", "a list of items")
- Common Word (e.g., "user", "bible")

Term: "{source_term}"

Return only the single category name from the list above.
'''

    try:
        response = client.chat.completions.create(
            model=model,
            max_tokens=20,
            messages=[{"role": "user", "content": prompt}]
        )
        analysis = response.choices[0].message.content.strip()

        # Save to cache
        with open(cache_file, 'w') as f:
            json.dump({"term": source_term, "analysis": analysis}, f, indent=2)
        
        print(f"      - Analyzed source term '{source_term}' as: {analysis}")
        return analysis

    except Exception as e:
        print(f"    Warning: LLM source term analysis failed: {e}")
        return "unknown" # Return a default on failure

def normalize_capitalization_with_llm(source_term, translated_term, target_lang):
    """
    Use an LLM to correct the capitalization of a translated term based on the source term's analysis
    and target language rules.
    """
    # Get the analysis of the source term (from cache or LLM)
    analysis = get_source_term_analysis(source_term)

    if analysis == "unknown":
        return translated_term # Cannot proceed

    try:
        from openai import OpenAI
    except ImportError:
        return translated_term

    api_key = os.getenv("OPENAI_API_KEY")
    base_url = os.getenv("OPENAI_API_BASE_URL", "https://api.openai.com/v1")
    model = os.getenv("OPENAI_MODEL", "gpt-4o-mini")

    if not api_key:
        return translated_term

    client = OpenAI(api_key=api_key, base_url=base_url)

    prompt = f'''You are a capitalization expert. Your task is to correct the capitalization of a translated term based on its source and the rules of the target language.

**Source Term (English):** "{source_term}"
**Source Term Type:** {analysis}
**Target Language:** {target_lang}
**Term to Correct:** "{translated_term}"

**Instructions:**
1.  Analyze the source term and its type.
2.  Consider the capitalization rules for the target language ({target_lang}). For example, German capitalizes all nouns. French has specific rules for titles.
3.  Correct the capitalization of the "Term to Correct" based on these rules.
4.  **IMPORTANT:** Return ONLY the corrected term. Do not add explanations, quotes, or any other text. Do not translate the term, only fix its capitalization.

**Example of process (do not use this specific word):** If the source term was "user" (a common noun) and the target language was German, you would correct "benutzer" to "Benutzer".

Return the corrected term now.
'''

    try:
        response = client.chat.completions.create(
            model=model,
            max_tokens=100,
            messages=[{"role": "user", "content": prompt}]
        )
        corrected_term = response.choices[0].message.content.strip()
        corrected_term = corrected_term.strip('"')
        
        if corrected_term != translated_term:
            print(f"      - Capitalization normalized: '{translated_term}' -> '{corrected_term}'")

        return corrected_term

    except Exception as e:
        print(f"    Warning: LLM capitalization normalization failed: {e}")
        return translated_term

def get_translation_pos_with_llm(term, lang, source_pos):
    """
    Determines the Part of Speech (POS) of a term in a given language,
    using the source POS as a hint. Caches results.
    """
    cache_key = f"{term}_{lang}_{source_pos}"
    term_hash = hashlib.md5(cache_key.encode()).hexdigest()
    cache_file = POS_CACHE_DIR / f"{term_hash}.json"

    if cache_file.exists():
        with open(cache_file, 'r') as f:
            return json.load(f)["pos"]

    try:
        from openai import OpenAI
    except ImportError:
        return None

    api_key = os.getenv("OPENAI_API_KEY")
    if not api_key:
        return None

    client = OpenAI(api_key=api_key, base_url=os.getenv("OPENAI_API_BASE_URL", "https://api.openai.com/v1"))
    model = os.getenv("OPENAI_MODEL", "gpt-4o-mini")

    prompt = f'''Analyze the term provided and determine its part of speech (e.g., noun, verb, adjective).
    The original English term had the part of speech: '{source_pos}'. The translated term should normally have the same part of speech.

    Term: "{term}"
    Language: {lang}

    Return only the English name for the part of speech (e.g., "noun", "verb", "adjective").
    '''

    try:
        response = client.chat.completions.create(
            model=model,
            max_tokens=20,
            messages=[{"role": "user", "content": prompt}]
        )
        pos = response.choices[0].message.content.strip().lower()

        with open(cache_file, 'w') as f:
            json.dump({"term": term, "lang": lang, "pos": pos}, f, indent=2)
        
        print(f"      - Determined POS for '{term}' ({lang}) as: {pos}")
        return pos

    except Exception as e:
        print(f"    Warning: LLM POS determination failed: {e}")
        return None

def find_translation(term_text, target_lang, source_cache, translation_cache, use_llm=True):
    """
    Search cached translations for this term in a given target language.

    First, it looks for exact-normalized matches and calculates confidence based on ambiguity.
    If no exact match is found, it falls back to LLM-based extraction from longer phrases.

    Args:
        term_text: The glossary term to find translation for
        target_lang: Target language code
        source_cache: Dict of normalized source text -> list of {id, original_text}
        translation_cache: Dict of string_id -> translation
        use_llm: Whether to use LLM extraction for partial matches

    Returns:
        A tuple of (translation, confidence, options_list) or (None, None, None)
    """
    normalized_term = normalize_text_for_matching(term_text)

    # --- New Logic: Check for ambiguity in exact-normalized matches ---
    string_infos = source_cache.get(normalized_term)
    if string_infos:
        translations = set()
        raw_translations = {}
        for info in string_infos:
            string_id = str(info["id"])
            translation = translation_cache.get(string_id)
            if translation:
                # Use normalized translation for uniqueness check
                normalized_translation = normalize_text_for_matching(translation)
                translations.add(normalized_translation)
                # Store raw translation to return it later
                if normalized_translation not in raw_translations:
                    raw_translations[normalized_translation] = translation

        if len(translations) == 1:
            # Exactly one unique translation found, high confidence.
            raw_translation = list(raw_translations.values())[0]
            cleaned_translation = clean_term_text(raw_translation)
            print(f"    Found single unique translation: {term_text} → {cleaned_translation}")
            return cleaned_translation, "100%", None
        
        elif len(translations) > 1:
            # Multiple different translations found. This is the ambiguity case.
            num_different = len(translations)
            confidence = f"{int(100 / num_different)}%"
            options = [clean_term_text(t) for t in raw_translations.values()]
            chosen_translation = options[0]
            
            print(f"    Found {num_different} distinct translations for '{term_text}'. Options: {options}")
            return chosen_translation, confidence, options

    # --- Fallback Logic: Use LLM for substring extraction ---
    if use_llm:
        # Find strings containing the term
        containing_strings = find_strings_containing_term(term_text, source_cache, max_results=5)

        if containing_strings:
            # Get translations for these strings
            source_examples = []
            target_examples = []

            for string_id, original_text in containing_strings:
                translation = translation_cache.get(str(string_id))
                if translation:
                    source_examples.append(original_text)
                    target_examples.append(translation)

            if source_examples and target_examples:
                print(f"    Attempting LLM extraction for '{term_text}' from {len(source_examples)} examples...")
                extracted, confidence = extract_translation_with_llm(term_text, source_examples, target_examples, target_lang)
                if extracted:
                    cleaned_extracted = clean_term_text(extracted)
                    print(f"    LLM extracted: {cleaned_extracted} (Confidence: {confidence})")
                    return cleaned_extracted, confidence, None

    return None, None, None


def add_glossary_term(concept_id, target_lang, translation_text, part_of_speech=None, confidence=None, translation_options=None, dry_run=False, modified_terms_list=None):
    """Add a translation to an existing glossary concept."""
    if dry_run:
        pos_info = f" (POS: {part_of_speech})" if part_of_speech else ""
        conf_info = f" (Confidence: {confidence})" if confidence else ""
        print(f"[DRY RUN] ✅ Would add {target_lang} → {translation_text}{pos_info}{conf_info}")
        if modified_terms_list is not None:
            new_term = {
                "data": {
                    "conceptId": concept_id,
                    "languageId": target_lang,
                    "text": translation_text,
                }
            }
            if part_of_speech:
                new_term["data"]["partOfSpeech"] = part_of_speech
            if confidence:
                new_term["data"]["confidence"] = confidence
            if translation_options:
                new_term["data"]["translation-options"] = translation_options
            modified_terms_list.append(new_term)
        return

    payload = {
        "text": translation_text,
        "languageId": target_lang,
        "conceptId": concept_id,
    }
    if part_of_speech:
        payload["partOfSpeech"] = part_of_speech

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
    parser = argparse.ArgumentParser(description="Update Crowdin glossary from existing translations.")
    parser.add_argument("--file", help="Path to a local JSON file containing glossary terms.")
    parser.add_argument("--dry-run", action="store_true", help="Simulate the script without making any changes.")
    parser.add_argument("--output-file", help="Path to write the modified glossary JSON to (only in dry-run mode).")
    parser.add_argument("--languages", help="Comma-separated list of language IDs to process (e.g., 'fr,es-ES,de'). If not specified, processes all project languages.")
    parser.add_argument("--no-cache", action="store_true", help="Don't use cached translations, fetch fresh from API.")
    parser.add_argument("--use-llm", action="store_true", help="Use LLM to extract translations from longer phrases (requires OPENAI_API_KEY).")
    parser.add_argument("--normalize-capitalization", action="store_true", help="Use LLM to normalize capitalization of found translations (requires --use-llm).")
    parser.add_argument("--determine-pos", action="store_true", help="Use LLM to determine part of speech for translations (requires --use-llm).")
    args = parser.parse_args()

    use_cache = not args.no_cache
    use_llm = args.use_llm
    normalize_caps = args.normalize_capitalization
    determine_pos = args.determine_pos

    if normalize_caps and not use_llm:
        print("Warning: --normalize-capitalization requires --use-llm. Capitalization normalization will be disabled.")
        normalize_caps = False
    if determine_pos and not use_llm:
        print("Warning: --determine-pos requires --use-llm. POS determination will be disabled.")
        determine_pos = False

    glossary_terms = get_glossary_terms(file_path=args.file)
    modified_glossary_terms = copy.deepcopy(glossary_terms)

    project_langs = get_project_languages()

    # Filter languages if specified
    if args.languages:
        requested_langs = [lang.strip() for lang in args.languages.split(',')]
        project_langs = [lang for lang in project_langs if lang in requested_langs]
        print(f"\n-- Processing only specified languages: {', '.join(project_langs)} --")

    # Group by concept
    concepts = {}
    for t in glossary_terms:
        c_id = t["data"]["conceptId"]
        lang = t["data"]["languageId"]
        txt = clean_term_text(t["data"]["text"])
        pos = t["data"].get("partOfSpeech")

        if c_id not in concepts:
            concepts[c_id] = {"langs": {}}
        
        concepts[c_id]["langs"][lang] = txt
        
        if lang == 'en' and pos:
            concepts[c_id]["partOfSpeech"] = pos

    # Build source string cache once
    print("\n-- Building source string cache --")
    source_cache = fetch_source_strings(use_cache=use_cache)

    # Build translation caches for each target language
    print("\n-- Building translation caches --")
    translation_caches = {}
    for lang in project_langs:
        translation_caches[lang] = fetch_all_translations_for_language(lang, use_cache=use_cache)

    # Filter out languages that have no translations in the cache
    active_languages = []
    print("\n-- Checking for languages with no project translations --")
    for lang in project_langs:
        if translation_caches.get(lang):
            active_languages.append(lang)
        else:
            print(f"  - Skipping {lang}: No translations found in the project.")

    print("\n-- Searching for missing glossary translations --")
    if use_llm:
        print("   LLM extraction enabled (requires OPENAI_API_KEY)")
    if normalize_caps:
        print("   LLM capitalization normalization enabled.")
    if determine_pos:
        print("   LLM Part of Speech determination enabled.")

    for cid, info in tqdm(concepts.items(), desc="Updating glossary"):
        langs = info["langs"]
        source_pos = info.get("partOfSpeech")
        if "en" not in langs:
            continue
        source_term = langs["en"]

        for lang in active_languages:
            if lang in langs:
                continue  # already exists
            
            translation, confidence, options = find_translation(source_term, lang, source_cache, translation_caches[lang], use_llm=use_llm)
            
            if translation:
                if normalize_caps:
                    translation = normalize_capitalization_with_llm(source_term, translation, lang)
                
                target_pos = None
                if determine_pos and source_pos:
                    target_pos = get_translation_pos_with_llm(translation, lang, source_pos)

                add_glossary_term(
                    cid, lang, translation,
                    part_of_speech=target_pos,
                    confidence=confidence,
                    translation_options=options,
                    dry_run=args.dry_run,
                    modified_terms_list=modified_glossary_terms if args.dry_run and args.output_file else None
                )

    if args.dry_run and args.output_file:
        print(f"\n-- Writing modified glossary to {args.output_file} --")
        with open(args.output_file, 'w') as f:
            # The glossary file is a JSON object with a 'data' key
            json.dump({"data": modified_glossary_terms}, f, indent=2)

if __name__ == "__main__":
    main()


