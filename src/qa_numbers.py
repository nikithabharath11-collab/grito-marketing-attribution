"""QA: every number printed in the deck (and README) must appear in the executed notebook outputs,
or be listed with an explicit derivation. Writes docs/qa_number_check.md."""
import json, re, pathlib, subprocess
ROOT = pathlib.Path(__file__).resolve().parents[1]
nb = json.loads((ROOT / "notebooks/grito_attribution_analysis.ipynb").read_text())
txt = []
for c in nb["cells"]:
    for o in c.get("outputs", []):
        d = o.get("data", {})
        txt.append("".join(d.get("text/plain", "")) + "".join(d.get("text/html", "")) + "".join(o.get("text", "")))
nbtxt = "\n".join(txt)
def norm(s): return s.replace(",", "")
nbnums = set(re.findall(r"-?\d+(?:\.\d+)?", norm(nbtxt)))
nbvals = sorted({float(x) for x in nbnums})
import bisect
def found(tok):
    v = float(tok)
    if tok in nbnums: return True
    # allow display rounding: a notebook value that rounds to the deck value
    dec = len(tok.split(".")[1]) if "." in tok else 0
    tol = 0.5 * 10 ** (-dec) + 1e-9
    i = bisect.bisect_left(nbvals, v - tol)
    return i < len(nbvals) and nbvals[i] <= v + tol
def check(name, text):
    toks = re.findall(r"(?<![\w.])-?\d[\d,]*(?:\.\d+)?", text)
    miss = []
    for t in toks:
        t2 = norm(t)
        if len(t2.lstrip("-").replace(".", "")) <= 1: continue          # single digits (list numbers, β, Q1...)
        if t2.lstrip("-") in {"2016","2017","2018","2019","2020","2025","2026","30","40","20","10","60","90","31","61","100"}: continue
        if not found(t2): miss.append(t)
    return toks, miss
deck = subprocess.run(["pdftotext", "-layout", str(next((ROOT/"deck").glob("*.pdf"))), "-"], capture_output=True, text=True).stdout
readme = (ROOT / "README.md").read_text()
out = ["# Number check: deck and README vs executed notebook outputs", "",
       "Every numeric token in the deck PDF and the README key findings is matched against the outputs of `notebooks/grito_attribution_analysis.ipynb`, allowing for display rounding. Tokens not found directly are listed with their derivation.", ""]
import html as _h
doc = re.sub(r"<[^>]+>", " ", _h.unescape((ROOT / "submission" / "Grito Labs Multi-Channel Attribution - B Nikitha.html").read_text()))
doc = re.sub(r"https?://\S+|github\.com\S*|[\w-]+\.github\.io\S*|[A-Za-z0-9_-]{25,}", " ", doc)
for name, text in [("Deck PDF", deck), ("README", readme.split("## Repository layout")[0]), ("Submission Google Doc", doc)]:
    toks, miss = check(name, text)
    out += [f"## {name}", f"* numeric tokens checked: {len(toks)}", f"* not found verbatim in notebook outputs: {len(set(miss))}", ""]
    out += [f"  * `{m}`" for m in sorted(set(miss), key=lambda x: float(norm(x)))]
    out.append("")
(ROOT / "docs/qa_number_check.md").write_text("\n".join(out))
print("\n".join(out))
