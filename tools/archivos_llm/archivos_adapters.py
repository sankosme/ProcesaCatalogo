from __future__ import annotations

import base64
import csv
import ctypes
import io
import json
import os
import queue
import shutil
import subprocess
import threading
import time
from collections import deque
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

from archivos_llm.archivos_core import (
    ArchivosError,
    SOURCE_EVERYTHING,
    SOURCE_RIPGREP,
    SENSITIVE_RG_GLOBS,
    add_warning,
)


MAX_ERROR_CHARS = 2000


@dataclass
class CommandResult:
    args: List[str]
    returncode: int
    stdout: str
    stderr: str
    duration_ms: int


@dataclass
class SearchOutcome:
    results: List[Dict[str, Any]]
    total_count: Optional[int]
    duration_ms: int
    truncated: bool
    warnings: List[str]
    timed_out: bool = False


class LocalProcessRunner:
    def run(self, args: Sequence[str], *, timeout_seconds: float) -> CommandResult:
        command = [str(item) for item in args]
        started = time.perf_counter()
        creationflags = subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0
        try:
            completed = subprocess.run(
                command,
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                shell=False,
                timeout=timeout_seconds,
                creationflags=creationflags,
            )
        except subprocess.TimeoutExpired as exc:
            raise ArchivosError("timeout", str(exc)) from exc
        except OSError as exc:
            raise ArchivosError("process_start_failed", str(exc)) from exc
        duration_ms = round((time.perf_counter() - started) * 1000)
        return CommandResult(
            args=command,
            returncode=completed.returncode,
            stdout=completed.stdout,
            stderr=completed.stderr,
            duration_ms=duration_ms,
        )


def _existing_override(value: Optional[str]) -> Tuple[Optional[Path], Optional[str]]:
    if not value:
        return None, None
    candidate = Path(os.path.expandvars(os.path.expanduser(value))).resolve(strict=False)
    if candidate.is_file():
        return candidate, None
    return None, f"configured_executable_not_found:{candidate}"


def discover_es(override: Optional[str]) -> Tuple[Optional[Path], List[str]]:
    configured, warning = _existing_override(override)
    if override:
        return configured, [warning] if warning else []

    from_path = shutil.which("es.exe") or shutil.which("es")
    candidates = [
        Path(from_path) if from_path else None,
        Path(r"C:\Program Files\Everything\es.exe"),
        Path(r"C:\Program Files (x86)\Everything\es.exe"),
        Path.home() / "scoop" / "apps" / "everything" / "current" / "es.exe",
        Path(r"C:\ProgramData\chocolatey\bin\es.exe"),
    ]
    for candidate in candidates:
        if candidate and candidate.is_file():
            return candidate.resolve(), []
    return None, []


def discover_everything(override: Optional[str]) -> Tuple[Optional[Path], List[str]]:
    configured, warning = _existing_override(override)
    if override:
        return configured, [warning] if warning else []

    from_path = shutil.which("Everything.exe") or shutil.which("Everything")
    candidates = [
        Path(from_path) if from_path else None,
        Path(r"C:\Program Files\Everything\Everything.exe"),
        Path(r"C:\Program Files (x86)\Everything\Everything.exe"),
        Path.home() / "scoop" / "apps" / "everything" / "current" / "Everything.exe",
        Path(r"C:\ProgramData\chocolatey\bin\Everything.exe"),
    ]
    for candidate in candidates:
        if candidate and candidate.is_file():
            return candidate.resolve(), []
    return None, []


def discover_rg(override: Optional[str]) -> Tuple[Optional[Path], List[str]]:
    configured, warning = _existing_override(override)
    if override:
        return configured, [warning] if warning else []
    from_path = shutil.which("rg.exe") or shutil.which("rg")
    return (Path(from_path).resolve(), []) if from_path else (None, [])


