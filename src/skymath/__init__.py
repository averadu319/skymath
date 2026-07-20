"""skymath — open-source astrology computation microservice."""

from importlib.metadata import PackageNotFoundError, version

try:
    __version__ = version("skymath")
except PackageNotFoundError:  # pragma: no cover - during local dev without install
    __version__ = "0.0.0"
