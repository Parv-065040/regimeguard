"""Headless Streamlit AppTest smoke tests for all Tier 1 pages."""

from __future__ import annotations

import sys
from pathlib import Path

from streamlit.testing.v1 import AppTest

DASHBOARD_DIR = Path(__file__).resolve().parent.parent


def _run_page_via_string(module_name: str) -> AppTest:
    """Run a page's `render()` function inside AppTest with full module imports."""
    script = f"""
import sys
from pathlib import Path
sys.path.insert(0, r"{DASHBOARD_DIR}")
from lib.theme import inject_css, register_plotly_template
from pages import {module_name}
inject_css()
register_plotly_template()
{module_name}.render()
"""
    at = AppTest.from_string(script, default_timeout=30)
    at.run()
    return at


def test_app_overview_renders() -> None:
    """Default Overview page via app.py renders with no exceptions."""
    if str(DASHBOARD_DIR) not in sys.path:
        sys.path.insert(0, str(DASHBOARD_DIR))
    at = AppTest.from_file(str(DASHBOARD_DIR / "app.py"), default_timeout=30)
    at.run()
    assert not at.exception
    assert len(at.title) >= 1


def test_live_analysis_page_renders() -> None:
    """Live Analysis page renders with no exceptions."""
    at = _run_page_via_string("live_analysis")
    assert not at.exception
    assert len(at.title) >= 1


def test_benchmark_page_renders() -> None:
    """Benchmark page renders with no exceptions."""
    at = _run_page_via_string("benchmark")
    assert not at.exception
    assert len(at.title) >= 1
