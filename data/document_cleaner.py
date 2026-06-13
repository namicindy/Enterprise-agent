"""
document_cleaner.py
--------------------
Cleans the raw .txt files downloaded from SEC EDGAR.

WHY CLEAN?
SEC reports contain a lot of useless "noise":
- Repeated headers and footers ("Apple Inc. | 2023 Form 10-K | 47")
- Page numbers
- Excessive empty lines
- Special characters and symbols
- Tables of contents (just dots and numbers)
- Repeated legal boilerplate text

If we feed this noise into Qdrant, the agent will return useless
results like "Page 47" instead of real financial information.

WHAT THIS SCRIPT DOES:
1. Reads each file in data/raw/
2. Applies a series of cleaning steps (regex + business rules)
3. Saves the clean text to data/processed/

RESULT:
  data/raw/apple_2023.txt        (raw, ~212 KB)
      ↓
  data/processed/apple_2023.txt  (clean, ~140 KB, ready for Qdrant)
"""

import os
import re
import json

#  Paths 
BASE_DIR       = os.path.dirname(__file__)
RAW_DIR        = os.path.join(BASE_DIR, "raw")
PROCESSED_DIR  = os.path.join(BASE_DIR, "processed")

os.makedirs(PROCESSED_DIR, exist_ok=True)



# CLEANING FUNCTIONS
# Each function does ONE precise thing → easy to explain


def remove_metadata_header(text: str) -> str:
    """
    Removes the header we added when downloading the file.

    Example of what gets removed:
        COMPANY: APPLE
        TICKER: AAPL
        YEAR: 2023
        SOURCE: SEC EDGAR 10-K Annual Report
        URL: https://...
        ════════════════════
    """
    # Look for the "===" separator line and keep everything after it.
    # download_reports.py writes a separator of 80 "=" characters, but we
    # search for a shorter run (40) so this still works even if the
    # separator length changes. We find the END of the run of "="
    # characters to avoid leaving trailing "=" in the output.
    match = re.search(r'={40,}', text)
    if match:
        return text[match.end():].strip()
    return text


def remove_page_headers_footers(text: str) -> str:
    """
    Removes repeated page headers/footers found in SEC reports.

    Examples of what gets removed:
        "Apple Inc. | 2023 Form 10-K | 34"
        "Microsoft Corporation | FORM 10-K | Page 12"
        "Alphabet Inc. | Annual Report | 2023"
        "Table of Contents"

    IMPORTANT: Inline XBRL filings are often flattened into a few very
    long "lines" containing the ENTIRE narrative text with page-footer
    markers like "Apple Inc. | 2023 Form 10-K | 5" scattered INSIDE
    the line (not on their own line). If we only check whether a whole
    line matches a footer pattern, such a line would match (because it
    CONTAINS a footer) and the entire line -- i.e. most of the document
    -- would be deleted. To avoid this, we FIRST strip out just the
    inline footer markers themselves (replacing them with a newline),
    so the surrounding narrative text is preserved and can be evaluated
    on its own line afterwards.
    """
    # Step 1: remove INLINE footer markers wherever they appear,
    # splitting the surrounding text onto separate lines.
    inline_footer_patterns = [
        r'[A-Za-z][A-Za-z0-9.,\' ]{1,50}\|\s*20\d{2}\s*Form\s*10-K\s*\|\s*\d+',
        r'[A-Za-z][A-Za-z0-9.,\' ]{1,50}\|\s*Annual Report\s*\|\s*20\d{2}',
    ]
    for pattern in inline_footer_patterns:
        text = re.sub(pattern, '\n', text, flags=re.IGNORECASE)

    patterns = [
        # Pattern: standalone page number
        r'^\s*Page\s+\d+\s*$',
        r'^\s*\d+\s*$',
        # Pattern: "Table of Contents" alone on a line
        r'^\s*Table\s+of\s+Contents\s*$',
        # Pattern: dotted lines (table of contents)
        r'\.{5,}',
        # Pattern: dashed or starred separator lines
        r'^[-_*=]{5,}\s*$',
    ]

    lines = text.split('\n')
    cleaned_lines = []

    for line in lines:
        skip = False
        for pattern in patterns:
            if re.search(pattern, line, re.IGNORECASE | re.MULTILINE):
                skip = True
                break
        if not skip:
            cleaned_lines.append(line)

    return '\n'.join(cleaned_lines)


def remove_exhibit_sections(text: str) -> str:
    """
    Removes "Exhibit" sections (legal appendices) from the reports.

    Appendices contain repetitive legal certifications like
    "I, Tim Cook, certify that..." which add nothing to our
    financial-information search agent.

    We keep only the text BEFORE the Exhibit 31/32 section.
    """
    # Appendices usually start with "EXHIBIT 31" or "Exhibit 32"
    exhibit_pattern = r'\n\s*EXHIBIT\s+3[12]'

    match = re.search(exhibit_pattern, text, re.IGNORECASE)
    if match:
        # Keep only the text before the appendices
        text = text[:match.start()]

    return text


