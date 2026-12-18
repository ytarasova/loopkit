"""Shared result types for A2A daemon backends."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class BackendResult:
    """Result returned by a backend execution."""

    output: str
    input_tokens: int = 0
    output_tokens: int = 0
