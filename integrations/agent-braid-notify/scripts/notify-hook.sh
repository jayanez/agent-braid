#!/bin/sh
# SPDX-License-Identifier: AGPL-3.0-only
# The only code that the host runs for the notices companion: notify-hook.sh <H1..H6>, hook input on standard input.
# The contract is "The wrapper" in SPEC-094. It fails open: whatever goes wrong, the exit status is 0, nothing is
# printed, and the record gets at most one line. It prints only the notice of H2, after checking its exact shape.

# A shell ends with status 2 when a redirection of a special built-in fails, and 2 would block the tool call.
trap 'exit 0' EXIT
exec 2>/dev/null
umask 077

# A hook starts in the repository of the session, and a relative or empty entry of PATH names a directory there. Only the absolute
# ones stay, as in the packaged launch.
rest=${PATH-}:
path=
while [ -n "$rest" ]; do
    entry=${rest%%:*}
    rest=${rest#*:}
    case "$entry" in /*) path=$path${path:+:}$entry ;; esac
done
export PATH="${path:-/usr/bin:/bin}"

# setting NAME DEFAULT: the word in notify/NAME, DEFAULT without a file, "unreadable" otherwise. Built-ins only.
setting() {
    word=unreadable
    for path in "$home" "$home/notify"; do
        [ ! -e "$path" ] || { [ -d "$path" ] && [ -x "$path" ]; } || return
    done
    path=$home/notify/$1
    [ ! -h "$home/notify" ] && [ ! -h "$path" ] || return
    [ -e "$path" ] || { word=$2; return; }
    [ -f "$path" ] || return
    { IFS= read -r word; IFS= read -r rest && word=unreadable; } <"$path"
    [ -z "$rest" ] || word=unreadable
}

# facts PATH: its mode, numeric owner and size as `ls` prints them; empty if it does not exist.
facts() {
    set -f  # a name can hold a pattern
    # shellcheck disable=SC2046  # the fields are what is wanted
    set -- $(ls -ldn "$1")
    bits=$1 owner=$3 size=$5
}

# own PATH...: each is no link, belongs to this user and cannot be written by the group or others.
own() {
    for path do
        [ ! -h "$path" ] || return 1
        facts "$path"
        case $bits in ?????-??-*) ;; *) return 1 ;; esac
        [ "$owner" = "$user" ] || return 1
    done
}

# private DIR: it is missing, or a directory of this user without any right for the group or others. The registry asks
# the same of the data directory. Otherwise another user could choose the mode, or what the record is.
private() {
    [ -e "$1" ] || [ -h "$1" ] || return 0
    [ ! -h "$1" ] || return 1
    facts "$1"
    set +f  # the search for `launch` needs a pattern
    case $bits in d???--[-S]--[-T]*) ;; *) return 1 ;; esac  # S and T: a setgid or sticky bit, which gives no right
    [ "$owner" = "$user" ]
}

# find_launch: the one usable `launch` of the main plugin in the marketplace directory of this plugin.
find_launch() {
    launch=
    case $CLAUDE_PLUGIN_ROOT in /*) ;; *) return 1 ;; esac
    market=$(CDPATH='' cd -P "$CLAUDE_PLUGIN_ROOT/../.." && pwd -P) && user=$(id -u) || return 1
    for candidate in "$market"/agent-braid/*/launch; do
        version=${candidate%/launch}
        [ ! -e "$version/.orphaned_at" ] || continue
        [ -f "$candidate" ] || continue
        own "$market/agent-braid" "$version" "$candidate" || continue
        [ -z "$launch" ] || return 1
        launch=$candidate
    done
    [ -n "$launch" ]
}

# record CODE: one failure line, in a place that `private` has accepted. The wrapper never reads or rotates the record,
# and drops its line when it is full.
record() {
    notify=$home/notify log=$home/notify/notices.log
    [ -e "$notify" ] || mkdir "$notify"  # not `-p`: without the data directory no repository is registered
    [ ! -h "$log" ] || return
    if [ -e "$log" ]; then
        facts "$log"
        [ -f "$log" ] && [ "$size" -le 262144 ] || return
    fi
    now=$(date -u '+%Y%m%dT%H%M%SZ %Y-%m-%dT%H:%M:%SZ') || return
    # In a shell of its own: after a write that fails, the macOS `sh` keeps the line and prints it where output goes next.
    (printf '%s\n' "agent-braid-notify-record/v0.1 false ${now%% *}-$$ ${now#* } unobserved $handler $mode no-opinion none guard-error:$1") >>"$log"
}

# Our own lines go through the pipe of the child's output. Each begins with `mark`, which has the number of this process,
# and has its only line end at its end: a shell can write at each line end, and a write of its own can be cut in two.
# Each comes twice: to the macOS `sh` a line ends at a zero byte, so one that the child left there hides the first.

