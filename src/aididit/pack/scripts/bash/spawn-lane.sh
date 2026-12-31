#!/usr/bin/env bash
# spawn-lane.sh: start the next link of an AI Did It lane as a detached Claude Code session.
#
# Usage (run from the project root):
#   spawn-lane.sh --lane <id> --link <stage> --prompt-file <path> [--mode claude|claude-remote] [--dry-run]
#
#   --lane         lane id, ^[a-z0-9][a-z0-9-]{0,62}$
#   --link         ideate | draft | iterate | deliver | investigate | tidy
#   --prompt-file  existing, non-empty file holding the link's prompt (max 32000 chars)
#   --mode         claude (default): claude -p "<prompt>"
#                  claude-remote:    claude --remote-control "<lane>-<link>" "<prompt>"
#   --dry-run      print one line "DRY-RUN: <bin> <args...>" and exit 0; creates nothing.
#                  What is shown is escaped, so the line stays single and is plain ASCII: a newline is \n, a
#                  carriage return \r, a tab stays, `<`, `>`, the backslash and every character outside printable
#                  ASCII is its code point (\xNN, \uNNNN, \UNNNNNNNN); the same for every value the config
#                  gives (an error, DRY-RUN-ENV). Only the display is escaped: the child gets the real text.
#
# The config is read as text: LF and CRLF end a line, and a config holding any other line break (VT, FF, FS, GS, RS,
# NEL, U+2028, U+2029, a lone CR) is malformed: exit 2, a fixed message that echoes none of it.
#
# The claude binary is $AIDIDIT_CLAUDE_BIN if set, else `claude` on PATH.
#
# Per-link model routing (optional): when .specify/extensions/aididit/aididit-config.yml has the
# `models`, `link_models`, `model_pins`, `model_bins` and `model_env` sections, the link runs on
# the model it is assigned (else the first non-suspect model in models.default), at that model's
# pin, on that model's binary, with that model's extra environment. The file is read at every
# link start. With no map, nothing changes. A dry run then also prints "DRY-RUN-ENV: NAME=value"
# lines for the environment the child would receive.
#
# Per-station executor (optional): the `station_executors`, `station_models`, `station_escalation` and
# `station_needs` sections give a station (a link, or merge) an executor (inline, subagent or floor), for a
# floor station the model alias it runs on (resolved through the model map above at every link start) and
# the escalation rule the lane follows when the step fails or is unsure. A floor station's child gets
# AIDIDIT_EXECUTOR and AIDIDIT_ESCALATE in its environment; an inline or subagent station is run by the
# calling session, so nothing is started. A config that gives merge to anything but inline, or a step that
# needs the network or the token to a floor lane, is rejected when the config loads.
#
# A floor station's child does not inherit the caller's environment. It gets an allowlist (PATH HOME USERPROFILE
# TEMP TMP TMPDIR LANG TZ SystemRoot ComSpec PATHEXT windir, and LC_* and AIDIDIT_* by prefix: see lane-runner.md),
# plus what the config gives its alias, and nothing else, so the caller's credentials never reach it. The dry
# run lists the names it dropped as "DRY-RUN-DROPPED: NAME,NAME" (names only, sorted). A model_env entry of a
# floor alias that names a credential is rejected when the config loads, unless model_env_auth.<alias> exempts
# that one variable for a local model (one with a model_bins entry). The one other exception: ANTHROPIC_API_KEY or
# ANTHROPIC_AUTH_TOKEN set to exactly `local` when the same alias's ANTHROPIC_BASE_URL is a local endpoint.
#
# Output on success: SPAWNED lane=<lane> link=<link> pid=<pid> log=<path>
# Exit codes: 0 ok, 2 usage/validation error (including a malformed model map or station config),
#             3 claude binary not found, 4 the link is assigned a model marked suspect,
#             5 the link's station runs in the calling session (inline or subagent): nothing started.
# The prompt is always passed as a single argv element; it is never evaluated by a shell.

set -euo pipefail