def get_windows_file_version(path: Path) -> Optional[str]:
    if os.name != "nt":
        return None

    class VSFixedFileInfo(ctypes.Structure):
        _fields_ = [
            ("dwSignature", ctypes.c_uint32),
            ("dwStrucVersion", ctypes.c_uint32),
            ("dwFileVersionMS", ctypes.c_uint32),
            ("dwFileVersionLS", ctypes.c_uint32),
            ("dwProductVersionMS", ctypes.c_uint32),
            ("dwProductVersionLS", ctypes.c_uint32),
            ("dwFileFlagsMask", ctypes.c_uint32),
            ("dwFileFlags", ctypes.c_uint32),
            ("dwFileOS", ctypes.c_uint32),
            ("dwFileType", ctypes.c_uint32),
            ("dwFileSubtype", ctypes.c_uint32),
            ("dwFileDateMS", ctypes.c_uint32),
            ("dwFileDateLS", ctypes.c_uint32),
        ]

    try:
        version_api = ctypes.windll.version
        unused = ctypes.c_uint32()
        size = version_api.GetFileVersionInfoSizeW(str(path), ctypes.byref(unused))
        if not size:
            return None
        buffer = ctypes.create_string_buffer(size)
        if not version_api.GetFileVersionInfoW(str(path), 0, size, buffer):
            return None
        pointer = ctypes.c_void_p()
        length = ctypes.c_uint()
        if not version_api.VerQueryValueW(
            buffer,
            "\\",
            ctypes.byref(pointer),
            ctypes.byref(length),
        ):
            return None
        info = ctypes.cast(pointer, ctypes.POINTER(VSFixedFileInfo)).contents
        return ".".join(
            str(part)
            for part in (
                info.dwFileVersionMS >> 16,
                info.dwFileVersionMS & 0xFFFF,
                info.dwFileVersionLS >> 16,
                info.dwFileVersionLS & 0xFFFF,
            )
        )
    except (AttributeError, OSError, ValueError):
        return None


def _compact_error(value: str) -> str:
    compact = value.strip()
    if len(compact) <= MAX_ERROR_CHARS:
        return compact
    return compact[:MAX_ERROR_CHARS].rstrip() + "..."


