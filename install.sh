#!/bin/sh
# SPDX-License-Identifier: AGPL-3.0-only
# Alternative frontend to the native plugin managers; no Python bootstrap.
set -eu
plugin_host=auto
plugin_marketplace=https://github.com/jayanez/agent-braid.git
plugin_ref=plugin-dist
plugin_ref_explicit=false
plugin_dry_run=false
# Oldest Claude Code on which a native install of this plugin was observed.
plugin_claude_minimum=2.1.292
# The notices companion (SPEC-094) is a second plugin, only for Claude Code and only with --with-notices. This is the
# version on which its host behaviour was observed.
plugin_notices=false
plugin_notices_minimum=2.1.358
plugin_notices_refusal=
plugin_notices_silence=
plugin_fallback=https://github.com/jayanez/agent-braid/blob/develop/docs/tooling/INSTALL.md
usage() {
    printf '%s\n' 'Usage: sh install.sh [--host codex|claude|opencode|all] [--marketplace URL_OR_PATH] [--ref REF] [--with-notices] [--dry-run]'
    printf '%s\n' '  all installs for every supported host found on PATH (Codex, Claude Code, OpenCode); both is a deprecated alias for codex + claude only.'
    printf '%s\n' '  --ref TAG pins one release, for example agent-braid--v0.1.0-alpha.10; without it the plugin-dist branch is followed.'
    printf '%s\n' "  --with-notices also installs the experimental notices companion, for Claude Code $plugin_notices_minimum or later."
    printf '%s\n' '  Supported: macOS on Apple silicon (arm64) and Linux x86_64 with glibc 2.28 or later.'
}
skip() { printf 'Agent Braid installer: %s not found on PATH; skipping.\n' "$1" >&2; }
refuse() { printf 'Agent Braid installer: %s\n' "$*" >&2; exit 2; }
# at_least HAVE NEED: compare up to three numeric version fields.
at_least() {
    awk -v have="$1" -v need="$2" 'BEGIN {
        split(have, h, "."); split(need, n, ".")
        for (i = 1; i <= 3; i++) if (h[i] + 0 != n[i] + 0) exit !(h[i] + 0 > n[i] + 0)
    }'
}
# json_rows KEY...: the quoted string values of KEYs, one line per object of the JSON array on standard input.
# Nested objects are not looked at, key order does not matter, and an incomplete document gives no line.
json_rows() {
    LC_ALL=C grep -oE '"([^"\\]|\\.)*"|[][{}:,]' | awk -v wanted="$*" '
        BEGIN { count = split(wanted, keys, " ") }
        NR == 1 { array = ($0 == "[") }
        /^[[{]$/ { depth++; if (depth == 2) { split("", value); key = ""; is_value = 0 }; next }
        /^[]}]$/ {
            if (depth == 2 && $0 == "}") {
                row = value[keys[1]]
                for (i = 2; i <= count; i++) row = row " " value[keys[i]]
                rows = rows row "\n"
            }
            depth--; next
        }
        depth != 2 { next }
        $0 == ":" { is_value = 1; next }
        $0 == "," { is_value = 0; next }
        is_value { value[key] = $0; next }
        { key = substr($0, 2, length($0) - 2) }
        END { if (array && depth == 0) printf "%s", rows }'
}
# The next three functions are the rule by which the companion finds the main plugin. They are the text of its
# scripts/notify-hook.sh, and a test compares the two.
# shellcheck disable=SC2034  # only the companion reads the size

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