readonly LANE_CHARS='abcdefghijklmnopqrstuvwxyz0123456789'
readonly LANE_PATTERN="^[${LANE_CHARS}][${LANE_CHARS}-]{0,62}\$"
readonly VALID_LINKS=(ideate draft iterate deliver investigate tidy)
readonly MAX_PROMPT_CHARS=32000
readonly LEDGER_ROOT='.specify/aididit/lanes'
readonly EXIT_USAGE=2
readonly EXIT_NO_CLAUDE=3
readonly EXIT_SUSPECT=4
readonly EXIT_NOT_SPAWNED=5
readonly CONFIG_FILE='.specify/extensions/aididit/aididit-config.yml'
readonly STATIONS=(ideate draft iterate deliver investigate tidy merge)
readonly EXECUTORS=(inline subagent floor)
readonly ESCALATIONS=(inline subagent stop)
readonly NEEDS=(network token)
# Stations that push, open or merge a pull request: they need the network and the token. A project adds
# more with station_needs.
readonly BUILT_IN_NEEDS_STATIONS=(iterate deliver merge)
readonly PIN_VARIABLES=(ANTHROPIC_DEFAULT_OPUS_MODEL ANTHROPIC_DEFAULT_SONNET_MODEL ANTHROPIC_DEFAULT_HAIKU_MODEL)
# A floor station's child gets an environment built from this allowlist, not inherited (each name is justified
# in shared/lane-runner.md): exact names, then prefixes. FLOOR_UNREPORTED are names the shells add themselves:
# they are dropped like the rest but never listed by the dry run.
readonly FLOOR_ALLOWED=(PATH HOME USERPROFILE TEMP TMP TMPDIR LANG TZ SystemRoot ComSpec PATHEXT windir)
# Git for Windows bash presents SystemRoot, ComSpec and windir in upper case (SYSTEMROOT, COMSPEC, WINDIR), and a
# Windows process cannot start without SystemRoot, so those three names, and only those, are also matched without
# regard to case (see windows_name_any_case); the child gets each under the spelling it arrived in.
readonly FLOOR_PREFIXES=(LC_ AIDIDIT_)
readonly FLOOR_UNREPORTED=(_ PWD OLDPWD SHLVL PSModulePath)
readonly CREDENTIAL_SUFFIX_RULE='it ends in _TOKEN, _KEY, _SECRET or _PASSWORD'
readonly CREDENTIAL_NAMED_RULE='it is TOKEN, KEY, SECRET, PASSWORD, SSH_AUTH_SOCK or GIT_ASKPASS'
readonly NEVER_EXEMPT_TEXT='GH_TOKEN, GITHUB_TOKEN, SSH_AUTH_SOCK, GIT_ASKPASS, ANTHROPIC_API_KEY, ANTHROPIC_AUTH_TOKEN'
# The one credential-shaped value a floor child may hold: the fixed placeholder `local`, for exactly these two
# names (case-sensitive), on an alias whose own ANTHROPIC_BASE_URL is a local endpoint. It authenticates
# nothing: it is a fixed public word, and the endpoint is this machine or the floor network. A local endpoint is
# `http` or `https` (lower case), then `localhost`, a literal 127.x.x.x (no leading zeros), `[::1]` or ONE bare
# lower-case word (`floor-coder`: no dot, so no public name), no user name, an optional port, an optional path.
readonly PLACEHOLDER_KEY='local'
readonly PLACEHOLDER_NAMES=(ANTHROPIC_API_KEY ANTHROPIC_AUTH_TOKEN)
readonly BASE_URL_NAME='ANTHROPIC_BASE_URL'
readonly OCTET='(25[0-5]|2[0-4][0-9]|1[0-9][0-9]|[1-9]?[0-9])'
readonly LOCAL_URL_PATTERN="^https?://(localhost|127(\\.${OCTET}){3}|\\[::1\\]|[a-z]([a-z0-9-]{0,61}[a-z0-9])?)(:[1-9][0-9]{0,4})?(/[A-Za-z0-9._~/:@%?=&#+,-]*)?\$"
readonly ENTRY_PATTERN='^[[:space:]]+([A-Za-z0-9][A-Za-z0-9._-]*):[[:space:]]*(.*)$'
readonly ENV_KEY_PATTERN='^([A-Za-z0-9_-]+)\.([A-Za-z_][A-Za-z0-9_]*)$'
# Line breaks other than LF and CRLF: VT, FF, FS, GS, RS, NEL, U+2028 and U+2029 (as UTF-8 bytes). A lone CR is
# found separately. A config that holds one is malformed (the PowerShell script rejects the same set).
readonly OTHER_LINE_BREAKS=($'\x0b' $'\x0c' $'\x1c' $'\x1d' $'\x1e' $'\xc2\x85' $'\xe2\x80\xa8' $'\xe2\x80\xa9')
# Text with nothing to escape: printable ASCII but `<`, `>` and the backslash, and tab.
readonly SHOWN_PLAIN=$'^[]^-~ -;=?-[\t]*$'

