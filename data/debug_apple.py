"""
debug_apple.py
--------------
Diagnostic script: shows the effect of each cleaning step on
apple_2022.txt and apple_2023.txt to find which function is
removing too much content.

USAGE:
    python data/debug_apple.py
"""

import os
import sys

sys.path.insert(0, os.path.dirname(__file__))

from document_cleaner import (
    remove_metadata_header,
    remove_exhibit_sections,
    remove_page_headers_footers,
    remove_xbrl_artifacts,
    normalize_whitespace,
    remove_short_lines,
    RAW_DIR,
)


def debug_file(filename):
    filepath = os.path.join(RAW_DIR, filename)

    if not os.path.exists(filepath):
        print(f" File not found: {filepath}")
        return

    with open(filepath, 'r', encoding='utf-8', errors='ignore') as f:
        raw_text = f.read()

    print(f"\n{'='*60}")
    print(f" {filename}")
    print(f"{'='*60}")
    print(f"  RAW                          : {len(raw_text):>10,} chars")

    text = remove_metadata_header(raw_text)
    print(f"  after remove_metadata_header : {len(text):>10,} chars")

    text = remove_exhibit_sections(text)
    print(f"  after remove_exhibit_sections: {len(text):>10,} chars")

    text = remove_page_headers_footers(text)
    print(f"  after remove_page_headers... : {len(text):>10,} chars")

    text = remove_xbrl_artifacts(text)
    print(f"  after remove_xbrl_artifacts  : {len(text):>10,} chars")

    text = normalize_whitespace(text)
    print(f"  after normalize_whitespace   : {len(text):>10,} chars")

    text = remove_short_lines(text, min_length=20)
    print(f"  after remove_short_lines     : {len(text):>10,} chars")

    text = normalize_whitespace(text)
    print(f"  after final normalize        : {len(text):>10,} chars")

    # Show a preview of what's left
    print(f"\n  --- PREVIEW (first 500 chars of final result) ---")
    print(text[:500])
    print("  --- END PREVIEW ---\n")

    # Show a preview of the raw text too, to understand the structure
    print(f"  --- RAW PREVIEW (first 1000 chars of raw file) ---")
    print(raw_text[:1000])
    print("  --- END RAW PREVIEW ---\n")


if __name__ == "__main__":
    debug_file("apple_2022.txt")
    debug_file("apple_2023.txt")