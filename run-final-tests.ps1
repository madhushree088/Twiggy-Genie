param(
    [double]$M6DelaySeconds = 2,
    [string]$ReportPath = "",
    [switch]$SkipM6Evaluation,
    [string]$ExistingM6ReportPath = ""
)

$ErrorActionPreference = "Stop"
$projectRoot = Split-Path -Parent $MyInvocation.MyCommand.Path
$backendDir = Join-Path $projectRoot "backend"
$frontendDir = Join-Path $projectRoot "frontend"
$python = Join-Path $backendDir ".venv\Scripts\python.exe"
$npm = (Get-Command npm.cmd -ErrorAction Stop).Source
$node = (Get-Command node.exe -ErrorAction Stop).Source
$runId = [guid]::NewGuid().ToString("N")
$tempDir = Join-Path $env:TEMP "TwiggyGenieFinalTests-$runId"
$null = New-Item -ItemType Directory -Path $tempDir
if ([string]::IsNullOrWhiteSpace($ReportPath)) {
    $ReportPath = Join-Path $projectRoot ("test-report-" + (Get-Date -Format "yyyyMMdd-HHmmss") + ".md")
}

$script:Results = New-Object System.Collections.Generic.List[object]
$serverProcesses = New-Object System.Collections.Generic.List[object]
$schema = ""
$databaseUrl = ""
$schemaReady = $false
$script:M6Summary = $null
$script:M6SourcePath = ""
$originalEnvironment = @{
    DATABASE_URL = $env:DATABASE_URL
    PYTHONPATH = $env:PYTHONPATH
    MCP_SERVER_URL = $env:MCP_SERVER_URL
    TWIGGY_TEST_CORS_ORIGIN = $env:TWIGGY_TEST_CORS_ORIGIN
    VITE_API_BASE_URL = $env:VITE_API_BASE_URL
    PLAYWRIGHT_BASE_URL = $env:PLAYWRIGHT_BASE_URL
    PLAYWRIGHT_API_URL = $env:PLAYWRIGHT_API_URL
    PLAYWRIGHT_REPORT_PATH = $env:PLAYWRIGHT_REPORT_PATH
    PLAYWRIGHT_OUTPUT_DIR = $env:PLAYWRIGHT_OUTPUT_DIR
}

function Add-Result {
    param(
        [string]$Name,
        [ValidateSet("PASS", "FAIL", "SKIPPED")][string]$Status,
        [string]$Reason = ""
    )
    $script:Results.Add([pscustomobject]@{
        Name = $Name
        Status = $Status
        Reason = $Reason
    })
}

function Get-FreePort {
    $listener = New-Object System.Net.Sockets.TcpListener([System.Net.IPAddress]::Loopback, 0)
    $listener.Start()
    $port = ([System.Net.IPEndPoint]$listener.LocalEndpoint).Port
    $listener.Stop()
    return $port
}

function Wait-ForHttp {
    param([string]$Url, [System.Diagnostics.Process]$Process, [int]$TimeoutSeconds = 60)
    $deadline = [DateTime]::UtcNow.AddSeconds($TimeoutSeconds)
    while ([DateTime]::UtcNow -lt $deadline) {
        if ($Process.HasExited) {
            return $false
        }
        try {
            $response = Invoke-WebRequest -Uri $Url -UseBasicParsing -TimeoutSec 3
            if ($response.StatusCode -ge 200 -and $response.StatusCode -lt 300) {
                return $true
            }
        } catch {
            Start-Sleep -Milliseconds 500
        }
    }
    return $false
}

function Get-ErrorSummary {
    param([string]$Path)
    if (-not (Test-Path $Path)) { return "No detailed output was produced." }
    $line = Get-Content $Path | Where-Object { $_.Trim() } | Select-Object -Last 1
    if ($line) { return $line.Trim() }
    return "No detailed output was produced."
}