usage() {
    printf 'Usage: %s --lane <id> --link <stage> --prompt-file <path> [--mode claude|claude-remote] [--dry-run]\n' \
        "$(basename "$0")"
}

fail_usage() {
    printf 'spawn-lane: %s\n' "$1" >&2
    usage >&2
    exit "$EXIT_USAGE"
}

fail_config() {
    printf 'spawn-lane: %s: %s\n' "$CONFIG_FILE" "$1" >&2
    exit "$EXIT_USAGE"
}

# shown <text>: the text as a diagnostic prints it, on stdout, as printable ASCII only. Text that came from the
# config or the prompt is shown through this and nowhere raw; a value handed to the child is never changed.
# Printable ASCII passes, except `<`, `>` and the backslash; a tab passes; LF and CR are `\n` and `\r`; every
# other character is its code point, `\xNN` below 256, `\uNNNN` below 65536, else `\UNNNNNNNN`, lower-case. The
# same rule, character for character, as the PowerShell script's Format-Shown (a stricter rule than the Python
# scripts', which let a visible accented letter through: a diagnostic can afford it, and ASCII needs no locale).
# The bytes are decoded as UTF-8 here, by hand, the way .NET does: a byte sequence that is not valid UTF-8
# shows as the escape of U+FFFD, once for each maximal invalid part (a stray byte, a cut-off sequence, an overlong form, a
# surrogate, a value past U+10FFFF). It does not depend on the locale or on the bash version: the function walks the
# text in the C locale (`${text:i:1}` is one byte), and each byte's number is masked to 0..255, because a bash whose
# printf reads the character as a signed char (macOS 3.2, Git for Windows' bash under a non-UTF-8 locale) gives a byte
# above 127 as a negative number.
shown() {
    local LC_ALL=C
    local text="$1" out="" i=0 n b code need low high ch k
    if [[ "$text" =~ $SHOWN_PLAIN ]]; then
        printf '%s' "$text"
        return 0
    fi
    n=${#text}
    while [ "$i" -lt "$n" ]; do
        ch="${text:i:1}"
        printf -v b '%d' "'$ch"
        b=$((b & 255)) # a byte above 127 comes out negative from a signed-char printf (macOS bash 3.2)
        i=$((i + 1))
        code=$b
        if [ "$b" -ge 128 ]; then
            need=0 low=128 high=191
            if [ "$b" -ge 194 ] && [ "$b" -le 223 ]; then
                need=1 code=$((b & 31))
            elif [ "$b" -ge 224 ] && [ "$b" -le 239 ]; then
                need=2 code=$((b & 15))
                if [ "$b" -eq 224 ]; then low=160; fi
                if [ "$b" -eq 237 ]; then high=159; fi
            elif [ "$b" -ge 240 ] && [ "$b" -le 244 ]; then
                need=3 code=$((b & 7))
                if [ "$b" -eq 240 ]; then low=144; fi
                if [ "$b" -eq 244 ]; then high=143; fi
            fi
            if [ "$need" -eq 0 ]; then
                code=65533
            else
                for ((k = 0; k < need; k++)); do
                    if [ "$i" -ge "$n" ]; then code=65533; break; fi
                    printf -v b '%d' "'${text:i:1}"
                    b=$((b & 255))
                    if [ "$b" -lt "$low" ] || [ "$b" -gt "$high" ]; then code=65533; break; fi
                    low=128 high=191
                    code=$((code << 6 | (b & 63)))
                    i=$((i + 1))
                done
            fi
        fi
        if [ "$code" -eq 10 ]; then
            out+='\n'
        elif [ "$code" -eq 13 ]; then
            out+='\r'
        elif [ "$code" -eq 9 ] || { [ "$code" -ge 32 ] && [ "$code" -le 126 ] && [ "$code" -ne 60 ] &&
            [ "$code" -ne 62 ] && [ "$code" -ne 92 ]; }; then
            out+="$ch"
        elif [ "$code" -lt 256 ]; then
            printf -v ch '\\x%02x' "$code"
            out+="$ch"
        elif [ "$code" -lt 65536 ]; then
            printf -v ch '\\u%04x' "$code"
            out+="$ch"
        else
            printf -v ch '\\U%08x' "$code"
            out+="$ch"
        fi
    done
    printf '%s' "$out"
}

# config_has_other_line_break <text>: success when the text holds a line break that is neither LF nor the CR of
# a CRLF. The text is read as bytes.
config_has_other_line_break() {
    local LC_ALL=C
    local text="$1" separator
    for separator in "${OTHER_LINE_BREAKS[@]}"; do
        if [[ "$text" == *"$separator"* ]]; then return 0; fi
    done
    text="${text//$'\r\n'/}"
    [[ "$text" == *$'\r'* ]]
}

# in_list <word> <items...>: success when the word is one of the items.
in_list() {
    local word="$1" item
    shift
    for item in "$@"; do
        if [ "$word" = "$item" ]; then return 0; fi
    done
    return 1
}

# windows_name_any_case <name>: success when the name is SystemRoot, ComSpec or windir in any case. Spelled as a
# case pattern with one bracket pair per letter, so it needs no bash 4 lower-casing and no fork, and a name that
# only starts or ends like one of them (SYSTEMROOTX, XCOMSPEC) does not match.
windows_name_any_case() {
    case "$1" in
        [Ss][Yy][Ss][Tt][Ee][Mm][Rr][Oo][Oo][Tt] | [Cc][Oo][Mm][Ss][Pp][Ee][Cc] | [Ww][Ii][Nn][Dd][Ii][Rr]) return 0 ;;
    esac
    return 1
}

