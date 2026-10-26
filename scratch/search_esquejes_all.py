import glob
import re

for filepath in glob.glob('app/**/*.py', recursive=True):
    with open(filepath, 'r', encoding='utf-8', errors='ignore') as f:
        content = f.read()
        for idx, line in enumerate(content.splitlines(), 1):
            if 'PLANEACIÓN Y ESQUEJES' in line or 'ESQUEJES' in line:
                print(f"{filepath}:{idx}: {line.strip()}")

