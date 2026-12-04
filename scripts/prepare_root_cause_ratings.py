import csv
import json
import subprocess
from pathlib import Path
from openpyxl import load_workbook

REPO = Path(__file__).resolve().parent.parent

RESULTS = REPO / "benchmark_daten" / "llm_ergebnisse"
OUTPUT = REPO / "benchmark_daten" / "auswertung" / "root_cause_ratings.csv"
OLD_EXCEL = Path.home() / "Downloads" / "root_cause_ratings.csv.xlsx"

def load_ground_truth(case_id):
    path = f"benchmark_daten/fehlerfaelle/{case_id}/ground_truth.json"

    content = subprocess.check_output(
        ["git", "show", f"develop:{path}"],
        cwd=REPO
    )

    return json.loads(content.decode("utf-8"))


def load_existing_ratings():
    ratings = {}

    
    if OUTPUT.exists():
        with OUTPUT.open("r", encoding="utf-8-sig", newline="") as file:
            reader = csv.DictReader(file, delimiter=";")

            for row in reader:
                key = (row["case_id"], row["variant"], str(row["repeat"]))
                ratings[key] = row

    if OLD_EXCEL.exists():
        workbook = load_workbook(OLD_EXCEL, read_only=True, data_only=True)
        sheet = workbook.active

        rows = sheet.iter_rows(values_only=True)
        headers = next(rows)

        columns = {
            str(name).strip(): index
            for index, name in enumerate(headers)
            if name is not None
        }

        required = ("case_id", "variant", "repeat", "rating")

        if not all(name in columns for name in required):
            workbook.close()
            raise ValueError("In der Excel-Sicherung fehlen benötigte Spalten.")

        for values in rows:
            case_id = values[columns["case_id"]]
            variant = values[columns["variant"]]
            repeat = values[columns["repeat"]]
            rating = values[columns["rating"]]

            if rating not in ("correct", "partial", "incorrect"):
                continue

            key = (str(case_id), str(variant), str(repeat))

            if key not in ratings:
                ratings[key] = {}

            if not ratings[key].get("rating"):
                ratings[key]["rating"] = rating

        workbook.close()

    return ratings

def main():
    existing = load_existing_ratings()
    rows = []
    ground_truths = {}

    for path in sorted(RESULTS.glob("*/results/*_run*.json")):
        with path.open(encoding="utf-8") as file:
            result = json.load(file)

        case_id = result["case_id"]

        if case_id not in ground_truths:
            ground_truths[case_id] = load_ground_truth(case_id)

        ground_truth = ground_truths[case_id]

        answer = result.get("parsed_answer")

        root_cause = (
            answer.get("root_cause", "")
            if isinstance(answer, dict)
            else ""
        )

        key = (
            case_id,
            result["variant"],
            str(result["repeat"])
        )

        previous = existing.get(key, {})

        rows.append({
            "case_id": case_id,
            "variant": result["variant"],
            "repeat": result["repeat"],
            "status": result.get("status", ""),
            "ground_truth": ground_truth["root_cause"],
            "llm_root_cause": root_cause,
            "rating": previous.get("rating", ""),
        })

    OUTPUT.parent.mkdir(parents=True, exist_ok=True)

    columns = [
        "case_id",
        "variant",
        "repeat",
        "status",
        "ground_truth",
        "llm_root_cause",
        "rating"
    ]

    with OUTPUT.open("w", encoding="utf-8-sig", newline="") as file:
        writer = csv.DictWriter(
            file,
            fieldnames=columns,
            delimiter=";"
        )

        writer.writeheader()
        writer.writerows(rows)

    print("Tabelle erstellt:", OUTPUT)
    print("Ergebnisse:", len(rows))
    print("Vorhandene Bewertungen wurden beibehalten.")


if __name__ == "__main__":
    main()
