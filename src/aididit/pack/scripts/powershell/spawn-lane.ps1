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
                 What is shown is escaped, so the line stays single and is plain ASCII: a newline is \n, a
                 carriage return \r, a tab stays, `<`, `>`, the backslash and every character outside
                 printable ASCII is its code point (\xNN, \uNNNN, \UNNNNNNNN); the same for every value the
                 config gives (an error, DRY-RUN-ENV). Only the display is escaped: the child gets the real text.

    The config is read as text: LF and CRLF end a line, and a config holding any other line break (VT, FF,
    FS, GS, RS, NEL, U+2028, U+2029, a lone CR) is malformed: exit 2, a fixed message that echoes none of it.
    Names and values are compared ordinally, as the bash script does.

    The claude binary is $env:AIDIDIT_CLAUDE_BIN if set, else `claude` on PATH. Batch shims
    (.cmd/.bat) are refused: cmd.exe re-parses their arguments, which would let prompt text
    act as shell syntax.

    Per-link model routing (optional): when .specify/extensions/aididit/aididit-config.yml has the
    `models`, `link_models`, `model_pins`, `model_bins` and `model_env` sections, the link runs on
    the model it is assigned (else the first non-suspect model in models.default), at that model's
    pin, on that model's binary, with that model's extra environment. The file is read at every
    link start. With no map, nothing changes. A dry run then also prints "DRY-RUN-ENV: NAME=value"
    lines for the environment the child would receive.

    Per-station executor (optional): the `station_executors`, `station_models`, `station_escalation` and
    `station_needs` sections give a station (a link, or merge) an executor (inline, subagent or floor), for a
    floor station the model alias it runs on (resolved through the model map above at every link start) and
    the escalation rule the lane follows when the step fails or is unsure. A floor station's child gets
    AIDIDIT_EXECUTOR and AIDIDIT_ESCALATE in its environment; an inline or subagent station is run by the
    calling session, so nothing is started. A config that gives merge to anything but inline, or a step that
    needs the network or the token to a floor lane, is rejected when the config loads.

    Output on success: SPAWNED lane=<lane> link=<link> pid=<pid> log=<path>
    stdout goes to <link>.log; stderr goes to <link>.err.log beside it, because Start-Process
    cannot send both streams to one file.
    Exit codes: 0 ok, 2 usage/validation error (including a malformed model map or station config),
                3 claude binary not found, 4 the link is assigned a model marked suspect,
                5 the link's station runs in the calling session (inline or subagent): nothing started.

    A floor station's child does not inherit the caller's environment. It gets an allowlist (PATH HOME
    USERPROFILE TEMP TMP TMPDIR LANG TZ SystemRoot ComSpec PATHEXT windir, and LC_* and AIDIDIT_* by prefix;
    names compared without regard to case: see lane-runner.md), plus what the config gives its alias, and
    nothing else, so the caller's credentials never reach it. The dry run lists the names it dropped as
    "DRY-RUN-DROPPED: NAME,NAME" (names only, sorted). A model_env entry of a floor alias that names a
    credential is rejected when the config loads, unless model_env_auth.<alias> exempts that one variable
    for a local model (one with a model_bins entry). The one other exception: ANTHROPIC_API_KEY or
    ANTHROPIC_AUTH_TOKEN set to exactly `local` when the same alias's ANTHROPIC_BASE_URL is a local endpoint.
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
$ExitNotSpawned = 5
$ConfigFile = '.specify/extensions/aididit/aididit-config.yml'
$ModelSections = @(
    'models', 'link_models', 'model_pins', 'model_bins', 'model_env', 'model_env_auth',
    'station_executors', 'station_models', 'station_escalation', 'station_needs'
)
$Stations = @('ideate', 'draft', 'iterate', 'deliver', 'investigate', 'tidy', 'merge')
$Executors = @('inline', 'subagent', 'floor')
$Escalations = @('inline', 'subagent', 'stop')
$Needs = @('network', 'token')
# Stations that push, open or merge a pull request: they need the network and the token. A project adds
# more with station_needs.
$BuiltInNeedsStations = @('iterate', 'deliver', 'merge')
$PinVariables = @('ANTHROPIC_DEFAULT_OPUS_MODEL', 'ANTHROPIC_DEFAULT_SONNET_MODEL', 'ANTHROPIC_DEFAULT_HAIKU_MODEL')
# A floor station's child gets an environment built from this allowlist, not inherited (each name is justified
# in shared/lane-runner.md): exact names, then prefixes. Names are compared without regard to case, as Windows
# does. $FloorUnreported are names the shells add themselves: dropped like the rest but never listed.
$FloorAllowed = @('PATH', 'HOME', 'USERPROFILE', 'TEMP', 'TMP', 'TMPDIR', 'LANG', 'TZ', 'SystemRoot', 'ComSpec', 'PATHEXT', 'windir')
$FloorPrefixes = @('LC_', 'AIDIDIT_')
$FloorUnreported = @('_', 'PWD', 'OLDPWD', 'SHLVL', 'PSModulePath')
$CredentialSuffixRule = 'it ends in _TOKEN, _KEY, _SECRET or _PASSWORD'
$CredentialNamedRule = 'it is TOKEN, KEY, SECRET, PASSWORD, SSH_AUTH_SOCK or GIT_ASKPASS'
$NeverExempt = @('GH_TOKEN', 'GITHUB_TOKEN', 'SSH_AUTH_SOCK', 'GIT_ASKPASS', 'ANTHROPIC_API_KEY', 'ANTHROPIC_AUTH_TOKEN')
# The one credential-shaped value a floor child may hold: the fixed placeholder `local`, for exactly these two
# names (case-sensitive), on an alias whose own ANTHROPIC_BASE_URL is a local endpoint. It authenticates
# nothing: it is a fixed public word, and the endpoint is this machine or the floor network. A local endpoint is
# `http` or `https` (lower case), then `localhost`, a literal 127.x.x.x (no leading zeros), `[::1]` or ONE bare
# lower-case word (`floor-coder`: no dot, so no public name), no user name, an optional port, an optional path.
# The same rule, character for character, as the bash script's.
$PlaceholderKey = 'local'
$PlaceholderNames = @('ANTHROPIC_API_KEY', 'ANTHROPIC_AUTH_TOKEN')
$BaseUrlName = 'ANTHROPIC_BASE_URL'
$Octet = '(25[0-5]|2[0-4][0-9]|1[0-9][0-9]|[1-9]?[0-9])'
$LocalUrlPattern = "^https?://(localhost|127(\.$Octet){3}|\[::1\]|[a-z]([a-z0-9-]{0,61}[a-z0-9])?)(:[1-9][0-9]{0,4})?(/[A-Za-z0-9._~/:@%?=&#+,-]*)?\z"
$EntryPattern ='^[ \t]+([A-Za-z0-9][A-Za-z0-9._-]*):[ \t]*(.*)$'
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

