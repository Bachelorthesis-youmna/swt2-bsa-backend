
import json
import subprocess
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
CASES = REPO / "scripts" / "cases"


def inject(case_id):
    branch = subprocess.check_output(
        ["git", "branch", "--show-current"],
        cwd=REPO,
        text=True
    ).strip()

    if branch != f"benchmark/{case_id}":
        raise RuntimeError("Falscher Git-Branch!")

    case_file = CASES / f"{case_id}.json"
    case = json.loads(case_file.read_text(encoding="utf-8"))

    if case["case_id"] != case_id:
        raise RuntimeError("Falsche Fehlerfall-ID!")


    changes = []

    for change in case["changes"]:
        file = (REPO / change["file"]).resolve()

        if not file.is_relative_to(REPO.resolve()):
            raise RuntimeError("Datei liegt ausserhalb des Projekts!")

        text = file.read_bytes().decode("utf-8")

        if text.count(change["old"]) != 1:
            raise RuntimeError(f"Originaltext nicht gefunden: {file.name}")

        changes.append((
            file,
            text.replace(change["old"], change["new"], 1)
        ))


    for file, new_text in changes:
        file.write_bytes(new_text.encode("utf-8"))
        print(f"Geaendert: {file.name}")

    print(f"Fehlerfall {case_id} erzeugt.")


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit("Verwendung: py scripts/inject.py <fehlerfall_id>")

    inject(sys.argv[1])
