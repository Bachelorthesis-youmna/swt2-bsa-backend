
import json
import subprocess
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
RESULTS = REPO / "benchmark_daten" / "llm_ergebnisse"


def load_ground_truth(case_id):
    branch = f"benchmark/{case_id}"
    path = f"benchmark_daten/fehlerfaelle/{case_id}/ground_truth.json"

    content = subprocess.check_output(
        ["git", "show", f"{branch}:{path}"],
        cwd=REPO
    )

    return json.loads(content.decode("utf-8"))


def load_llm_results(case_id):
    folder = RESULTS / case_id / "results"
    results = []

    for variant in ("v0", "v1", "v2"):
        for repeat in range(1, 6):
            path = folder / f"{variant}_run{repeat}.json"

            if path.exists():
                with path.open(encoding="utf-8") as file:
                    results.append(json.load(file))

    return results


def show_comparison(case_id):
    ground_truth = load_ground_truth(case_id)
    results = load_llm_results(case_id)

    print("Fehlerfall:", case_id)
    print("Ground Truth:")
    print("Fehlerklasse:", ground_truth["error_class"])
    print("Datei:", ground_truth["causal_file"])
    print("Ursache:", ground_truth["root_cause"])

    for result in results:
        print("Variante:", result["variant"])
        print("Durchlauf:", result["repeat"])

        answer = result.get("parsed_answer")

        if not isinstance(answer, dict):
            print("Keine auswertbare JSON-Antwort")
            continue

        print("Fehlerklasse:", answer.get("error_class"))
        print("Datei:", answer.get("causal_file"))
        print("Ursache:", answer.get("root_cause"))
        print("Formal gültig:", result.get("validation", {}).get("valid"))


def main():
    show_comparison("configuration_003")


if __name__ == "__main__":
    main()
