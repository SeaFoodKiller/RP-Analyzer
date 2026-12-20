"""Public recovery trials for an explicitly configured disposable local database."""

from pathlib import Path

from .admission import KEYS, cold_rebuild


def run_trial(key: str, *, directory: Path, observer: str = "off") -> dict:
    """Run an extra observation control without changing the 45 assigned trials."""
    if key not in KEYS or observer not in {"off", "local", "failed"}:
        raise ValueError("Unknown public trial or observer")
    from .scenarios import evaluate

    directory.mkdir(parents=True, exist_ok=True, mode=0o700)
    return evaluate(key, directory, cold_rebuild(directory), observer)
