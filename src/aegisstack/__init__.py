"""
AegisStack - local-first security and engineering toolkit.

The package version is the single source of truth for the release number.
The build metadata in `pyproject.toml` reads it dynamically so the CLI, the
HTTP API, the container image label and the release workflow can never drift
apart.
"""

from pathlib import Path

__version__ = "2.0.0"

#: Directory of the installed package.
PACKAGE_ROOT = Path(__file__).resolve().parent

#: Repository root when running from a source checkout, otherwise ``None``.
#:
#: The check looks for the two files that only exist in a checkout, so an
#: installed wheel resolves this to ``None`` instead of pointing at a
#: directory inside ``site-packages``.
_REPO_ROOT_CANDIDATE = PACKAGE_ROOT.parent.parent

IS_SOURCE_CHECKOUT = (_REPO_ROOT_CANDIDATE / "pyproject.toml").is_file() and (
    _REPO_ROOT_CANDIDATE / "main.py"
).is_file()

REPO_ROOT: Path | None = _REPO_ROOT_CANDIDATE if IS_SOURCE_CHECKOUT else None

__all__ = ["__version__", "PACKAGE_ROOT", "REPO_ROOT", "IS_SOURCE_CHECKOUT"]
