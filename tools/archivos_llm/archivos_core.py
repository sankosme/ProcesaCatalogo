from __future__ import annotations

import codecs
import ctypes
import os
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Sequence, Tuple


DOMAIN = "archivos"
SOURCE_EVERYTHING = "everything_es"
SOURCE_RIPGREP = "ripgrep"
SOURCE_FILESYSTEM = "local_filesystem"

PROFILE_DEVELOPMENT = "desarrollo"
PROFILE_AUDIT = "auditoria"
SUPPORTED_PROFILES = (PROFILE_DEVELOPMENT, PROFILE_AUDIT)

DEFAULT_EXCLUDED_DIRS = (
    ".git",
    "bin",
    "obj",
    "node_modules",
    "__pycache__",
    ".venv",
    "venv",
)
SENSITIVE_PART_NAMES = {
    ".env",
    "secret",
    "secrets",
    "credential",
    "credentials",
    "token",
    "tokens",
    "password",
    "passwords",
    "passwd",
    "apikey",
    "api_key",
}
SENSITIVE_RG_GLOBS = (
    "!**/.env",
    "!**/secret",
    "!**/secret/**",
    "!**/secrets",
    "!**/secrets/**",
    "!**/credential",
    "!**/credential/**",
    "!**/credentials",
    "!**/credentials/**",
    "!**/token",
    "!**/token/**",
    "!**/tokens",
    "!**/tokens/**",
    "!**/password",
    "!**/password/**",
    "!**/passwords",
    "!**/passwords/**",
    "!**/passwd",
    "!**/apikey",
    "!**/api_key",
)

MAX_FRAGMENT_BYTES = 64 * 1024
MAX_FRAGMENT_LINES = 500


class ArchivosError(Exception):
    def __init__(self, warning: str, error: str = "") -> None:
        super().__init__(error or warning)
        self.warning = warning
        self.error = error


def add_warning(warnings: List[str], warning: str) -> None:
    if warning not in warnings:
        warnings.append(warning)


def _expanded_path(value: str) -> Path:
    expanded = os.path.expandvars(os.path.expanduser(value.strip()))
    return Path(expanded)


def _path_key(path: Path) -> str:
    return os.path.normcase(str(path))


def _is_relative_to(path: Path, root: Path) -> bool:
    try:
        path.relative_to(root)
    except ValueError:
        return False
    return True


def _normalize_roots(values: Iterable[str], warnings: List[str]) -> Tuple[Path, ...]:
    roots: List[Path] = []
    seen: set[str] = set()
    for value in values:
        if not value.strip():
            continue
        candidate = _expanded_path(value)
        try:
            resolved = candidate.resolve(strict=True)
        except (OSError, RuntimeError) as exc:
            add_warning(warnings, f"invalid_allowed_root:{candidate}")
            continue
        if not resolved.is_dir():
            add_warning(warnings, f"allowed_root_is_not_directory:{resolved}")
            continue
        key = _path_key(resolved)
        if key in seen:
            continue
        seen.add(key)
        roots.append(resolved)

    roots.sort(key=lambda item: (len(item.parts), _path_key(item)))
    compact: List[Path] = []
    for root in roots:
        if any(_is_relative_to(root, parent) for parent in compact):
            continue
        compact.append(root)
    return tuple(compact)


def is_administrator() -> bool:
    if os.name == "nt":
        try:
            return bool(ctypes.windll.shell32.IsUserAnAdmin())
        except (AttributeError, OSError):
            return False
    geteuid = getattr(os, "geteuid", None)
    return bool(geteuid and geteuid() == 0)


