"""DRISHTI: structured, evidence-backed extraction from web pages and feeds."""

__version__ = "0.2.1"

from .config import Settings
from .engine import Drishti, extract
from .errors import DrishtiError, FailureCategory
from .models import ExtractionResult, Status
from .task import TaskSpec, interpret

__all__ = [
    "Drishti",
    "DrishtiError",
    "ExtractionResult",
    "FailureCategory",
    "Settings",
    "Status",
    "TaskSpec",
    "extract",
    "interpret",
]