class EverythingAdapter:
    def __init__(self, executable: Path, runner: Optional[LocalProcessRunner] = None) -> None:
        self.executable = executable
        self.runner = runner or LocalProcessRunner()

    def status(self, timeout_seconds: float) -> Tuple[Dict[str, Any], List[str], int]:
        warnings: List[str] = []
        duration_ms = 0
        version: Optional[str] = None
        everything_version: Optional[str] = None
        ipc_available = False

        version_result = self.runner.run(
            [str(self.executable), "-version"],
            timeout_seconds=timeout_seconds,
        )
        duration_ms += version_result.duration_ms
        if version_result.returncode == 0:
            version = version_result.stdout.strip() or None
        else:
            add_warning(warnings, f"es_version_failed:{version_result.returncode}")

        ipc_result = self.runner.run(
            [str(self.executable), "-get-everything-version"],
            timeout_seconds=timeout_seconds,
        )
        duration_ms += ipc_result.duration_ms
        if ipc_result.returncode == 0:
            everything_version = ipc_result.stdout.strip() or None
            ipc_available = True
        elif ipc_result.returncode == 8:
            add_warning(warnings, "everything_not_running")
        else:
            add_warning(warnings, f"everything_ipc_failed:{ipc_result.returncode}")

        return (
            {
                "name": "es.exe",
                "available": True,
                "path": str(self.executable),
                "version": version,
                "everything_ipc_available": ipc_available,
                "everything_version": everything_version,
            },
            warnings,
            duration_ms,
        )

    def _search_args(
        self,
        *,
        text: str,
        root: Path,
        extensions: Sequence[str],
        kind: str,
        match_scope: str,
        modified_from: Optional[str],
        modified_to: Optional[str],
    ) -> List[str]:
        search_terms = [text]
        if extensions:
            search_terms.append("ext:" + ";".join(extensions))
        if modified_from:
            search_terms.append(f"dm:>={modified_from}")
        if modified_to:
            search_terms.append(f"dm:<={modified_to}")

        args = [str(self.executable)]
        if match_scope == "path":
            args.append("-match-path")
        args.extend(["-path", str(root), *search_terms])
        if kind == "file":
            args.append("/a-d")
        elif kind == "directory":
            args.append("/ad")
        return args

    def _run_checked(self, args: Sequence[str], timeout_seconds: float) -> CommandResult:
        result = self.runner.run(args, timeout_seconds=timeout_seconds)
        if result.returncode == 8:
            raise ArchivosError("everything_not_running", _compact_error(result.stderr))
        if result.returncode != 0:
            raise ArchivosError(
                f"everything_failed:{result.returncode}",
                _compact_error(result.stderr or result.stdout),
            )
        return result

    def _count(
        self,
        base_args: Sequence[str],
        timeout_seconds: float,
    ) -> Tuple[int, int]:
        result = self._run_checked(
            [*base_args, "-no-digit-grouping", "-get-result-count"],
            timeout_seconds,
        )
        raw = result.stdout.strip().lstrip("\ufeff")
        try:
            count = int(raw)
        except ValueError as exc:
            raise ArchivosError("invalid_everything_count", _compact_error(raw)) from exc
        return count, result.duration_ms

    def _rows(
        self,
        base_args: Sequence[str],
        *,
        limit: int,
        timeout_seconds: float,
    ) -> Tuple[List[Dict[str, Any]], int]:
        if limit <= 0:
            return [], 0
        result = self._run_checked(
            [
                *base_args,
                "-n",
                str(limit),
                "-csv",
                "-no-header",
                "-no-digit-grouping",
                "-date-format",
                "1",
                "-full-path-and-name",
                "-name",
                "-extension",
                "-size",
                "-date-modified",
                "-attributes",
            ],
            timeout_seconds,
        )
        rows: List[Dict[str, Any]] = []
        reader = csv.reader(io.StringIO(result.stdout.lstrip("\ufeff")))
        for row in reader:
            if not row:
                continue
            padded = [*row, "", "", "", "", "", ""]
            full_path, name, extension, size, modified_at, attributes = padded[:6]
            try:
                size_bytes: Optional[int] = int(size) if size.strip() else None
            except ValueError:
                size_bytes = None
            rows.append(
                {
                    "source": SOURCE_EVERYTHING,
                    "path": full_path,
                    "name": name or Path(full_path).name,
                    "extension": extension,
                    "size_bytes": size_bytes,
                    "modified_at": modified_at or None,
                    "type": "directory" if "D" in attributes.upper() else "file",
                }
            )
        return rows, result.duration_ms

    def search(
        self,
        *,
        text: str,
        roots: Sequence[Path],
        extensions: Sequence[str],
        kind: str,
        match_scope: str = "name",
        modified_from: Optional[str],
        modified_to: Optional[str],
        limit: int,
        timeout_seconds: float,
    ) -> SearchOutcome:
        started = time.perf_counter()
        total_count = 0
        results: List[Dict[str, Any]] = []
        seen_paths: set[str] = set()
        command_duration_ms = 0

        for root in roots:
            base_args = self._search_args(
                text=text,
                root=root,
                extensions=extensions,
                kind=kind,
                match_scope=match_scope,
                modified_from=modified_from,
                modified_to=modified_to,
            )
            root_count, count_duration = self._count(base_args, timeout_seconds)
            total_count += root_count
            command_duration_ms += count_duration

            remaining = limit - len(results)
            if remaining <= 0:
                continue
            root_rows, rows_duration = self._rows(
                base_args,
                limit=remaining,
                timeout_seconds=timeout_seconds,
            )
            command_duration_ms += rows_duration
            for item in root_rows:
                key = os.path.normcase(item["path"])
                if key in seen_paths:
                    continue
                seen_paths.add(key)
                results.append(item)
                if len(results) >= limit:
                    break

        duration_ms = max(command_duration_ms, round((time.perf_counter() - started) * 1000))
        truncated = total_count > len(results)
        warnings = ["results_truncated:use_root_or_extension"] if truncated else []
        return SearchOutcome(
            results=results,
            total_count=total_count,
            duration_ms=duration_ms,
            truncated=truncated,
            warnings=warnings,
        )


def _json_field_text(field: Any) -> str:
    if not isinstance(field, dict):
        return ""
    if isinstance(field.get("text"), str):
        return field["text"]
    if isinstance(field.get("bytes"), str):
        try:
            return base64.b64decode(field["bytes"]).decode("utf-8", errors="replace")
        except (ValueError, TypeError):
            return ""
    return ""


