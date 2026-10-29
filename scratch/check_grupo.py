import sqlite3
import pandas as pd
import glob
import os

conn = sqlite3.connect('planeacion.db')
cursor = conn.cursor()
cursor.execute("SELECT name FROM sqlite_master WHERE type='table'")
tables = cursor.fetchall()
for t in tables:
    t_name = t[0]
    cursor.execute(f"PRAGMA table_info({t_name})")
    cols = [col[1] for col in cursor.fetchall()]
    for c in cols:
        if 'grup' in c.lower():
            print(f"Table {t_name} has column {c}")

# Check files in data/ or root
for f in glob.glob("**/*.xlsx", recursive=True) + glob.glob("**/*.csv", recursive=True):
    if 'git' in f or 'venv' in f:
        continue
    try:
        if f.endswith('.csv'):
            df = pd.read_csv(f, nrows=2)
        else:
            df = pd.read_excel(f, nrows=2)
        for c in df.columns:
            if 'grup' in str(c).lower():
                print(f"File {f} has column {c}")
    except Exception:
        pass

