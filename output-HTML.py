import json
import argparse
from collections import defaultdict
import html

def generate_html_report(input_file, source_lang, target_lang, output_file):
    """
    Reads a glossary JSON file, processes the data for a given language pair,
    and generates a styled HTML report with completion statistics.
    """
    # 1. Read and process the JSON data
    try:
        with open(input_file, 'r', encoding='utf-8') as f:
            glossary_data = json.load(f).get('data', [])
    except FileNotFoundError:
        print(f"Error: Input file not found at '{input_file}'")
        return
    except json.JSONDecodeError:
        print(f"Error: Could not decode JSON from '{input_file}'")
        return

    # 2. Group terms by conceptId
    concepts = defaultdict(dict)
    for term_obj in glossary_data:
        term_data = term_obj.get('data', {})
        concept_id = term_data.get('conceptId')
        lang_id = term_data.get('languageId')
        text = term_data.get('text')
        if concept_id and lang_id and text:
            concepts[concept_id][lang_id] = text

    # 3. Prepare data for the report
    report_items = []
    total_concepts = 0
    translated_concepts = 0

    for concept_id, terms in concepts.items():
        if source_lang in terms:
            total_concepts += 1
            source_term = terms[source_lang]
            target_term = terms.get(target_lang)
            
            is_translated = target_term is not None
            if is_translated:
                translated_concepts += 1
            
            report_items.append({
                'source': source_term,
                'target': target_term or "[Missing]",
                'translated': is_translated
            })
    
    # Sort items by source term for readability
    report_items.sort(key=lambda x: x['source'].lower())

    # 4. Calculate statistics
    if total_concepts > 0:
        completion_percentage = (translated_concepts / total_concepts) * 100
    else:
        completion_percentage = 0

    # 5. Generate HTML content
    html_content = f'''
<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>Glossary Translation Report: {source_lang.upper()} to {target_lang.upper()}</title>
    <style>
        body {{
            font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, Helvetica, Arial, sans-serif;
            line-height: 1.6;
            color: #333;
            max-width: 960px;
            margin: 2rem auto;
            padding: 0 1rem;
        }}
        h1, h2 {{
            color: #111;
            border-bottom: 2px solid #f0f0f0;
            padding-bottom: 0.5rem;
        }}
        .stats {{
            background-color: #f7f7f7;
            border: 1px solid #ddd;
            padding: 1rem 1.5rem;
            border-radius: 8px;
            margin-bottom: 2rem;
        }}
        .progress-bar {{
            background-color: #e0e0e0;
            border-radius: 5px;
            overflow: hidden;
            height: 24px;
            margin-top: 0.5rem;
        }}
        .progress-bar-inner {{
            background-color: #4CAF50;
            height: 100%;
            text-align: center;
            color: white;
            line-height: 24px;
            font-weight: bold;
            transition: width 0.5s ease-in-out;
        }}
        table {{
            width: 100%;
            border-collapse: collapse;
            margin-top: 1rem;
        }}
        th, td {{
            padding: 0.75rem;
            text-align: left;
            border-bottom: 1px solid #ddd;
        }}
        th {{
            background-color: #f8f8f8;
        }}
        .status-translated {{
            color: #2e7d32;
            font-weight: bold;
        }}
        .status-missing {{
            color: #c62828;
            font-weight: bold;
        }}
        .term-missing {{
            color: #888;
            font-style: italic;
        }}
    </style>
</head>
<body>
    <h1>Glossary Translation Report</h1>
    <h2>{html.escape(source_lang.upper())} → {html.escape(target_lang.upper())}</h2>

    <div class="stats">
        <h3>Completion Statistics</h3>
        <p>
            <strong>{translated_concepts}</strong> of <strong>{total_concepts}</strong> source terms translated.
        </p>
        <div class="progress-bar">
            <div class="progress-bar-inner" style="width: {completion_percentage:.2f}%;">
                {completion_percentage:.1f}%
            </div>
        </div>
    </div>

    <table>
        <thead>
            <tr>
                <th>Source Term ({html.escape(source_lang.upper())})</th>
                <th>Translation ({html.escape(target_lang.upper())})</th>
                <th>Status</th>
            </tr>
        </thead>
        <tbody>
'''

    for item in report_items:
        if item['translated']:
            status_class = "status-translated"
            status_text = "Translated"
            target_cell_content = html.escape(item['target'])
        else:
            status_class = "status-missing"
            status_text = "Missing"
            target_cell_content = f"<span class='term-missing'>{html.escape(item['target'])}</span>"

        html_content += f'''
            <tr>
                <td>{html.escape(item['source'])}</td>
                <td>{target_cell_content}</td>
                <td class="{status_class}">{status_text}</td>
            </tr>
'''

    html_content += '''
        </tbody>
    </table>
</body>
</html>
'''

    # 6. Write to output file
    with open(output_file, 'w', encoding='utf-8') as f:
        f.write(html_content)
    
    print(f"✓ Report successfully generated: {output_file}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Generate an HTML report for glossary translation status.")
    parser.add_argument(
        "--input-file",
        default="update_existing/glossary-final.json",
        help="Path to the input glossary JSON file (default: update_existing/glossary-final.json)"
    )
    parser.add_argument(
        "--source-lang",
        required=True,
        help="Source language code (e.g., 'en')"
    )
    parser.add_argument(
        "--target-lang",
        required=True,
        help="Target language code (e.g., 'zh-CN')"
    )
    parser.add_argument(
        "--output-file",
        default="glossary_report.html",
        help="Path to write the output HTML file (default: glossary_report.html)"
    )

    args = parser.parse_args()
    
    generate_html_report(args.input_file, args.source_lang, args.target_lang, args.output_file)
