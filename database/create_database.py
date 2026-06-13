"""
create_database.py
-------------------
This script creates the SQLite database with financial data.

WHY SQLITE?
- It's a single file (financial_data.db), no server needed
- Perfect for demonstration projects
- The agent will be able to write SQL queries against it via the execute_sql() tool

WHAT THIS SCRIPT DOES:
1. Creates 3 tables: companies, revenues, risk_factors
2. Inserts realistic financial data (in billions of USD)
3. Verifies that everything was inserted correctly
"""

import sqlite3
import os

# Path to the database 
DB_PATH = os.path.join(os.path.dirname(__file__), "financial_data.db")


def create_tables(cursor):
    """
    Creates the 3 tables of the database.

    TABLE companies    → general information about each company
    TABLE revenues     → financial figures per quarter
    TABLE risk_factors → risk factors mentioned in the annual reports
    """

    # Table 1: Companies
    # Each company has a unique id (primary key)
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS companies (
            id          INTEGER PRIMARY KEY,
            name        TEXT    NOT NULL,   -- e.g. "Apple"
            ticker      TEXT    NOT NULL,   -- e.g. "AAPL"
            sector      TEXT    NOT NULL,   -- e.g. "Technology"
            country     TEXT    NOT NULL    -- e.g. "USA"
        )
    """)

    # Table 2: Quarterly revenues
    # Linked to companies via company_id (foreign key)
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS revenues (
            id              INTEGER PRIMARY KEY,
            company_id      INTEGER NOT NULL,
            year            INTEGER NOT NULL,   -- e.g. 2023
            quarter         INTEGER NOT NULL,   -- 1, 2, 3 or 4
            total_revenue   REAL    NOT NULL,   -- in billions USD
            hardware_revenue REAL,              -- hardware revenue
            software_revenue REAL,              -- software revenue
            services_revenue REAL,              -- services revenue
            net_income      REAL    NOT NULL,   -- net income
            FOREIGN KEY (company_id) REFERENCES companies(id)
        )
    """)

    # Table 3: Risk factors (mentioned in the annual reports)
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS risk_factors (
            id          INTEGER PRIMARY KEY,
            company_id  INTEGER NOT NULL,
            year        INTEGER NOT NULL,
            category    TEXT    NOT NULL,   -- e.g. "Supply Chain", "Regulatory"
            description TEXT    NOT NULL,
            severity    TEXT    NOT NULL,   -- "Low", "Medium", "High"
            FOREIGN KEY (company_id) REFERENCES companies(id)
        )
    """)

    print(" Tables created: companies, revenues, risk_factors")


def insert_companies(cursor):
    """
    Inserts the 5 tech companies into the companies table.
    """
    companies = [
        (1, "Apple",     "AAPL", "Technology", "USA"),
        (2, "Microsoft", "MSFT", "Technology", "USA"),
        (3, "Google",    "GOOGL","Technology", "USA"),
        (4, "Amazon",    "AMZN", "E-Commerce", "USA"),
        (5, "Meta",      "META", "Social Media","USA"),
    ]

    cursor.executemany(
        "INSERT OR IGNORE INTO companies VALUES (?, ?, ?, ?, ?)",
        companies
    )
    print(f" {len(companies)} companies inserted")


def insert_revenues(cursor):
    """
    Inserts revenue data for each company,
    for years 2022, 2023, 2024, all 4 quarters.

    Figures are in billions of US dollars (USD).
    Source: approximations from public annual reports.
    """
    revenues = [
        # (company_id, year, quarter, total, hardware, software, services, net_income)

        # APPLE (id=1) 
        # Apple has 3 segments: iPhone/Mac/iPad = hardware, App Store = software, iCloud = services
        (1, 2022, 1,  97.3, 73.4,  7.8, 16.1, 25.0),
        (1, 2022, 2,  83.0, 61.2,  7.1, 14.7, 19.4),
        (1, 2022, 3,  90.1, 66.3,  7.9, 15.9, 23.1),
        (1, 2022, 4, 117.2, 87.5,  9.1, 20.6, 29.9),

        (1, 2023, 1,  94.8, 70.2,  8.1, 16.5, 24.2),
        (1, 2023, 2,  81.8, 58.9,  7.5, 15.4, 19.9),
        (1, 2023, 3,  89.5, 65.1,  8.3, 16.1, 22.9),
        (1, 2023, 4, 119.6, 89.0,  9.4, 21.2, 33.9),

        (1, 2024, 1,  90.8, 66.9,  8.6, 15.3, 23.6),
        (1, 2024, 2,  85.8, 61.6,  7.7, 16.5, 21.4),
        (1, 2024, 3,  94.9, 69.6,  8.9, 16.4, 25.0),
        (1, 2024, 4, 124.3, 92.8,  9.8, 21.7, 36.3),

        # MICROSOFT (id=2) 
        # Microsoft: Azure (cloud) = software, Xbox = hardware, Office = services
        (2, 2022, 1,  49.4,  4.1, 32.7, 12.6, 16.7),
        (2, 2022, 2,  51.9,  4.3, 34.5, 13.1, 16.9),
        (2, 2022, 3,  52.7,  4.2, 35.0, 13.5, 17.6),
        (2, 2022, 4,  50.1,  3.9, 33.2, 13.0, 17.2),

        (2, 2023, 1,  52.9,  4.5, 35.0, 13.4, 18.3),
        (2, 2023, 2,  56.2,  4.8, 37.1, 14.3, 20.1),
        (2, 2023, 3,  61.9,  5.1, 41.0, 15.8, 22.3),
        (2, 2023, 4,  62.0,  5.0, 41.2, 15.8, 21.9),

        (2, 2024, 1,  61.9,  4.9, 41.0, 16.0, 21.9),
        (2, 2024, 2,  64.7,  5.2, 42.9, 16.6, 22.0),
        (2, 2024, 3,  69.1,  5.5, 45.8, 17.8, 24.7),
        (2, 2024, 4,  65.6,  5.0, 43.5, 17.1, 24.7),

        # GOOGLE / ALPHABET (id=3) 
        # Google: Search = software, hardware very small, Cloud = services
        (3, 2022, 1,  68.0,  1.1, 54.7, 12.2, 16.4),
        (3, 2022, 2,  69.7,  1.0, 56.3, 12.4, 13.9),
        (3, 2022, 3,  69.1,  1.0, 55.3, 12.8, 13.9),
        (3, 2022, 4,  76.0,  1.2, 59.0, 15.8, 13.6),

        (3, 2023, 1,  69.8,  1.0, 54.5, 14.3, 15.1),
        (3, 2023, 2,  74.6,  1.1, 57.9, 15.6, 18.4),
        (3, 2023, 3,  76.7,  1.2, 59.7, 15.8, 19.7),
        (3, 2023, 4,  86.3,  1.3, 65.5, 19.5, 20.4),

        (3, 2024, 1,  80.5,  1.1, 61.7, 17.7, 23.7),
        (3, 2024, 2,  84.7,  1.2, 64.6, 18.9, 23.6),
        (3, 2024, 3,  88.3,  1.3, 65.9, 21.1, 26.3),
        (3, 2024, 4,  96.5,  1.4, 72.5, 22.6, 26.5),

        # AMAZON (id=4) 
        # Amazon: Devices (Echo) = hardware, AWS = software, Prime/Ads = services
        (4, 2022, 1, 116.4,  3.2, 62.2, 51.0,  3.2),
        (4, 2022, 2, 121.2,  3.1, 64.5, 53.6, -2.0),
        (4, 2022, 3, 127.1,  3.3, 67.3, 56.5,  2.9),
        (4, 2022, 4, 149.2,  3.9, 77.4, 67.9,  0.3),

        (4, 2023, 1, 127.4,  3.5, 68.3, 55.6,  3.2),
        (4, 2023, 2, 134.4,  3.6, 72.0, 58.8,  6.7),
        (4, 2023, 3, 143.1,  3.8, 76.8, 62.5, 11.6),
        (4, 2023, 4, 169.9,  4.5, 89.5, 75.9, 10.6),

        (4, 2024, 1, 143.3,  3.7, 77.0, 62.6, 10.4),
        (4, 2024, 2, 148.0,  3.9, 79.4, 64.7, 13.5),
        (4, 2024, 3, 158.9,  4.1, 85.4, 69.4, 15.3),
        (4, 2024, 4, 187.8,  5.0, 98.9, 83.9, 17.4),

        # META (id=5) 
        # Meta: Oculus = hardware, Instagram/FB ads = software, VR services
        (5, 2022, 1,  27.9,  0.9, 24.2,  2.8,  7.5),
        (5, 2022, 2,  28.8,  0.8, 25.0,  3.0,  6.7),
        (5, 2022, 3,  27.7,  0.8, 24.1,  2.8,  4.4),
        (5, 2022, 4,  32.2,  1.0, 27.9,  3.3,  4.7),

        (5, 2023, 1,  28.6,  0.7, 25.2,  2.7,  5.7),
        (5, 2023, 2,  32.0,  0.8, 28.2,  3.0, 11.6),
        (5, 2023, 3,  34.1,  0.9, 30.0,  3.2, 11.6),
        (5, 2023, 4,  40.1,  1.1, 35.2,  3.8, 14.0),

        (5, 2024, 1,  36.5,  0.8, 32.3,  3.4, 12.4),
        (5, 2024, 2,  39.1,  0.9, 34.6,  3.6, 13.5),
        (5, 2024, 3,  40.6,  0.9, 35.7,  4.0, 15.7),
        (5, 2024, 4,  48.4,  1.1, 42.6,  4.7, 20.8),
    ]

    cursor.executemany(
        """INSERT OR IGNORE INTO revenues
           (company_id, year, quarter, total_revenue, hardware_revenue,
            software_revenue, services_revenue, net_income)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
        revenues
    )
    print(f" {len(revenues)} revenue rows inserted")


