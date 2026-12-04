"""Operating regime fingerprinting and matching.

Purpose:
    Learn compact spectral/amplitude fingerprints for normal operating states
    and distinguish unseen operating regimes from fault anomalies.

Inputs:
    1D signal windows and sampling rate in Hz.

Outputs:
    `RegimeMatch` records identifying the closest known state and distance.

Usage:
    >>> from regimeguard.regime.fingerprint import RegimeFingerprinter
"""
