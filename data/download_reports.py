"""
download_reports.py
--------------------
Downloads the real annual reports (10-K) from SEC EDGAR.

WHY SEC EDGAR?
- 100% free and legal (publicly mandated disclosure data)
- Every publicly traded company MUST file there
- Free public API, no API key required

WHAT THIS SCRIPT DOES:
1. Tries the automatic EDGAR API to find each company's 10-K
2. Falls back to verified direct URLs if the API fails
3. Downloads and lightly cleans the HTML content
4. Saves everything as .txt files in data/raw/

RESULT: up to 10 text files in data/raw/
  → apple_2022.txt, apple_2023.txt
  → microsoft_2022.txt, microsoft_2023.txt
  → etc.
"""

import requests
import os
import time
import json
import re

RAW_DIR = os.path.join(os.path.dirname(__file__), "raw")
os.makedirs(RAW_DIR, exist_ok=True)

HEADERS = {
    "User-Agent": "EnterpriseAgent student-project contact@example.com",
    "Accept-Encoding": "gzip, deflate",
}

# ─── CIK numbers + verified fallback direct URLs ──────────────────────────
# If the automatic API fails, we use verified direct URLs from EDGAR
COMPANIES = [
    {
        "name": "apple", "ticker": "AAPL", "cik": "0000320193",
        "fallback": {
            2023: "https://www.sec.gov/Archives/edgar/data/320193/000032019323000106/aapl-20230930.htm",
            2022: "https://www.sec.gov/Archives/edgar/data/320193/000032019322000108/aapl-20220924.htm",
        }
    },
    {
        "name": "microsoft", "ticker": "MSFT", "cik": "0000789019",
        "fallback": {
            2023: "https://www.sec.gov/Archives/edgar/data/789019/000078901923000010/msft-20230630.htm",
            2022: "https://www.sec.gov/Archives/edgar/data/789019/000078901922000032/msft-20220630.htm",
        }
    },
    {
        # Google's legal entity name on SEC EDGAR is Alphabet Inc.
        "name": "google", "ticker": "GOOGL", "cik": "0001652044",
        "fallback": {
            2023: "https://www.sec.gov/Archives/edgar/data/1652044/000165204424000022/goog-20231231.htm",
            2022: "https://www.sec.gov/Archives/edgar/data/1652044/000165204423000016/goog-20221231.htm",
        }
    },
    {
        "name": "amazon", "ticker": "AMZN", "cik": "0001018724",
        "fallback": {
            2023: "https://www.sec.gov/Archives/edgar/data/1018724/000101872424000008/amzn-20231231.htm",
            2022: "https://www.sec.gov/Archives/edgar/data/1018724/000101872423000006/amzn-20221231.htm",
        }
    },
    {
        # Meta Platforms (formerly Facebook)
        "name": "meta", "ticker": "META", "cik": "0001326801",
        "fallback": {
            2023: "https://www.sec.gov/Archives/edgar/data/1326801/000132680124000012/meta-20231231.htm",
            2022: "https://www.sec.gov/Archives/edgar/data/1326801/000132680123000013/meta-20221231.htm",
        }
    },
]

TARGET_YEARS = [2022, 2023]


def clean_html(content: str) -> str:
    """Removes HTML tags and cleans up the text."""
    text = re.sub(r'<style[^>]*>.*?</style>', ' ', content, flags=re.DOTALL)
    text = re.sub(r'<script[^>]*>.*?</script>', ' ', text, flags=re.DOTALL)
    text = re.sub(r'<[^>]+>', ' ', text)
    text = re.sub(r'&nbsp;', ' ', text)
    text = re.sub(r'&amp;', '&', text)
    text = re.sub(r'&lt;', '<', text)
    text = re.sub(r'&gt;', '>', text)
    text = re.sub(r'&#\d+;', ' ', text)
    text = re.sub(r'&[a-zA-Z]+;', ' ', text)
    text = re.sub(r'\t', ' ', text)
    text = re.sub(r' {3,}', ' ', text)
    text = re.sub(r'\n\s*\n\s*\n', '\n\n', text)
    return text.strip()


