"""Load the CSVs into a SQLite warehouse and run the 15 analysis queries in sql/.

    python scripts/build_sql.py

Writes data/raktsetu.db (not committed: rebuild it with this script), reports/sql_results/*.csv
and reports/SQL_RESULTS.md (each question, the query file and the first rows of the answer).
"""
import sqlite3
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
D, SQL, REP = ROOT / "data", ROOT / "sql", ROOT / "reports"
INDEXES = [
    "CREATE INDEX ix_unit_comp ON fact_blood_unit(component, status)",
    "CREATE INDEX ix_unit_line ON fact_blood_unit(line_id)",
    "CREATE INDEX ix_req_comp ON fact_request(component)",
    "CREATE INDEX ix_req_patient ON fact_request(patient_id)",
    "CREATE INDEX ix_don_donor ON fact_donation(donor_id, status)",
    "CREATE INDEX ix_stock_date ON fact_stock_daily(stock_date)",
]


def build_db():
    db = D / "raktsetu.db"
    if db.exists():
        db.unlink()
    con = sqlite3.connect(db)
    for f in sorted(D.glob("*.csv")):
        pd.read_csv(f).to_sql(f.stem, con, index=False)
    for s in INDEXES:
        con.execute(s)
    con.commit()
    return con


def md_table(df, n=12):
    df = df.head(n)
    head = "| " + " | ".join(map(str, df.columns)) + " |\n|" + "---|" * len(df.columns) + "\n"
    return head + "\n".join("| " + " | ".join("" if pd.isna(v) else str(v) for v in r) + " |"
                            for r in df.itertuples(index=False))


def main():
    con = build_db()
    out = REP / "sql_results"
    out.mkdir(parents=True, exist_ok=True)
    md = ["# SQL analysis - questions and answers", "",
          "Warehouse: SQLite (`data/raktsetu.db`, built by `scripts/build_sql.py`). Techniques: CTEs, joins, "
          "window functions (RANK, DENSE_RANK, NTILE, LAG, ROW_NUMBER, running SUM), CASE banding, HAVING, "
          "self-joins and correlated sub-queries.", ""]
    for f in sorted(SQL.glob("*.sql")):
        q = f.read_text(encoding="utf-8")
        df = pd.read_sql_query(q, con)
        df.to_csv(out / f"{f.stem}.csv", index=False)
        head = []
        for line in q.splitlines():
            if not line.startswith("--"):
                break
            head.append(line.lstrip("- ").strip())
        title = " ".join(head)
        md += [f"## {title}", f"[`sql/{f.name}`](../sql/{f.name}) · {len(df)} rows", "", md_table(df), ""]
        print(f"{f.name:42s} {len(df):5d} rows")
    (REP / "SQL_RESULTS.md").write_text("\n".join(md), encoding="utf-8")
    con.close()


if __name__ == "__main__":
    main()