# notices_silence ROOT: why the companion that is installed in ROOT finds no main plugin; empty if it finds one.
# A second line, if there is one, is the command that lets it.
notices_silence() (
    set +eu
    exec 2>/dev/null
    CLAUDE_PLUGIN_ROOT=$1
    market='' user=''
    if find_launch; then exit 0; fi
    set +f  # `facts` sets it
    if [ -z "$market" ]; then
        echo "'claude plugin list --json' shows no directory of it at user scope that can be read"
        exit 0
    fi
    count=0 foreign=''
    for candidate in "$market"/agent-braid/*/launch; do
        version=${candidate%/launch}
        [ ! -e "$version/.orphaned_at" ] && [ -f "$candidate" ] || continue
        count=$((count + 1))
        for name in "$market/agent-braid" "$version" "$candidate"; do
            facts "$name"
            [ ! -h "$name" ] && [ "$owner" = "$user" ] || foreign=1
        done
    done
    if [ "$count" = 0 ]; then
        echo "there is no main plugin in $market"
    elif [ "$count" != 1 ]; then
        echo "there are $count versions of the main plugin in $market/agent-braid, and the host has not marked the old one yet; run this installer again later"
    elif [ -n "$foreign" ]; then
        echo "the main plugin in $market/agent-braid is a link or belongs to another user"
    else
        echo "the group or others can write to the main plugin in $market/agent-braid"
        printf "chmod -R go-w '%s'\\n" "$(printf '%s\n' "$market/agent-braid" | sed "s/'/'\\\\''/g")"
    fi
)
# notices_root: the directory of the companion that is installed at user scope; empty if there is none.
notices_root() {
    claude plugin list --json </dev/null 2>/dev/null | json_rows id scope installPath |
        sed -n 's/^"agent-braid-notify@agent-braid" "user" "\(.*\)"$/\1/p'
}
unsupported() {
    refuse "Unsupported platform: $1. Nothing was installed. The native plugin runs on macOS on Apple silicon (arm64) and on Linux x86_64 with glibc 2.28 or later. On other platforms use the Python fallback install: $plugin_fallback"
}
run() {
    if [ "$plugin_dry_run" = true ]; then
        printf 'Would run:'
        printf ' <%s>' "$@"
        printf '\n'
    else
        # A piped install.sh is read from stdin, so no host command may consume it.
        "$@" </dev/null || refuse 'Native manager failed; inspect its output. Earlier selected host operations may already have completed.'
    fi
}
# quote WORD: as it is, or in single quotes when a shell would read something else.
quote() {
    case $1 in
        ''|=*|*[!A-Za-z0-9_./:@=+,-]*) printf "'%s'" "$(printf '%s\n' "$1" | sed "s/'/'\\\\''/g")" ;;
        *) printf '%s' "$1" ;;
    esac
}
# rerun_line OPTION...: the command that starts this installer again with the same options. A piped one has no file.
rerun_line() {
    case $0 in
        *.sh) printf 'sh %s' "$(quote "$0")" ;;
        *) printf '%s' 'curl -fsSL https://raw.githubusercontent.com/jayanez/agent-braid/develop/install.sh | sh -s --' ;;
    esac
    for word do printf ' %s' "$(quote "$word")"; done
    printf '\n'
}
# Everything that acts is in main, and only the last line calls it, inside braces that must close: a download that was cut in
# the pipe form installs nothing.
main() {
    # Before the first program starts: a relative or empty entry of PATH names a directory below the current one, which can
    # be a repository that carries a program of this name. Only the absolute entries stay, as in the packaged launch.
    plugin_rest=${PATH-}:
    plugin_path=
    while [ -n "$plugin_rest" ]; do
        plugin_entry=${plugin_rest%%:*}
        plugin_rest=${plugin_rest#*:}
        case "$plugin_entry" in /*) plugin_path=$plugin_path${plugin_path:+:}$plugin_entry ;; esac
    done
    export PATH="${plugin_path:-/usr/bin:/bin}"
    plugin_rerun=$(rerun_line "$@")
    while [ "$#" -gt 0 ]; do
        case "$1" in
            --host|--marketplace|--ref)
                [ "$#" -ge 2 ] || refuse "Missing value for $1"
                case "$2" in ''|-*) refuse "Invalid value for $1" ;; esac
                case "$1" in
                    --host) plugin_host=$2 ;;
                    --marketplace) plugin_marketplace=$2; [ "$plugin_ref_explicit" = true ] || plugin_ref= ;;
                    --ref) plugin_ref=$2; plugin_ref_explicit=true ;;
                esac
                shift 2 ;;
            --with-notices) plugin_notices=true; shift ;;
            --dry-run) plugin_dry_run=true; shift ;;
            --help|-h) usage; exit 0 ;;
            *) usage >&2; refuse "Unknown option: $1" ;;
        esac
    done
    case "$plugin_host" in auto|codex|claude|opencode|all|both) ;; *) refuse 'Select codex, claude, opencode or all' ;; esac
    [ -n "$plugin_marketplace" ] || refuse 'Marketplace cannot be empty'
    plugin_platform="$(uname -s) $(uname -m)"
    case "$plugin_platform" in
        'Darwin arm64') ;;
        'Darwin x86_64') unsupported "$plugin_platform (on an Apple silicon Mac, use a terminal that does not run under Rosetta)" ;;
        'Linux x86_64')
            plugin_glibc=$(getconf GNU_LIBC_VERSION 2>/dev/null) || plugin_glibc=
            plugin_glibc=${plugin_glibc#glibc }
            [ -n "$plugin_glibc" ] || unsupported "$plugin_platform without glibc"
            at_least "$plugin_glibc" 2.28 || unsupported "$plugin_platform with glibc $plugin_glibc"
            case "$(uname -r)" in
                *[Mm]icrosoft*) printf '%s\n' 'Agent Braid installer: WSL detected; this plugin has not been observed on WSL. Installing the Linux x86_64 package.' >&2 ;;
            esac ;;
        *) unsupported "$plugin_platform" ;;
    esac
    command -v git >/dev/null 2>&1 || refuse 'Git is required by the native marketplace managers'
    plugin_codex=false
    plugin_claude=false
    plugin_opencode=false
    command -v codex >/dev/null 2>&1 && plugin_codex=true
    command -v claude >/dev/null 2>&1 && plugin_claude=true
    command -v opencode >/dev/null 2>&1 && plugin_opencode=true
    if [ "$plugin_host" = auto ]; then
        if [ "$plugin_codex:$plugin_claude" = true:true ]; then
            if [ -t 0 ]; then
                printf 'Install for codex, claude or all? ' >&2
                read -r plugin_host
                case "$plugin_host" in codex|claude|all) ;; *) refuse 'No valid host selected' ;; esac
            else
                refuse 'Both hosts found; pass --host codex, --host claude or --host all'
            fi
        elif [ "$plugin_codex" = true ]; then plugin_host=codex
        elif [ "$plugin_claude" = true ]; then plugin_host=claude
        elif [ "$plugin_opencode" = true ]; then plugin_host=opencode
        else refuse 'Install Codex, Claude Code or OpenCode first, then rerun this command'
        fi
    fi
    # Resolve the selected hosts and preflight them all before changing any.
    plugin_do_codex=false
    plugin_do_claude=false
    plugin_do_opencode=false
    case "$plugin_host" in
        codex) plugin_do_codex=true ;;
        claude) plugin_do_claude=true ;;
        opencode) plugin_do_opencode=true ;;
        both)
            printf '%s\n' 'Agent Braid installer: --host both is deprecated; use --host all.' >&2
            plugin_do_codex=true
            plugin_do_claude=true ;;
        all)
            if [ "$plugin_codex" = true ]; then plugin_do_codex=true; else skip Codex; fi
            if [ "$plugin_claude" = true ]; then plugin_do_claude=true; else skip 'Claude Code'; fi
            if [ "$plugin_opencode" = true ]; then plugin_do_opencode=true; else skip OpenCode; fi
            [ "$plugin_do_codex:$plugin_do_claude:$plugin_do_opencode" != false:false:false ] || refuse 'No supported host found; install Codex, Claude Code or OpenCode first, then rerun this command' ;;
    esac
    [ "$plugin_do_codex" = false ] || [ "$plugin_codex" = true ] || refuse 'Codex is unavailable'
    [ "$plugin_do_claude" = false ] || [ "$plugin_claude" = true ] || refuse 'Claude Code is unavailable'
    [ "$plugin_do_opencode" = false ] || [ "$plugin_opencode" = true ] || refuse 'OpenCode is unavailable'
    [ "$plugin_notices" = false ] || [ "$plugin_do_claude" = true ] ||
        refuse 'The notices companion is a Claude Code plugin; use --with-notices with --host claude, or with --host all when Claude Code is on PATH. Nothing was installed'
    if [ "$plugin_do_claude" = true ]; then
        plugin_claude_version=$(claude --version </dev/null 2>/dev/null | sed -n '1s/^\([0-9][0-9.]*\).*/\1/p')
        [ -n "$plugin_claude_version" ] || refuse "Could not read the Claude Code version from 'claude --version'; nothing was installed"
        at_least "$plugin_claude_version" "$plugin_claude_minimum" ||
            refuse "Claude Code $plugin_claude_version is too old; this plugin needs $plugin_claude_minimum or later. Nothing was installed. Update Claude Code ('claude update'), then rerun this command"
    fi
    if [ "$plugin_notices" = true ]; then
        # Claude Code loads the plugins of a directory in place, and there the companion cannot find the main plugin.
        plugin_notices_path="the marketplace $plugin_marketplace is a directory path; it needs a marketplace from a Git source"
        case "$plugin_marketplace" in
            /*|.|..|./*|../*|'~'*) plugin_notices_refusal=$plugin_notices_path ;;
            *) [ ! -e "$plugin_marketplace" ] || plugin_notices_refusal=$plugin_notices_path ;;
        esac
        at_least "$plugin_claude_version" "$plugin_notices_minimum" ||
            plugin_notices_refusal="it needs Claude Code $plugin_notices_minimum or later, and this is $plugin_claude_version"
    fi
    if [ "$plugin_do_codex" = true ]; then
        if [ -n "$plugin_ref" ]; then
            run codex plugin marketplace add "$plugin_marketplace" --ref "$plugin_ref"
        else
            run codex plugin marketplace add "$plugin_marketplace"
        fi
        run codex plugin add agent-braid@agent-braid
    fi
    if [ "$plugin_do_claude" = true ]; then
        # The package is over 100 MiB; Claude Code stops a clone after 120 s unless told otherwise.
        export CLAUDE_CODE_PLUGIN_GIT_TIMEOUT_MS="${CLAUDE_CODE_PLUGIN_GIT_TIMEOUT_MS:-600000}"
        plugin_umask=$(umask)
        # The host creates its cache with this umask, and the companion refuses a main plugin that others can write. So a
        # companion that is already there needs it too, in a run without the option.
        plugin_notices_known=false
        [ "$plugin_notices" = true ] || [ -z "$(notices_root)" ] || plugin_notices_known=true
        case "$plugin_notices_known:$plugin_notices:$plugin_notices_refusal" in true:*|false:true:) umask go-w ;; esac
        plugin_claude_source=$plugin_marketplace
        [ -z "$plugin_ref" ] || plugin_claude_source="$plugin_marketplace#$plugin_ref"
        # A marketplace that is already there keeps its source and its cached version: install alone would leave
        # an older plugin in place and end as success.
        plugin_claude_known=false
        if claude plugin marketplace list --json </dev/null 2>/dev/null | json_rows name | grep -Fx '"agent-braid"' >/dev/null; then
            plugin_claude_known=true
        fi
        if [ "$plugin_claude_known" = true ] && [ "$plugin_dry_run" = false ]; then
            claude plugin install agent-braid --marketplace "$plugin_claude_source" --scope user </dev/null || {
                printf '%s\n' 'Agent Braid installer: Claude Code already has a marketplace named agent-braid and did not accept this source; the installed plugin was not changed.' \
                    'If the message above says that the source does not match, remove the old marketplace, which also uninstalls its plugin, and rerun this installer with the same options:' \
                    '  claude plugin marketplace remove agent-braid' \
                    "  $plugin_rerun" \
                    'Registered workspaces, results and consents are stored outside the plugin and stay.' >&2
                exit 2
            }
        else
            run claude plugin install agent-braid --marketplace "$plugin_claude_source" --scope user
        fi
        if [ "$plugin_claude_known" = true ]; then
            run claude plugin marketplace update agent-braid
            run claude plugin update agent-braid@agent-braid --scope user
        fi
        if [ "$plugin_dry_run" = false ]; then
            plugin_installed=$(claude plugin list --json </dev/null 2>/dev/null | json_rows id scope version |
                sed -n 's/^"agent-braid@agent-braid" "user" "\([^"]*\)"$/\1/p')
            case "$plugin_ref" in
                agent-braid--v*)
                    [ -n "$plugin_installed" ] ||
                        refuse "Could not confirm the installed version: 'claude plugin list --json' shows no version of agent-braid@agent-braid at user scope. The requested release is $plugin_ref; check it with 'claude plugin list'"
                    [ "$plugin_installed" = "${plugin_ref#agent-braid--v}" ] ||
                        refuse "Claude Code has plugin version $plugin_installed, not the requested $plugin_ref" ;;
            esac
            [ -z "$plugin_installed" ] || printf 'Installed for Claude Code: agent-braid %s\n' "$plugin_installed"
        fi
        if [ "$plugin_notices:$plugin_notices_refusal" = true: ]; then
            # `run` ends the installer on a failure, so a subshell keeps the hosts that follow.
            if (
                run claude plugin install agent-braid-notify@agent-braid --scope user
                [ "$plugin_claude_known" = false ] || run claude plugin update agent-braid-notify@agent-braid --scope user
            ); then
                if [ "$plugin_dry_run" = false ]; then
                    plugin_notices_silence=$(notices_silence "$(notices_root)")
                    [ -n "$plugin_notices_silence" ] || printf '%s\n' \
                        'Installed for Claude Code: the experimental notices companion, agent-braid-notify. Its hooks run in every session, also with the main plugin disabled.' \
                        'To remove it: claude plugin uninstall agent-braid-notify@agent-braid --scope user'
                fi
            else
                plugin_notices_refusal='Claude Code did not accept it; see its output above. The release that you selected may not have the companion'
            fi
        elif [ "$plugin_notices_known:$plugin_dry_run" = true:false ]; then
            plugin_notices_silence=$(notices_silence "$(notices_root)")
        fi
        umask "$plugin_umask"
    fi
    if [ "$plugin_do_opencode" = true ]; then
        # OpenCode installs from a Git source, not a marketplace: map the marketplace to one.
        case "$plugin_marketplace" in
            https://github.com/*/*) plugin_opencode_source=${plugin_marketplace#https://github.com/}
                plugin_opencode_source=github:${plugin_opencode_source%.git} ;;
            /*) plugin_opencode_source=git+file://$plugin_marketplace ;;
            *) plugin_opencode_source=git+$plugin_marketplace ;;
        esac
        [ -z "$plugin_ref" ] || plugin_opencode_source="$plugin_opencode_source#$plugin_ref"
        run opencode plugin add "$plugin_opencode_source::path:plugins/agent-braid"
    fi
    printf '%s\n' 'Next: open Agent Braid setup in your selected local host, select repositories, inspect/apply the preview and reconnect MCP.'
    printf '%s\n' 'No provider session was started. Native managers own plugin updates and removal.'
    if [ -n "$plugin_notices_refusal" ]; then
        printf 'Agent Braid installer: The notices companion was not installed: %s. The main plugin does not depend on it.\n' "$plugin_notices_refusal" >&2
        exit 3
    fi
    if [ -n "$plugin_notices_silence" ]; then
        printf 'Agent Braid installer: The notices companion does not work: Claude Code has it, but it cannot find the main plugin and says nothing, because %s. The main plugin does not depend on it.\n' \
            "$(printf '%s\n' "$plugin_notices_silence" | sed 1q)" >&2
        plugin_notices_command=$(printf '%s\n' "$plugin_notices_silence" | sed 1d)
        if [ -n "$plugin_notices_command" ]; then
            printf '%s\n' 'This installer changes no permission. To correct it, run this command and then this installer again:' \
                "  $plugin_notices_command" >&2
        fi
        printf '%s\n' 'To remove the companion: claude plugin uninstall agent-braid-notify@agent-braid --scope user' >&2
        exit 3
    fi
}
{ main "$@"; }