# The model map: one row per "key: value" line of the model and station sections, kept in parallel arrays.
cfg_section=() cfg_key=() cfg_value=() cfg_raw=()

load_model_map() {
    [ -f "$CONFIG_FILE" ] || return 0
    local LC_ALL=C
    local line before_comment section="" key value raw model name known_link candidate need text
    # Read as text, whole, so that the same line breaks are looked at as in the PowerShell script: LF and CRLF
    # end a line, and a config holding any other line break is malformed (nothing of it is echoed).
    text="$(cat -- "$CONFIG_FILE"; printf x)"
    text="${text%x}"
    if config_has_other_line_break "$text"; then
        fail_config "the config holds a line break other than LF or CRLF"
    fi
    while IFS= read -r line || [ -n "$line" ]; do
        line="${line%$'\r'}"
        if [[ ! "$line" =~ [^[:space:]] ]] || [[ "$line" =~ ^[[:space:]]*# ]]; then continue; fi
        if [[ ! "$line" =~ ^[[:space:]] ]]; then
            section="${line%%:*}"
            continue
        fi
        case "$section" in
            models|link_models|model_pins|model_bins|model_env|model_env_auth) ;;
            station_executors|station_models|station_escalation|station_needs) ;;
            *) continue ;;
        esac
        before_comment="$line"
        line="${line%%[[:space:]]#*}"
        # the space that ran up to a comment is not part of the value as written
        if [ "$line" != "$before_comment" ]; then line="${line%"${line##*[![:space:]]}"}"; fi
        if [[ ! "$line" =~ $ENTRY_PATTERN ]]; then
            line="${line#"${line%%[![:space:]]*}"}"
            line="${line%"${line##*[![:space:]]}"}"
            fail_config "unreadable line in $(shown "$section"): '$(shown "$line")' (expected 'key: value')"
        fi
        key="${BASH_REMATCH[1]}"
        value="${BASH_REMATCH[2]}"
        raw="$value" # the text as written (the comment cut off): the placeholder must be spelled exactly
        value="${value%"${value##*[![:space:]]}"}"
        case "$value" in
            \"*\"|\'*\') value="${value:1:${#value}-2}" ;;
        esac
        case "$section" in
            models)
                case "$key" in
                    default|suspect) ;;
                    *) fail_config "models: unknown key '$key' (use default or suspect)" ;;
                esac
                ;;
            link_models)
                known_link=0
                for candidate in "${VALID_LINKS[@]}"; do
                    if [ "$key" = "$candidate" ]; then known_link=1; fi
                done
                [ "$known_link" -eq 1 ] || fail_config "link_models: '$key' is not a lane link (one of: ${VALID_LINKS[*]})"
                ;;
            model_env)
                [[ "$key" =~ $ENV_KEY_PATTERN ]] || fail_config "model_env: key '$key' must be <model>.<NAME>"
                ;;
            station_*)
                in_list "$key" "${STATIONS[@]}" ||
                    fail_config "$section: '$key' is not a station (one of: ${STATIONS[*]})"
                [ -n "$value" ] || fail_config "$section: station '$key' has no value"
                case "$section" in
                    station_executors)
                        in_list "$value" "${EXECUTORS[@]}" ||
                            fail_config "station_executors: station '$key' has unknown executor '$(shown "$value")' (one of: ${EXECUTORS[*]})"
                        ;;
                    station_escalation)
                        in_list "$value" "${ESCALATIONS[@]}" ||
                            fail_config "station_escalation: station '$key' has unknown escalation rule '$(shown "$value")' (one of: ${ESCALATIONS[*]})"
                        ;;
                    station_needs)
                        while IFS= read -r need; do
                            in_list "$need" "${NEEDS[@]}" ||
                                fail_config "station_needs: station '$key' lists unknown need '$(shown "$need")' (use network and token)"
                        done < <(list_items "$value")
                        ;;
                esac
                ;;
        esac
        cfg_section+=("$section")
        cfg_key+=("$key")
        cfg_value+=("$value")
        cfg_raw+=("$raw")
    done <<<"$text"
}

