"""Typed response models for the application API."""

from typing import Literal

from pydantic import BaseModel


class HealthResponse(BaseModel):
    """Application process health response."""

    status: Literal["ok"]
    application: str
    version: str


class DependencyChecks(BaseModel):
    """Availability of required application dependencies."""

    database: bool
    knowledge_store: bool
    ollama: bool
    model: bool


class ReadinessResponse(BaseModel):
    """Application dependency readiness response."""

    status: Literal["ready", "not_ready"]
    checks: DependencyChecks