# The text as a diagnostic prints it: printable ASCII only. Text that came from the config or the prompt is shown
# through this and nowhere raw; a value handed to the child is never changed. Printable ASCII passes, except `<`,
# `>` and the backslash; a tab passes; LF and CR are `\n` and `\r`; every other character is its code point,
# `\xNN` below 256, `\uNNNN` below 65536, else `\UNNNNNNNN`, lower-case (a surrogate pair is one character, a lone
# surrogate its own `\udNNN`). The same rule, character for character, as the bash script's `shown`: stricter than
# the Python scripts' (a visible accented letter is escaped too), which a diagnostic can afford and which needs no
# Unicode tables and no console encoding.
function Format-Shown([string]$Text) {
    if ($Text -cmatch '^[\x09\x20-\x3b\x3d\x3f-\x5b\x5d-\x7e]*\z') { return $Text }
    $builder = [System.Text.StringBuilder]::new()
    for ($i = 0; $i -lt $Text.Length; $i++) {
        $code = [int]$Text[$i]
        if ([char]::IsHighSurrogate($Text[$i]) -and ($i + 1) -lt $Text.Length -and [char]::IsLowSurrogate($Text[$i + 1])) {
            $code = [char]::ConvertToUtf32($Text[$i], $Text[$i + 1])
            $i++
        }
        if ($code -eq 10) {
            [void]$builder.Append('\n')
        } elseif ($code -eq 13) {
            [void]$builder.Append('\r')
        } elseif ($code -eq 9 -or ($code -ge 32 -and $code -le 126 -and $code -ne 60 -and $code -ne 62 -and $code -ne 92)) {
            [void]$builder.Append([char]$code)
        } elseif ($code -lt 256) {
            [void]$builder.Append(('\x{0:x2}' -f $code))
        } elseif ($code -lt 65536) {
            [void]$builder.Append(('\u{0:x4}' -f $code))
        } else {
            [void]$builder.Append(('\U{0:x8}' -f $code))
        }
    }
    return $builder.ToString()
}