# model_map_get <section> <key>: the value on stdout, nothing when there is no such row.
model_map_get() {
    local i
    for ((i = 0; i < ${#cfg_section[@]}; i++)); do
        if [ "${cfg_section[i]}" = "$1" ] && [ "${cfg_key[i]}" = "$2" ]; then
            printf '%s' "${cfg_value[i]}"
            return 0
        fi
    done
}

# list_items <value>: a comma-separated value, one trimmed item per line.
list_items() {
    local items item
    IFS=',' read -r -a items <<<"$1"
    for item in ${items[@]+"${items[@]}"}; do
        item="${item#"${item%%[![:space:]]*}"}"
        item="${item%"${item##*[![:space:]]}"}"
        if [ -n "$item" ]; then printf '%s\n' "$item"; fi
    done
}

# model_list <section> <key>: the comma-separated value, one trimmed item per line.
model_list() {
    list_items "$(model_map_get "$1" "$2")"
}

model_is_suspect() {
    local item
    while IFS= read -r item; do
        if [ "$item" = "$1" ]; then return 0; fi
    done < <(model_list models suspect)
    return 1
}

model_is_known() {
    local i
    for ((i = 0; i < ${#cfg_section[@]}; i++)); do
        case "${cfg_section[i]}" in
            model_pins|model_bins) if [ "${cfg_key[i]}" = "$1" ]; then return 0; fi ;;
            model_env) if [ "${cfg_key[i]%%.*}" = "$1" ]; then return 0; fi ;;
        esac
    done
    return 1
}

# station_needs_text <station>: "the network", "the token" or "the network and the token" when the station
# needs either (built in for the stations that push or merge, plus station_needs), else nothing.
station_needs_text() {
    local station="$1" network=0 token=0 need
    if in_list "$station" "${BUILT_IN_NEEDS_STATIONS[@]}"; then
        network=1
        token=1
    fi
    while IFS= read -r need; do
        case "$need" in
            network) network=1 ;;
            token) token=1 ;;
        esac
    done < <(model_list station_needs "$station")
    if [ "$network" -eq 1 ] && [ "$token" -eq 1 ]; then
        printf 'the network and the token'
    elif [ "$network" -eq 1 ]; then
        printf 'the network'
    elif [ "$token" -eq 1 ]; then
        printf 'the token'
    fi
}

# credential_rule <NAME>: the rule a variable name breaks when it names a credential, nothing otherwise.
credential_rule() {
    local upper
    upper="$(printf '%s' "$1" | LC_ALL=C tr 'a-z' 'A-Z')"
    case "$upper" in
        *_TOKEN|*_KEY|*_SECRET|*_PASSWORD) printf '%s' "$CREDENTIAL_SUFFIX_RULE" ;;
        TOKEN|KEY|SECRET|PASSWORD|SSH_AUTH_SOCK|GIT_ASKPASS) printf '%s' "$CREDENTIAL_NAMED_RULE" ;;
    esac
}

# placeholder_ok <alias> <name> <raw>: whether this model_env row is the fixed placeholder on a local endpoint:
# the name is exactly one of PLACEHOLDER_NAMES, the value as written is exactly `local`, and every
# ANTHROPIC_BASE_URL row of the same alias (at least one) is a local endpoint. Anything else: no.
placeholder_ok() {
    local LC_ALL=C alias="$1" name="$2" raw="$3" i found=0
    in_list "$name" "${PLACEHOLDER_NAMES[@]}" || return 1
    [ "$raw" = "$PLACEHOLDER_KEY" ] || return 1
    for ((i = 0; i < ${#cfg_section[@]}; i++)); do
        if [ "${cfg_section[i]}" = "model_env" ] && [ "${cfg_key[i]}" = "$alias.$BASE_URL_NAME" ]; then
            [[ "${cfg_value[i]}" =~ $LOCAL_URL_PATTERN ]] || return 1
            found=1
        fi
    done
    [ "$found" -eq 1 ]
}

# check_floor_alias_env <alias>: a floor child holds no credentials, so a floor alias's model_env may not
# name one. Two exemptions. model_env_auth.<alias> names ONE plain variable for a local alias (one with a
# model_bins entry), exact and case-sensitive, never a forge, agent or provider credential. And the fixed
# placeholder (see PLACEHOLDER_KEY) for ANTHROPIC_API_KEY or ANTHROPIC_AUTH_TOKEN on a local endpoint.
check_floor_alias_env() {
    local alias="$1" auth exempt="" upper name rule i
    auth="$(model_map_get model_env_auth "$alias")"
    if [ -n "$auth" ]; then
        [[ "$auth" =~ ^[A-Za-z_][A-Za-z0-9_]*$ ]] ||
            fail_config "model_env_auth: alias '$(shown "$alias")' must name one variable (letters, digits and _, not starting with a digit)"
        [ -n "$(model_map_get model_bins "$alias")" ] ||
            fail_config "model_env_auth: alias '$(shown "$alias")' has no model_bins entry, so it is not a local model and cannot hold an auth variable"
        upper="$(printf '%s' "$auth" | LC_ALL=C tr 'a-z' 'A-Z')"
        case "$upper" in
            GH_TOKEN|GITHUB_TOKEN|SSH_AUTH_SOCK|GIT_ASKPASS|ANTHROPIC_API_KEY|ANTHROPIC_AUTH_TOKEN)
                fail_config "model_env_auth: alias '$(shown "$alias")' cannot exempt $auth (never exempt: $NEVER_EXEMPT_TEXT)"
                ;;
        esac
        exempt="$auth"
    fi
    for ((i = 0; i < ${#cfg_section[@]}; i++)); do
        if [ "${cfg_section[i]}" = "model_env" ] && [ "${cfg_key[i]%%.*}" = "$alias" ]; then
            name="${cfg_key[i]#*.}"
            rule="$(credential_rule "$name")"
            if [ -n "$rule" ] && [ "$name" != "$exempt" ] && ! placeholder_ok "$alias" "$name" "${cfg_raw[i]}"; then
                fail_config "model_env: alias '$(shown "$alias")' sets $name, a credential name ($rule); a floor child holds no credentials"
            fi
        fi
    done
}

# build_floor_env: floor_pairs gets NAME=value for each name of the caller's environment the allowlist keeps;
# floor_dropped gets the other names (plain identifiers only, shell bookkeeping excluded). Only the names
# are listed: a value is read for an allowed name alone.
floor_pairs=() floor_dropped=()
build_floor_env() {
    local name prefix keep
    while IFS= read -r name; do
        [[ "$name" =~ ^[A-Za-z_][A-Za-z0-9_]*$ ]] || continue
        keep=0
        if in_list "$name" "${FLOOR_ALLOWED[@]}" || windows_name_any_case "$name"; then keep=1; fi
        for prefix in "${FLOOR_PREFIXES[@]}"; do
            if [[ "$name" == "$prefix"* ]]; then keep=1; fi
        done
        if [ "$keep" -eq 1 ]; then
            floor_pairs+=("$name=${!name}")
        elif ! in_list "$name" "${FLOOR_UNREPORTED[@]}"; then
            floor_dropped+=("$name")
        fi
    done < <(compgen -e)
}

# validate_stations: the rules that hold for the whole config, whichever link starts. Station order.
validate_stations() {
    local station executor station_model escalation needs
    for station in "${STATIONS[@]}"; do
        executor="$(model_map_get station_executors "$station")"
        station_model="$(model_map_get station_models "$station")"
        escalation="$(model_map_get station_escalation "$station")"
        if [ -z "$executor" ]; then
            [ -z "$station_model" ] ||
                fail_config "station '$station' has an alias in station_models but no executor in station_executors"
            [ -z "$escalation" ] ||
                fail_config "station '$station' has a rule in station_escalation but no executor in station_executors"
            continue
        fi
        if [ "$station" = "merge" ] && [ "$executor" != "inline" ]; then
            fail_config "station_executors: station 'merge' cannot be given to the $executor executor: merge cannot be delegated (only inline is allowed)"
        fi
        if [ "$executor" != "floor" ]; then
            [ -z "$station_model" ] ||
                fail_config "station_models: station '$station' runs on the $executor executor; an alias applies only to the floor executor"
            [ -z "$escalation" ] ||
                fail_config "station_escalation: station '$station' runs on the $executor executor; an escalation rule applies only to the floor executor"
            continue
        fi
        needs="$(station_needs_text "$station")"
        [ -z "$needs" ] ||
            fail_config "station_executors: station '$station' needs $needs, so it cannot run on the floor executor"
        [ -n "$station_model" ] ||
            fail_config "station '$station' runs on the floor executor but station_models has no alias for it"
        [ -n "$escalation" ] ||
            fail_config "station '$station' runs on the floor executor but station_escalation has no rule for it"
        if [ -n "$(model_map_get link_models "$station")" ] &&
            [ "$(model_map_get link_models "$station")" != "$station_model" ]; then
            fail_config "station '$station' has model '$(shown "$(model_map_get link_models "$station")")' in link_models but alias '$(shown "$station_model")' in station_models; use one"
        fi
        check_floor_alias_env "$station_model"
    done
}

lane="" link="" prompt_file="" mode="claude" dry_run=0

while [ "$#" -gt 0 ]; do
    case "$1" in
        --lane|--link|--prompt-file|--mode)
            [ "$#" -ge 2 ] || fail_usage "missing value for $1"
            case "$1" in
                --lane) lane="$2" ;;
                --link) link="$2" ;;
                --prompt-file) prompt_file="$2" ;;
                --mode) mode="$2" ;;
            esac
            shift 2
            ;;
        --dry-run) dry_run=1; shift ;;
        -h|--help) usage; exit 0 ;;
        *) fail_usage "unknown argument: $(shown "$1")" ;;
    esac
