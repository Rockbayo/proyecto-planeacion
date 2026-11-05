import os
import ast
import re

app_files = []
for root, dirs, files in os.walk('app'):
    for f in files:
        if f.endswith('.py'):
            app_files.append(os.path.join(root, f).replace('\\', '/'))

print("=== App Python Files ===")
print(f"Total files: {len(app_files)}")

# Check imports of each file
all_content = {}
for af in app_files:
    with open(af, 'r', encoding='utf-8') as f:
        all_content[af] = f.read()

print("\n=== Unused / Orphan App Files ===")
for af in app_files:
    mod_name = os.path.splitext(os.path.basename(af))[0]
    if mod_name in ['__init__', 'main_ui']:
        continue
    # Count occurrences across all OTHER files
    count = 0
    referencing_files = []
    for other_af, content in all_content.items():
        if other_af == af:
            continue
        if re.search(r'\b' + re.escape(mod_name) + r'\b', content):
            count += 1
            referencing_files.append(other_af)
    if count == 0:
        print(f"  [ORPHAN] {af} is NOT referenced in any other file in app/")

print("\n=== CSV Usage Analysis ===")
csv_reads = []
csv_writes = []
for af, content in all_content.items():
    for line_no, line in enumerate(content.splitlines(), 1):
        if '.csv' in line.lower():
            if 'read_csv' in line or 'open(' in line:
                csv_reads.append((af, line_no, line.strip()))
            elif 'to_csv' in line:
                csv_writes.append((af, line_no, line.strip()))

print(f"Total CSV reads found: {len(csv_reads)}")
for af, ln, line in csv_reads:
    print(f"  READ: {af}:{ln} -> {line}")
