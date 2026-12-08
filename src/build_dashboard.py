"""Inject dashboard/data.json into dashboard/template.html -> docs-site/index.html (GitHub Pages root)."""
import pathlib, json
ROOT = pathlib.Path(__file__).resolve().parents[1]
data = (ROOT / "dashboard" / "data.json").read_text()
json.loads(data)
html = (ROOT / "dashboard" / "template.html").read_text().replace("/*DATA*/", data)
(ROOT / "dashboard" / "index.html").write_text(html)
print("dashboard/index.html", len(html) // 1024, "KB")
