# One-shot reproduction: data -> offline matrix -> ablation -> prompts -> report -> tests.
$ErrorActionPreference = "Stop"
Set-Location (Split-Path -Parent $PSScriptRoot)

Write-Host "[1/6] generating dataset"
python bench/src/synthetic.py | Out-Null

Write-Host "[2/6] running offline matrix"
python bench/src/experiment.py --out bench/runs/offline-v2 | Out-Null

Write-Host "[3/6] running ablation matrix"
python bench/src/experiment.py --out bench/runs/ablation-v1 --systems ablation | Out-Null

Write-Host "[4/6] dumping prompts"
python bench/src/experiment.py --out bench/runs/prompts-v2 --dump-prompts | Out-Null

Write-Host "[5/6] rendering reports"
python bench/src/report.py

Write-Host "[6/6] unit tests"
python -m pytest bench/tests -q -p no:cacheprovider

Write-Host "done: see bench/runs/offline-v2 and bench/runs/ablation-v1"
