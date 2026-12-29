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
#                  Newlines in the prompt are shown as \n and \r so the line stays single.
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
# Output on success: SPAWNED lane=<lane> link=<link> pid=<pid> log=<path>
# Exit codes: 0 ok, 2 usage/validation error (including a malformed model map),
#             3 claude binary not found, 4 the link is assigned a model marked suspect.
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
readonly CONFIG_FILE='.specify/extensions/aididit/aididit-config.yml'
readonly PIN_VARIABLES=(ANTHROPIC_DEFAULT_OPUS_MODEL ANTHROPIC_DEFAULT_SONNET_MODEL ANTHROPIC_DEFAULT_HAIKU_MODEL)
readonly ENTRY_PATTERN='^[[:space:]]+([A-Za-z0-9][A-Za-z0-9._-]*):[[:space:]]*(.*)$'
readonly ENV_KEY_PATTERN='^([A-Za-z0-9_-]+)\.([A-Za-z_][A-Za-z0-9_]*)$'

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

# The model map: one row per "key: value" line of the five model sections, kept in parallel arrays.
cfg_section=() cfg_key=() cfg_value=()

load_model_map() {
    [ -f "$CONFIG_FILE" ] || return 0
    local line section="" key value model name known_link candidate
    while IFS= read -r line || [ -n "$line" ]; do
        line="${line%$'\r'}"
        if [[ ! "$line" =~ [^[:space:]] ]] || [[ "$line" =~ ^[[:space:]]*# ]]; then continue; fi
        if [[ ! "$line" =~ ^[[:space:]] ]]; then
            section="${line%%:*}"
            continue
        fi
        case "$section" in
            models|link_models|model_pins|model_bins|model_env) ;;
            *) continue ;;
        esac
        line="${line%%[[:space:]]#*}"
        if [[ ! "$line" =~ $ENTRY_PATTERN ]]; then
            line="${line#"${line%%[![:space:]]*}"}"
            fail_config "unreadable line in $section: '$line' (expected 'key: value')"
        fi
        key="${BASH_REMATCH[1]}"
        value="${BASH_REMATCH[2]}"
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
        esac
        cfg_section+=("$section")
        cfg_key+=("$key")
        cfg_value+=("$value")
    done <"$CONFIG_FILE"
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

# model_list <section> <key>: the comma-separated value, one trimmed item per line.
model_list() {
    local items item
    IFS=',' read -r -a items <<<"$(model_map_get "$1" "$2")"
    for item in ${items[@]+"${items[@]}"}; do
        item="${item#"${item%%[![:space:]]*}"}"
        item="${item%"${item##*[![:space:]]}"}"
        if [ -n "$item" ]; then printf '%s\n' "$item"; fi
    done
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
        *) fail_usage "unknown argument: $1" ;;
    esac
done

[ -n "$lane" ] || fail_usage "--lane is required"
[ -n "$link" ] || fail_usage "--link is required"
[ -n "$prompt_file" ] || fail_usage "--prompt-file is required"
[[ "$lane" =~ $LANE_PATTERN ]] || fail_usage "invalid lane id '$lane' (must match ^[a-z0-9][a-z0-9-]{0,62}\$)"

link_is_valid=0
for valid_link in "${VALID_LINKS[@]}"; do
    if [ "$link" = "$valid_link" ]; then link_is_valid=1; fi
done
[ "$link_is_valid" -eq 1 ] || fail_usage "invalid link '$link' (one of: ${VALID_LINKS[*]})"

case "$mode" in
    claude|claude-remote) ;;
    *) fail_usage "invalid mode '$mode' (claude or claude-remote)" ;;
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
model="$(model_map_get link_models "$link")"
if [ -n "$model" ]; then
    if model_is_suspect "$model"; then
        printf "spawn-lane: link '%s' is assigned model '%s', which is marked suspect in %s; clear it (models.suspect) or assign another model\n" \
            "$link" "$model" "$CONFIG_FILE" >&2
        exit "$EXIT_SUSPECT"
    fi
else
    while IFS= read -r candidate; do
        if ! model_is_suspect "$candidate"; then model="$candidate"; break; fi
    done < <(model_list models default)
fi
if [ -n "$model" ]; then
    model_is_known "$model" ||
        fail_config "model '$model' (used by link '$link') has no entry in model_pins, model_bins or model_env"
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

if [ "$mode" = "claude-remote" ]; then
    claude_args=(--remote-control "${lane}-${link}" "$prompt")
else
    claude_args=(-p "$prompt")
fi

if [ "$dry_run" -eq 1 ]; then
    display="DRY-RUN: $claude_bin"
    for arg in "${claude_args[@]}"; do
        display+=" $arg"
    done
    display="${display//$'\r'/\\r}"
    printf '%s\n' "${display//$'\n'/\\n}"
    for pair in ${child_env[@]+"${child_env[@]}"}; do
        printf 'DRY-RUN-ENV: %s\n' "$pair"
    done
    exit 0
fi

if [ "$bin_is_explicit" -eq 1 ] && [ -f "$claude_bin" ] && [ -x "$claude_bin" ]; then
    resolved_bin="$claude_bin"
elif resolved_bin="$(command -v -- "$claude_bin" 2>/dev/null)" && [ -n "$resolved_bin" ]; then
    :
else
    printf 'spawn-lane: claude binary not found: %s (set AIDIDIT_CLAUDE_BIN or put claude on PATH)\n' "$claude_bin" >&2
    exit "$EXIT_NO_CLAUDE"
fi

lane_dir="$LEDGER_ROOT/$lane"
log_path="$lane_dir/$link.log"
mkdir -p -- "$lane_dir"

# setsid (where available) detaches the session from this shell's process group so it
# survives the caller exiting; nohup covers hangups. Both exec in place, so $! is claude's pid.
for pair in ${child_env[@]+"${child_env[@]}"}; do
    export "$pair"
done
launcher=(nohup)
if command -v setsid >/dev/null 2>&1; then
    launcher=(setsid nohup)
fi
"${launcher[@]}" "$resolved_bin" "${claude_args[@]}" >"$log_path" 2>&1 </dev/null &
spawned_pid=$!
disown "$spawned_pid" 2>/dev/null || true

printf 'SPAWNED lane=%s link=%s pid=%s log=%s\n' "$lane" "$link" "$spawned_pid" "$log_path"