def discover_fixed_roots(warnings: Optional[List[str]] = None) -> Tuple[Path, ...]:
    target_warnings = warnings if warnings is not None else []
    if os.name != "nt":
        return _normalize_roots([os.path.abspath(os.sep)], target_warnings)

    try:
        drive_mask = ctypes.windll.kernel32.GetLogicalDrives()
    except (AttributeError, OSError):
        add_warning(target_warnings, "audit_fixed_roots_discovery_failed")
        return ()
    if not drive_mask:
        add_warning(target_warnings, "audit_fixed_roots_discovery_failed")
        return ()

    fixed_roots: List[str] = []
    for index in range(26):
        if not drive_mask & (1 << index):
            continue
        root = f"{chr(ord('A') + index)}:\\"
        try:
            drive_type = ctypes.windll.kernel32.GetDriveTypeW(root)
        except (AttributeError, OSError):
            add_warning(target_warnings, f"audit_drive_type_failed:{root}")
            continue
        if drive_type == 3:  # DRIVE_FIXED
            fixed_roots.append(root)
    return _normalize_roots(fixed_roots, target_warnings)


def assess_root_coverage(roots: Sequence[Path]) -> Tuple[Dict[str, Any], ...]:
    coverage: List[Dict[str, Any]] = []
    for root in roots:
        accessible = True
        error: Optional[str] = None
        try:
            with os.scandir(root) as entries:
                next(entries, None)
        except OSError as exc:
            accessible = False
            error = type(exc).__name__
        coverage.append(
            {
                "root": str(root),
                "accessible": accessible,
                "error": error,
            }
        )
    return tuple(coverage)


@dataclass(frozen=True)
class ArchivosConfig:
    profile: str
    case_id: Optional[str]
    is_administrator: bool
    root_source: str
    allowed_roots: Tuple[Path, ...]
    coverage: Tuple[Dict[str, Any], ...]
    coverage_complete: bool
    excluded_dirs: Tuple[str, ...]
    include_hidden: bool
    respect_ignore_files: bool
    protect_sensitive_content: bool
    es_path_override: Optional[str]
    everything_path_override: Optional[str]
    rg_path_override: Optional[str]
    warnings: Tuple[str, ...]

    @classmethod
    def from_env(
        cls,
        environ: Optional[Dict[str, str]] = None,
        *,
        profile: str = PROFILE_DEVELOPMENT,
        case_id: Optional[str] = None,
        administrator: Optional[bool] = None,
        fixed_roots: Optional[Sequence[Path]] = None,
    ) -> "ArchivosConfig":
        if profile not in SUPPORTED_PROFILES:
            raise ArchivosError("unsupported_profile", profile)

        env = os.environ if environ is None else environ
        warnings: List[str] = []
        normalized_case_id = case_id.strip() if case_id and case_id.strip() else None
        administrator_value = is_administrator() if administrator is None else administrator

        if profile == PROFILE_AUDIT:
            roots = (
                discover_fixed_roots(warnings)
                if fixed_roots is None
                else _normalize_roots((str(root) for root in fixed_roots), warnings)
            )
            if not roots:
                add_warning(warnings, "audit_fixed_roots_not_found")
            if not administrator_value:
                add_warning(warnings, "audit_requires_administrator")
            if not normalized_case_id:
                add_warning(warnings, "audit_case_id_required")
            add_warning(warnings, "audit_sensitive_content_protection_enabled")
            root_source = "fixed_volumes"
            exclusions: Tuple[str, ...] = ()
            include_hidden = True
            respect_ignore_files = False
        else:
            root_values = env.get("ARCHIVOS_ALLOWED_ROOTS", "").split(os.pathsep)
            roots = _normalize_roots(root_values, warnings)
            if not roots:
                add_warning(warnings, "allowed_roots_not_configured")
            configured_exclusions = [
                item.strip()
                for item in env.get("ARCHIVOS_EXCLUDED_DIRS", "").split(",")
                if item.strip()
            ]
            exclusions = tuple(
                dict.fromkeys([*DEFAULT_EXCLUDED_DIRS, *configured_exclusions])
            )
            root_source = "environment"
            include_hidden = False
            respect_ignore_files = True

        coverage = assess_root_coverage(roots)
        coverage_complete = bool(roots) and all(
            item["accessible"] for item in coverage
        )
        if profile == PROFILE_AUDIT:
            coverage_complete = coverage_complete and administrator_value
            if not coverage_complete:
                add_warning(warnings, "coverage_partial")
            for item in coverage:
                if not item["accessible"]:
                    add_warning(warnings, f"audit_root_inaccessible:{item['root']}")

        return cls(
            profile=profile,
            case_id=normalized_case_id,
            is_administrator=administrator_value,
            root_source=root_source,
            allowed_roots=roots,
            coverage=coverage,
            coverage_complete=coverage_complete,
            excluded_dirs=exclusions,
            include_hidden=include_hidden,
            respect_ignore_files=respect_ignore_files,
            protect_sensitive_content=True,
            es_path_override=env.get("ARCHIVOS_ES_PATH") or None,
            everything_path_override=env.get("ARCHIVOS_EVERYTHING_PATH") or None,
            rg_path_override=env.get("ARCHIVOS_RG_PATH") or None,
            warnings=tuple(warnings),
        )

    def require_operation_access(self) -> None:
        if self.profile == PROFILE_AUDIT:
            if not self.case_id:
                raise ArchivosError("audit_case_id_required")
            if not self.is_administrator:
                raise ArchivosError("audit_requires_administrator")
            if not self.allowed_roots:
                raise ArchivosError("audit_fixed_roots_not_found")
            return
        if not self.allowed_roots:
            raise ArchivosError("allowed_roots_not_configured")