done

[ -n "$lane" ] || fail_usage "--lane is required"
[ -n "$link" ] || fail_usage "--link is required"
[ -n "$prompt_file" ] || fail_usage "--prompt-file is required"
[[ "$lane" =~ $LANE_PATTERN ]] || fail_usage "invalid lane id '$(shown "$lane")' (must match ^[a-z0-9][a-z0-9-]{0,62}\$)"

link_is_valid=0
for valid_link in "${VALID_LINKS[@]}"; do
    if [ "$link" = "$valid_link" ]; then link_is_valid=1; fi
done
[ "$link_is_valid" -eq 1 ] || fail_usage "invalid link '$(shown "$link")' (one of: ${VALID_LINKS[*]})"

case "$mode" in
    claude|claude-remote) ;;
    *) fail_usage "invalid mode '$(shown "$mode")' (claude or claude-remote)" ;;
esac

if [ ! -f "$prompt_file" ] || [ ! -r "$prompt_file" ]; then
    fail_usage "prompt file not found or unreadable: $prompt_file"
fi
prompt="$(cat -- "$prompt_file")"
[ -n "$prompt" ] || fail_usage "prompt file is empty: $prompt_file"
[ "${#prompt}" -le "$MAX_PROMPT_CHARS" ] || fail_usage "prompt exceeds $MAX_PROMPT_CHARS characters"