def get_10k_url_from_api(cik: str, year: int) -> str | None:
    """Tries to find the 10-K URL via the EDGAR API."""
    url = f"https://data.sec.gov/submissions/CIK{cik}.json"
    try:
        r = requests.get(url, headers=HEADERS, timeout=15)
        if r.status_code != 200:
            return None
        data = r.json()
        filings = data.get("filings", {}).get("recent", {})
        forms   = filings.get("form", [])
        dates   = filings.get("filingDate", [])
        accnums = filings.get("accessionNumber", [])
        docs    = filings.get("primaryDocument", [])
        for i, form in enumerate(forms):
            if form in ("10-K",) and dates[i][:4] == str(year):
                accession = accnums[i].replace("-", "")
                cik_int = int(cik)
                return f"https://www.sec.gov/Archives/edgar/data/{cik_int}/{accession}/{docs[i]}"
    except Exception:
        return None
    return None


def download_report(url: str, company: str, year: int) -> str | None:
    """Downloads and cleans a report. Returns the text or None."""
    try:
        r = requests.get(url, headers=HEADERS, timeout=45)
        if r.status_code != 200:
            return None
        text = clean_html(r.text)
        if len(text.strip()) < 5000:
            return None
        return text
    except Exception as e:
        print(f"      Error: {e}")
        return None


def main():
    print(" Downloading annual 10-K reports from SEC EDGAR\n")
    print("=" * 60)

    all_metadata = []
    total_ok = 0

    for company in COMPANIES:
        print(f"\n {company['name'].upper()} ({company['ticker']})")
        print("-" * 40)

        for year in TARGET_YEARS:
            filename = f"{company['name']}_{year}.txt"
            filepath = os.path.join(RAW_DIR, filename)

            # Already downloaded?
            if os.path.exists(filepath) and os.path.getsize(filepath) > 10000:
                print(f"  ⏭  {filename} already present — skipped")
                total_ok += 1
                continue

            # Step 1: try the automatic API
            print(f"   Looking up {year} via EDGAR API...")
            url = get_10k_url_from_api(company["cik"], year)

            # Step 2: if the API fails, use the fallback URL
            if not url:
                print(f"  ↩  API unavailable → using direct URL")
                url = company["fallback"].get(year)

            if not url:
                print(f"   No URL available for {company['name']} {year}")
                continue

            print(f"   Downloading from: {url[:70]}...")
            text = download_report(url, company["name"], year)

            if not text:
                print(f"   Download failed for {company['name']} {year}")
                continue

            # Save with metadata header
            with open(filepath, 'w', encoding='utf-8') as f:
                f.write(f"COMPANY: {company['name'].upper()}\n")
                f.write(f"TICKER: {company['ticker']}\n")
                f.write(f"YEAR: {year}\n")
                f.write(f"SOURCE: SEC EDGAR 10-K Annual Report\n")
                f.write(f"URL: {url}\n")
                f.write("=" * 80 + "\n\n")
                f.write(text)

            size_kb = os.path.getsize(filepath) / 1024
            print(f"   Saved: {filename} ({size_kb:.0f} KB)")
            total_ok += 1

            all_metadata.append({
                "filename":     filename,
                "company_name": company["name"].capitalize(),
                "ticker":       company["ticker"],
                "year":         year,
                "source":       "SEC EDGAR 10-K",
                "url":          url
            })

            time.sleep(1)  # Respect SEC rate limits (10 req/s max)

    # Save metadata
    if all_metadata:
        meta_path = os.path.join(RAW_DIR, "metadata.json")
        # Merge with existing metadata if present
        existing = []
        if os.path.exists(meta_path):
            with open(meta_path) as f:
                existing = json.load(f)
        merged = {m["filename"]: m for m in existing + all_metadata}
        with open(meta_path, 'w') as f:
            json.dump(list(merged.values()), f, indent=2)
        print(f"\n Metadata saved: metadata.json")

    # Summary
    print("\n" + "=" * 60)
    print(f" Done! {total_ok}/10 reports available\n")
    print(" Files in data/raw/:")
    for fname in sorted(os.listdir(RAW_DIR)):
        if fname.endswith(".txt"):
            size = os.path.getsize(os.path.join(RAW_DIR, fname)) / 1024
            status = "✅" if size > 10 else "⚠️ "
            print(f"  {status} {fname:30s} ({size:.0f} KB)")


if __name__ == "__main__":
    main()