from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parent.parent

SUITES = [
    ("Ingestion", ROOT / "tests" / "ingestion"),
    ("BLIC UI", ROOT / "tests" / "ui" / "blic"),
]

print("\n====================================")
print("       BLIC REGRESSION SUITE")
print("====================================")

failed = False

for name, test_dir in SUITES:
    print(f"\n--- {name} Tests ---", flush=True)

    result = subprocess.run(
        [
            sys.executable,
            "-m",
            "unittest",
            "discover",
            "-s",
            str(test_dir),
            "-p",
            "test_*.py",
            "-v",
        ],
        cwd=ROOT,
    )

    if result.returncode != 0:
        failed = True

print("\n====================================")
if failed:
    print("BLIC REGRESSION SUITE: FAILED")
    sys.exit(1)

print("BLIC REGRESSION SUITE: PASSED")
print("====================================")
