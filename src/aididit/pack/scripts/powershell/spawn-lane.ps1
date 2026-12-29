<#
.SYNOPSIS
    Start the next link of an AI Did It lane as a detached Claude Code session.

.DESCRIPTION
    Run from the project root:
      spawn-lane.ps1 -Lane <id> -Link <stage> -PromptFile <path> [-Mode claude|claude-remote] [-DryRun]

    -Lane        lane id, ^[a-z0-9][a-z0-9-]{0,62}$ (case-sensitive)
    -Link        ideate | draft | iterate | deliver | investigate | tidy
    -PromptFile  existing, non-empty file holding the link's prompt (max 32000 chars)
    -Mode        claude (default): claude -p "<prompt>"
                 claude-remote:    claude --remote-control "<lane>-<link>" "<prompt>"
    -DryRun      print one line "DRY-RUN: <bin> <args...>" and exit 0; creates nothing.
                 Newlines in the prompt are shown as \n and \r so the line stays single.

    The claude binary is $env:AIDIDIT_CLAUDE_BIN if set, else `claude` on PATH. Batch shims
    (.cmd/.bat) are refused: cmd.exe re-parses their arguments, which would let prompt text
    act as shell syntax.

    Per-link model routing (optional): when .specify/extensions/aididit/aididit-config.yml has the
    `models`, `link_models`, `model_pins`, `model_bins` and `model_env` sections, the link runs on
    the model it is assigned (else the first non-suspect model in models.default), at that model's
    pin, on that model's binary, with that model's extra environment. The file is read at every
    link start. With no map, nothing changes. A dry run then also prints "DRY-RUN-ENV: NAME=value"
    lines for the environment the child would receive.

    Output on success: SPAWNED lane=<lane> link=<link> pid=<pid> log=<path>
    stdout goes to <link>.log; stderr goes to <link>.err.log beside it, because Start-Process
    cannot send both streams to one file.
    Exit codes: 0 ok, 2 usage/validation error (including a malformed model map),
                3 claude binary not found, 4 the link is assigned a model marked suspect.
    The prompt is encoded as a single argv element; it is never evaluated by a shell.
#>
[CmdletBinding(PositionalBinding = $false)]
param(
    [string]$Lane,
    [string]$Link,
    [string]$PromptFile,
    [string]$Mode = 'claude',
    [switch]$DryRun,
    [Parameter(ValueFromRemainingArguments = $true)]
    [string[]]$UnexpectedArguments
)

Set-StrictMode -Version Latest
$ErrorActionPreference = 'Stop'

$LanePattern = '^[a-z0-9][a-z0-9-]{0,62}\z'
$ValidLinks = @('ideate', 'draft', 'iterate', 'deliver', 'investigate', 'tidy')
$ValidModes = @('claude', 'claude-remote')
$BatchShimExtensions = @('.cmd', '.bat')
$MaxPromptChars = 32000
$LedgerRoot = '.specify/aididit/lanes'
$ExitUsage = 2
$ExitNoClaude = 3
$ExitSuspect = 4
$ConfigFile = '.specify/extensions/aididit/aididit-config.yml'
$ModelSections = @('models', 'link_models', 'model_pins', 'model_bins', 'model_env')
$PinVariables = @('ANTHROPIC_DEFAULT_OPUS_MODEL', 'ANTHROPIC_DEFAULT_SONNET_MODEL', 'ANTHROPIC_DEFAULT_HAIKU_MODEL')
$EntryPattern = '^\s+([A-Za-z0-9][A-Za-z0-9._-]*):\s*(.*)$'
$EnvKeyPattern = '^[A-Za-z0-9_-]+\.[A-Za-z_][A-Za-z0-9_]*$'

function Stop-WithUsage([string]$Message) {
    [Console]::Error.WriteLine("spawn-lane: $Message")
    [Console]::Error.WriteLine('Usage: spawn-lane.ps1 -Lane <id> -Link <stage> -PromptFile <path> [-Mode claude|claude-remote] [-DryRun]')
    exit $ExitUsage
}

function Stop-WithConfigError([string]$Message) {
    [Console]::Error.WriteLine("spawn-lane: ${ConfigFile}: $Message")
    exit $ExitUsage
}

# The model map: one row per "key: value" line of the five model sections.
$ModelRows = [System.Collections.Generic.List[object]]::new()

