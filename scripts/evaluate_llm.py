import subprocess
import json
from collections import Counter
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
RESULTS = REPO / "benchmark_daten" / "llm_ergebnisse"

VARIANTS = ("v0", "v1", "v2")
CLASSES = (
    "compilation",
    "assertion",
    "runtime",
    "dependency",
    "configuration",
)

def load_results():
    results = []

    for path in sorted(RESULTS.glob("*/results/*_run*.json")):
        with path.open(encoding="utf-8") as file:
            results.append(json.load(file))

    return results

def load_ground_truth(case_id):
    path = f"benchmark_daten/fehlerfaelle/{case_id}/ground_truth.json"

    content = subprocess.check_output(
        ["git", "show", f"develop:{path}"],
        cwd=REPO
    )

    return json.loads(content.decode("utf-8"))



def load_project_files(case_id):
    branch = f"benchmark/{case_id}"

    content = subprocess.check_output(
        ["git", "ls-tree", "-r", "--name-only", branch],
        cwd=REPO
    )

    return content.decode("utf-8").splitlines()


def normalize_path(path):
    if not isinstance(path, str):
        return None

    return (
        path.replace("\\", "/")
        .removeprefix("./")
        .removeprefix("/workspace/")
    )



def resolve_file(candidate, project_files):
    candidate = normalize_path(candidate)

    if not candidate:
        return None

    if candidate in project_files:
        return candidate

    matches = [
        path for path in project_files
        if path.endswith("/" + candidate)
    ]

    if len(matches) == 1:
        return matches[0]

    return None


def calculate_macro_f1(results, ground_truths):
    scores = []

    for error_class in CLASSES:
        tp = 0
        fp = 0
        fn = 0

        for result in results:
            expected = ground_truths[result["case_id"]]["error_class"]

            answer = result.get("parsed_answer")
            predicted = (
                answer.get("error_class")
                if isinstance(answer, dict)
                else None
            )

            if predicted == error_class and expected == error_class:
                tp += 1
            elif predicted == error_class:
                fp += 1
            elif expected == error_class:
                fn += 1

        denominator = 2 * tp + fp + fn
        f1 = 2 * tp / denominator if denominator else 0
        scores.append(f1)

    return sum(scores) / len(scores)


def evaluate_variant(results, variant, ground_truths, project_files):
    selected = [r for r in results if r["variant"] == variant]

    statuses = Counter(r.get("status") for r in selected)
    valid = sum(
        1 for r in selected
        if r.get("validation", {}).get("valid") is True
    )

    issues = Counter()
    for result in selected:
        for issue in result.get("validation", {}).get("issues", []):
            issues[issue] += 1

    correct_classes = 0
    top1_hits = 0
    top3_hits = 0

    for result in selected:
        case_id = result["case_id"]
        ground_truth = ground_truths[case_id]
        answer = result.get("parsed_answer")

        if not isinstance(answer, dict):
            continue

        if answer.get("error_class") == ground_truth["error_class"]:
            correct_classes += 1

        expected_file = normalize_path(ground_truth["causal_file"])

        candidates = answer.get("candidate_files", [])

        if not isinstance(candidates, list):
            candidates = []

        resolved = [
            resolve_file(candidate, project_files[case_id])
            for candidate in candidates[:3]
        ]

        if resolved and resolved[0] == expected_file:
            top1_hits += 1

        if expected_file in resolved:
            top3_hits += 1

    prompt_tokens = sum(
        (r.get("usage") or {}).get("prompt_tokens") or 0
        for r in selected
    )

    completion_tokens = sum(
        (r.get("usage") or {}).get("completion_tokens") or 0
        for r in selected
    )

    total = len(selected)

    accuracy = correct_classes / total if total else 0
    top1 = top1_hits / total if total else 0
    top3 = top3_hits / total if total else 0

    macro_f1 = (
        calculate_macro_f1(selected, ground_truths)
        if selected else 0
    )

    print("Variante:", variant)
    print("Ergebnisse:", total)
    print(f"Abgeschlossen: {statuses['completed']}")
    print(f"API-Fehler: {statuses['api_error']}")
    print(f"Formal gültig: {valid}")
    print(f"Formal ungültig: {total - valid}")

    print(f"Accuracy: {accuracy:.3f} ({correct_classes}/{total})")
    print(f"Macro-F1: {macro_f1:.3f}")
    print(f"Top-1: {top1:.3f} ({top1_hits}/{total})")
    print(f"Top-3: {top3:.3f} ({top3_hits}/{total})")

    print(f"Prompt-Tokens: {prompt_tokens}")
    print(f"Completion-Tokens: {completion_tokens}")
    print(f"Tokens gesamt: {prompt_tokens + completion_tokens}")

    print("Validierungsprobleme:")
    for issue, count in sorted(issues.items()):
        print(f"  {issue}: {count}")


def show_comparison(case_id, results, ground_truths):
    ground_truth = ground_truths[case_id]

    print("Fehlerfall:", case_id)
    print("Ground Truth:")
    print("Fehlerklasse:", ground_truth["error_class"])
    print("Datei:", ground_truth["causal_file"])
    print("Ursache:", ground_truth["root_cause"])

    for result in results:
        if result["case_id"] != case_id:
            continue

        print("Variante:", result["variant"])
        print("Durchlauf:", result["repeat"])
        

        answer = result.get("parsed_answer")

        if not isinstance(answer, dict):
            print("Keine auswertbare JSON-Antwort")
            continue

        print("Fehlerklasse:", answer.get("error_class"))
        print("Datei:", answer.get("causal_file"))
        print("Kandidaten:", answer.get("candidate_files"))
        print("Ursache:", answer.get("root_cause"))
        print("Formal gültig:", result.get("validation", {}).get("valid"))




def main():
    results = load_results()
    print(f"Insgesamt geladene Ergebnisse: {len(results)}")

    if not results:
        return

    case_ids = sorted({r["case_id"] for r in results})

    ground_truths = {
        case_id: load_ground_truth(case_id)
        for case_id in case_ids
    }

    project_files = {
        case_id: load_project_files(case_id)
        for case_id in case_ids
    }

    for variant in VARIANTS:
        evaluate_variant(
            results,
            variant,
            ground_truths,
            project_files
        )
        
if __name__ == "__main__":
    main()
