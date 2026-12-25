import json
import shutil
import subprocess
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
CASES = REPO / "scripts" / "cases"
RESULTS = REPO / "benchmark_daten" / "fehlerfaelle"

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

    
    output = RESULTS / case_id
    output.mkdir(parents=True, exist_ok=True)


    diff = git("diff", "--binary")
    (output / "change.diff").write_text(
        diff, encoding="utf-8"
    )

    print("Maven-Build startet ...")

    command = [
        "docker", "run", "--rm",
        "-v", f"{REPO}:/workspace",
        "-w", "/workspace/bogenliga",
        "maven:3.9-eclipse-temurin-17",
        "mvn", "-B", "test"
    ]

    with (output / "build.log").open("w", encoding="utf-8") as log:
        result = subprocess.run(
            command,
            cwd=REPO,
            stdout=log,
            stderr=subprocess.STDOUT
        )

        reports_output = output / "surefire-reports"

    for report_dir in (REPO / "bogenliga").rglob("surefire-reports"):
        if report_dir.parent.name != "target":
            continue

        module = report_dir.parent.parent.name

        for report in report_dir.iterdir():
            if report.is_file() and report.suffix in (".xml", ".txt"):
                destination = reports_output / module / report.name
                destination.parent.mkdir(parents=True, exist_ok=True)

                try:
                    shutil.copy2(report, destination)
                except OSError:
                    print("Quelldatei:", report)
                    print("Zieldatei:", destination)
                    print("Quellpfad-Länge:", len(str(report.resolve())))
                    print("Zielpfad-Länge:", len(str(destination.resolve())))
                    raise


    metadata = {
        "case_id": case_id,
        "branch": branch,
        "build_exit_code": result.returncode,
        "build_success": result.returncode == 0
    }

    (output / "metadata.json").write_text(
        json.dumps(metadata, indent=2),
        encoding="utf-8"
    )

    print(f"Build-Exit-Code: {result.returncode}")
    print(f"Ergebnisse gespeichert: {output}")


def collect_reports(case_id):
    branch = f"benchmark/{case_id}"

    if git("branch", "--show-current") != "develop":
        raise RuntimeError("Bitte zuerst auf develop wechseln!")

    if git("status", "--porcelain"):
        raise RuntimeError("Bitte zuerst alle Änderungen committen!")

    if not git("branch", "--list", branch):
        raise RuntimeError(f"Branch {branch} nicht gefunden!")

    git("switch", branch)

    try:
        output = RESULTS / case_id
        reports_output = output / "surefire-reports"

        for folder in (REPO / "bogenliga").rglob("surefire-reports"):
            if folder.parent.name == "target":
                shutil.rmtree(folder)

        if reports_output.exists():
            raise RuntimeError(
                f"Surefire-Reports für {case_id} sind bereits gespeichert!"
            )

        command = [
            "docker", "run", "--rm",
            "-v", f"{REPO}:/workspace",
            "-w", "/workspace/bogenliga",
            "maven:3.9-eclipse-temurin-17",
            "mvn", "-B", "test"
        ]

        print(f"Build für {case_id} startet ...")

        result = subprocess.run(
            command,
            cwd=REPO
        )

        metadata = json.loads(
            (output / "metadata.json").read_text(encoding="utf-8")
        )

        print("Ursprünglicher Build erfolgreich:",
            metadata["build_success"])
        print("Neuer Exit-Code:", result.returncode)

        if (result.returncode == 0) != metadata["build_success"]:
            raise RuntimeError(
                f"Abweichender Build-Status bei {case_id}"
            )

        count = 0

        for folder in (REPO / "bogenliga").rglob("surefire-reports"):
            if folder.parent.name != "target":
                continue

            module = folder.parent.parent.name

            for report in folder.iterdir():
                if report.is_file() and report.suffix in (".xml", ".txt"):
                    destination = reports_output / module / report.name
                    destination.parent.mkdir(parents=True, exist_ok=True)
                    try:
                        shutil.copyfile(
                            "\\\\?\\" + str(report.resolve()),
                            "\\\\?\\" + str(destination.resolve())
                        )
                    except OSError as error:
                        print("Kopierfehler:", error, flush=True)
                        print("Quelldatei:", report, flush=True)
                        print("Zieldatei:", destination, flush=True)
                        print("Quellpfad-Länge:", len(str(report)), flush=True)
                        print("Zielpfad-Länge:", len(str(destination)), flush=True)
                        raise

                    count += 1

        if count:
            relative = reports_output.relative_to(REPO)
            git("-c", "core.longpaths=true", "add", "-f", "--", relative.as_posix())

            changed = subprocess.run(
                ["git", "diff", "--cached", "--quiet"],
                cwd=REPO
            ).returncode

            if changed == 1:
                git("commit", "-m", f"Add Surefire reports for {case_id}")

        print(f"{case_id}: {count} Surefire-Dateien gespeichert")

    finally:
        git("switch", "develop")

if __name__ == "__main__":
    try:
        if len(sys.argv) == 3 and sys.argv[2] == "--reports-only":
            collect_reports(sys.argv[1])
        elif len(sys.argv) == 2:
            create_branch(sys.argv[1])
        else:
            print("Verwendung:")
            print("python scripts/run.py <fehlerfall-id>")
            print("python scripts/run.py <fehlerfall-id> --reports-only")
            sys.exit(1)

    except (RuntimeError, subprocess.CalledProcessError) as error:
        print(f"Fehler: {error}")
        sys.exit(1)