function Add-M6Results {
    param($Evaluation, [string]$Label = "", [string]$ServerLogPath = "")
    foreach ($intent in $Evaluation.results) {
        $name = "M6 intent $($intent.id)$Label"
        if ($intent.status -eq "success") {
            Add-Result $name "PASS"
        } elseif ($intent.error_type -eq "rate_limit") {
            $retry = if ($null -ne $intent.retry_after) { "Retry-After: $($intent.retry_after)" } else { "Retry-After not provided" }
            Add-Result $name "SKIPPED" "Groq HTTP 429 at $($intent.rate_limit_stage); $retry."
        } else {
            $detail = if ($intent.error_detail) {
                $intent.error_detail
            } elseif ($intent.constraint_violations) {
                "Constraint violations: $($intent.constraint_violations -join '; ')"
            } elseif ($intent.error_type) {
                $intent.error_type
            } elseif ($intent.http_status) {
                "HTTP $($intent.http_status)"
            } else {
                "Intent did not satisfy its M6 expectations."
            }
            if ($intent.http_status -and $intent.error_id) {
                $detail = "HTTP $($intent.http_status) (error id $($intent.error_id)): $detail"
                if ($ServerLogPath -and (Test-Path $ServerLogPath)) {
                    $serverLogText = Get-Content -Raw $ServerLogPath
                    $errorIndex = $serverLogText.IndexOf("error_id=$($intent.error_id)", [StringComparison]::OrdinalIgnoreCase)
                    if ($errorIndex -ge 0) {
                        $contextLength = [Math]::Min(16000, $serverLogText.Length - $errorIndex)
                        $errorContext = $serverLogText.Substring($errorIndex, $contextLength)
                        if ($errorContext -match 'Error code:\s*413') {
                            if ($errorContext -match 'Limit\s+(\d+),\s+Requested\s+(\d+)') {
                                $detail += " Upstream Groq returned HTTP 413: token-per-minute limit $($Matches[1]), request $($Matches[2]) tokens."
                            } else {
                                $detail += " Upstream Groq returned HTTP 413 for a token-per-minute request limit."
                            }
                        }
                    }
                }
            }
            Add-Result $name "FAIL" "M6 evaluation failed: $detail"
        }
    }
}

function Restore-EnvironmentValue {
    param([string]$Name, [string]$Value)
    if ($null -eq $Value) {
        Remove-Item "Env:$Name" -ErrorAction SilentlyContinue
    } else {
        Set-Item "Env:$Name" $Value
    }
}

$backendXml = Join-Path $tempDir "backend-junit.xml"
$backendLog = Join-Path $tempDir "backend-pytest.log"
$compileLog = Join-Path $tempDir "backend-compile.log"
$frontendLog = Join-Path $tempDir "frontend-tests.log"
$buildLog = Join-Path $tempDir "frontend-build.log"
$browserReport = Join-Path $tempDir "playwright.json"
$m6Report = Join-Path $tempDir "m6-results.json"
$m6Log = Join-Path $tempDir "m6-evaluation.log"
$backendOut = Join-Path $tempDir "backend-server.out.log"
$backendErr = Join-Path $tempDir "backend-server.err.log"
$frontendOut = Join-Path $tempDir "frontend-server.out.log"
$frontendErr = Join-Path $tempDir "frontend-server.err.log"

