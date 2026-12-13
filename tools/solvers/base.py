"""Base solver adapter & job contracts for REALIS async CAE orchestration."""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any, Callable, Dict, List, Literal, Optional

JobState = Literal["queued", "running", "completed", "failed", "cancelled", "unavailable"]


@dataclass
class SolverCapability:
    name: str
    domain: str  # "cad" | "mesh" | "multibody" | "fem"
    available: bool
    version: Optional[str] = None
    binary_path: Optional[str] = None
    install_hint: str = ""
    description: str = ""

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass
class SolverResult:
    ok: bool
    domain: str
    solver_name: str
    solver_version: str
    result_hash: str
    dependency_hashes: Dict[str, str]
    payload: Dict[str, Any] = field(default_factory=dict)
    warnings: List[str] = field(default_factory=list)
    assumptions: List[str] = field(default_factory=list)
    limitations: List[str] = field(default_factory=list)
    cache_hit: bool = False

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass
class SolverJob:
    job_id: str
    domain: str
    solver_name: str
    dependency_hashes: Dict[str, str]
    result_hash: str
    config: Dict[str, Any]
    work_dir: str
    timeout_s: float = 120.0
    state: JobState = "queued"
    progress: float = 0.0
    logs: List[str] = field(default_factory=list)
    error: Optional[str] = None
    created_at: str = ""
    updated_at: str = ""
    cache_hit: bool = False

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


class SolverAdapter(ABC):
    """Abstract base for pluggable REALIS engineering solver workers."""

    name: str = "base"
    domain: str = "fem"

    @abstractmethod
    def capability(self) -> SolverCapability:
        """Report solver availability, binary/module version, and install hints."""

    @abstractmethod
    def run(
        self,
        config: Dict[str, Any],
        work_dir: Path,
        *,
        dependency_hashes: Dict[str, str],
        result_hash: str,
        cancel_check: Callable[[], bool],
        progress_cb: Callable[[float, str], None],
        timeout_s: float,
    ) -> SolverResult:
        """Execute solver inside isolated work_dir (never inline in HTTP request threads)."""