def _trim_chars(value: str, max_chars: int) -> Tuple[str, bool]:
    stripped = value.rstrip("\r\n")
    if len(stripped) <= max_chars:
        return stripped, False
    return stripped[:max_chars], True


class RipgrepAdapter:
    def __init__(self, executable: Path) -> None:
        self.executable = executable

    def status(
        self,
        timeout_seconds: float,
        runner: Optional[LocalProcessRunner] = None,
    ) -> Tuple[Dict[str, Any], List[str], int]:
        process_runner = runner or LocalProcessRunner()
        result = process_runner.run(
            [str(self.executable), "--version"],
            timeout_seconds=timeout_seconds,
        )
        warnings: List[str] = []
        version = None
        if result.returncode == 0:
            version = result.stdout.splitlines()[0].strip() if result.stdout else None
        else:
            add_warning(warnings, f"rg_version_failed:{result.returncode}")
        return (
            {
                "name": "ripgrep",
                "available": result.returncode == 0,
                "path": str(self.executable),
                "version": version,
            },
            warnings,
            result.duration_ms,
        )

    def _build_args(
        self,
        *,
        text: str,
        paths: Sequence[Path],
        regex: bool,
        extensions: Sequence[str],
        ignore_case: bool,
        before_context: int,
        after_context: int,
        max_line_chars: int,
        excluded_dirs: Sequence[str],
        include_hidden: bool,
        respect_ignore_files: bool,
        protect_sensitive_content: bool,
    ) -> List[str]:
        args = [
            str(self.executable),
            "--json",
            "--no-config",
            "--line-number",
            "--color",
            "never",
            "--max-columns",
            str(max_line_chars),
            "--max-columns-preview",
        ]
        if not regex:
            args.append("--fixed-strings")
        if ignore_case:
            args.append("--ignore-case")
        if before_context:
            args.extend(["--before-context", str(before_context)])
        if after_context:
            args.extend(["--after-context", str(after_context)])
        if include_hidden:
            args.append("--hidden")
        if not respect_ignore_files:
            args.append("--no-ignore")
        for excluded in excluded_dirs:
            args.extend(["--glob", f"!{excluded}"])
            args.extend(["--glob", f"!{excluded}/**"])
            args.extend(["--glob", f"!**/{excluded}"])
            args.extend(["--glob", f"!**/{excluded}/**"])
        if protect_sensitive_content:
            for glob in SENSITIVE_RG_GLOBS:
                args.extend(["--glob", glob])
        for extension in extensions:
            args.extend(["--glob", f"*.{extension}"])
        args.extend(["-e", text])
        args.extend(str(path) for path in paths)
        return args

    def search(
        self,
        *,
        text: str,
        paths: Sequence[Path],
        regex: bool,
        extensions: Sequence[str],
        ignore_case: bool,
        before_context: int,
        after_context: int,
        max_line_chars: int,
        excluded_dirs: Sequence[str],
        include_hidden: bool,
        respect_ignore_files: bool,
        protect_sensitive_content: bool,
        limit: int,
        timeout_seconds: float,
    ) -> SearchOutcome:
        args = self._build_args(
            text=text,
            paths=paths,
            regex=regex,
            extensions=extensions,
            ignore_case=ignore_case,
            before_context=before_context,
            after_context=after_context,
            max_line_chars=max_line_chars,
            excluded_dirs=excluded_dirs,
            include_hidden=include_hidden,
            respect_ignore_files=respect_ignore_files,
            protect_sensitive_content=protect_sensitive_content,
        )
        started = time.perf_counter()
        creationflags = subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0
        try:
            process = subprocess.Popen(
                args,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
                encoding="utf-8",
                errors="replace",
                bufsize=1,
                shell=False,
                creationflags=creationflags,
            )
        except OSError as exc:
            raise ArchivosError("process_start_failed", str(exc)) from exc

        output_queue: queue.Queue[Optional[str]] = queue.Queue(maxsize=256)
        stderr_parts: List[str] = []

        def read_stdout() -> None:
            assert process.stdout is not None
            try:
                for line in process.stdout:
                    output_queue.put(line)
            finally:
                output_queue.put(None)

        def read_stderr() -> None:
            assert process.stderr is not None
            remaining = MAX_ERROR_CHARS
            for chunk in iter(lambda: process.stderr.read(512), ""):
                if remaining <= 0:
                    continue
                stderr_parts.append(chunk[:remaining])
                remaining -= len(chunk)

        stdout_thread = threading.Thread(target=read_stdout, daemon=True)
        stderr_thread = threading.Thread(target=read_stderr, daemon=True)
        stdout_thread.start()
        stderr_thread.start()

        warnings: List[str] = []
        results: List[Dict[str, Any]] = []
        recent_context: deque[Dict[str, Any]] = deque(maxlen=max(1, before_context))
        current_result: Optional[Dict[str, Any]] = None
        total_count: Optional[int] = None
        line_was_truncated = False
        timed_out = False
        deadline = time.monotonic() + timeout_seconds

        while True:
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                timed_out = True
                break
            try:
                line = output_queue.get(timeout=remaining)
            except queue.Empty:
                timed_out = True
                break
            if line is None:
                break
            try:
                event = json.loads(line)
            except json.JSONDecodeError:
                add_warning(warnings, "invalid_rg_json_line")
                continue

            event_type = event.get("type")
            data = event.get("data") or {}
            if event_type == "begin":
                recent_context.clear()
                current_result = None
            elif event_type == "context":
                context_text, was_truncated = _trim_chars(
                    _json_field_text(data.get("lines")),
                    max_line_chars,
                )
                line_was_truncated = line_was_truncated or was_truncated
                context_item = {
                    "line_number": data.get("line_number"),
                    "text": context_text,
                }
                recent_context.append(context_item)
                if (
                    current_result is not None
                    and len(current_result["context_after"]) < after_context
                    and isinstance(data.get("line_number"), int)
                    and data["line_number"] > current_result["line_number"]
                ):
                    current_result["context_after"].append(context_item)
            elif event_type == "match":
                total_line = data.get("line_number")
                if len(results) >= limit or not isinstance(total_line, int):
                    current_result = None
                    continue
                match_text, was_truncated = _trim_chars(
                    _json_field_text(data.get("lines")),
                    max_line_chars,
                )
                line_was_truncated = line_was_truncated or was_truncated
                path_text = _json_field_text(data.get("path"))
                resolved_path = str(Path(path_text).resolve(strict=False))
                item = {
                    "source": SOURCE_RIPGREP,
                    "path": resolved_path,
                    "line_number": total_line,
                    "text": match_text,
                    "submatches": [
                        {
                            "start": submatch.get("start"),
                            "end": submatch.get("end"),
                            "text": _json_field_text(submatch.get("match")),
                        }
                        for submatch in data.get("submatches") or []
                    ],
                    "context_before": list(recent_context)[-before_context:] if before_context else [],
                    "context_after": [],
                }
                results.append(item)
                current_result = item
            elif event_type == "summary":
                stats = data.get("stats") or {}
                matched_lines = stats.get("matched_lines")
                total_count = int(matched_lines) if isinstance(matched_lines, int) else None

        if timed_out:
            process.kill()
            add_warning(warnings, "timeout")
        try:
            returncode = process.wait(timeout=2)
        except subprocess.TimeoutExpired:
            process.kill()
            returncode = process.wait(timeout=2)
        stderr_thread.join(timeout=1)

        if line_was_truncated:
            add_warning(warnings, "line_truncated")
        if not timed_out and returncode not in (0, 1):
            raise ArchivosError(
                f"ripgrep_failed:{returncode}",
                _compact_error("".join(stderr_parts)),
            )

        duration_ms = round((time.perf_counter() - started) * 1000)
        truncated = timed_out or (total_count is not None and total_count > len(results))
        if truncated and not timed_out:
            add_warning(warnings, "results_truncated:use_root_or_extension")
        return SearchOutcome(
            results=results,
            total_count=None if timed_out else total_count,
            duration_ms=duration_ms,
            truncated=truncated,
            warnings=warnings,
            timed_out=timed_out,
        )