# Ordinal, case-sensitive equality. PowerShell's -ceq, -ccontains and -clike compare as the culture does, which
# ignores a tag character or a zero-width one: `floor` plus one would be `floor`. Bash compares bytes.
function Test-Same([string]$Left, [string]$Right) {
    return [string]::Equals($Left, $Right, [System.StringComparison]::Ordinal)
}

# Whether the word is one of the items, compared ordinally (or, with -IgnoreCase, ordinally ignoring case).
function Test-InList([string]$Word, [string[]]$List, [switch]$IgnoreCase) {
    $comparison = if ($IgnoreCase) { [System.StringComparison]::OrdinalIgnoreCase } else { [System.StringComparison]::Ordinal }
    foreach ($item in $List) {
        if ([string]::Equals($Word, $item, $comparison)) { return $true }
    }
    return $false
}

# Whether the text holds a line break that is neither LF nor the CR of a CRLF: VT, FF, FS, GS, RS, NEL, U+2028,
# U+2029 or a lone CR.
$OtherLineBreak = '[\x0b\x0c\x1c\x1d\x1e\x85' + [char]0x2028 + [char]0x2029 + ']|\r(?!\n)'
function Test-HasOtherLineBreak([string]$Text) {
    return $Text -cmatch $OtherLineBreak
}

# The model map: one row per "key: value" line of the five model sections.
$ModelRows = [System.Collections.Generic.List[object]]::new()

