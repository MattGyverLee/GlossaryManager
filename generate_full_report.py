import json
import argparse
import html
from collections import defaultdict

def get_color_for_confidence(confidence_str):
    """
    Converts a confidence percentage string (e.g., "85%") to an HSL color string.
    The color ranges from light red (0%) to light green (100%).
    """
    if not confidence_str:
        return "hsl(0, 0%, 95%)" # A light grey for missing confidence
    try:
        # Remove '%' and convert to a float between 0 and 100
        confidence_percent = float(confidence_str.strip('%'))
    except (ValueError, TypeError):
        return "hsl(0, 0%, 95%)" # Default color for invalid format

    # Clamp the value between 0 and 100
    confidence_percent = max(0, min(100, confidence_percent))

    # Map confidence (0-100) to hue (0-120, from red to green)
    # 0% = hue 0 (red), 100% = hue 120 (green)
    hue = confidence_percent * 1.2

    # Use light saturation and high lightness for a subtle pastel background
    saturation = '80%'
    lightness = '90%'

    return f"hsl({hue:.0f}, {saturation}, {lightness})"

def generate_full_report(input_file, output_file):
    """
    Reads a glossary JSON file and generates a full, color-coded HTML report
    for all languages.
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

    # 2. Group terms by conceptId and collect all languages
    concepts = defaultdict(dict)
    all_langs = set()
    for term_obj in glossary_data:
        term_data = term_obj.get('data', {})
        concept_id = term_data.get('conceptId')
        lang_id = term_data.get('languageId')
        if concept_id and lang_id:
            concepts[concept_id][lang_id] = term_data
            all_langs.add(lang_id)

    # 3. Prepare table headers (sorted, with 'en' first if present)
    sorted_langs = sorted(list(all_langs))
    if 'en' in sorted_langs:
        sorted_langs.remove('en')
        sorted_langs.insert(0, 'en')

        # 4. Generate HTML content

        header_cols = ''.join(f"<th>{lang.upper()}</th>" for lang in sorted_langs)

        html_content = f'''

    <!DOCTYPE html>

    <html lang="en">

    <head>

        <meta charset="UTF-8">

        <meta name="viewport" content="width=device-width, initial-scale=1.0">

        <title>Full Glossary Report</title>

        <style>

            body {{ font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, Helvetica, Arial, sans-serif; line-height: 1.5; color: #333; margin: 0; padding: 1rem; }}

            h1 {{ border-bottom: 2px solid #eee; padding-bottom: 0.5rem; }}

            .table-wrapper {{ overflow: auto; max-height: calc(100vh - 100px); max-width: 100%; }}

            table {{ border-collapse: collapse; font-size: 0.9em; }}

            th, td {{ padding: 0.5rem 0.75rem; text-align: left; border: 1px solid #ddd; vertical-align: top; white-space: nowrap; }}

            th {{ background-color: #f8f8f8; position: sticky; top: 0; z-index: 2; }}

            td {{ min-height: 2.5em; }}

            /* Freeze first column */
            th:first-child, td:first-child {{
                position: sticky;
                left: 0;
                background-color: #f8f8f8;
                z-index: 1;
                font-weight: 500;
            }}

            /* First cell (top-left corner) needs higher z-index */
            th:first-child {{
                z-index: 3;
            }}

            .tooltip {{ position: relative; cursor: help; }}

            .tooltip-text {{ visibility: hidden; width: 250px; background-color: #333; color: #fff; text-align: left; border-radius: 6px; padding: 8px; position: absolute; z-index: 4; bottom: 125%; left: 50%; margin-left: -125px; opacity: 0; transition: opacity 0.3s; }}

            .tooltip:hover .tooltip-text {{ visibility: visible; opacity: 1; }}

            .tooltip-text ul {{ padding-left: 20px; margin: 0; }}

        </style>

    </head>

    <body>

        <h1>Full Glossary Report</h1>

        <div class="table-wrapper">

            <table>

                <thead>

                    <tr>

                        <th>Concept</th>

                        {header_cols}

                    </tr>

                </thead>

                <tbody>

    '''

    # 5. Generate rows for each concept
    for concept_id in sorted(concepts.keys()):
        lang_terms = concepts[concept_id]

        # Get English term for the concept column (or first available term)
        concept_label = ""
        if 'en' in lang_terms:
            concept_label = html.escape(lang_terms['en'].get('text', ''))
        elif lang_terms:
            first_lang = next(iter(lang_terms))
            concept_label = html.escape(lang_terms[first_lang].get('text', ''))

        html_content += f'                <tr>\n'
        html_content += f'                    <td>{concept_label}</td>\n'

        # Add cells for each language
        for lang in sorted_langs:
            if lang in lang_terms:
                term_data = lang_terms[lang]
                text = html.escape(term_data.get('text', '') or '')
                description = html.escape(term_data.get('description') or '')
                confidence = term_data.get('confidence', '')
                alternates = term_data.get('alternates', [])
                translation_options = term_data.get('translation-options', [])

                # Get background color based on confidence
                bg_color = get_color_for_confidence(confidence)

                # Build tooltip content
                tooltip_parts = []
                if description:
                    tooltip_parts.append(f"<strong>Description:</strong> {description}")
                if confidence:
                    tooltip_parts.append(f"<strong>Confidence:</strong> {confidence}")

                # Add alternates to tooltip if present
                if alternates and isinstance(alternates, list):
                    alternates_escaped = [html.escape(str(alt)) for alt in alternates]
                    tooltip_parts.append(f"<strong>Alternates:</strong> {', '.join(alternates_escaped)}")

                # Add translation options to tooltip if present
                if translation_options and isinstance(translation_options, list):
                    options_escaped = [html.escape(str(opt)) for opt in translation_options]
                    tooltip_parts.append(f"<strong>Translation Options:</strong> {', '.join(options_escaped)}")

                tooltip_html = '<br><br>'.join(tooltip_parts) if tooltip_parts else ''

                if tooltip_html:
                    html_content += f'                    <td style="background-color: {bg_color};" class="tooltip">{text}<span class="tooltip-text">{tooltip_html}</span></td>\n'
                else:
                    html_content += f'                    <td style="background-color: {bg_color};">{text}</td>\n'
            else:
                html_content += f'                    <td></td>\n'

        html_content += f'                </tr>\n'

    # 6. Close HTML
    html_content += '''
                </tbody>
            </table>
        </div>
    </body>
    </html>
    '''

    # 7. Write to output file
    try:
        with open(output_file, 'w', encoding='utf-8') as f:
            f.write(html_content)
        print(f"Successfully generated report: {output_file}")
    except IOError as e:
        print(f"Error: Could not write to '{output_file}': {e}")

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description='Generate a full glossary report in HTML format.')
    parser.add_argument('input_file', help='Path to the input JSON glossary file')
    parser.add_argument('output_file', nargs='?', default='glossary-all.html',
                        help='Path to the output HTML file (default: glossary-all.html)')

    args = parser.parse_args()
    generate_full_report(args.input_file, args.output_file)
