import subprocess
import json
from collections import Counter
from pathlib import Path
import csv

REPO = Path(__file__).resolve().parent.parent
RESULTS = REPO / "benchmark_daten" / "llm_ergebnisse"
RATINGS = REPO / "benchmark_daten" / "auswertung" / "root_cause_ratings.csv"

VARIANTS = ("v0", "v1", "v2")
CLASSES = (
    "compilation",
    "assertion",
    "runtime",
    "dependency",
    "configuration",
)



RATING_VALUES = ("correct", "partial", "incorrect")
HALLUCINATION_ISSUES = {
    "Genannte Datei nicht nachweisbar",
    "Kandidatendatei nicht nachweisbar",
    "Logbeleg ist nicht nachweisbar",
}

def load_results():
    results = []

    for path in sorted(RESULTS.glob("*/results/*_run*.json")):
        with path.open(encoding="utf-8") as file:
            results.append(json.load(file))

    return results

def result_key(result):
    return (str(result["case_id"]), str(result["variant"]), str(result["repeat"]))


def load_ratings():
    if not RATINGS.is_file():
        raise FileNotFoundError(
            f"Rating-Datei fehlt: {RATINGS}\n"
            "Speichere die fertige CSV unter diesem Pfad."
        )

    ratings = {}
    with RATINGS.open("r", encoding="utf-8-sig", newline="") as file:
        reader = csv.DictReader(file, delimiter=";")
        required = {"case_id", "variant", "repeat", "rating"}
        if not required.issubset(reader.fieldnames or []):
            raise ValueError(
                f"CSV-Spalten fehlen: {', '.join(sorted(required - set(reader.fieldnames or [])))}"
            )

        for row_number, row in enumerate(reader, start=2):
            key = result_key(row)
            if key in ratings:
                raise ValueError(f"Doppelter Rating-Schlüssel in CSV-Zeile {row_number}: {key}")
            rating = (row["rating"] or "").strip().lower()
            if rating and rating not in RATING_VALUES:
                raise ValueError(f"Unbekanntes Rating in CSV-Zeile {row_number}: {rating!r}")
            ratings[key] = rating
    return ratings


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


def evaluate_variant(results, variant, ground_truths, project_files, ratings, repeat=None):
    selected = [
            r for r in results
            if r["variant"] == variant
            and (repeat is None or str(r["repeat"]) == str(repeat))
    ]

    total = len(selected)
    statuses = Counter(r.get("status") for r in selected)
    valid = sum(
        1 for r in selected
        if (r.get("validation") or {}).get("valid") is True
    )

    issues = Counter()
    hallucination_cases = 0
    for result in selected:
        result_issues = (result.get("validation") or {}).get("issues") or []
        issues.update(result_issues)
        
        if HALLUCINATION_ISSUES.intersection(result_issues):
            hallucination_cases += 1

    correct_classes = 0
    top1_hits = 0
    top3_hits = 0
    rating_counts = Counter()
    missing_ratings = []
    inconsistent_ratings = []

    for result in selected:
        case_id = result["case_id"]
        ground_truth = ground_truths[case_id]
        answer = result.get("parsed_answer")
        key = result_key(result)
        rating = ratings.get(key, "")

        if key not in ratings:
            missing_ratings.append(key)
        if rating:
            rating_counts[rating] += 1
            if not isinstance(answer, dict) or not str(answer.get("root_cause") or "").strip():
                inconsistent_ratings.append(key)
        else:
            rating_counts["unrated"] += 1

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
    accuracy = correct_classes / total if total else 0
    top1 = top1_hits / total if total else 0
    top3 = top3_hits / total if total else 0
    macro_f1 = calculate_macro_f1(selected, ground_truths) if selected else 0


    print("Variante:", variant, "| Wiederholung:", repeat if repeat is not None else "Gesamt")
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

    print("Ursachenbewertung:")
    for rating in RATING_VALUES:
        print(f"  {rating}: {rating_counts[rating]}")
    print(f"  Ohne Rating: {rating_counts['unrated']}")
    
    rated = sum(rating_counts[r] for r in RATING_VALUES)
    print(f"  Bewertete Ursachen: {rated}/{total}")
    print(
        "Halluzinationsindikator-Quote (alle Durchläufe): "
        f"{hallucination_cases / total if total else 0:.3f} "
        f"({hallucination_cases}/{total})"
    )
    if missing_ratings:
        print(f"WARNUNG: {len(missing_ratings)} Durchläufe fehlen vollständig in der Rating-CSV:")
        for key in missing_ratings:
            print("  ", "/".join(key))
    if inconsistent_ratings:
        print(f"WARNUNG: {len(inconsistent_ratings)} Ratings ohne auswertbaren Ursachen-Text:")
        for key in inconsistent_ratings:
            print("  ", "/".join(key))
    print()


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


def evaluate_error_classes(results, ground_truths, project_files, ratings):
    print("\n ERGEBNISSE NACH FEHLERKLASSEN \n")

    for error_class in CLASSES:
        print("Fehlerklasse:", error_class)

        for variant in VARIANTS:
            selected = [
                r for r in results
                if r["variant"] == variant
                and r.get("status") == "completed"
                and isinstance(r.get("parsed_answer"), dict)
                and ground_truths[r["case_id"]]["error_class"] == error_class
            ]

            total = len(selected)
            correct_classes = 0
            top1_hits = 0
            top3_hits = 0
            rating_counts = Counter()

            for result in selected:
                case_id = result["case_id"]
                answer = result["parsed_answer"]
                ground_truth = ground_truths[case_id]

                if answer.get("error_class") == error_class:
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

                rating = ratings.get(result_key(result), "")
                rating_counts[rating or "unrated"] += 1

            accuracy = correct_classes / total if total else 0
            top1 = top1_hits / total if total else 0
            top3 = top3_hits / total if total else 0

            print(
                f"  {variant}: "
                f"Accuracy={accuracy:.3f} ({correct_classes}/{total}), "
                f"Top-1={top1:.3f}, "
                f"Top-3={top3:.3f}, "
                f"correct={rating_counts['correct']}, "
                f"partial={rating_counts['partial']}, "
                f"incorrect={rating_counts['incorrect']}, "
                f"unrated={rating_counts['unrated']}"
            )



def main():
    results = load_results()
    print(f"Insgesamt geladene Ergebnisse: {len(results)}")

    if not results:
        return

    ratings = load_ratings()
    result_keys = [result_key(result) for result in results]
    duplicate_result_keys = [key for key, count in Counter(result_keys).items() if count > 1]
    
    if duplicate_result_keys:
        raise ValueError(f"Doppelte Ergebnis-Schlüssel: {duplicate_result_keys}")
    extra_rating_keys = set(ratings) - set(result_keys)
    
    if extra_rating_keys:
        print(f"WARNUNG: {len(extra_rating_keys)} CSV-Zeilen ohne Ergebnisdatei")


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
                project_files,
                ratings
            )
    
            for repeat in range(1, 6):
                evaluate_variant(
                    results,
                    variant,
                    ground_truths,
                    project_files,
                    ratings,
                    repeat=repeat
                )
                
    evaluate_error_classes(
        results,
        ground_truths,
        project_files,
        ratings
    )

if __name__ == "__main__":
    main()
