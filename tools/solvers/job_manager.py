"""Local SQLite Asynchronous Job Queue, Isolated Worker Pool & SHA-256 Artifact Cache.

Executes CAD, Gmsh meshing, and CalculiX FEM jobs off FastAPI HTTP threads in
isolated per-job working directories (`data/jobs/<job_id>/`) with timeout,
cancellation, progress/log tracking, and dependency-graph SHA-256 artifact reuse.
"""

from __future__ import annotations

from concurrent.futures import Future, ThreadPoolExecutor
from contextlib import closing
from datetime import datetime, timezone
import json
from pathlib import Path
import sqlite3
import threading
import time
from typing import Any, Dict, List, Optional
import uuid

from tools.ir.versioning import DOMAIN_DEPENDENCIES, compute_result_hash, sha256_hex

from .base import JobState, SolverAdapter, SolverCapability, SolverJob, SolverResult

REPO_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_JOBS_DIR = REPO_ROOT / "data" / "jobs"


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


class JobManager:
    """Thread-safe local SQLite job queue + SHA-256 provenance artifact registry."""

    def __init__(
        self,
        jobs_dir: Optional[Path] = None,
        max_workers: int = 2,
    ) -> None:
        self.jobs_dir = Path(jobs_dir) if jobs_dir else DEFAULT_JOBS_DIR
        self.jobs_dir.mkdir(parents=True, exist_ok=True)
        self.db_path = self.jobs_dir / "realis_jobs.db"
        self._lock = threading.RLock()
        self._adapters: Dict[str, SolverAdapter] = {}
        self._cancel_events: Dict[str, threading.Event] = {}
        self._futures: Dict[str, Future] = {}
        self._executor = ThreadPoolExecutor(max_workers=max(1, max_workers), thread_name_prefix="realis-worker")
        self._init_db()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(str(self.db_path), timeout=30.0, check_same_thread=False)
        conn.row_factory = sqlite3.Row
        return conn

    def _init_db(self) -> None:
        with self._lock, closing(self._connect()) as conn:
            conn.execute("PRAGMA journal_mode=WAL;")
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS jobs (
                    job_id TEXT PRIMARY KEY,
                    domain TEXT NOT NULL,
                    solver_name TEXT NOT NULL,
                    dependency_hashes_json TEXT NOT NULL,
                    result_hash TEXT NOT NULL,
                    config_json TEXT NOT NULL,
                    work_dir TEXT NOT NULL,
                    timeout_s REAL NOT NULL,
                    state TEXT NOT NULL,
                    progress REAL NOT NULL,
                    logs_json TEXT NOT NULL,
                    error TEXT,
                    cache_hit INTEGER NOT NULL DEFAULT 0,
                    result_json TEXT,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                )
                """
            )
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS artifacts (
                    cache_key TEXT PRIMARY KEY,
                    domain TEXT NOT NULL,
                    solver_name TEXT NOT NULL,
                    result_hash TEXT NOT NULL,
                    dependency_hashes_json TEXT NOT NULL,
                    result_json TEXT NOT NULL,
                    created_at TEXT NOT NULL
                )
                """
            )
            conn.commit()

    def register_adapter(self, adapter: SolverAdapter) -> None:
        with self._lock:
            self._adapters[adapter.name] = adapter

    def list_capabilities(self) -> List[Dict[str, Any]]:
        with self._lock:
            adapters = list(self._adapters.values())
        return [a.capability().to_dict() for a in adapters]

    def _compute_cache_key(
        self,
        domain: str,
        solver_name: str,
        dependency_hashes: Dict[str, str],
        config: Optional[Dict[str, Any]] = None,
    ) -> tuple[str, str]:
        if domain in DOMAIN_DEPENDENCIES and all(k in dependency_hashes for k in DOMAIN_DEPENDENCIES[domain]):
            result_hash = compute_result_hash(domain, dependency_hashes)
        else:
            payload = {"dependency_hashes": dependency_hashes, "config": config or {}}
            result_hash = sha256_hex(f"result:{domain}:{json.dumps(payload, sort_keys=True, default=str)}")
        config_hash = sha256_hex(json.dumps(config or {}, sort_keys=True, default=str))
        cache_key = sha256_hex(f"{domain}:{solver_name}:{result_hash}:{config_hash}")
        return result_hash, cache_key

    def submit(
        self,
        *,
        domain: str,
        solver_name: str,
        config: Dict[str, Any],
        dependency_hashes: Optional[Dict[str, str]] = None,
        timeout_s: float = 120.0,
        use_cache: bool = True,
    ) -> SolverJob:
        dep_hashes = dict(dependency_hashes or {})
        result_hash, cache_key = self._compute_cache_key(domain, solver_name, dep_hashes, config)
        job_id = f"job_{uuid.uuid4().hex[:12]}"
        work_dir = self.jobs_dir / job_id
        work_dir.mkdir(parents=True, exist_ok=True)
        now = _utc_now()

        with self._lock:
            adapter = self._adapters.get(solver_name)

        if adapter is None:
            job = SolverJob(
                job_id=job_id,
                domain=domain,
                solver_name=solver_name,
                dependency_hashes=dep_hashes,
                result_hash=result_hash,
                config=config,
                work_dir=str(work_dir),
                timeout_s=timeout_s,
                state="unavailable",
                progress=0.0,
                logs=[f"Solver '{solver_name}' is not registered."],
                error=f"Solver '{solver_name}' is unavailable.",
                created_at=now,
                updated_at=now,
            )
            self._insert_job(job, None)
            return job

        cap = adapter.capability()
        if not cap.available:
            hint = f" Install hint: {cap.install_hint}" if cap.install_hint else ""
            job = SolverJob(
                job_id=job_id,
                domain=domain,
                solver_name=solver_name,
                dependency_hashes=dep_hashes,
                result_hash=result_hash,
                config=config,
                work_dir=str(work_dir),
                timeout_s=timeout_s,
                state="unavailable",
                progress=0.0,
                logs=[f"Solver '{solver_name}' binary/package unavailable.{hint}"],
                error=f"Solver '{solver_name}' unavailable.{hint}",
                created_at=now,
                updated_at=now,
            )
            self._insert_job(job, None)
            return job

        # Check SHA-256 dependency-graph artifact cache before scheduling worker
        if use_cache:
            cached = self._lookup_artifact(cache_key)
            if cached is not None:
                cached["cache_hit"] = True
                job = SolverJob(
                    job_id=job_id,
                    domain=domain,
                    solver_name=solver_name,
                    dependency_hashes=dep_hashes,
                    result_hash=result_hash,
                    config=config,
                    work_dir=str(work_dir),
                    timeout_s=timeout_s,
                    state="completed",
                    progress=1.0,
                    logs=[f"Reused cached {domain} artifact for result_hash={result_hash[:12]}."],
                    error=None,
                    created_at=now,
                    updated_at=now,
                    cache_hit=True,
                )
                self._insert_job(job, cached)
                return job

        job = SolverJob(
            job_id=job_id,
            domain=domain,
            solver_name=solver_name,
            dependency_hashes=dep_hashes,
            result_hash=result_hash,
            config=config,
            work_dir=str(work_dir),
            timeout_s=timeout_s,
            state="queued",
            progress=0.0,
            logs=[f"Queued {domain} job on solver '{solver_name}'."],
            created_at=now,
            updated_at=now,
        )
        self._insert_job(job, None)

        cancel_evt = threading.Event()
        with self._lock:
            self._cancel_events[job_id] = cancel_evt
            fut = self._executor.submit(
                self._execute_job,
                job_id,
                adapter,
                domain,
                dep_hashes,
                result_hash,
                cache_key,
                config,
                work_dir,
                timeout_s,
                cancel_evt,
            )
            self._futures[job_id] = fut

        return job

    def _execute_job(
        self,
        job_id: str,
        adapter: SolverAdapter,
        domain: str,
        dep_hashes: Dict[str, str],
        result_hash: str,
        cache_key: str,
        config: Dict[str, Any],
        work_dir: Path,
        timeout_s: float,
        cancel_evt: threading.Event,
    ) -> None:
        if cancel_evt.is_set():
            self._update_job(job_id, state="cancelled", log="Cancelled before execution.")
            return

        start = time.monotonic()
        self._update_job(job_id, state="running", progress=0.05, log=f"Started in {work_dir}.")

        def progress_cb(pct: float, message: str) -> None:
            self._update_job(job_id, progress=max(0.0, min(1.0, float(pct))), log=message)

        def is_cancelled_or_timed_out() -> bool:
            if cancel_evt.is_set():
                return True
            if timeout_s > 0 and (time.monotonic() - start) > timeout_s:
                return True
            return False

        try:
            result = adapter.run(
                config,
                work_dir,
                dependency_hashes=dep_hashes,
                result_hash=result_hash,
                cancel_check=is_cancelled_or_timed_out,
                progress_cb=progress_cb,
                timeout_s=timeout_s,
            )
            elapsed = time.monotonic() - start
            if cancel_evt.is_set():
                self._update_job(job_id, state="cancelled", log="Job cancelled during execution.")
                return
            if timeout_s > 0 and elapsed > timeout_s:
                self._update_job(
                    job_id,
                    state="failed",
                    error=f"Job exceeded timeout of {timeout_s:.1f}s (elapsed {elapsed:.2f}s).",
                    log="Timed out.",
                )
                return

            res_dict = result.to_dict()
            with self._lock:
                if cancel_evt.is_set():
                    self._update_job(job_id, state="cancelled", log="Job cancelled before completion commit.")
                    return
                if result.ok:
                    self._store_artifact(cache_key, domain, adapter.name, result_hash, dep_hashes, res_dict)
                    self._update_job(
                        job_id,
                        state="completed",
                        progress=1.0,
                        result=res_dict,
                        log=f"Completed in {elapsed:.3f}s.",
                    )
                else:
                    self._update_job(
                        job_id,
                        state="failed",
                        progress=1.0,
                        result=res_dict,
                        error="; ".join(result.warnings) or "Solver reported failure.",
                        log="Solver finished with errors.",
                    )
        except Exception as exc:
            if cancel_evt.is_set():
                self._update_job(job_id, state="cancelled", log=f"Cancelled ({exc}).")
            else:
                self._update_job(job_id, state="failed", error=str(exc), log=f"Exception: {exc}")
        finally:
            with self._lock:
                self._cancel_events.pop(job_id, None)
                self._futures.pop(job_id, None)

    def _insert_job(self, job: SolverJob, result_dict: Optional[Dict[str, Any]]) -> None:
        with self._lock, closing(self._connect()) as conn:
            conn.execute(
                """
                INSERT INTO jobs (
                    job_id, domain, solver_name, dependency_hashes_json, result_hash,
                    config_json, work_dir, timeout_s, state, progress, logs_json,
                    error, cache_hit, result_json, created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    job.job_id,
                    job.domain,
                    job.solver_name,
                    json.dumps(job.dependency_hashes, sort_keys=True),
                    job.result_hash,
                    json.dumps(job.config, sort_keys=True),
                    job.work_dir,
                    job.timeout_s,
                    job.state,
                    job.progress,
                    json.dumps(job.logs),
                    job.error,
                    1 if job.cache_hit else 0,
                    json.dumps(result_dict) if result_dict is not None else None,
                    job.created_at,
                    job.updated_at,
                ),
            )
            conn.commit()

    def _update_job(
        self,
        job_id: str,
        *,
        state: Optional[JobState] = None,
        progress: Optional[float] = None,
        log: Optional[str] = None,
        error: Optional[str] = None,
        result: Optional[Dict[str, Any]] = None,
    ) -> None:
        with self._lock, closing(self._connect()) as conn:
            row = conn.execute("SELECT state, progress, logs_json, error, result_json FROM jobs WHERE job_id = ?", (job_id,)).fetchone()
            if row is None:
                return
            logs = json.loads(row["logs_json"])
            if log:
                logs.append(log)
            conn.execute(
                """
                UPDATE jobs
                SET state = ?, progress = ?, logs_json = ?, error = ?, result_json = ?, updated_at = ?
                WHERE job_id = ?
                """,
                (
                    state if state is not None else row["state"],
                    progress if progress is not None else row["progress"],
                    json.dumps(logs),
                    error if error is not None else row["error"],
                    json.dumps(result) if result is not None else row["result_json"],
                    _utc_now(),
                    job_id,
                ),
            )
            conn.commit()

    def _lookup_artifact(self, cache_key: str) -> Optional[Dict[str, Any]]:
        with self._lock, closing(self._connect()) as conn:
            row = conn.execute("SELECT result_json FROM artifacts WHERE cache_key = ?", (cache_key,)).fetchone()
            if row is None:
                return None
            return json.loads(row["result_json"])

    def _store_artifact(
        self,
        cache_key: str,
        domain: str,
        solver_name: str,
        result_hash: str,
        dep_hashes: Dict[str, str],
        result_dict: Dict[str, Any],
    ) -> None:
        with self._lock, closing(self._connect()) as conn:
            conn.execute(
                """
                INSERT OR REPLACE INTO artifacts (
                    cache_key, domain, solver_name, result_hash, dependency_hashes_json, result_json, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    cache_key,
                    domain,
                    solver_name,
                    result_hash,
                    json.dumps(dep_hashes, sort_keys=True),
                    json.dumps(result_dict),
                    _utc_now(),
                ),
            )
            conn.commit()

    def status(self, job_id: str) -> Optional[SolverJob]:
        with self._lock, closing(self._connect()) as conn:
            row = conn.execute("SELECT * FROM jobs WHERE job_id = ?", (job_id,)).fetchone()
            if row is None:
                return None
            return SolverJob(
                job_id=row["job_id"],
                domain=row["domain"],
                solver_name=row["solver_name"],
                dependency_hashes=json.loads(row["dependency_hashes_json"]),
                result_hash=row["result_hash"],
                config=json.loads(row["config_json"]),
                work_dir=row["work_dir"],
                timeout_s=float(row["timeout_s"]),
                state=row["state"],
                progress=float(row["progress"]),
                logs=json.loads(row["logs_json"]),
                error=row["error"],
                created_at=row["created_at"],
                updated_at=row["updated_at"],
                cache_hit=bool(row["cache_hit"]),
            )

    def get_result(self, job_id: str) -> Optional[Dict[str, Any]]:
        with self._lock, closing(self._connect()) as conn:
            row = conn.execute("SELECT result_json FROM jobs WHERE job_id = ?", (job_id,)).fetchone()
            if row is None or row["result_json"] is None:
                return None
            return json.loads(row["result_json"])

    def cancel(self, job_id: str) -> bool:
        with self._lock:
            evt = self._cancel_events.get(job_id)
            if evt is not None:
                evt.set()
                self._update_job(job_id, state="cancelled", log="Cancellation requested by caller.")
                return True
        return False

    def wait(self, job_id: str, timeout: float = 30.0) -> Optional[SolverJob]:
        with self._lock:
            fut = self._futures.get(job_id)
        if fut is not None:
            fut.result(timeout=timeout)
        return self.status(job_id)

    def shutdown(self) -> None:
        self._executor.shutdown(wait=True)


_DEFAULT_MANAGER: Optional[JobManager] = None
_DEFAULT_LOCK = threading.Lock()


def get_default_job_manager() -> JobManager:
    global _DEFAULT_MANAGER
    with _DEFAULT_LOCK:
        if _DEFAULT_MANAGER is None:
            _DEFAULT_MANAGER = JobManager()
            try:
                from .gmsh_adapter import GmshSolverAdapter
                _DEFAULT_MANAGER.register_adapter(GmshSolverAdapter())
            except Exception:
                pass
            try:
                from .calculix_adapter import CalculiXSolverAdapter
                _DEFAULT_MANAGER.register_adapter(CalculiXSolverAdapter())
            except Exception:
                pass
            try:
                from .fem_pipeline import ConnectingRodFemPipelineAdapter
                _DEFAULT_MANAGER.register_adapter(ConnectingRodFemPipelineAdapter())
            except Exception:
                pass
        return _DEFAULT_MANAGER
