
import json
from collections import Counter
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
RESULTS = REPO / "benchmark_daten" / "llm_ergebnisse"


def load_results():
    results = []

    for path in sorted(RESULTS.glob("*/results/*_run*.json")):
        with path.open(encoding="utf-8") as file:
            results.append(json.load(file))

    return results


def evaluate_variant(results, variant):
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

    prompt_tokens = sum(
        r.get("usage", {}).get("prompt_tokens", 0)
        for r in selected
    )
    completion_tokens = sum(
        r.get("usage", {}).get("completion_tokens", 0)
        for r in selected
    )

    print("\nVariante:", variant)
    print(f"Ergebnisse: {len(selected)}")
    print(f"Abgeschlossen: {statuses['completed']}")
    print(f"API-Fehler: {statuses['api_error']}")
    print(f"Formal gültig: {valid}")
    print(f"Formal ungültig: {len(selected) - valid}")
    print(f"Prompt-Tokens gesamt: {prompt_tokens}")
    print(f"Completion-Tokens gesamt: {completion_tokens}")
    print(f"Tokens gesamt: {prompt_tokens + completion_tokens}")

    print("Validierungsprobleme:")
    for issue, count in issues.items():
        print(f"  {issue}: {count}")


def main():
    results = load_results()
    print(f"Insgesamt geladene Ergebnisse: {len(results)}")

    for variant in ("v0", "v1", "v2"):
        evaluate_variant(results, variant)


if __name__ == "__main__":
    main()