def insert_risk_factors(cursor):
    """
    Inserts typical risk factors from annual reports (10-K).
    This data will serve as a link between the DB and the PDFs in Qdrant.
    """
    risks = [
        # (company_id, year, category, description, severity)
        (1, 2023, "Supply Chain",  "Dependency on Taiwanese suppliers for A-series chips", "High"),
        (1, 2023, "Regulatory",    "EU antitrust investigations regarding the App Store", "High"),
        (1, 2023, "Competition",   "Growing pressure from Android manufacturers in the smartphone market", "Medium"),
        (1, 2024, "Supply Chain",  "Diversification toward India to reduce dependency on China", "Medium"),
        (1, 2024, "AI",            "Perceived delay in rolling out generative AI features", "Medium"),

        (2, 2023, "Regulatory",    "GDPR compliance in Europe affecting Azure services", "Medium"),
        (2, 2023, "Competition",   "Intense competition from AWS and Google Cloud in the cloud segment", "High"),
        (2, 2023, "Cybersecurity", "Attacks targeting Microsoft Azure cloud infrastructure", "High"),
        (2, 2024, "AI",            "Significant costs related to integrating Copilot across all products", "Medium"),
        (2, 2024, "Competition",   "OpenAI (partner) developing its own competing tools", "Low"),

        (3, 2023, "Regulatory",    "Potential breakup ordered by the US DOJ", "High"),
        (3, 2023, "AI",            "LLM race against Microsoft/OpenAI with Bard/Gemini", "High"),
        (3, 2023, "Competition",   "TikTok capturing screen time at the expense of YouTube", "Medium"),
        (3, 2024, "Regulatory",    "EUR 2.4 billion fine for abuse of dominant position", "High"),
        (3, 2024, "AI",            "Massive investments in data centers for Gemini Ultra", "Medium"),

        (4, 2023, "Regulatory",    "Regulations on warehouse labor practices", "Medium"),
        (4, 2023, "Competition",   "Walmart and Target strengthening their online marketplaces", "Medium"),
        (4, 2023, "Cybersecurity", "Customer data leaks from misconfigured AWS S3 buckets", "High"),
        (4, 2024, "Supply Chain",  "Logistics disruptions linked to Red Sea tensions", "High"),
        (4, 2024, "AI",            "$150 billion investment in AWS AI infrastructure by 2027", "Low"),

        (5, 2023, "Regulatory",    "Digital Services Act (DSA) in Europe imposing audits", "High"),
        (5, 2023, "Competition",   "TikTok dominating short-video advertising among 18-24 year olds", "High"),
        (5, 2023, "Metaverse",     "Reality Labs accumulating $16 billion in operating losses", "High"),
        (5, 2024, "AI",            "Open-source Llama 3 reducing AI costs but creating security risks", "Medium"),
        (5, 2024, "Regulatory",    "Investigation into advertising practices targeting minors", "High"),
    ]

    cursor.executemany(
        """INSERT OR IGNORE INTO risk_factors
           (company_id, year, category, description, severity)
           VALUES (?, ?, ?, ?, ?)""",
        risks
    )
    print(f" {len(risks)} risk factors inserted")