def normalize_whitespace(text: str) -> str:
    """
    Normalizes whitespace and line breaks.

    - Replaces tabs with spaces
    - Collapses multiple spaces on a line into one
    - Limits consecutive line breaks to a maximum of 2
    - Strips leading/trailing spaces from each line
    """
    # Tabs → spaces
    text = text.replace('\t', ' ')

    # Multiple spaces on a line → 1 space
    text = re.sub(r' {2,}', ' ', text)

    # Strip leading/trailing whitespace on each line
    lines = [line.strip() for line in text.split('\n')]
    text = '\n'.join(lines)

    # More than 2 consecutive line breaks → max 2
    text = re.sub(r'\n{3,}', '\n\n', text)

    return text.strip()


def remove_short_lines(text: str, min_length: int = 15) -> str:
    """
    Removes lines that are too short, which are usually noise.

    Examples of useless short lines:
        "   "          (whitespace)
        "N/A"
        "—"
        "47"           (standalone page number)
        "PART I"       (section title with no content)

    We keep short lines that PRECEDE a long line, since they
    may be important section titles.

    Args:
        min_length: minimum length of a line to keep it
    """
    lines = text.split('\n')
    result = []

    for i, line in enumerate(lines):
        stripped = line.strip()

        # Keep empty lines (paragraph separators)
        if stripped == '':
            result.append(line)
            continue

        # Keep if long enough
        if len(stripped) >= min_length:
            result.append(line)
            continue

        # Keep if it's an important section title
        # (followed by a long line)
        if i + 1 < len(lines) and len(lines[i+1].strip()) > 50:
            important_keywords = [
                'revenue', 'income', 'risk', 'business', 'overview',
                'results', 'operations', 'financial', 'strategy',
                'competition', 'products', 'services', 'employees'
            ]
            if any(kw in stripped.lower() for kw in important_keywords):
                result.append(line)

    return '\n'.join(result)


def remove_xbrl_artifacts(text: str) -> str:
    """
    Removes XBRL artifacts (financial data XML format).

    Modern "Inline XBRL" 10-K filings embed huge blocks of taxonomy
    reference URLs (e.g. http://fasb.org/us-gaap/2023#SomeConcept)
    and namespace prefixes (ix:, dei:, us-gaap:) directly in the HTML,
    usually concentrated near the start of the document (cover page
    XBRL tagging block). If left in, these dense single-line blocks
    confuse the later line-based cleaning steps and can wipe out the
    entire document (seen on Apple's filings).
    """
    # Remove full XBRL taxonomy reference URLs, e.g.:
    # http://fasb.org/us-gaap/2023#OtherAssetsNoncurrent
    text = re.sub(r'https?://\S*?fasb\.org/\S+', ' ', text)
    text = re.sub(r'https?://\S*?xbrl\.\S+', ' ', text)
    text = re.sub(r'https?://\S*?sec\.gov/\S+', ' ', text)

    # Leftover XBRL namespace prefixes
    text = re.sub(r'ix:[a-zA-Z]+', '', text)
    text = re.sub(r'dei:[a-zA-Z]+', '', text)
    text = re.sub(r'us-gaap:[a-zA-Z]+', '', text)

    # Currency/unit codes left isolated
    text = re.sub(r'\bUSD\b', 'USD', text)  # keep but clean

    # Isolated references to legal exhibit pages
    text = re.sub(r'^\s*S-\d+\s*$', '', text, flags=re.MULTILINE)
    text = re.sub(r'^\s*F-\d+\s*$', '', text, flags=re.MULTILINE)

    return text


def extract_main_sections(text: str) -> str:
    """
    Keeps only the most relevant sections for our agent.

    A 10-K report has this structure:
        Part I   → Business description, risk factors    KEEP
        Part II  → Financial results, figures             KEEP
        Part III → Management, compensation               OPTIONAL
        Part IV  → Appendices and exhibits                 IGNORE

    We only cut if PART IV is followed by Exhibits/Signatures,
    to avoid cutting too early on well-structured reports.
    """
    # Look for "PART IV" followed by "Exhibits" on the next lines
    # Stricter pattern to avoid false positives
    part4_pattern = r'\n\s*PART\s+IV[^\n]*\n[^\n]*EXHIBIT'
    match = re.search(part4_pattern, text, re.IGNORECASE)

    if match:
        text = text[:match.start()]

    return text