try {
    if (-not (Test-Path $python)) {
        Add-Result "Test database provisioning" "FAIL" "Backend virtual environment Python was not found."
    } else {
        $env:PYTHONPATH = $backendDir
        Push-Location $backendDir
        try {
            $provisionOutput = & $python scripts\test_database.py provision 2>&1
            $provisionExit = $LASTEXITCODE
        } finally {
            Pop-Location
        }
        if ($provisionExit -eq 0) {
            $provision = ($provisionOutput -join [Environment]::NewLine) | ConvertFrom-Json
            $schema = [string]$provision.schema
            $databaseUrl = [string]$provision.database_url
            if ($schema -notmatch '^twiggy_test_[0-9a-f]{12}$') {
                Add-Result "Test database provisioning" "FAIL" "Provisioner returned a schema outside the guarded test namespace."
            } else {
                $schemaReady = $true
                Add-Result "Test database provisioning" "PASS" "Created an isolated PostgreSQL schema; production/public tables are not in the test search path."
                $env:DATABASE_URL = $databaseUrl
                $env:PYTHONPATH = $backendDir

                Push-Location $backendDir
                try {
                    $seedOutput = & $python scripts\test_database.py seed 2>&1
                    $seedExit = $LASTEXITCODE
                } finally {
                    Pop-Location
                }
                if ($seedExit -eq 0) {
                    $seed = ($seedOutput -join [Environment]::NewLine) | ConvertFrom-Json
                    Add-Result "Isolated catalog seed" "PASS" "Loaded $($seed.restaurants) restaurants and $($seed.dishes) dishes into the isolated schema."
                } else {
                    Add-Result "Isolated catalog seed" "FAIL" ($seedOutput -join " ")
                    $schemaReady = $false
                }
            }
        } else {
            Add-Result "Test database provisioning" "FAIL" ($provisionOutput -join " ")
        }
    }

    if ($schemaReady) {
        Push-Location $backendDir
        try {
            & $python -m compileall -q src tests scripts 2>&1 | Tee-Object -FilePath $compileLog
            $compileExit = $LASTEXITCODE
        } finally {
            Pop-Location
        }
        if ($compileExit -eq 0) {
            Add-Result "Backend compile" "PASS" "Python source, tests, and support scripts compile."
        } else {
            Add-Result "Backend compile" "FAIL" (Get-ErrorSummary $compileLog)
        }

        $testArguments = @("-m", "pytest", "-q", "-p", "no:cacheprovider", "--junitxml=$backendXml")
        Push-Location $backendDir
        try {
            & $python @testArguments 2>&1 | Tee-Object -FilePath $backendLog
            $pytestExit = $LASTEXITCODE
        } finally {
            Pop-Location
        }
        if (Test-Path $backendXml) {
            try {
                [xml]$junit = Get-Content -Raw $backendXml
                foreach ($case in $junit.SelectNodes("//testcase")) {
                    $failure = $case.SelectSingleNode("failure")
                    $errorNode = $case.SelectSingleNode("error")
                    $skipped = $case.SelectSingleNode("skipped")
                    if ($failure) {
                        Add-Result "$($case.classname).$($case.name)" "FAIL" ([string]$failure.message)
                    } elseif ($errorNode) {
                        Add-Result "$($case.classname).$($case.name)" "FAIL" ([string]$errorNode.message)
                    } elseif ($skipped) {
                        Add-Result "$($case.classname).$($case.name)" "SKIPPED" ([string]$skipped.message)
                    } else {
                        Add-Result "$($case.classname).$($case.name)" "PASS"
                    }
                }
            } catch {
                Add-Result "Backend pytest report parsing" "FAIL" $_.Exception.Message
            }
        }
        if ($pytestExit -ne 0 -and -not (Test-Path $backendXml)) {
            Add-Result "Backend pytest" "FAIL" (Get-ErrorSummary $backendLog)
        }
    } else {
        Add-Result "Backend compile" "SKIPPED" "No isolated test schema was provisioned."
        Add-Result "Backend pytest" "SKIPPED" "Skipped to prevent database tests from touching a non-test schema."
    }

    Push-Location $frontendDir
    try {
        & $npm test 2>&1 | Tee-Object -FilePath $frontendLog
        $frontendExit = $LASTEXITCODE
    } finally {
        Pop-Location
    }
    $nodeCases = Get-Content $frontendLog | Where-Object { $_ -match '^(ok|not ok) \d+ - ' }
    foreach ($line in $nodeCases) {
        if ($line -match '^ok \d+ - (.+)$') {
            Add-Result "Frontend: $($Matches[1])" "PASS"
        } elseif ($line -match '^not ok \d+ - (.+)$') {
            Add-Result "Frontend: $($Matches[1])" "FAIL" "Node test runner reported a failure."
        }
    }
    if ($frontendExit -ne 0 -and $nodeCases.Count -eq 0) {
        Add-Result "Frontend tests" "FAIL" (Get-ErrorSummary $frontendLog)
    }

    Push-Location $frontendDir
    try {
        & $npm run build 2>&1 | Tee-Object -FilePath $buildLog
        $buildExit = $LASTEXITCODE
    } finally {
        Pop-Location
    }
    if ($buildExit -eq 0) {
        Add-Result "Frontend production build" "PASS" "Vite production build completed."
    } else {
        Add-Result "Frontend production build" "FAIL" (Get-ErrorSummary $buildLog)
    }

    if ($schemaReady) {
        $backendPort = Get-FreePort
        $frontendPort = Get-FreePort
        $backendUrl = "http://127.0.0.1:$backendPort"
        $frontendUrl = "http://127.0.0.1:$frontendPort"
        $env:MCP_SERVER_URL = "$backendUrl/mcp"
        $env:TWIGGY_TEST_CORS_ORIGIN = $frontendUrl
        $backendArgs = @(
            "-m", "uvicorn", "scripts.final_test_server:app",
            "--host", "127.0.0.1", "--port", [string]$backendPort
        )
        $backendProcess = Start-Process -FilePath $python -ArgumentList $backendArgs `
            -WorkingDirectory $backendDir -PassThru -NoNewWindow `
            -RedirectStandardOutput $backendOut -RedirectStandardError $backendErr
        $serverProcesses.Add($backendProcess)
        if (Wait-ForHttp "$backendUrl/health/database" $backendProcess) {
            Add-Result "Isolated backend startup and database health" "PASS"

            $env:VITE_API_BASE_URL = $backendUrl
            $frontendArgs = @(
                "node_modules\vite\bin\vite.js", "--host", "127.0.0.1",
                "--port", [string]$frontendPort, "--strictPort"
            )
            $frontendProcess = Start-Process -FilePath $node -ArgumentList $frontendArgs `
                -WorkingDirectory $frontendDir -PassThru -NoNewWindow `
                -RedirectStandardOutput $frontendOut -RedirectStandardError $frontendErr
            $serverProcesses.Add($frontendProcess)
            if (Wait-ForHttp $frontendUrl $frontendProcess) {
                Add-Result "Isolated frontend startup" "PASS"
                $env:PLAYWRIGHT_BASE_URL = $frontendUrl
                $env:PLAYWRIGHT_API_URL = $backendUrl
                $env:PLAYWRIGHT_REPORT_PATH = $browserReport
                $env:PLAYWRIGHT_OUTPUT_DIR = Join-Path $tempDir "playwright-output"

                Push-Location $frontendDir
                try {
                    & $npm run test:e2e 2>&1 | Tee-Object -FilePath (Join-Path $tempDir "playwright.log")
                    $browserExit = $LASTEXITCODE
                } finally {
                    Pop-Location
                }
                if (Test-Path $browserReport) {
                    try {
                        $pwReport = Get-Content -Raw $browserReport | ConvertFrom-Json
                        foreach ($suite in $pwReport.suites) {
                            foreach ($spec in $suite.specs) {
                                foreach ($case in $spec.tests) {
                                    $caseResult = $case.results | Select-Object -Last 1
                                    $caseName = "$($spec.title) [$($case.projectName)]"
                                    if ($caseResult.status -eq "passed") {
                                        Add-Result "Browser: $caseName" "PASS"
                                    } elseif ($caseResult.status -eq "skipped") {
                                        Add-Result "Browser: $caseName" "SKIPPED" "Playwright marked this case skipped."
                                    } else {
                                        $reason = if ($caseResult.error.message) { $caseResult.error.message } else { "Playwright status: $($caseResult.status)" }
                                        Add-Result "Browser: $caseName" "FAIL" $reason
                                    }
                                }
                            }
                        }
                    } catch {
                        Add-Result "Browser E2E report parsing" "FAIL" $_.Exception.Message
                    }
                }
                if ($browserExit -ne 0 -and -not (Test-Path $browserReport)) {
                    Add-Result "Browser E2E" "FAIL" (Get-ErrorSummary (Join-Path $tempDir "playwright.log"))
                }
            } else {
                Add-Result "Isolated frontend startup" "FAIL" "Vite did not become ready; see $frontendOut and $frontendErr."
                Add-Result "Browser E2E" "SKIPPED" "Frontend server failed to start."
            }
        } else {
            $serverReason = "Backend did not become ready; see $backendOut and $backendErr."
            Add-Result "Isolated backend startup and database health" "FAIL" $serverReason
            Add-Result "Isolated frontend startup" "SKIPPED" "Backend was unavailable."
            Add-Result "Browser E2E" "SKIPPED" "Backend was unavailable."
        }

        $groqCheck = & $python -c "import os; from src.config import GROQ_MODEL; print('configured' if os.getenv('GROQ_API_KEY') else 'missing')" 2>&1
        if ($SkipM6Evaluation) {
            if (-not [string]::IsNullOrWhiteSpace($ExistingM6ReportPath) -and (Test-Path $ExistingM6ReportPath)) {
                try {
                    $m6 = Get-Content -Raw $ExistingM6ReportPath | ConvertFrom-Json
                    if ($m6.results.Count -ne 25) {
                        throw "The supplied M6 report does not contain exactly 25 intent results."
                    }
                    $script:M6Summary = $m6
                    $script:M6SourcePath = $ExistingM6ReportPath
                    $priorServerLog = Join-Path (Split-Path -Parent $ExistingM6ReportPath) "backend-server.err.log"
                    Add-M6Results $m6 " (prior run)" $priorServerLog
                    Add-Result "M6 live evaluation this run" "SKIPPED" "Live Groq requests were explicitly skipped; the prior 25-intent report was included."
                } catch {
                    Add-Result "M6 prior report" "FAIL" $_.Exception.Message
                }
            } else {
                Add-Result "M6 real Groq evaluation" "SKIPPED" "Live Groq evaluation was explicitly skipped."
            }
        } elseif (($groqCheck -join "").Trim() -eq "configured") {
            $env:PLAYWRIGHT_BASE_URL = $frontendUrl
            Push-Location $backendDir
            try {
                & $python scripts\run_m6_evaluation.py --base-url $backendUrl `
                    --report-path $m6Report --delay-seconds $M6DelaySeconds 2>&1 |
                    Tee-Object -FilePath $m6Log
                $m6Exit = $LASTEXITCODE
            } finally {
                Pop-Location
            }
            if (Test-Path $m6Report) {
                $m6 = Get-Content -Raw $m6Report | ConvertFrom-Json
                $script:M6Summary = $m6
                $script:M6SourcePath = $m6Report
                Add-M6Results $m6 "" $backendErr
                if ($m6Exit -ne 0 -and $m6.non_rate_limit_failures -eq 0 -and $m6.rate_limit_errors -eq 0) {
                    Add-Result "M6 evaluation runner" "FAIL" "Evaluation exited with code $m6Exit."
                }
            } elseif ($script:M6Summary) {
                $reportLines.Add("- M6 real Groq: $($m6Results.Count) intents; $m6Passed passed, $m6Failed failed, $m6RateLimits rate-limited/skipped (HTTP 429).")
                $reportLines.Add("- M6 evidence: $($script:M6SourcePath)")
                $retryValues = @($script:M6Summary.rate_limit_retry_after_seconds | Where-Object { $null -ne $_ } | Select-Object -Unique)
                if ($retryValues.Count -gt 0) {
                    $reportLines.Add("- Groq Retry-After values (seconds): $($retryValues -join ', ').")
                }
            } else {
                Add-Result "M6 real Groq evaluation" "FAIL" (Get-ErrorSummary $m6Log)
            }
        } else {
            Add-Result "M6 real Groq evaluation" "SKIPPED" "No Groq API key is configured in the backend environment."
        }
    } else {
        Add-Result "Isolated backend startup and database health" "SKIPPED" "No isolated test schema was provisioned."
        Add-Result "Isolated frontend startup" "SKIPPED" "No isolated test schema was provisioned."
        Add-Result "Browser E2E" "SKIPPED" "No isolated test schema was provisioned."
        Add-Result "M6 real Groq evaluation" "SKIPPED" "No isolated test database was available."
    }
} catch {
    Add-Result "Test runner" "FAIL" $_.Exception.Message
} finally {
    foreach ($process in $serverProcesses) {
        if (-not $process.HasExited) {
            Stop-Process -Id $process.Id -ErrorAction SilentlyContinue
            $process.WaitForExit(5000)
        }
    }

    Restore-EnvironmentValue "DATABASE_URL" $originalEnvironment.DATABASE_URL
    Restore-EnvironmentValue "PYTHONPATH" $originalEnvironment.PYTHONPATH
    Restore-EnvironmentValue "MCP_SERVER_URL" $originalEnvironment.MCP_SERVER_URL
    Restore-EnvironmentValue "TWIGGY_TEST_CORS_ORIGIN" $originalEnvironment.TWIGGY_TEST_CORS_ORIGIN
    Restore-EnvironmentValue "VITE_API_BASE_URL" $originalEnvironment.VITE_API_BASE_URL
    Restore-EnvironmentValue "PLAYWRIGHT_BASE_URL" $originalEnvironment.PLAYWRIGHT_BASE_URL
    Restore-EnvironmentValue "PLAYWRIGHT_API_URL" $originalEnvironment.PLAYWRIGHT_API_URL
    Restore-EnvironmentValue "PLAYWRIGHT_REPORT_PATH" $originalEnvironment.PLAYWRIGHT_REPORT_PATH
    Restore-EnvironmentValue "PLAYWRIGHT_OUTPUT_DIR" $originalEnvironment.PLAYWRIGHT_OUTPUT_DIR

    if ($schema -match '^twiggy_test_[0-9a-f]{12}$') {
        $env:DATABASE_URL = $databaseUrl
        $env:PYTHONPATH = $backendDir
        Push-Location $backendDir
        try {
            $dropOutput = & $python scripts\test_database.py drop --schema $schema 2>&1
            $dropExit = $LASTEXITCODE
            if ($dropExit -eq 0) {
                Add-Result "Isolated test schema cleanup" "PASS" "Removed only generated schema $schema."
            } else {
                Add-Result "Isolated test schema cleanup" "FAIL" ($dropOutput -join " ")
            }
        } catch {
            Add-Result "Isolated test schema cleanup" "FAIL" $_.Exception.Message
        } finally {
            Pop-Location
            Restore-EnvironmentValue "DATABASE_URL" $originalEnvironment.DATABASE_URL
            Restore-EnvironmentValue "PYTHONPATH" $originalEnvironment.PYTHONPATH
        }
    }
    Restore-EnvironmentValue "DATABASE_URL" $originalEnvironment.DATABASE_URL
    Restore-EnvironmentValue "PYTHONPATH" $originalEnvironment.PYTHONPATH
    Restore-EnvironmentValue "MCP_SERVER_URL" $originalEnvironment.MCP_SERVER_URL
    Restore-EnvironmentValue "TWIGGY_TEST_CORS_ORIGIN" $originalEnvironment.TWIGGY_TEST_CORS_ORIGIN
    Restore-EnvironmentValue "VITE_API_BASE_URL" $originalEnvironment.VITE_API_BASE_URL
    Restore-EnvironmentValue "PLAYWRIGHT_BASE_URL" $originalEnvironment.PLAYWRIGHT_BASE_URL
    Restore-EnvironmentValue "PLAYWRIGHT_API_URL" $originalEnvironment.PLAYWRIGHT_API_URL
    Restore-EnvironmentValue "PLAYWRIGHT_REPORT_PATH" $originalEnvironment.PLAYWRIGHT_REPORT_PATH
    Restore-EnvironmentValue "PLAYWRIGHT_OUTPUT_DIR" $originalEnvironment.PLAYWRIGHT_OUTPUT_DIR
}

$passed = @($script:Results | Where-Object { $_.Status -eq "PASS" }).Count
$failed = @($script:Results | Where-Object { $_.Status -eq "FAIL" }).Count
$skipped = @($script:Results | Where-Object { $_.Status -eq "SKIPPED" }).Count
$decided = $passed + $failed
$successPercent = if ($decided -gt 0) { [Math]::Round(($passed / $decided) * 100, 1) } else { 0 }
$overall = if ($failed -eq 0) { "PASS" } else { "FAIL" }
$m6Results = @($script:Results | Where-Object { $_.Name -like "M6 intent *" })
$m6RateLimits = @($m6Results | Where-Object { $_.Status -eq "SKIPPED" }).Count
$m6Passed = @($m6Results | Where-Object { $_.Status -eq "PASS" }).Count
$m6Failed = @($m6Results | Where-Object { $_.Status -eq "FAIL" }).Count

$reportLines = New-Object System.Collections.Generic.List[string]
$reportLines.Add("# Twiggy Genie final test report")
$reportLines.Add("")
$reportLines.Add("Generated: $(Get-Date -Format 'yyyy-MM-dd HH:mm:ss zzz')")
$reportLines.Add("")
$reportLines.Add("**Overall:** $overall")
$reportLines.Add("**Test-case success rate:** $successPercent% ($passed passed / $decided pass-or-fail; $skipped skipped, excluded from the percentage).")
$reportLines.Add("")
$reportLines.Add("| Test name | Result | Failure reason / notes |")
$reportLines.Add("|---|---|---|")
foreach ($result in $script:Results) {
    $name = ([string]$result.Name).Replace("|", "\|").Replace("`r", " ").Replace("`n", " ")
    $reason = ([string]$result.Reason).Replace("|", "\|").Replace("`r", " ").Replace("`n", " ")
    $reportLines.Add("| $name | $($result.Status) | $reason |")
}
$reportLines.Add("")
$reportLines.Add("## Build and M6 summary")
$reportLines.Add("")
$compileResult = $script:Results | Where-Object { $_.Name -eq "Backend compile" } | Select-Object -Last 1
$buildResult = $script:Results | Where-Object { $_.Name -eq "Frontend production build" } | Select-Object -Last 1
$reportLines.Add("- Backend compile: $($compileResult.Status)")
$reportLines.Add("- Frontend production build: $($buildResult.Status)")
if ($script:M6Summary) {
    $reportLines.Add("- M6 real Groq: $($m6Results.Count) intents; $m6Passed passed, $m6Failed failed, $m6RateLimits rate-limited/skipped (HTTP 429).")
    $reportLines.Add("- M6 evidence: $($script:M6SourcePath)")
    $retryValues = @($script:M6Summary.rate_limit_retry_after_seconds | Where-Object { $null -ne $_ } | Select-Object -Unique)
    if ($retryValues.Count -gt 0) {
        $reportLines.Add("- Groq Retry-After values (seconds): $($retryValues -join ', ').")
    }
} else {
    $reportLines.Add("- M6 real Groq: SKIPPED; see the test table for the reason.")
}
$reportLines.Add("")
$reportLines.Add("## Manual browser checks")
$reportLines.Add("")
$reportLines.Add("- Grant microphone permission and verify English (India) and Hindi/Hinglish speech recognition, including transcript editing before send.")
$reportLines.Add("- Verify spoken replies are audible, language selection is honored, and Stop speaking halts active speech in the target browser.")
$reportLines.Add("- Check microphone permissions and speech behavior in each target browser/device; Playwright cannot validate physical microphone/audio hardware reliably.")
$reportLines.Add("- Confirm notification permission prompts and real browser notifications while an order status changes.")
$reportLines.Add("")
$reportLines.Add("## Isolation and artifacts")
$reportLines.Add("")
$reportLines.Add("- Database tests ran in a unique PostgreSQL schema with no `public` schema in its search path; only that generated schema was removed.")
$reportLines.Add("- Backend JUnit, frontend logs, Playwright JSON, M6 JSON, and server logs are in: $tempDir")

$reportParent = Split-Path -Parent $ReportPath
if ($reportParent -and -not (Test-Path $reportParent)) {
    $null = New-Item -ItemType Directory -Path $reportParent
}
$reportLines | Set-Content -Path $ReportPath -Encoding UTF8

Write-Output ""
Write-Output "Twiggy Genie final tests: $overall"
Write-Output "Pass rate: $successPercent% ($passed passed, $failed failed, $skipped skipped)"
Write-Output "Report: $ReportPath"
Write-Output "Detailed logs: $tempDir"
if ($m6Results.Count -gt 0) {
    Write-Output "M6: $($m6Results.Count) intents; $m6Passed passed, $m6Failed failed, $m6RateLimits Groq rate-limited/skipped"
}
if ($failed -gt 0) { exit 1 }
