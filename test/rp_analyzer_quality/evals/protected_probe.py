"""Public-only check of the P isolation mechanism. Never inspect evaluator custody."""

from pathlib import Path
from tempfile import TemporaryDirectory

from .offline import prepare_candidate
from .protected import probe_isolation


def main() -> None:
    with TemporaryDirectory() as install, TemporaryDirectory() as public_files:
        python, wheel = prepare_candidate(Path(install).resolve())
        marker = Path(public_files) / "public-read-probe"
        marker.write_text("public synthetic marker")
        probe_isolation(python, marker)
    print(f"PUBLIC_PROBE_OK wheel={wheel} protected_trials=0")


if __name__ == "__main__":
    main()