def verify_database(cursor):
    """
    Verifies that everything was inserted correctly by running
    a few sanity-check queries.
    """
    print("\n Database verification:")
    print("─" * 50)

    # Count rows in each table
    for table in ["companies", "revenues", "risk_factors"]:
        cursor.execute(f"SELECT COUNT(*) FROM {table}")
        count = cursor.fetchone()[0]
        print(f"  {table:20s} → {count} rows")

    # Business query example: Apple hardware revenue in 2023
    print("\n Example query: Apple hardware revenue 2023")
    cursor.execute("""
        SELECT 
            c.name,
            SUM(r.hardware_revenue) AS total_hardware_revenue
        FROM revenues r
        JOIN companies c ON r.company_id = c.id
        WHERE c.name = 'Apple' AND r.year = 2023
        GROUP BY c.name
    """)
    row = cursor.fetchone()
    print(f"  → {row[0]}: ${row[1]:.1f} billion in hardware revenue in 2023")

    # Example: top 3 companies by total revenue in 2024
    print("\n Top 3 companies by total revenue in 2024:")
    cursor.execute("""
        SELECT 
            c.name,
            SUM(r.total_revenue) AS annual_revenue
        FROM revenues r
        JOIN companies c ON r.company_id = c.id
        WHERE r.year = 2024
        GROUP BY c.name
        ORDER BY annual_revenue DESC
        LIMIT 3
    """)
    for i, row in enumerate(cursor.fetchall(), 1):
        print(f"  {i}. {row[0]:12s} → ${row[1]:.1f} billion")


def main():
    """
    Main entry point of the script.
    Creates the database, inserts the data, verifies everything.
    """
    print(" Creating SQLite database...")
    print(f"   Path: {DB_PATH}\n")

    # Connect to SQLite (creates the file if it doesn't exist)
    connection = sqlite3.connect(DB_PATH)
    cursor = connection.cursor()

    # Enable foreign keys (not active by default in SQLite)
    cursor.execute("PRAGMA foreign_keys = ON")

    # Create tables
    create_tables(cursor)

    # Insert data
    insert_companies(cursor)
    insert_revenues(cursor)
    insert_risk_factors(cursor)

    # Save (commit) the changes to the .db file
    connection.commit()

    # Verify
    verify_database(cursor)

    # Close the connection
    connection.close()

    print(f"\n Database successfully created: {DB_PATH}")


# This block runs only if this file is executed directly
# (not if it's imported from another script)
if __name__ == "__main__":
    main()