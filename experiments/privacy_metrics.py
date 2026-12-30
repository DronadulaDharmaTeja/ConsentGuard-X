"""Small synthetic fixture check, not a held-out benchmark."""
import json
import sys
from pathlib import Path

root = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(root / "backend"))
from app.privacy.analyzer import inspect


def ratio(n, d):
    return round(n / d, 4) if d else None


if __name__ == "__main__":
    rows = json.loads((root / "backend/tests/fixtures/samples.json").read_text())
    tp = fp = fn = tn = correct_type = 0
    for index, (expected, sample) in enumerate(rows, 1):
        detected = {h["type"] for h in inspect(sample)["findings"]}
        if expected:
            tp += bool(detected)
            fn += not detected
            correct_type += expected in detected
        else:
            fp += bool(detected)
            tn += not detected
        if (expected and expected not in detected) or (not expected and detected):
            print("Review sample", index, expected, sorted(detected))
    print(json.dumps(dict(n=len(rows), tp=tp, fp=fp, fn=fn, tn=tn,
        precision=ratio(tp,tp+fp), recall=ratio(tp,tp+fn),
        false_positive_rate=ratio(fp,tn+fp), expected_type_recall=ratio(correct_type,tp+fn))))