function Read-ModelMap {
    $path = Join-Path (Get-Location).ProviderPath $ConfigFile
    if (-not (Test-Path -LiteralPath $path -PathType Leaf)) { return }
    $section = ''
    foreach ($raw in [System.IO.File]::ReadAllLines($path)) {
        $line = $raw.TrimEnd("`r")
        if ($line -notmatch '\S' -or $line -match '^\s*#') { continue }
        if ($line -notmatch '^\s') { $section = ($line -split ':', 2)[0]; continue }
        if ($ModelSections -cnotcontains $section) { continue }
        $line = $line -replace '\s#.*$', ''
        if ($line -notmatch $EntryPattern) {
            Stop-WithConfigError "unreadable line in ${section}: '$($line.Trim())' (expected 'key: value')"
        }
        $key = $Matches[1]
        $value = $Matches[2].TrimEnd()
        if ($value -match '^(["''])(.*)\1$') { $value = $Matches[2] }
        switch ($section) {
            'models' {
                if (@('default', 'suspect') -cnotcontains $key) { Stop-WithConfigError "models: unknown key '$key' (use default or suspect)" }
            }
            'link_models' {
                if ($ValidLinks -cnotcontains $key) { Stop-WithConfigError "link_models: '$key' is not a lane link (one of: $($ValidLinks -join ' '))" }
            }
            'model_env' {
                if ($key -notmatch $EnvKeyPattern) { Stop-WithConfigError "model_env: key '$key' must be <model>.<NAME>" }
            }
        }
        $ModelRows.Add([pscustomobject]@{ Section = $section; Key = $key; Value = $value })
    }
}

# The value of one row, or an empty string when there is no such row.
function Get-ModelMapValue([string]$Section, [string]$Key) {
    foreach ($row in $ModelRows) {
        if ($row.Section -ceq $Section -and $row.Key -ceq $Key) { return $row.Value }
    }
    return ''
}

# A comma-separated value as trimmed, non-empty items.
function Get-ModelList([string]$Section, [string]$Key) {
    return @((Get-ModelMapValue $Section $Key) -split ',' | ForEach-Object { $_.Trim() } | Where-Object { $_ })
}

function Test-ModelKnown([string]$Model) {
    foreach ($row in $ModelRows) {
        if (@('model_pins', 'model_bins') -ccontains $row.Section -and $row.Key -ceq $Model) { return $true }
        if ($row.Section -ceq 'model_env' -and $row.Key.Substring(0, $row.Key.IndexOf('.')) -ceq $Model) { return $true }
    }
    return $false
}

