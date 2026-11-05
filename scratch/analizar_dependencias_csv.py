import glob
import re

csv_reads = {}
csv_writes = {}

for f in glob.glob('app/**/*.py', recursive=True):
    with open(f, 'r', encoding='utf-8') as fp:
        lines = fp.readlines()
        for idx, line in enumerate(lines, 1):
            if 'read_csv' in line:
                m = re.findall(r'read_csv\((.*?)\)', line)
                csv_reads.setdefault(f, []).append((idx, line.strip()))
            if 'to_csv' in line:
                m = re.findall(r'to_csv\((.*?)\)', line)
                csv_writes.setdefault(f, []).append((idx, line.strip()))

print("=== LECTURAS DE CSV (read_csv) ===")
for f, items in csv_reads.items():
    print(f"\nArchivo: {f}")
    for idx, l in items:
        print(f"  Línea {idx}: {l}")

print("\n=== ESCRITURAS DE CSV (to_csv) ===")
for f, items in csv_writes.items():
    print(f"\nArchivo: {f}")
    for idx, l in items:
        print(f"  Línea {idx}: {l}")

