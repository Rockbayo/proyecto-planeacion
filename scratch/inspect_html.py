import urllib.request
import re

with urllib.request.urlopen('http://localhost:8501') as resp:
    html = resp.read().decode('utf-8', errors='ignore')

print('Title in html:', re.findall(r'<title>(.*?)</title>', html))
# Streamlit loads frontend via JS bundle
print('Bundle scripts:', re.findall(r'src="([^"]+\.js)"', html))
