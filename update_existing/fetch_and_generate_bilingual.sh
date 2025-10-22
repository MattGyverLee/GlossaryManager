#!/bin/bash
# Fetch glossary from Crowdin API and generate bilingual English-French glossary

set -e

# Load environment variables
export $(cat .env | grep -v '^#' | xargs)

echo "=== Step 1: Fetching glossary from Crowdin API ==="
curl -s -H "Authorization: Bearer $CROWDIN_TOKEN" \
    "${CROWDIN_BASE_URL}/api/v2/glossaries/${CROWDIN_GLOSSARY_ID}/terms?limit=500" \
    | python3 -m json.tool > glossary.json

echo "✓ Glossary fetched and saved to glossary.json"
echo ""

echo "=== Step 2: Generating French translations with LLM ==="
source .venv/bin/activate
python3 update_glossary_from_translations.py \
    --file glossary.json \
    --languages fr \
    --use-llm \
    --dry-run \
    --output-file glossary-bilingual.json

echo ""
echo "✓ Bilingual glossary generated: glossary-bilingual.json"
echo ""

echo "=== Step 3: Creating readable bilingual glossary ==="
python3 << 'PYEOF'
import json

# Load the bilingual glossary
with open('glossary-bilingual.json', 'r') as f:
    data = json.load(f)

# Group by concept
concepts = {}
for entry in data['data']:
    concept_id = entry['data']['conceptId']
    lang = entry['data']['languageId']
    text = entry['data']['text']
    
    if concept_id not in concepts:
        concepts[concept_id] = {}
    concepts[concept_id][lang] = text

# Generate readable output
print("\n" + "="*70)
print("ENGLISH - FRENCH GLOSSARY")
print("="*70 + "\n")

for concept_id in sorted(concepts.keys()):
    terms = concepts[concept_id]
    en_term = terms.get('en', '[missing]')
    fr_term = terms.get('fr', '[missing]')
    
    print(f"{en_term:30s} → {fr_term}")

# Save to CSV
with open('glossary-bilingual.csv', 'w', encoding='utf-8') as f:
    f.write("English,French,ConceptID\n")
    for concept_id in sorted(concepts.keys()):
        terms = concepts[concept_id]
        en_term = terms.get('en', '')
        fr_term = terms.get('fr', '')
        f.write(f'"{en_term}","{fr_term}",{concept_id}\n')

print("\n✓ CSV saved to glossary-bilingual.csv")
PYEOF

echo ""
echo "=== Complete! ==="
echo "Files generated:"
echo "  - glossary.json (raw from Crowdin)"
echo "  - glossary-bilingual.json (with French translations)"
echo "  - glossary-bilingual.csv (readable format)"