# watch PID: TERM after 3 s, with a line of our own before it. TERM ends it with its sleep.
watch() {
    trap '' PIPE  # with the reader gone, the line would end the watchdog before it stops the child
    trap 'kill "$!"; exit' TERM
    sleep 3 &
    wait "$!"
    trap '' TERM  # a signal could break off the line, which can have to wait for the reader
    printf '%s timeout\n' "$mark" "$mark" >&4
    kill -TERM "$1"
}

# stop PID: KILL after 4 s, unless TERM ends it before. It is a process of its own and writes nothing: a child that never
# stops writing keeps the pipe full, and then `watch` waits with its line for as long as the reader needs.
stop() {
    trap 'kill "$!"; exit' TERM
    sleep 4 &
    wait "$!"
    kill -KILL "$1"
}

# run: the child under the watchdog, its output, and then one line of our own with its status.
run() {
    # A background command reads /dev/null unless it is redirected, and in dash `<&0` would be that /dev/null.
    "$launch" plugin hook-check --handler "$handler" <&3 3<&- &
    child=$!
    watch "$child" 4>&1 </dev/null >/dev/null 3<&- &
    watchdog=$!
    stop "$child" </dev/null >/dev/null 3<&- &
    wait "$child"
    status=$?
    kill "$watchdog" "$!"  # and no `wait` for them: a shell that is about to wait for its sleep can handle TERM only after it
    # Except after KILL: then the line of the watchdog can still be waiting, and it has to come before the last line.
    [ "$status" != 137 ] || wait "$watchdog"
    printf '%s end %s\n' "$mark" "$status" "$mark" "$status"
}

# judge: read what `run` writes, up to its last line and not to the end: a process that the child left can hold the pipe.
judge() {
    LC_ALL=C
    count=0 output='' status='' watchdog=''
    while IFS= read -r line; do
        case $line in
            *"$mark timeout") watchdog=1; continue ;;
            *"$mark end "*) status=${line##*"$mark end "} line=${line%"$mark end "*} ;;
        esac
        # Before our last line stands nothing, or a last line of the child without its end.
        if [ -z "$status" ] || [ -n "$line" ]; then
            count=$((count + 1))
            [ "$count" -gt 1 ] || output=$line
        fi
        [ -z "$status" ] || break
    done
    if [ "$status" != 0 ]; then
        if [ "$watchdog" = 1 ]; then record timeout; else record child-failed; fi
        return
    fi
    [ "$watchdog" != 1 ] || return  # it ended with 0 after TERM and has written its own line
    [ "$count" -le 1 ] || { record output-rejected; return; }
    [ "$output" != '{}' ] || return
    prefix='{"hookSpecificOutput":{"hookEventName":"PreToolUse","additionalContext":"' suffix='"}}'
    body=
    case $output in "$prefix"*"$suffix") body=${output#"$prefix"} body=${body%"$suffix"} ;; esac
    case $body in '' | *[!A-Za-z0-9\ .,\;:\(\)/-]*) record output-rejected; return ;; esac
    [ "${#body}" -le 600 ] || { record output-rejected; return; }
    [ "$handler $mode" = 'H2 warn' ] || return
    printf '%s\n' "$output"
}

mark=notify-hook-$$
handler=$1
case $handler in H[1-6]) ;; *) exit 0 ;; esac
# The data directory as `plugin_registry.home_path` finds it. The runtime supports two systems; only macOS has this path.
# shellcheck disable=SC2088  # Python expands these two forms, and a shell does not
case $AGENT_BRAID_HOME in
    '')
        [ -n "$HOME" ] || exit 0
        if [ -d /System/Library/CoreServices ]; then
            home="$HOME/Library/Application Support/AgentBraid"
        else
            case $XDG_DATA_HOME in /*) home=$XDG_DATA_HOME/agent-braid ;; *) home=$HOME/.local/share/agent-braid ;; esac
        fi ;;
    '~' | '~/'*)
        [ -n "$HOME" ] || exit 0
        home=$HOME${AGENT_BRAID_HOME#'~'} ;;
    *) home=$AGENT_BRAID_HOME ;;
esac
# Anything else is below the working directory, which is the repository of the session; so is the `~name` of another user.
case $home in /*) ;; *) exit 0 ;; esac
setting mode warn
mode=$word
case $mode in audit | warn) ;; *) exit 0 ;; esac
case $handler in H[3-6]) setting inbox on; [ "$word" = on ] || exit 0 ;; esac
user=$(id -u)
# Not a line about it either: in such a place nothing is written.
private "$home" && private "$home/notify" || exit 0
if find_launch; then
    run 3<&0 | judge
else
    record runtime-not-found
fi
exit 0
