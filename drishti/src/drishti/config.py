"""Limits and identity. Every limit has a default, so no run is unbounded."""

import os
from collections.abc import Mapping
from typing import Literal, Self

from pydantic import BaseModel, ConfigDict, Field

from . import __version__


class Settings(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    user_agent: str = f"Mozilla/5.0 (compatible; DrishtiBot/{__version__})"
    robots_agent: str = "DrishtiBot"
    respect_robots: bool = True
    allow_private_network: bool = Field(
        default=False,
        description="Only for tests and trusted local sites; turns off the private-address check.",
    )
    allowed_ports: frozenset[int] = frozenset({80, 443, 8080, 8443})

    request_timeout: float = Field(default=15.0, gt=0, description="Seconds for one whole download.")
    max_bytes: int = Field(default=5_000_000, gt=0, description="Largest decoded body, per download.")
    max_redirects: int = Field(default=5, ge=0)
    max_retries: int = Field(default=2, ge=0, le=10)
    backoff_base: float = Field(default=0.5, ge=0)
    backoff_cap: float = Field(default=10.0, ge=0)
    host_interval: float = Field(default=1.0, ge=0, description="Seconds between requests to one host.")

    task_seconds: float = Field(default=120.0, gt=0, description="Seconds for one whole task.")
    task_requests: int = Field(default=60, gt=0, description="Downloads for one task, robots.txt included.")
    max_records: int = Field(default=100, gt=0)

    browser: Literal["auto", "never", "always"] = Field(
        default="auto", description="auto: only when a page holds nothing without JavaScript."
    )
    browser_seconds: float = Field(default=25.0, gt=0, description="Seconds for JavaScript to build one page.")
    browser_requests: int = Field(default=80, gt=0, description="Files that one page may load in the browser.")
    browser_interval: float = Field(default=0.05, ge=0, description="Seconds between the files of one page.")
    pdf_pages: int = Field(default=100, gt=0, description="Pages read from one PDF.")

    @classmethod
    def from_env(cls, env: Mapping[str, str] | None = None) -> Self:
        """Read DRISHTI_<NAME> variables, such as DRISHTI_MAX_BYTES."""
        env = os.environ if env is None else env
        values: dict[str, object] = {}
        for name in cls.model_fields:
            raw = env.get(f"DRISHTI_{name.upper()}")
            if raw:
                values[name] = [p.strip() for p in raw.split(",")] if name == "allowed_ports" else raw
        return cls.model_validate(values)