# Encodes one argument so the child's argv parser (Windows CommandLineToArgvW rules, which
# .NET also applies on Unix) yields exactly the original string.
function ConvertTo-ArgvToken([string]$Value) {
    if ($Value.Length -gt 0 -and $Value -notmatch '[\s"]') { return $Value }
    $builder = [System.Text.StringBuilder]::new('"')
    $pendingBackslashes = 0
    foreach ($character in $Value.ToCharArray()) {
        if ($character -eq [char]'\') { $pendingBackslashes++; continue }
        $repeat = if ($character -eq [char]'"') { 2 * $pendingBackslashes + 1 } else { $pendingBackslashes }
        [void]$builder.Append([char]'\', $repeat).Append($character)
        $pendingBackslashes = 0
    }
    [void]$builder.Append([char]'\', 2 * $pendingBackslashes).Append([char]'"')
    return $builder.ToString()
}

if ($UnexpectedArguments) { Stop-WithUsage "unknown argument: $($UnexpectedArguments -join ' ')" }
if ([string]::IsNullOrEmpty($Lane)) { Stop-WithUsage '-Lane is required' }
if ([string]::IsNullOrEmpty($Link)) { Stop-WithUsage '-Link is required' }
if ([string]::IsNullOrEmpty($PromptFile)) { Stop-WithUsage '-PromptFile is required' }
if ($Lane -cnotmatch $LanePattern) { Stop-WithUsage "invalid lane id '$Lane' (must match ^[a-z0-9][a-z0-9-]{0,62}$)" }
if ($ValidLinks -cnotcontains $Link) { Stop-WithUsage "invalid link '$Link' (one of: $($ValidLinks -join ' '))" }
if ($ValidModes -cnotcontains $Mode) { Stop-WithUsage "invalid mode '$Mode' (claude or claude-remote)" }
if (-not (Test-Path -LiteralPath $PromptFile -PathType Leaf)) { Stop-WithUsage "prompt file not found: $PromptFile" }

$promptPath = (Resolve-Path -LiteralPath $PromptFile).ProviderPath
$prompt = [System.IO.File]::ReadAllText($promptPath).TrimEnd("`r", "`n")
if ($prompt.Length -eq 0) { Stop-WithUsage "prompt file is empty: $PromptFile" }
if ($prompt.Length -gt $MaxPromptChars) { Stop-WithUsage "prompt exceeds $MaxPromptChars characters" }

$claudeBin = if ($env:AIDIDIT_CLAUDE_BIN) { $env:AIDIDIT_CLAUDE_BIN } else { 'claude' }

# Per-link model routing: an explicit assignment, else the first non-suspect default, else nothing
# (the global binary, as before). The map is read here, at every link start, and never cached.
$childEnv = [System.Collections.Generic.List[string]]::new()
Read-ModelMap
$suspects = Get-ModelList 'models' 'suspect'
$model = Get-ModelMapValue 'link_models' $Link
if ($model) {
    if ($suspects -ccontains $model) {
        [Console]::Error.WriteLine("spawn-lane: link '$Link' is assigned model '$model', which is marked suspect in $ConfigFile; clear it (models.suspect) or assign another model")
        exit $ExitSuspect
    }
} else {
    $model = Get-ModelList 'models' 'default' | Where-Object { $suspects -cnotcontains $_ } | Select-Object -First 1
}
if ($model) {
    if (-not (Test-ModelKnown $model)) {
        Stop-WithConfigError "model '$model' (used by link '$Link') has no entry in model_pins, model_bins or model_env"
    }
    $pin = Get-ModelMapValue 'model_pins' $model
    if ($pin) { foreach ($variable in $PinVariables) { $childEnv.Add("$variable=$pin") } }
    $routedBin = Get-ModelMapValue 'model_bins' $model
    if ($routedBin) { $claudeBin = $routedBin }
    foreach ($row in $ModelRows) {
        if ($row.Section -ceq 'model_env' -and $row.Key.Substring(0, $row.Key.IndexOf('.')) -ceq $model) {
            $childEnv.Add("$($row.Key.Substring($row.Key.IndexOf('.') + 1))=$($row.Value)")
        }
    }
}

$claudeArgs = if ($Mode -eq 'claude-remote') {
    @('--remote-control', "${Lane}-${Link}", $prompt)
} else {
    @('-p', $prompt)
}

if ($DryRun) {
    $line = "DRY-RUN: $claudeBin " + ($claudeArgs -join ' ')
    Write-Output $line.Replace("`r", '\r').Replace("`n", '\n')
    foreach ($pair in $childEnv) { Write-Output "DRY-RUN-ENV: $pair" }
    exit 0
}

$resolved = Get-Command -Name $claudeBin -CommandType Application -ErrorAction SilentlyContinue |
    Where-Object { $BatchShimExtensions -notcontains $_.Extension } |
    Select-Object -First 1
if ($null -eq $resolved) {
    [Console]::Error.WriteLine("spawn-lane: claude binary not found: $claudeBin (set AIDIDIT_CLAUDE_BIN or put claude on PATH; .cmd/.bat shims are refused)")
    exit $ExitNoClaude
}

$laneDir = "$LedgerRoot/$Lane"
$logPath = "$laneDir/$Link.log"
$projectRoot = (Get-Location).ProviderPath
$null = New-Item -ItemType Directory -Path (Join-Path $projectRoot $laneDir) -Force

$startArgs = @{
    FilePath               = $resolved.Source
    ArgumentList           = ($claudeArgs | ForEach-Object { ConvertTo-ArgvToken $_ }) -join ' '
    RedirectStandardOutput = Join-Path $projectRoot $logPath
    RedirectStandardError  = Join-Path $projectRoot "$laneDir/$Link.err.log"
    PassThru               = $true
}
if ([System.Environment]::OSVersion.Platform -ne [System.PlatformID]::Win32NT) {
    $startArgs.RedirectStandardInput = '/dev/null'
}
foreach ($pair in $childEnv) {
    $name, $value = $pair -split '=', 2
    [System.Environment]::SetEnvironmentVariable($name, $value)
}
$process = Start-Process @startArgs

Write-Output "SPAWNED lane=$Lane link=$Link pid=$($process.Id) log=$logPath"
exit 0