class PathGuard:
    def __init__(self, allowed_roots: Sequence[Path]) -> None:
        self.allowed_roots = tuple(allowed_roots)

    def require_configured(self) -> None:
        if not self.allowed_roots:
            raise ArchivosError("allowed_roots_not_configured")

    def resolve_allowed(
        self,
        value: str | Path,
        *,
        require_file: bool = False,
        require_directory: bool = False,
        reject_sensitive: bool = False,
    ) -> Path:
        self.require_configured()
        candidate = _expanded_path(str(value))
        lexical = Path(os.path.abspath(str(candidate)))
        try:
            resolved = candidate.resolve(strict=True)
        except FileNotFoundError as exc:
            raise ArchivosError("path_not_found", str(candidate)) from exc
        except (OSError, RuntimeError) as exc:
            raise ArchivosError("path_resolution_failed", str(exc)) from exc

        lexical_inside = any(_is_relative_to(lexical, root) for root in self.allowed_roots)
        resolved_inside = any(_is_relative_to(resolved, root) for root in self.allowed_roots)
        if not resolved_inside:
            warning = "path_escape_via_link" if lexical_inside else "path_outside_allowed_roots"
            raise ArchivosError(warning, str(resolved))
        if require_file and not resolved.is_file():
            raise ArchivosError("path_is_not_file", str(resolved))
        if require_directory and not resolved.is_dir():
            raise ArchivosError("path_is_not_directory", str(resolved))
        if reject_sensitive and is_sensitive_path(resolved, self.allowed_roots):
            raise ArchivosError("sensitive_path_rejected", str(resolved))
        return resolved

    def roots_for_search(self, requested_root: Optional[str]) -> Tuple[Path, ...]:
        self.require_configured()
        if requested_root:
            return (self.resolve_allowed(requested_root, require_directory=True),)
        return self.allowed_roots


def is_sensitive_path(path: Path, allowed_roots: Sequence[Path]) -> bool:
    resolved = path.resolve(strict=False)
    parts: Sequence[str] = resolved.parts
    for root in allowed_roots:
        if _is_relative_to(resolved, root):
            parts = resolved.relative_to(root).parts
            break
    for part in parts:
        lowered = part.casefold()
        stem = Path(lowered).stem
        if lowered in SENSITIVE_PART_NAMES or stem in SENSITIVE_PART_NAMES:
            return True
    return False


def validate_iso_datetime(value: Optional[str]) -> Optional[str]:
    if value is None:
        return None
    text = value.strip()
    if not text:
        raise ArchivosError("invalid_datetime", value)
    normalized = text[:-1] + "+00:00" if text.endswith("Z") else text
    try:
        from datetime import datetime

        datetime.fromisoformat(normalized)
    except ValueError as exc:
        raise ArchivosError("invalid_datetime", value) from exc
    return text


