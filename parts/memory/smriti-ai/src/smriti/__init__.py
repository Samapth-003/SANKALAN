"""SMRITI: persistent memory for AI agents and applications, in one file."""

from .embed import Embedder, OnnxEmbedder, OnnxReranker, Reranker
from .engine import Smriti, Space
from .errors import ModelMissing, NewerDatabase, NotFound, SensitiveContent, SmritiError
from .models import SCHEMA_VERSION, Category, Entity, Fact, NewMemory, RelationKind, Source, Step, Verification

__version__ = "0.2.0"
__all__ = [
    "SCHEMA_VERSION",
    "Category",
    "Embedder",
    "Entity",
    "Fact",
    "ModelMissing",
    "NewMemory",
    "NewerDatabase",
    "NotFound",
    "OnnxEmbedder",
    "OnnxReranker",
    "RelationKind",
    "Reranker",
    "SensitiveContent",
    "Smriti",
    "SmritiError",
    "Source",
    "Space",
    "Step",
    "Verification",
]
