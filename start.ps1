$ErrorActionPreference = 'Stop'
Set-Location $PSScriptRoot
$demoPython = Join-Path $PSScriptRoot '.venv\Scripts\python.exe'
if (-not (Test-Path -LiteralPath $demoPython)) {
    python -m venv .venv
    if ($LASTEXITCODE -ne 0) { throw 'Unable to create Python virtual environment.' }
}
& $demoPython -c "import importlib.metadata as m, sys; installed = {d.metadata['Name'].lower(): d.version for d in m.distributions()}; sys.exit(0 if installed.get('streamlit') == '1.67.0' and installed.get('openai') == '3.60.0' else 1)"
if ($LASTEXITCODE -ne 0) {
    & $demoPython -m ensurepip --upgrade
    if ($LASTEXITCODE -ne 0) { throw 'Unable to bootstrap pip.' }
    & $demoPython -m pip install -r requirements.txt
    if ($LASTEXITCODE -ne 0) { throw 'Dependency installation failed. Check network access.' }
}
& $demoPython -c "from demo.config import load_config; print('Model key configured' if load_config()['api_key'] else 'Model key missing: configure server-side secrets first')"
Write-Host 'Open http://localhost:8501 in your browser. Keep this window running.'
& $demoPython -m streamlit run app.py --server.address 127.0.0.1 --server.port 8501