def clean_document(raw_text: str) -> str:
    """
    Applies ALL cleaning functions in the right order.

    This is the main function that orchestrates the cleaning pipeline.
    Order matters: we first remove the biggest noise, then refine.
    """
    # Step 1: Remove our download metadata header
    text = remove_metadata_header(raw_text)

    # Step 2: Remove legal appendices (end of document)
    # NOTE: extract_main_sections() (cutting at "PART IV") was removed.
    # On some reports (e.g. Apple), "PART IV" can appear inside an early
    # table of contents, causing the entire document to be cut away.
    # remove_exhibit_sections() already removes the legal certifications
    # at the end, so this extra step isn't needed and was too risky.
    text = remove_exhibit_sections(text)

    # Step 3: Remove XBRL artifacts FIRST.
    # Modern Inline XBRL filings (e.g. Apple) embed huge dense blocks of
    # fasb.org taxonomy URLs near the top of the document. If left in
    # place, these blocks confuse the line-based header/footer removal
    # below and can wipe out the entire document.
    text = remove_xbrl_artifacts(text)

    # Step 4: Remove repeated page headers/footers
    text = remove_page_headers_footers(text)

    # Step 6: Normalize whitespace
    text = normalize_whitespace(text)

    # Step 7: Remove lines that are too short (residual noise)
    text = remove_short_lines(text, min_length=20)

    # Step 8: Final whitespace normalization after all filters
    text = normalize_whitespace(text)

    return text


def get_stats(raw: str, cleaned: str) -> dict:
    """
    Computes before/after cleaning statistics.
    Useful to verify that cleaning is effective.
    """
    return {
        "raw_chars":     len(raw),
        "cleaned_chars": len(cleaned),
        "raw_lines":     raw.count('\n'),
        "cleaned_lines": cleaned.count('\n'),
        "reduction_pct": round((1 - len(cleaned) / max(len(raw), 1)) * 100, 1),
        "raw_kb":        round(len(raw.encode('utf-8')) / 1024, 1),
        "cleaned_kb":    round(len(cleaned.encode('utf-8')) / 1024, 1),
    }


def process_all_documents():
    """
    Processes all .txt files in data/raw/
    and saves the cleaned versions to data/processed/
    """
    # Get all .txt files (except metadata.json)
    raw_files = [
        f for f in sorted(os.listdir(RAW_DIR))
        if f.endswith('.txt')
    ]

    if not raw_files:
        print(" No .txt files found in data/raw/")
        print(f"   Check that the folder exists: {RAW_DIR}")
        return

    print(f" {len(raw_files)} files to clean\n")

    all_stats = {}

    for filename in raw_files:
        raw_path       = os.path.join(RAW_DIR, filename)
        processed_path = os.path.join(PROCESSED_DIR, filename)

        print(f"🧹 Cleaning: {filename}")

        # Read the raw file
        with open(raw_path, 'r', encoding='utf-8', errors='ignore') as f:
            raw_text = f.read()

        # Clean
        cleaned_text = clean_document(raw_text)

        # Check the result isn't empty
        if len(cleaned_text.strip()) < 500:
            print(f"    Result too short after cleaning — file skipped")
            # DEBUG: show the effect of each step IN THE SAME ORDER as
            # clean_document(), to find which one removes too much content
            debug_text = remove_metadata_header(raw_text)
            print(f"     after remove_metadata_header : {len(debug_text)} chars")
            debug_text = remove_exhibit_sections(debug_text)
            print(f"     after remove_exhibit_sections: {len(debug_text)} chars")
            debug_text = remove_xbrl_artifacts(debug_text)
            print(f"     after remove_xbrl_artifacts  : {len(debug_text)} chars")
            debug_text = remove_page_headers_footers(debug_text)
            print(f"     after remove_page_headers... : {len(debug_text)} chars")
            debug_text = normalize_whitespace(debug_text)
            print(f"     after normalize_whitespace   : {len(debug_text)} chars")
            debug_text = remove_short_lines(debug_text, min_length=20)
            print(f"     after remove_short_lines     : {len(debug_text)} chars")
            continue

        # Compute stats
        stats = get_stats(raw_text, cleaned_text)
        all_stats[filename] = stats

        # Save the cleaned file
        with open(processed_path, 'w', encoding='utf-8') as f:
            f.write(cleaned_text)

        print(f"   {stats['raw_kb']} KB → {stats['cleaned_kb']} KB "
              f"(-{stats['reduction_pct']}% noise removed)")

    # Save the stats to a JSON file
    stats_path = os.path.join(PROCESSED_DIR, "cleaning_stats.json")
    with open(stats_path, 'w') as f:
        json.dump(all_stats, f, indent=2)

    # Final summary
    print("\n" + "=" * 55)
    print(" Cleaning complete!")
    print(f"   Clean files in: {PROCESSED_DIR}")
    print(f"\n Summary:")

    total_raw     = sum(s["raw_kb"]     for s in all_stats.values())
    total_cleaned = sum(s["cleaned_kb"] for s in all_stats.values())
    avg_reduction = sum(s["reduction_pct"] for s in all_stats.values()) / max(len(all_stats), 1)

    print(f"   Total raw size      : {total_raw:.0f} KB")
    print(f"   Total cleaned size  : {total_cleaned:.0f} KB")
    print(f"   Average reduction   : -{avg_reduction:.1f}%")
    print(f"\n Cleaned files:")
    for fname in sorted(os.listdir(PROCESSED_DIR)):
        if fname.endswith('.txt'):
            size = os.path.getsize(os.path.join(PROCESSED_DIR, fname)) / 1024
            print(f"    {fname:30s} ({size:.0f} KB)")


if __name__ == "__main__":
    process_all_documents()