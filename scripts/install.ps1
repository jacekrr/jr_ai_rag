#Requires -Version 5.1
param(
    [switch]$SkipModels,
    [switch]$StartQdrant
)

$ErrorActionPreference = "Stop"
# W PowerShell 7 błąd programu (np. docker) ma rzucać wyjątek. Tu sami czytamy kod wyjścia.
if (Get-Variable -Name PSNativeCommandUseErrorActionPreference -ErrorAction SilentlyContinue) {
    $PSNativeCommandUseErrorActionPreference = $false
}
$Root = Split-Path -Parent $PSScriptRoot

$Already = New-Object System.Collections.Generic.List[string]
$Installed = New-Object System.Collections.Generic.List[string]
$Untouched = New-Object System.Collections.Generic.List[string]
$Problems = New-Object System.Collections.Generic.List[string]

$OllamaWingetId = "Ollama.Ollama"
$QdrantImage = "qdrant/qdrant"
$QdrantContainer = "jr-ai-rag-qdrant"
$QdrantRun = "docker run -d --name $QdrantContainer -p 6333:6333 -p 6334:6334 -v ${QdrantContainer}:/qdrant/storage $QdrantImage"

function Show-Summary {
    Write-Host ""
    Write-Host "Już było:"
    if ($Already.Count -eq 0) { Write-Host "- (nic)" }
    else { foreach ($item in $Already) { Write-Host "- $item" } }

    Write-Host ""
    Write-Host "Zainstalowano lub uzupełniono:"
    if ($Installed.Count -eq 0) { Write-Host "- (nic)" }
    else { foreach ($item in $Installed) { Write-Host "- $item" } }

    Write-Host ""
    Write-Host "Nie ruszano:"
    if ($Untouched.Count -eq 0) { Write-Host "- (nic)" }
    else { foreach ($item in $Untouched) { Write-Host "- $item" } }

    if ($Problems.Count -gt 0) {
        Write-Host ""
        Write-Host "Do zrobienia:"
        foreach ($item in $Problems) { Write-Host "- $item" }
    }
}

function Test-LocalHost {
    param([string]$Url)
    try {
        $hostName = ([Uri]$Url).Host
    } catch {
        return $false
    }
    return $hostName -in @("localhost", "127.0.0.1", "::1")
}

function Test-HttpOk {
    param([string]$Url)
    try {
        $response = Invoke-WebRequest -Uri $Url -UseBasicParsing -TimeoutSec 5
        return ($response.StatusCode -ge 200 -and $response.StatusCode -lt 300)
    } catch {
        return $false
    }
}

function Read-DotEnv {
    param([string]$Path)
    $map = @{}
    foreach ($raw in Get-Content -Path $Path) {
        $line = $raw.Trim()
        if ($line -eq "" -or $line.StartsWith("#")) { continue }
        $splitAt = $line.IndexOf("=")
        if ($splitAt -lt 1) { continue }
        $key = $line.Substring(0, $splitAt).Trim()
        $map[$key] = $line.Substring($splitAt + 1).Trim()
    }
    return $map
}

function Find-Python {
    $candidates = @(
        @{ Exe = "python"; Prefix = @() },
        @{ Exe = "py"; Prefix = @("-3.12") },
        @{ Exe = "py"; Prefix = @("-3.11") }
    )
    foreach ($candidate in $candidates) {
        if (-not (Get-Command $candidate.Exe -ErrorAction SilentlyContinue)) { continue }
        & $candidate.Exe @($candidate.Prefix) -c "import sys; raise SystemExit(0 if sys.version_info >= (3, 11) else 1)"
        if ($LASTEXITCODE -ne 0) { continue }
        $version = & $candidate.Exe @($candidate.Prefix) -c "import sys; print('%d.%d.%d' % sys.version_info[:3])"
        return @{
            Exe     = $candidate.Exe
            Prefix  = $candidate.Prefix
            Version = $version.Trim()
        }
    }
    return $null
}

function Update-SessionPath {
    $userPath = [Environment]::GetEnvironmentVariable("Path", "User")
    $machinePath = [Environment]::GetEnvironmentVariable("Path", "Machine")
    $env:Path = "$userPath;$machinePath"
}

function Find-OllamaExe {
    $cmd = Get-Command ollama -ErrorAction SilentlyContinue
    if ($cmd) { return $cmd.Source }
    $candidate = Join-Path $env:LOCALAPPDATA "Programs\Ollama\ollama.exe"
    if (Test-Path $candidate) { return $candidate }
    return $null
}

function Wait-Http {
    param(
        [string]$Url,
        [int]$Attempts = 15
    )
    for ($i = 0; $i -lt $Attempts; $i++) {
        if (Test-HttpOk $Url) { return $true }
        Start-Sleep -Seconds 2
    }
    return $false
}