def normalize_extensions(values: Optional[Sequence[str]]) -> Tuple[str, ...]:
    extensions: List[str] = []
    for value in values or []:
        extension = value.strip().lower().lstrip(".")
        if not extension:
            continue
        if not re.fullmatch(r"[a-z0-9_+-]+", extension):
            raise ArchivosError("invalid_extension", value)
        if extension not in extensions:
            extensions.append(extension)
    return tuple(extensions)


def _looks_binary(data: bytes, encoding: str) -> bool:
    normalized_encoding = encoding.lower().replace("_", "-")
    if normalized_encoding.startswith(("utf-16", "utf-32")):
        return False
    if b"\x00" in data:
        return True
    if not data:
        return False
    control_count = sum(1 for byte in data if byte < 32 and byte not in (9, 10, 12, 13))
    return control_count / len(data) > 0.10


def _detect_encoding(sample: bytes, requested: str, warnings: List[str]) -> str:
    if requested != "auto":
        try:
            codecs.lookup(requested)
        except LookupError as exc:
            raise ArchivosError("unknown_encoding", requested) from exc
        return requested

    if sample.startswith(codecs.BOM_UTF8):
        return "utf-8-sig"
    if sample.startswith((codecs.BOM_UTF32_LE, codecs.BOM_UTF32_BE)):
        return "utf-32"
    if sample.startswith((codecs.BOM_UTF16_LE, codecs.BOM_UTF16_BE)):
        return "utf-16"
    try:
        sample.decode("utf-8", errors="strict")
        return "utf-8"
    except UnicodeDecodeError:
        add_warning(warnings, "encoding_fallback:cp1252")
        return "cp1252"


def _trim_utf8_bytes(value: str, max_bytes: int) -> str:
    encoded = value.encode("utf-8")
    if len(encoded) <= max_bytes:
        return value
    return encoded[:max_bytes].decode("utf-8", errors="ignore")


def read_text_fragment(
    path: Path,
    *,
    start_line: int,
    max_lines: int,
    max_bytes: int,
    requested_encoding: str,
) -> Tuple[Dict[str, Any], List[str]]:
    if start_line < 1:
        raise ArchivosError("invalid_start_line", str(start_line))
    if max_lines < 1 or max_lines > MAX_FRAGMENT_LINES:
        raise ArchivosError("invalid_max_lines", str(max_lines))
    if max_bytes < 1 or max_bytes > MAX_FRAGMENT_BYTES:
        raise ArchivosError("invalid_max_bytes", str(max_bytes))

    warnings: List[str] = []
    with path.open("rb") as stream:
        sample = stream.read(8192)
    encoding = _detect_encoding(sample, requested_encoding, warnings)
    if _looks_binary(sample, encoding):
        raise ArchivosError("binary_file_rejected", str(path))

    collected: List[str] = []
    used_bytes = 0
    last_line = start_line - 1
    truncated = False

    try:
        with path.open("r", encoding=encoding, errors="strict", newline="") as stream:
            for line_number, line in enumerate(stream, start=1):
                if line_number < start_line:
                    continue
                if len(collected) >= max_lines:
                    truncated = True
                    break

                remaining = max_bytes - used_bytes
                encoded_length = len(line.encode("utf-8"))
                if encoded_length > remaining:
                    if remaining > 0:
                        collected.append(_trim_utf8_bytes(line, remaining))
                        last_line = line_number
                    truncated = True
                    break

                collected.append(line)
                used_bytes += encoded_length
                last_line = line_number
    except UnicodeDecodeError as exc:
        raise ArchivosError("decode_error", f"{encoding}:{exc.start}") from exc

    if truncated:
        add_warning(warnings, "fragment_truncated")

    return (
        {
            "source": SOURCE_FILESYSTEM,
            "path": str(path),
            "encoding": encoding,
            "start_line": start_line,
            "end_line": last_line if collected else None,
            "max_lines": max_lines,
            "max_bytes": max_bytes,
            "returned_bytes": len("".join(collected).encode("utf-8")),
            "truncated": truncated,
            "content": "".join(collected),
        },
        warnings,
    )
