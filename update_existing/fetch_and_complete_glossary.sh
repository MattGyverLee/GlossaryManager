#!/bin/bash
# Fetch all project translations from Crowdin and generate a complete glossary.

set -e

# Load environment variables
if [ -f .env ]; then
    export $(cat .env | grep -v '^#' | xargs)
fi

echo "=== Step 1: Fetching project languages from Crowdin API ==="
# Fetch project details and extract target language IDs
LANGUAGES=$(curl -s -H "Authorization: Bearer $CROWDIN_TOKEN" \
    "${CROWDIN_BASE_URL}/api/v2/projects/${CROWDIN_PROJECT_ID}" \
    | python3 -c "import sys, json; print(','.join(json.load(sys.stdin)['data']['targetLanguageIds']))")

if [ -z "$LANGUAGES" ]; then
    echo "Error: Could not fetch project languages. Check your CROWDIN_TOKEN and CROWDIN_PROJECT_ID."
    exit 1
fi

echo "✓ Found target languages: $LANGUAGES"
echo ""

echo "=== Step 2: Fetching base glossary from Crowdin API ==="
curl -s -H "Authorization: Bearer $CROWDIN_TOKEN" \
    "${CROWDIN_BASE_URL}/api/v2/glossaries/${CROWDIN_GLOSSARY_ID}/terms?limit=500" \
    | python3 -m json.tool > glossary.json

echo "✓ Base glossary fetched and saved to glossary.json"
echo ""

echo "=== Step 3: Generating completed glossary using existing translations ==="
source .venv/bin/activate
python3 update_glossary_from_translations.py \
    --file glossary.json \
    --languages "$LANGUAGES" \
    --dry-run \
    --output-file glossary-final.json \
    --use-llm \
    --normalize-capitalization \
    --determine-pos

echo ""
echo "✓ Completed glossary data generated: glossary-final.json"
echo ""

echo "=== Step 4: Creating readable completed glossary CSV ==="
python3 << 'PYEOF'
import json
import csv

# Load the completed glossary
try:
    with open('glossary-final.json', 'r') as f:
        data = json.load(f)
except FileNotFoundError:
    print("glossary-final.json not found. Skipping CSV generation.")
    exit()
except json.JSONDecodeError:
    print("Error decoding glossary-final.json. Skipping CSV generation.")
    exit()

if not data.get('data'):
    print("No data in glossary-final.json. Skipping CSV generation.")
    exit()

# Get all language IDs from the data
all_langs = sorted(list(set(entry['data']['languageId'] for entry in data['data'])))
if 'en' in all_langs:
    all_langs.remove('en')
    all_langs.insert(0, 'en') # put english first
else:
    # If 'en' is not present, just use the first language as the base
    pass

# Group by concept
concepts = {}
for entry in data['data']:
    concept_id = entry['data']['conceptId']
    lang = entry['data']['languageId']
    text = entry['data']['text']
    
    if concept_id not in concepts:
        concepts[concept_id] = {}
    concepts[concept_id][lang] = text

# Save to CSV
output_csv_file = 'glossary-completed.csv'
with open(output_csv_file, 'w', encoding='utf-8', newline='') as f:
    writer = csv.writer(f)
    
    header = ['ConceptID'] + all_langs
    writer.writerow(header)
    
    for concept_id in sorted(concepts.keys()):
        terms = concepts[concept_id]
        row = [concept_id]
        for lang in all_langs:
            row.append(terms.get(lang, ''))
        writer.writerow(row)

print(f"✓ CSV saved to {output_csv_file}")

# Also print a snippet to the console
print("\n--- Glossary Snippet (see glossary-completed.csv for full data) ---\\n")
# Re-open and print first 15 lines of CSV
with open(output_csv_file, 'r') as f:
    for i, line in enumerate(f):
        if i >= 15:
            break
        print(line.strip())

PYEOF

echo ""
echo "=== Complete! ==="
echo "Files generated:"
echo "  - glossary.json (raw from Crowdin)"
echo "  - glossary-final.json (with all translations from project)"
echo "  - glossary-completed.csv (readable multi-language format)"