function Install-PythonDependencies {
    param($Python)
    $venvPython = Join-Path $Root ".venv\Scripts\python.exe"
    $hadVenv = Test-Path $venvPython

    if (Get-Command uv -ErrorAction SilentlyContinue) {
        # uv sync sam dociąga brakujące paczki i nic nie robi, gdy lock się zgadza.
        & uv sync --extra dev
        if ($LASTEXITCODE -ne 0) {
            $Problems.Add("uv sync zakończyło się kodem $LASTEXITCODE.")
            return
        }
        if ($hadVenv) { $Already.Add("zależności Pythona (uv sync)") }
        else { $Installed.Add("zależności Pythona (uv sync)") }
        return
    }

    $Untouched.Add("uv (brak na PATH, użyto venv i pip)")
    if (-not $hadVenv) {
        & $Python.Exe @($Python.Prefix) -m venv (Join-Path $Root ".venv")
        if ($LASTEXITCODE -ne 0) {
            $Problems.Add("Nie udało się utworzyć .venv.")
            return
        }
    }
    & $venvPython -m pip install -e ".[dev]"
    if ($LASTEXITCODE -ne 0) {
        $Problems.Add("pip install zakończyło się kodem $LASTEXITCODE.")
        return
    }
    if ($hadVenv) { $Already.Add("zależności Pythona (venv)") }
    else { $Installed.Add("zależności Pythona (venv)") }
}

function Ensure-EnvFile {
    $envFile = Join-Path $Root ".env"
    $example = Join-Path $Root ".env.example"
    if (Test-Path $envFile) {
        # Istniejący .env może mieć lokalne modele i progi. Kopia by je skasowała.
        $Already.Add(".env")
        return
    }
    if (-not (Test-Path $example)) {
        $Problems.Add("Brak .env.example, nie utworzono .env.")
        return
    }
    Copy-Item $example $envFile
    $Installed.Add(".env (kopia .env.example)")
}

function Test-ModelPresent {
    param(
        [string[]]$ListedNames,
        [string]$Wanted
    )
    foreach ($name in $ListedNames) {
        if ($name -eq $Wanted -or $name.StartsWith("${Wanted}:")) { return $true }
    }
    return $false
}

