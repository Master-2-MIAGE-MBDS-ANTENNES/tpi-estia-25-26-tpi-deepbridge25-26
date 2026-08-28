param(
    [string]$LabelsCsv = "artifacts\manual-review-v1\training_ready_manual_ai_labels.csv",
    [string]$OutDir = "outputs\training\manual-ai-dicom-cnn-long-v1",
    [string]$TaskName = "DeepBridge-DicomCnn-Long",
    [int]$Epochs = 30,
    [int]$BatchSize = 4,
    [int]$ImageSize = 224,
    [int]$Patience = 8,
    [double]$MinDelta = 0.001,
    [int]$PlateauPatience = 3,
    [int]$Seed = 42
)

$ErrorActionPreference = "Stop"

$repo = (Resolve-Path (Join-Path $PSScriptRoot "..\..")).Path
$pythonw = Join-Path $repo ".runtime\python311-embed\pythonw.exe"
$trainScript = Join-Path $repo "LLM\training\train_ternary_dicom_cnn.py"
$outPath = Join-Path $repo $OutDir
New-Item -ItemType Directory -Force -Path $outPath | Out-Null

$stdout = Join-Path $outPath "train.log"
$stderr = Join-Path $outPath "train.err.log"
$exitCode = Join-Path $outPath "train.exitcode"
$cmdFile = Join-Path $outPath "run_training.cmd"
$taskFile = Join-Path $outPath "scheduled_task.txt"

$systemRoot = if ($env:SystemRoot) { $env:SystemRoot } else { $env:WINDIR }
$programFiles = $env:ProgramFiles
$cudaPath = $env:CUDA_PATH
$cleanPathParts = @(
    (Join-Path $repo ".runtime\python311-embed")
    if ($systemRoot) {
        Join-Path $systemRoot "System32"
        $systemRoot
        Join-Path $systemRoot "System32\Wbem"
        Join-Path $systemRoot "System32\WindowsPowerShell\v1.0"
    }
    if ($programFiles) {
        Join-Path $programFiles "NVIDIA Corporation\NVSMI"
    }
    if ($cudaPath) {
        Join-Path $cudaPath "bin"
    }
) | Where-Object { Test-Path $_ }
$cleanPath = ($cleanPathParts -join ";")

$argsLine = @(
    "`"$trainScript`"",
    "--labels-csv", "`"$(Join-Path $repo $LabelsCsv)`"",
    "--out-dir", "`"$outPath`"",
    "--epochs", "$Epochs",
    "--batch-size", "$BatchSize",
    "--image-size", "$ImageSize",
    "--split-by-patient",
    "--require-cuda",
    "--patience", "$Patience",
    "--min-delta", "$MinDelta",
    "--lr-scheduler", "plateau",
    "--plateau-patience", "$PlateauPatience",
    "--seed", "$Seed"
) -join " "

$cmdLines = @(
    "@echo off",
    "set `"PATH=$cleanPath`"",
    "cd /d `"$repo`"",
    "`"$pythonw`" $argsLine 1> `"$stdout`" 2> `"$stderr`"",
    "echo %ERRORLEVEL%> `"$exitCode`""
)
$cmdLines | Set-Content -Path $cmdFile -Encoding ASCII

$runAt = (Get-Date).AddMinutes(5).ToString("HH:mm")
$taskPath = $TaskName
$taskPath | Set-Content -Path $taskFile -Encoding UTF8

schtasks.exe /Create /TN $taskPath /TR "`"$cmdFile`"" /SC ONCE /ST $runAt /F | Out-Null
schtasks.exe /Run /TN $taskPath | Out-Null

[pscustomobject]@{
    task = $taskPath
    out_dir = $outPath
    stdout = $stdout
    stderr = $stderr
    exit_code = $exitCode
    command = $cmdFile
}
