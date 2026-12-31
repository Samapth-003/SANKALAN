"""The start of the installed package india_sentiment. See pyproject.toml."""
from .india import rule
from .reader import read

__all__ = ["read", "rule"]
