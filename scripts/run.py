import subprocess
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
CASES = REPO / "scripts" / "cases"

def git(*args):
    result = subprocess.run(
        ["git", *args],
        cwd=REPO,
        text=True,
        capture_output=True,
        check=True,
    )
    return result.stdout.strip()


def create_branch(case_id):
    branch = f"benchmark/{case_id}"

    if not case_id:
        raise RuntimeError("Fehlerfall-ID fehlt!")

    if not (CASES / f"{case_id}.json").is_file():
        raise RuntimeError("Fehlerfall-JSON nicht gefunden!")

    if git("branch", "--show-current") != "develop":
        raise RuntimeError("Bitte zuerst auf develop wechseln!")

    if git("status", "--porcelain"):
        raise RuntimeError("Bitte zuerst alle Aenderungen speichern!")

    if git("branch", "--list", branch):
        raise RuntimeError(f"Branch {branch} existiert bereits!")

    git("switch", "-c", branch)
    print(f"Branch erstellt: {branch}")

    subprocess.run(
        [sys.executable, str(REPO / "scripts" / "inject.py"), case_id],
        cwd=REPO,
        check=True
    )

    print(f"Fehlerfall {case_id} wurde eingebaut.")


if __name__ == "__main__":
    if len(sys.argv) != 2:
        print("Verwendung: python scripts/run.py <fehlerfall-id>")
        sys.exit(1)

    try:
        create_branch(sys.argv[1])
    except (RuntimeError, subprocess.CalledProcessError) as error:
        print(f"Fehler: {error}")
        sys.exit(1)
