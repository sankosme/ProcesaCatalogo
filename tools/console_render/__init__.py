"""Terminal renderers for common LLM wrapper JSON responses."""

from .report_builder import build_grouped_report
from .rich_renderer import detect_profile, render_response

__all__ = ["build_grouped_report", "detect_profile", "render_response"]
