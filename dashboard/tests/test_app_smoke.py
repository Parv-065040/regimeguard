"""Headless Streamlit AppTest smoke and interaction tests for all 10 RegimeGuard pages."""

from __future__ import annotations

import sys
from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

DASHBOARD_DIR = Path(__file__).resolve().parent.parent


def _run_page_via_string(module_name: str) -> AppTest:
    """Run a page's `render()` function inside AppTest with full module imports."""
    script = f"""
import sys
sys.path.insert(0, r"{DASHBOARD_DIR}")
from lib.theme import inject_css, register_plotly_template
from pages import {module_name}
inject_css()
register_plotly_template()
{module_name}.render()
"""
    at = AppTest.from_string(script, default_timeout=45)
    at.run()
    return at


def test_app_entrypoint_renders() -> None:
    """Main dashboard entrypoint renders Command Center without exceptions."""
    if str(DASHBOARD_DIR) not in sys.path:
        sys.path.insert(0, str(DASHBOARD_DIR))
    at = AppTest.from_file(str(DASHBOARD_DIR / "app.py"), default_timeout=45)
    at.run()
    assert not at.exception
    assert len(at.title) >= 1


@pytest.mark.parametrize(
    "page_module",
    [
        "overview",
        "live_monitoring",
        "live_analysis",
        "regime_explorer",
        "benchmark",
        "incidents_actions",
        "audit_trail",
        "try_your_data",
        "business_impact",
        "about",
    ],
)
def test_all_dashboard_pages_render_without_exception(page_module: str) -> None:
    """Every page in the redesigned dashboard loads cleanly with real data."""
    at = _run_page_via_string(page_module)
    assert not at.exception
    assert len(at.title) >= 1


def test_live_monitoring_step_button_updates_state() -> None:
    """Clicking 'Step 1 Window' in Live Machine Monitoring advances real telemetry state."""
    at = _run_page_via_string("live_monitoring")
    assert not at.exception
    step_btns = [b for b in at.button if "Step 1 Window" in b.label]
    assert len(step_btns) == 1
    step_btns[0].click().run()
    assert not at.exception
    sess = at.session_state["streaming_session"]
    assert len(sess.snapshot()["windows_df"]) == 1