function Install-OllamaAndModels {
    param([hashtable]$Config)
    $baseUrl = "http://127.0.0.1:11434"
    if ($Config.OLLAMA_BASE_URL) { $baseUrl = $Config.OLLAMA_BASE_URL.TrimEnd("/") }

    $up = Test-HttpOk $baseUrl
    if ($up) {
        $Already.Add("Ollama ($baseUrl)")
    } elseif (-not (Test-LocalHost $baseUrl)) {
        $Problems.Add("Ollama nie odpowiada na $baseUrl. To nie jest adres lokalny, więc skrypt jej nie instaluje.")
    } else {
        $exe = Find-OllamaExe
        if (-not $exe) {
            if (-not (Get-Command winget -ErrorAction SilentlyContinue)) {
                $Problems.Add("Brak Ollama i brak winget. Zainstaluj Ollama ze strony https://ollama.com/download")
            } else {
                & winget install --id $OllamaWingetId --exact --source winget --silent `
                    --accept-package-agreements --accept-source-agreements --disable-interactivity
                if ($LASTEXITCODE -ne 0) {
                    $Problems.Add("winget install --id $OllamaWingetId nie powiódł się (kod $LASTEXITCODE).")
                } else {
                    $Installed.Add("Ollama (winget $OllamaWingetId)")
                    Update-SessionPath
                    $exe = Find-OllamaExe
                    if (-not $exe) {
                        $Problems.Add("Ollama jest zainstalowana, ale w tej sesji nie widać ollama.exe. Otwórz nowe okno terminala i uruchom skrypt ponownie.")
                    }
                }
            }
        } else {
            $Already.Add("program Ollama")
        }

        if ($exe -and -not (Test-HttpOk $baseUrl)) {
            # Sam instalator nie zawsze zdąży uruchomić serwer. ollama serve trzyma API na porcie 11434.
            Start-Process -FilePath $exe -ArgumentList "serve" -WindowStyle Hidden
            $up = Wait-Http $baseUrl
            if ($up) { $Installed.Add("serwer Ollama") }
            else { $Problems.Add("Ollama jest zainstalowana, ale $baseUrl nie odpowiada.") }
        } elseif ($exe) {
            $up = $true
        }
    }

    if (-not $up) { return }
    if ($SkipModels) {
        $Untouched.Add("modele Ollama (-SkipModels)")
        return
    }

    $ollamaCmd = Find-OllamaExe
    if (-not $ollamaCmd) { $ollamaCmd = "ollama" }
    $rawList = & $ollamaCmd list
    if ($LASTEXITCODE -ne 0) {
        $Problems.Add("ollama list zakończyło się kodem $LASTEXITCODE.")
        return
    }
    $listed = @()
    foreach ($row in @($rawList)) {
        $name = ($row -split "\s+", 2)[0]
        if ($name -and $name -ne "NAME") { $listed += $name }
    }

    $wanted = @(@($Config.OLLAMA_LLM_MODEL, $Config.OLLAMA_EMBED_MODEL) | Where-Object { $_ } | Select-Object -Unique)
    if (-not $wanted) {
        $Problems.Add("W .env brak OLLAMA_LLM_MODEL i OLLAMA_EMBED_MODEL.")
        return
    }
    foreach ($model in $wanted) {
        if (Test-ModelPresent $listed $model) {
            $Already.Add("model $model")
            continue
        }
        & $ollamaCmd pull $model
        if ($LASTEXITCODE -ne 0) {
            $Problems.Add("ollama pull $model zakończyło się kodem $LASTEXITCODE.")
        } else {
            $Installed.Add("model $model")
        }
    }
}

function Ensure-Qdrant {
    param([hashtable]$Config)
    $baseUrl = "http://127.0.0.1:6333"
    if ($Config.QDRANT_URL) { $baseUrl = $Config.QDRANT_URL.TrimEnd("/") }
    $healthUrl = "$baseUrl/healthz"

    if (Test-HttpOk $healthUrl) {
        $Already.Add("Qdrant ($healthUrl)")
        return
    }
    if (-not (Test-LocalHost $baseUrl)) {
        $Problems.Add("Qdrant nie odpowiada na $healthUrl. To nie jest adres lokalny, więc skrypt go nie uruchamia.")
        return
    }
    if (-not $StartQdrant) {
        $Untouched.Add("Qdrant (dodaj -StartQdrant, gdy Docker działa)")
        $Problems.Add("Qdrant nie odpowiada na $healthUrl. Docker nie jest instalowany automatycznie. Gdy Docker działa: $QdrantRun")
        return
    }
    if (-not (Get-Command docker -ErrorAction SilentlyContinue)) {
        $Untouched.Add("Docker")
        $Problems.Add("Brak polecenia docker. Zainstaluj Docker Desktop ręcznie, potem uruchom skrypt z -StartQdrant. Polecenie: $QdrantRun")
        return
    }

    $listed = docker ps -a --format "{{.Names}}"
    if ($LASTEXITCODE -ne 0) {
        $Problems.Add("Docker jest na PATH, ale demon nie odpowiada. Uruchom Docker Desktop i powtórz skrypt z -StartQdrant.")
        return
    }
    $names = @()
    if ($listed) { $names = @($listed) }
    if ($names -contains $QdrantContainer) {
        docker start $QdrantContainer | Out-Null
    } else {
        docker run -d --name $QdrantContainer -p 6333:6333 -p 6334:6334 -v "${QdrantContainer}:/qdrant/storage" $QdrantImage | Out-Null
    }
    if ($LASTEXITCODE -ne 0) {
        $Problems.Add("Nie udało się uruchomić kontenera $QdrantContainer.")
        return
    }
    if (Wait-Http $healthUrl) { $Installed.Add("Qdrant ($QdrantContainer)") }
    else { $Problems.Add("Kontener wystartował, ale $healthUrl nadal nie odpowiada.") }
}

$failed = $false
$pushed = $false
try {
    Push-Location $Root
    $pushed = $true
    $python = Find-Python
    if (-not $python) {
        $Problems.Add("Brak Pythona 3.11 lub nowszego na PATH (python albo py -3.11). Zainstaluj go z https://www.python.org/downloads/ i zaznacz dodanie do PATH. Skrypt nie pobiera Pythona sam.")
        $failed = $true
    } else {
        $Already.Add("Python $($python.Version)")
        Install-PythonDependencies $python
        Ensure-EnvFile
        $envFile = Join-Path $Root ".env"
        if (Test-Path $envFile) {
            $config = Read-DotEnv $envFile
            Install-OllamaAndModels $config
            Ensure-Qdrant $config
        }
        if ($Problems.Count -gt 0) { $failed = $true }
    }
} catch {
    $Problems.Add($_.Exception.Message)
    $failed = $true
} finally {
    if ($pushed) { Pop-Location }
    Show-Summary
}

if ($failed) { exit 1 }
exit 0


<#
.SYNOPSIS
    Sprawdza i uzupełnia lokalne środowisko asystenta na Windows.

.DESCRIPTION
    Skrypt jest idempotentny: każdy składnik najpierw sprawdza, a instalacja
    rusza tylko przy braku. Pliku .env nie nadpisuje. Pythona i Dockera nie
    pobiera. Qdrant w kontenerze startuje wyłącznie z przełącznikiem -StartQdrant.

.EXAMPLE
    powershell -ExecutionPolicy Bypass -File .\scripts\install.ps1

.EXAMPLE
    powershell -ExecutionPolicy Bypass -File .\scripts\install.ps1 -SkipModels

.EXAMPLE
    powershell -ExecutionPolicy Bypass -File .\scripts\install.ps1 -StartQdrant
#>
