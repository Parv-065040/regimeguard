param(
    [Parameter(Position = 0)]
    [ValidateSet("setup", "test", "demo-offline", "demo", "eval", "dashboard", "clean")]
    [string]$Target = "test"
)

$ErrorActionPreference = "Stop"
$VenvPy = ".venv\Scripts\python.exe"

switch ($Target) {
    "setup" {
        $SysPy311 = Join-Path $env:LOCALAPPDATA "Python\bin\python3.11.exe"
        if (Test-Path $SysPy311) {
            & $SysPy311 -m venv .venv
        } else {
            uv venv --python 3.11 --python-preference only-managed .venv
        }
        uv pip install --python $VenvPy -r requirements.txt
        uv pip install --python $VenvPy -e .
    }
    "test" {
        & $VenvPy -m pytest -v
    }
    "demo-offline" {
        & $VenvPy -m regimeguard.cli --demo --offline
    }
    "demo" {
        & $VenvPy -m regimeguard.cli --demo
    }
    "eval" {
        & $VenvPy scripts/evaluate.py
    }
    "dashboard" {
        & $VenvPy -m streamlit run dashboard/app.py
    }
    "clean" {
        if (Test-Path ".pytest_cache") { Remove-Item -Recurse -Force ".pytest_cache" }
        Get-ChildItem -Path "runs" -Filter "*.tmp" -ErrorAction SilentlyContinue | Remove-Item -Recurse -Force
    }
}