function Read-ModelMap {
    $path = Join-Path (Get-Location).ProviderPath $ConfigFile
    if (-not (Test-Path -LiteralPath $path -PathType Leaf)) { return }
    $section = ''
    # Read as text, whole, so that the same line breaks are looked at as in the bash script: LF and CRLF end a
    # line, and a config holding any other line break is malformed (nothing of it is echoed).
    $text = [System.IO.File]::ReadAllText($path)
    if (Test-HasOtherLineBreak $text) { Stop-WithConfigError 'the config holds a line break other than LF or CRLF' }
    foreach ($raw in ($text -split "`n")) {
        $line = $raw.TrimEnd("`r")
        if ($line -cnotmatch '[^ \t]' -or $line -cmatch '^[ \t]*#') { continue }
        if ($line -cnotmatch '^[ \t]') { $section = ($line -split ':', 2)[0]; continue }
        if (-not (Test-InList $section $ModelSections)) { continue }
        $line = $line -creplace '[ \t]+#.*$', ''  # the space that ran up to a comment is not part of the value
        if ($line -cnotmatch $EntryPattern) {
            Stop-WithConfigError "unreadable line in $(Format-Shown $section): '$(Format-Shown ($line.Trim(' ', "`t")))' (expected 'key: value')"
        }
        $key = $Matches[1]
        $written = $Matches[2]  # the text as written (the comment cut off): the placeholder must be spelled exactly
        $value = $Matches[2].TrimEnd(' ', "`t")
        if ($value -cmatch '^(["''])(.*)\1$') { $value = $Matches[2] }
        switch ($section) {
            'models' {
                if (-not (Test-InList $key @('default', 'suspect'))) { Stop-WithConfigError "models: unknown key '$key' (use default or suspect)" }
            }
            'link_models' {
                if (-not (Test-InList $key $ValidLinks)) { Stop-WithConfigError "link_models: '$key' is not a lane link (one of: $($ValidLinks -join ' '))" }
            }
            'model_env' {
                if ($key -cnotmatch $EnvKeyPattern) { Stop-WithConfigError "model_env: key '$key' must be <model>.<NAME>" }
            }
            { $_.StartsWith('station_', [System.StringComparison]::Ordinal) } {
                if (-not (Test-InList $key $Stations)) {
                    Stop-WithConfigError "${section}: '$key' is not a station (one of: $($Stations -join ' '))"
                }
                if (-not $value) { Stop-WithConfigError "${section}: station '$key' has no value" }
                if ((Test-Same $section 'station_executors') -and -not (Test-InList $value $Executors)) {
                    Stop-WithConfigError "station_executors: station '$key' has unknown executor '$(Format-Shown $value)' (one of: $($Executors -join ' '))"
                }
                if ((Test-Same $section 'station_escalation') -and -not (Test-InList $value $Escalations)) {
                    Stop-WithConfigError "station_escalation: station '$key' has unknown escalation rule '$(Format-Shown $value)' (one of: $($Escalations -join ' '))"
                }
                if (Test-Same $section 'station_needs') {
                    foreach ($need in (@($value -split ',' | ForEach-Object { $_.Trim(' ', "`t") } | Where-Object { $_ }))) {
                        if (-not (Test-InList $need $Needs)) {
                            Stop-WithConfigError "station_needs: station '$key' lists unknown need '$(Format-Shown $need)' (use network and token)"
                        }
                    }
                }
            }
        }
        $ModelRows.Add([pscustomobject]@{ Section = $section; Key = $key; Value = $value; Raw = $written })
    }
}

# The value of one row, or an empty string when there is no such row.
function Get-ModelMapValue([string]$Section, [string]$Key) {
    foreach ($row in $ModelRows) {
        if ((Test-Same $row.Section $Section) -and (Test-Same $row.Key $Key)) { return $row.Value }
    }
    return ''
}

# A comma-separated value as trimmed, non-empty items.
function Get-ModelList([string]$Section, [string]$Key) {
    return @((Get-ModelMapValue $Section $Key) -split ',' | ForEach-Object { $_.Trim(' ', "`t") } | Where-Object { $_ })
}

function Test-ModelKnown([string]$Model) {
    foreach ($row in $ModelRows) {
        if ((Test-InList $row.Section @('model_pins', 'model_bins')) -and (Test-Same $row.Key $Model)) { return $true }
        if ((Test-Same $row.Section 'model_env') -and (Test-Same ($row.Key.Substring(0, $row.Key.IndexOf([char]'.'))) $Model)) { return $true }
    }
    return $false
}

# "the network", "the token" or "the network and the token" when the station needs either (built in for the
# stations that push or merge, plus station_needs), else an empty string.
function Get-StationNeedsText([string]$Station) {
    $network = $false
    $token = $false
    if (Test-InList $Station $BuiltInNeedsStations) { $network = $true; $token = $true }
    foreach ($need in (Get-ModelList 'station_needs' $Station)) {
        if (Test-Same $need 'network') { $network = $true }
        if (Test-Same $need 'token') { $token = $true }
    }
    if ($network -and $token) { return 'the network and the token' }
    if ($network) { return 'the network' }
    if ($token) { return 'the token' }
    return ''
}

# Takes a variable out of this process. PowerShell turns a plain $null argument into an empty string, which on
# Unix would set the variable to empty instead of removing it, so a real null is passed.
function Remove-EnvironmentVariable([string]$Name) {
    [System.Environment]::SetEnvironmentVariable($Name, [System.Management.Automation.Language.NullString]::Value)
}

# The rule a variable name breaks when it names a credential, an empty string otherwise.
function Get-CredentialRule([string]$Name) {
    $upper = $Name.ToUpperInvariant()
    if ($upper -cmatch '(_TOKEN|_KEY|_SECRET|_PASSWORD)\z') { return $CredentialSuffixRule }
    if (Test-InList $upper @('TOKEN', 'KEY', 'SECRET', 'PASSWORD', 'SSH_AUTH_SOCK', 'GIT_ASKPASS')) { return $CredentialNamedRule }
    return ''
}

# Whether this model_env row is the fixed placeholder on a local endpoint: the name is exactly one of
# $PlaceholderNames, the value as written is exactly `local`, and every ANTHROPIC_BASE_URL row of the same alias
# (at least one) is a local endpoint. Anything else: no.
function Test-PlaceholderOk([string]$Alias, [string]$Name, [string]$Raw) {
    if (-not (Test-InList $Name $PlaceholderNames)) { return $false }
    if (-not (Test-Same $Raw $PlaceholderKey)) { return $false }
    $found = $false
    foreach ($row in $ModelRows) {
        if ((Test-Same $row.Section 'model_env') -and (Test-Same $row.Key "$Alias.$BaseUrlName")) {
            if ($row.Value -cnotmatch $LocalUrlPattern) { return $false }
            $found = $true
        }
    }
    return $found
}

# A floor child holds no credentials, so a floor alias's model_env may not name one. Two exemptions.
# model_env_auth.<alias> names ONE plain variable for a local alias (one with a model_bins entry), exact and
# case-sensitive, never a forge, agent or provider credential. And the fixed placeholder (see $PlaceholderKey)
# for ANTHROPIC_API_KEY or ANTHROPIC_AUTH_TOKEN on a local endpoint.
function Test-FloorAliasEnv([string]$Alias) {
    $auth = Get-ModelMapValue 'model_env_auth' $Alias
    $exempt = ''
    if ($auth) {
        if ($auth -cnotmatch '^[A-Za-z_][A-Za-z0-9_]*\z') {
            Stop-WithConfigError "model_env_auth: alias '$(Format-Shown $Alias)' must name one variable (letters, digits and _, not starting with a digit)"
        }
        if (-not (Get-ModelMapValue 'model_bins' $Alias)) {
            Stop-WithConfigError "model_env_auth: alias '$(Format-Shown $Alias)' has no model_bins entry, so it is not a local model and cannot hold an auth variable"
        }
        if (Test-InList ($auth.ToUpperInvariant()) $NeverExempt) {
            Stop-WithConfigError "model_env_auth: alias '$(Format-Shown $Alias)' cannot exempt $auth (never exempt: $($NeverExempt -join ', '))"
        }
        $exempt = $auth
    }
    foreach ($row in $ModelRows) {
        if ((Test-Same $row.Section 'model_env') -and (Test-Same ($row.Key.Substring(0, $row.Key.IndexOf([char]'.'))) $Alias)) {
            $name = $row.Key.Substring($row.Key.IndexOf([char]'.') + 1)
            $rule = Get-CredentialRule $name
            if ($rule -and -not (Test-Same $name $exempt) -and -not (Test-PlaceholderOk $Alias $name $row.Raw)) {
                Stop-WithConfigError "model_env: alias '$(Format-Shown $Alias)' sets $name, a credential name ($rule); a floor child holds no credentials"
            }
        }
    }
}

# The caller's environment sorted for a floor child: the names the allowlist keeps (a case-folding set) and the
# names it drops (plain identifiers only, shell bookkeeping left out), sorted byte-wise. A value is read for
# nothing here; only the names are kept or listed.
function Get-FloorEnvironment {
    $keep = [System.Collections.Generic.HashSet[string]]::new([System.StringComparer]::OrdinalIgnoreCase)
    $dropped = [System.Collections.Generic.List[string]]::new()
    $allowed = @($FloorAllowed | ForEach-Object { $_.ToUpperInvariant() })
    $unreported = @($FloorUnreported | ForEach-Object { $_.ToUpperInvariant() })
    foreach ($name in [System.Environment]::GetEnvironmentVariables().Keys) {
        if ($name -cnotmatch '^[A-Za-z_][A-Za-z0-9_]*\z') { continue }
        $upper = $name.ToUpperInvariant()
        $kept = Test-InList $upper $allowed
        foreach ($prefix in $FloorPrefixes) {
            if ($upper.StartsWith($prefix.ToUpperInvariant(), [System.StringComparison]::Ordinal)) { $kept = $true }
        }
        if ($kept) {
            [void]$keep.Add($name)
        } elseif (-not (Test-InList $upper $unreported)) {
            $dropped.Add($name)
        }
    }
    $names = $dropped.ToArray()
    [System.Array]::Sort($names, [System.StringComparer]::Ordinal)
    return [pscustomobject]@{ Keep = $keep; Dropped = $names }
}

# The rules that hold for the whole config, whichever link starts. Station order.
function Test-StationRules {
    foreach ($station in $Stations) {
        $executor = Get-ModelMapValue 'station_executors' $station
        $stationModel = Get-ModelMapValue 'station_models' $station
        $escalation = Get-ModelMapValue 'station_escalation' $station
        if (-not $executor) {
            if ($stationModel) { Stop-WithConfigError "station '$station' has an alias in station_models but no executor in station_executors" }
            if ($escalation) { Stop-WithConfigError "station '$station' has a rule in station_escalation but no executor in station_executors" }
            continue
        }
        if ((Test-Same $station 'merge') -and -not (Test-Same $executor 'inline')) {
            Stop-WithConfigError "station_executors: station 'merge' cannot be given to the $executor executor: merge cannot be delegated (only inline is allowed)"
        }
        if (-not (Test-Same $executor 'floor')) {
            if ($stationModel) { Stop-WithConfigError "station_models: station '$station' runs on the $executor executor; an alias applies only to the floor executor" }
            if ($escalation) { Stop-WithConfigError "station_escalation: station '$station' runs on the $executor executor; an escalation rule applies only to the floor executor" }
            continue
        }
        $needs = Get-StationNeedsText $station
        if ($needs) { Stop-WithConfigError "station_executors: station '$station' needs $needs, so it cannot run on the floor executor" }
        if (-not $stationModel) { Stop-WithConfigError "station '$station' runs on the floor executor but station_models has no alias for it" }
        if (-not $escalation) { Stop-WithConfigError "station '$station' runs on the floor executor but station_escalation has no rule for it" }
        $linkModel = Get-ModelMapValue 'link_models' $station
        if ($linkModel -and -not (Test-Same $linkModel $stationModel)) {
            Stop-WithConfigError "station '$station' has model '$(Format-Shown $linkModel)' in link_models but alias '$(Format-Shown $stationModel)' in station_models; use one"
        }
        Test-FloorAliasEnv $stationModel
    }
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

if ($UnexpectedArguments) { Stop-WithUsage "unknown argument: $(Format-Shown ($UnexpectedArguments -join ' '))" }
if ([string]::IsNullOrEmpty($Lane)) { Stop-WithUsage '-Lane is required' }
if ([string]::IsNullOrEmpty($Link)) { Stop-WithUsage '-Link is required' }
if ([string]::IsNullOrEmpty($PromptFile)) { Stop-WithUsage '-PromptFile is required' }
if ($Lane -cnotmatch $LanePattern) { Stop-WithUsage "invalid lane id '$(Format-Shown $Lane)' (must match ^[a-z0-9][a-z0-9-]{0,62}$)" }
if (-not (Test-InList $Link $ValidLinks)) { Stop-WithUsage "invalid link '$(Format-Shown $Link)' (one of: $($ValidLinks -join ' '))" }
if (-not (Test-InList $Mode $ValidModes)) { Stop-WithUsage "invalid mode '$(Format-Shown $Mode)' (claude or claude-remote)" }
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
Test-StationRules
# The station's executor (optional): a floor station's alias takes the place of the link's model; a station
# the calling session runs (inline, subagent) starts no session.
$executor = Get-ModelMapValue 'station_executors' $Link
$suspects = Get-ModelList 'models' 'suspect'
$model = ''
if (Test-Same $executor 'floor') {
    $model = Get-ModelMapValue 'station_models' $Link
} elseif (-not (Test-Same $executor 'inline') -and -not (Test-Same $executor 'subagent')) {
    $model = Get-ModelMapValue 'link_models' $Link
}
if ((Test-Same $executor 'inline') -or (Test-Same $executor 'subagent')) {
    $model = ''
} elseif ($model) {
    if (Test-InList $model $suspects) {
        [Console]::Error.WriteLine("spawn-lane: link '$Link' is assigned model '$(Format-Shown $model)', which is marked suspect in $ConfigFile; clear it (models.suspect) or assign another model")
        exit $ExitSuspect
    }
} else {
    $model = Get-ModelList 'models' 'default' | Where-Object { -not (Test-InList $_ $suspects) } | Select-Object -First 1
}
if ($model) {
    if (-not (Test-ModelKnown $model)) {
        Stop-WithConfigError "model '$(Format-Shown $model)' (used by link '$Link') has no entry in model_pins, model_bins or model_env"
    }
    $pin = Get-ModelMapValue 'model_pins' $model
    if ($pin) { foreach ($variable in $PinVariables) { $childEnv.Add("$variable=$pin") } }
    $routedBin = Get-ModelMapValue 'model_bins' $model
    if ($routedBin) { $claudeBin = $routedBin }
    foreach ($row in $ModelRows) {
        if ((Test-Same $row.Section 'model_env') -and (Test-Same ($row.Key.Substring(0, $row.Key.IndexOf([char]'.'))) $model)) {
            $childEnv.Add("$($row.Key.Substring($row.Key.IndexOf([char]'.') + 1))=$($row.Value)")
        }
    }
}

$escalation = ''
if (Test-Same $executor 'floor') {
    $escalation = Get-ModelMapValue 'station_escalation' $Link
    $childEnv.Add('AIDIDIT_EXECUTOR=floor')
    $childEnv.Add("AIDIDIT_ESCALATE=$escalation")
}

# A floor child's environment is built from the allowlist, not inherited. The dry run reports the names the
# caller's environment held and the allowlist does not keep, names only, sorted.
$floorEnvironment = $null
$droppedText = '(none)'
if (Test-Same $executor 'floor') {
    $floorEnvironment = Get-FloorEnvironment
    if ($floorEnvironment.Dropped.Count -gt 0) { $droppedText = $floorEnvironment.Dropped -join ',' }
}

$claudeArgs = if (Test-Same $Mode 'claude-remote') {
    @('--remote-control', "${Lane}-${Link}", $prompt)
} else {
    @('-p', $prompt)
}

if ($DryRun) {
    # Only the display is escaped: the child gets the real binary, prompt and values.
    $line = "DRY-RUN: $(Format-Shown $claudeBin) " + (($claudeArgs | ForEach-Object { Format-Shown $_ }) -join ' ')
    Write-Output $line
    foreach ($pair in $childEnv) { Write-Output "DRY-RUN-ENV: $(Format-Shown $pair)" }
    if (Test-Same $executor 'floor') {
        Write-Output "DRY-RUN-DROPPED: $(Format-Shown $droppedText)"
        Write-Output "DRY-RUN-EXECUTOR: floor model=$(Format-Shown $model) escalate=$escalation"
    } elseif ($executor) {
        Write-Output "DRY-RUN-EXECUTOR: $executor"
    }
    exit 0
}

if ((Test-Same $executor 'inline') -or (Test-Same $executor 'subagent')) {
    [Console]::Error.WriteLine("spawn-lane: link '$Link' is set to run on the $executor executor in $ConfigFile (station_executors); nothing was started: run it in the calling session")
    exit $ExitNotSpawned
}

$resolved = Get-Command -Name $claudeBin -CommandType Application -ErrorAction SilentlyContinue |
    Where-Object { -not (Test-InList $_.Extension $BatchShimExtensions -IgnoreCase) } |
    Select-Object -First 1
if ($null -eq $resolved) {
    [Console]::Error.WriteLine("spawn-lane: claude binary not found: $(Format-Shown $claudeBin) (set AIDIDIT_CLAUDE_BIN or put claude on PATH; .cmd/.bat shims are refused)")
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
$saved = $null
try {
    if ($null -ne $floorEnvironment) {
        # Take the other variables out of this process for the start only; the finally gives them back, so a
        # caller that runs this script in its own session keeps its environment.
        $saved = [System.Environment]::GetEnvironmentVariables()
        foreach ($name in @($saved.Keys)) {
            if (-not $floorEnvironment.Keep.Contains($name)) { Remove-EnvironmentVariable $name }
        }
    }
    foreach ($pair in $childEnv) {
        $name, $value = $pair -split '=', 2
        [System.Environment]::SetEnvironmentVariable($name, $value)
    }
    $process = Start-Process @startArgs
} finally {
    if ($null -ne $saved) {
        foreach ($name in @([System.Environment]::GetEnvironmentVariables().Keys)) {
            Remove-EnvironmentVariable $name
        }
        foreach ($name in $saved.Keys) { [System.Environment]::SetEnvironmentVariable($name, [string]$saved[$name]) }
    }
}

Write-Output "SPAWNED lane=$Lane link=$Link pid=$($process.Id) log=$logPath"
exit 0