claude_bin="${AIDIDIT_CLAUDE_BIN:-claude}"
bin_is_explicit=0
if [ -n "${AIDIDIT_CLAUDE_BIN:-}" ]; then bin_is_explicit=1; fi

# Per-link model routing: an explicit assignment, else the first non-suspect default, else nothing
# (the global binary, as before). The map is read here, at every link start, and never cached.
child_env=()
load_model_map
validate_stations
# The station's executor (optional): a floor station's alias takes the place of the link's model; a station
# the calling session runs (inline, subagent) starts no session.
executor="$(model_map_get station_executors "$link")"
model=""
case "$executor" in
    floor) model="$(model_map_get station_models "$link")" ;;
    inline|subagent) ;;
    *) model="$(model_map_get link_models "$link")" ;;
esac
if [ "$executor" = "inline" ] || [ "$executor" = "subagent" ]; then
    :
elif [ -n "$model" ]; then
    if model_is_suspect "$model"; then
        printf "spawn-lane: link '%s' is assigned model '%s', which is marked suspect in %s; clear it (models.suspect) or assign another model\n" \
            "$link" "$(shown "$model")" "$CONFIG_FILE" >&2
        exit "$EXIT_SUSPECT"
    fi
else
    while IFS= read -r candidate; do
        if ! model_is_suspect "$candidate"; then model="$candidate"; break; fi
    done < <(model_list models default)
