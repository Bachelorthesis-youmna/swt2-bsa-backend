import csv
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CASES_DIR = ROOT / "benchmark_daten" / "fehlerfaelle"
LLM_DIR = ROOT / "benchmark_daten" / "llm_ergebnisse"
OUTPUT_DIR = ROOT / "benchmark_daten" / "baseline"

CLASSES = [
    "compilation",
    "assertion",
    "runtime",
    "dependency",
    "configuration",
]

RULES = [
    ("dependency", [
        r"could not resolve dependencies",
        r"could not find artifact",
        r"failed to collect dependencies",
        r"dependencyresolutionexception",
        r"artifactresolutionexception",
        r"non-resolvable parent pom",
    ]),
    ("compilation", [
        r"compilation failure",
        r"compilation error",
        r"cannot find symbol",
        r"does not exist",
        r"incompatible types",
        r"maven-compiler-plugin.*compile",
    ]),
    ("assertion", [
        r"comparisonfailure",
        r"assertionfailederror",
        r"assertionerror",
        r"expected:<",
    ]),
    ("runtime", [
        r"nullpointerexception",
        r"illegalstateexception",
        r"illegalargumentexception",
        r"indexoutofboundsexception",
        r"exceptionininitializererror",
    ]),
    ("configuration", [
        r"unknown lifecycle phase",
        r"no plugin found for prefix",
        r"plugin configuration",
        r"malformed",
        r"non-parseable",
        r"unrecognised tag",
        r"unrecognized tag",
        r"pluginresolutionexception",
    ]),
]


def read_log(case_id):
    path = (
        LLM_DIR / case_id / "results" / "v0_run1.json"
    )

    with path.open(encoding="utf-8") as file:
        result = json.load(file)

    user_messages = [
        message for message in result["messages"]
        if message["role"] == "user"
    ]

    payload = json.loads(user_messages[0]["content"])
    lines = payload["maven_log"]

    return "\n".join(
        str(line["text"]) for line in lines
    )


def classify(log):
    text = log.lower()

    for category, patterns in RULES:
        for pattern in patterns:
            if re.search(pattern, text):
                return category
        

    return "unknown"


def find_file(log):
    log = log.replace(chr(92), "/")

    for word in log.split():
        if "src/main/java/" in word or "src/test/java/" in word:
            if ".java" in word:
                start = word.find("src/")
                end = word.find(".java", start) + 5

                return word[start:end]

    return ""


def normalize_path(path):
    path = str(path or "")
    path = path.replace(chr(92), "/")

    if "/src/" in path:
        start = path.find("/src/") + 1
        path = path[start:]

    return path

def macro_f1(rows):
    scores = []

    for category in CLASSES:
        tp = sum(
            r["true_class"] == category
            and r["predicted_class"] == category
            for r in rows
        )
        fp = sum(
            r["true_class"] != category
            and r["predicted_class"] == category
            for r in rows
        )
        fn = sum(
            r["true_class"] == category
            and r["predicted_class"] != category
            for r in rows
        )

        denominator = 2 * tp + fp + fn
        f1 = 2 * tp / denominator if denominator else 0
        scores.append(f1)

    return sum(scores) / len(scores)


def main():
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    rows = []

    for case_dir in sorted(CASES_DIR.iterdir()):
        gt_path = case_dir / "ground_truth.json"

        if not gt_path.exists():
            continue

        case_id = case_dir.name
        log = read_log(case_id)

        predicted_class = classify(log)
        predicted_file = find_file(log)

        with gt_path.open(encoding="utf-8") as file:
            gt = json.load(file)

        true_class = gt["error_class"]
        true_file = gt["causal_file"]

        class_correct = predicted_class == true_class
        file_correct = (
            bool(predicted_file) and normalize_path(predicted_file) == normalize_path(true_file)
        )

        rows.append({
            "case_id": case_id,
            "true_class": true_class,
            "predicted_class": predicted_class,
            "class_correct": class_correct,
            "true_file": true_file,
            "predicted_file": predicted_file,
            "file_correct": file_correct,
        })

    if not rows:
        raise RuntimeError("Keine Fehlerfälle gefunden.")

    output_path = OUTPUT_DIR / "baseline_results.csv"

    with output_path.open(
        "w", newline="", encoding="utf-8-sig"
    ) as file:
        writer = csv.DictWriter(
            file, fieldnames=list(rows[0].keys()),
            delimiter=";",
        )
        writer.writeheader()
        writer.writerows(rows)

    total = len(rows)
    correct_classes = sum(r["class_correct"] for r in rows)
    correct_files = sum(r["file_correct"] for r in rows)

    print(f"Fehlerfälle: {total}")
    print(
        f"Category Accuracy: "
        f"{correct_classes / total:.3f} "
        f"({correct_classes}/{total})"
    )
    print(f"Macro-F1: {macro_f1(rows):.3f}")
    print(
        f"Datei Top-1: "
        f"{correct_files / total:.3f} "
        f"({correct_files}/{total})"
    )

    print("\nEinzelergebnisse:")
    for row in rows:
        print(
            f"{row['case_id']}: "
            f"{row['predicted_class']} "
            f"(richtig: {row['class_correct']})"
        )

    print(f"\nGespeichert: {output_path}")


if __name__ == "__main__":
    main()
