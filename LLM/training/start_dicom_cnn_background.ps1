param(
    [string]$LabelsCsv = "artifacts\manual-review-v1\training_ready_manual_ai_labels.csv",
    [string]$OutDir = "outputs\training\manual-ai-dicom-cnn-long-v1",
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
$python = Join-Path $repo ".runtime\python311-embed\python.exe"
$script = Join-Path $repo "LLM\training\train_ternary_dicom_cnn.py"
$outPath = Join-Path $repo $OutDir
New-Item -ItemType Directory -Force -Path $outPath | Out-Null

$stdout = Join-Path $outPath "train.log"
$stderr = Join-Path $outPath "train.err.log"
$pidFile = Join-Path $outPath "train.pid"
$commandFile = Join-Path $outPath "train_command.txt"
$cmdFile = Join-Path $outPath "run_training.cmd"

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

$trainingArgs = @(
    "`"$script`"",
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
)

$pythonCommand = "`"$python`" " + ($trainingArgs -join " ")
$cmdLines = @(
    "@echo off",
    "set `"PATH=$cleanPath`"",
    "cd /d `"$repo`"",
    "$pythonCommand 1> `"$stdout`" 2> `"$stderr`""
)
$cmdLines | Set-Content -Path $cmdFile -Encoding ASCII
$pythonCommand | Set-Content -Path $commandFile -Encoding UTF8

$psi = New-Object System.Diagnostics.ProcessStartInfo
$psi.FileName = "cmd.exe"
$psi.Arguments = "/d /c `"$cmdFile`""
$psi.WorkingDirectory = $repo
$psi.UseShellExecute = $false
$psi.CreateNoWindow = $true
$psi.WindowStyle = [System.Diagnostics.ProcessWindowStyle]::Hidden
$process = [System.Diagnostics.Process]::Start($psi)
$process.Id | Set-Content -Path $pidFile -Encoding ASCII

[pscustomobject]@{
    pid = $process.Id
    out_dir = $outPath
    stdout = $stdout
    stderr = $stderr
    command = $commandFile
    cmd = $cmdFile
}