fi
if [ -n "$model" ]; then
    model_is_known "$model" ||
        fail_config "model '$(shown "$model")' (used by link '$link') has no entry in model_pins, model_bins or model_env"
    pin="$(model_map_get model_pins "$model")"
    if [ -n "$pin" ]; then
        for pin_variable in "${PIN_VARIABLES[@]}"; do child_env+=("$pin_variable=$pin"); done
    fi
    routed_bin="$(model_map_get model_bins "$model")"
    if [ -n "$routed_bin" ]; then
        claude_bin="$routed_bin"
        bin_is_explicit=1
    fi
    for ((i = 0; i < ${#cfg_section[@]}; i++)); do
        if [ "${cfg_section[i]}" = "model_env" ] && [ "${cfg_key[i]%%.*}" = "$model" ]; then
            child_env+=("${cfg_key[i]#*.}=${cfg_value[i]}")
        fi
    done
fi
escalation=""
if [ "$executor" = "floor" ]; then
    escalation="$(model_map_get station_escalation "$link")"
    child_env+=("AIDIDIT_EXECUTOR=floor" "AIDIDIT_ESCALATE=$escalation")
fi

# A floor child's environment is built from the allowlist, not inherited. The names the caller's
# environment held and the allowlist does not keep are reported by the dry run, names only, sorted.
dropped_text="(none)"
if [ "$executor" = "floor" ]; then
    build_floor_env
    if [ "${#floor_dropped[@]}" -gt 0 ]; then
        dropped_text="$(printf '%s\n' "${floor_dropped[@]}" | LC_ALL=C sort | paste -sd, -)"
    fi
fi

if [ "$mode" = "claude-remote" ]; then
    claude_args=(--remote-control "${lane}-${link}" "$prompt")
else
    claude_args=(-p "$prompt")
fi

if [ "$dry_run" -eq 1 ]; then
    # Only the display is escaped: the child gets the real binary, prompt and values.
    display="DRY-RUN: $(shown "$claude_bin")"
    for arg in "${claude_args[@]}"; do
        display+=" $(shown "$arg")"
    done
    printf '%s\n' "$display"
    for pair in ${child_env[@]+"${child_env[@]}"}; do
        printf 'DRY-RUN-ENV: %s\n' "$(shown "$pair")"
    done
    case "$executor" in
        floor)
            printf 'DRY-RUN-DROPPED: %s\n' "$(shown "$dropped_text")"
            printf 'DRY-RUN-EXECUTOR: floor model=%s escalate=%s\n' "$(shown "$model")" "$escalation"
            ;;
        inline|subagent) printf 'DRY-RUN-EXECUTOR: %s\n' "$executor" ;;
    esac
    exit 0
fi

if [ "$executor" = "inline" ] || [ "$executor" = "subagent" ]; then
    printf "spawn-lane: link '%s' is set to run on the %s executor in %s (station_executors); nothing was started: run it in the calling session\n" \
        "$link" "$executor" "$CONFIG_FILE" >&2
    exit "$EXIT_NOT_SPAWNED"
fi

if [ "$bin_is_explicit" -eq 1 ] && [ -f "$claude_bin" ] && [ -x "$claude_bin" ]; then
    resolved_bin="$claude_bin"
elif resolved_bin="$(command -v -- "$claude_bin" 2>/dev/null)" && [ -n "$resolved_bin" ]; then
    :
else
    printf 'spawn-lane: claude binary not found: %s (set AIDIDIT_CLAUDE_BIN or put claude on PATH)\n' "$(shown "$claude_bin")" >&2
    exit "$EXIT_NO_CLAUDE"
fi

lane_dir="$LEDGER_ROOT/$lane"
log_path="$lane_dir/$link.log"
mkdir -p -- "$lane_dir"

# setsid (where available) detaches the session from this shell's process group so it
# survives the caller exiting; nohup covers hangups. Both exec in place, so $! is claude's pid.
launcher=(nohup)
if command -v setsid >/dev/null 2>&1; then
    launcher=(setsid nohup)
fi
if [ "$executor" = "floor" ]; then
    # Nothing but the allowed pairs and the map's reaches the child; env -i drops the rest, the map's pairs win.
    launcher=(env -i ${floor_pairs[@]+"${floor_pairs[@]}"} ${child_env[@]+"${child_env[@]}"} "${launcher[@]}")
else
    for pair in ${child_env[@]+"${child_env[@]}"}; do
        export "$pair"
    done
fi
"${launcher[@]}" "$resolved_bin" "${claude_args[@]}" >"$log_path" 2>&1 </dev/null &
spawned_pid=$!
disown "$spawned_pid" 2>/dev/null || true

printf 'SPAWNED lane=%s link=%s pid=%s log=%s\n' "$lane" "$link" "$spawned_pid" "$log_path"
