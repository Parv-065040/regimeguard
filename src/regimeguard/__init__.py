"""RegimeGuard: agentic, regime-aware sensor anomaly detection package.

Purpose:
    Provides modular signal processing, regime fingerprinting, System-One
    decision backends, crewAI strategy/diagnostic agents, and action dispatchers.

Inputs:
    Sensor recordings loaded as `Recording` objects plus `config/default.yaml`.

Outputs:
    Structured window decisions, markdown audit logs in `runs/`, and evaluation
    metrics in `results/`.

Usage:
    >>> import regimeguard
    >>> regimeguard.__version__
    '0.1.0'
"""

__version__ = "0.1.0"
