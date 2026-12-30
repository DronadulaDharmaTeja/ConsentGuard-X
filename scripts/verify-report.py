"""Offline consistency check for the Phase 14 report and archived measurements."""
from pathlib import Path
import json
import re
import xml.etree.ElementTree as ET
from zipfile import ZipFile

docs = Path(__file__).resolve().parents[1] / "docs"
source = (docs / "phase-14.md").read_text(encoding="utf-8")
metrics = json.loads((docs / "security-metrics.json").read_text())
headings = re.findall(r"^## (.+)$", source, re.M)
refs = re.findall(r"\]\((https://[^)]+)\)", source)


def check(ok, label):
    if not ok:
        raise SystemExit("Report mismatch: " + label)


check([h.split(".")[0] for h in headings] == list(map(str, range(1, 21))), "section numbers")
check(len(set(refs)) == 4, "reference count")
with ZipFile(docs / "ConsentGuard-X.docx") as word:
    check(word.testzip() is None, "Word archive")
    xml = ET.fromstring(word.read("word/document.xml"))
    text = "\n".join(node.text or "" for node in xml.iter() if node.tag.endswith("}t"))
    check(all(h in text for h in headings), "Word headings")
    links = ET.fromstring(word.read("word/_rels/document.xml.rels"))
    check(set(refs) <= {n.get("Target") for n in links}, "Word links")
    check(len(xml.findall(".//{*}footnoteReference")) == 4, "literature notes")

pdf = (docs / "ConsentGuard-X.pdf").read_bytes()
check(pdf.startswith(b"%PDF-") and pdf.rstrip().endswith(b"%%EOF"), "PDF file")
comparison = metrics["comparison"]
count = comparison["counts"]
check(count == {"tp": 20, "tn": 8, "fp": 2, "fn": 0}, "fixture counts")
for report in (text, source):
    for key in ("precision", "recall", "false_positive_rate"):
        check(f"{comparison[key]*100:g}%" in report or f"{comparison[key]:.2%}" in report, key)
    for method, value in comparison["blocked"].items():
        check(f"{value}/{comparison['unauthorized']}" in report, method)
        stopped = round(comparison["leakage_prevention"][method] * comparison["sensitive"])
        check(f"{stopped}/{comparison['sensitive']}" in report, method)
    for group in metrics["latency"].values():
        check(group["n"] == 20, "latency sample")
        for field in ("p50_ms", "p95_ms"):
            check(f"{group[field]:.3f} ms" in report, field)
print("Verified 20 sections, 4 linked references and matching aggregate results.")

