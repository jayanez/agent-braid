#!/bin/sh
# SPDX-License-Identifier: AGPL-3.0-only
# Alternative frontend to the native plugin managers; no Python bootstrap.
# First of all, for `curl ... | sh`: when the download was cut, the shell comes to the end without having started `main`.
trap 'echo "Agent Braid installer: the script is not complete. Nothing was installed; download it again" >&2; exit 1' EXIT
set -eu
plugin_host=auto
plugin_marketplace=https://github.com/jayanez/agent-braid.git
plugin_ref=plugin-dist
plugin_ref_explicit=false
plugin_dry_run=false
# Oldest Claude Code on which a native install of this plugin was observed.
plugin_claude_minimum=2.1.292
# Oldest Codex and OpenCode on which an installation, a removal and a new installation were observed.
plugin_codex_minimum=0.164.0
plugin_opencode_minimum=2.1.4
plugin_uninstall=false
# The private directory for the package that is verified before Codex or OpenCode changes; removed at the end.
plugin_work=
# The notices companion (SPEC-094) is a second plugin, only for Claude Code and only with --with-notices. This is the
# version on which its host behaviour was observed.
plugin_notices=false
plugin_notices_minimum=2.1.358
plugin_notices_refusal=
plugin_notices_silence=
plugin_fallback=https://github.com/jayanez/agent-braid/blob/develop/docs/tooling/INSTALL.md
usage() {
    printf '%s\n' 'Usage: sh install.sh [--host codex|claude|opencode|all] [--marketplace URL_OR_PATH] [--ref REF] [--with-notices] [--dry-run]'
    printf '%s\n' '       sh install.sh --uninstall --host codex|claude|opencode|all [--dry-run]'
    printf '%s\n' '  all installs for every supported host found on PATH (Codex, Claude Code, OpenCode); both is a deprecated alias for codex + claude only.'
    printf '%s\n' '  --ref TAG pins one release, as agent-braid--v<version>; without it the plugin-dist branch is followed.'
    printf '%s\n' "  --with-notices also installs the experimental notices companion, for Claude Code $plugin_notices_minimum or later."
    printf '%s\n' '  For Codex and OpenCode the package is downloaded and verified before the host changes, so it is downloaded twice.'
    printf '%s\n' '  --uninstall removes the plugin and its marketplace; registered workspaces, results and consents stay.'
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
# Nested objects are not looked at, key order does not matter, and an incomplete document gives no line and status 1.
json_rows() { json_rows_at '[' 2 "$@"; }
# codex_rows KEY...: the same for the arrays in the JSON object that Codex prints.
codex_rows() { json_rows_at '{' 3 "$@"; }
json_rows_at() {
    json_root=$1 json_level=$2
    shift 2
    LC_ALL=C grep -oE '"([^"\\]|\\.)*"|[][{}:,]' | awk -v root="$json_root" -v level="$json_level" -v wanted="$*" '
        BEGIN { count = split(wanted, keys, " ") }
        NR == 1 { array = ($0 == root) }
        /^[[{]$/ { depth++; if (depth == level) { split("", value); key = ""; is_value = 0 }; next }
        /^[]}]$/ {
            if (depth == level && $0 == "}") {
                row = value[keys[1]]
                for (i = 2; i <= count; i++) row = row " " value[keys[i]]
                rows = rows row "\n"
            }
            depth--; next
        }
        depth != level { next }
        $0 == ":" { is_value = 1; next }
        $0 == "," { is_value = 0; next }
        is_value { value[key] = $0; next }
        { key = substr($0, 2, length($0) - 2) }
        END { if (!array || depth != 0) exit 1; printf "%s", rows }'
}
# listed READER KEYS ROW COMMAND...: whether the list that COMMAND prints has ROW. Sets list_has to yes, no, or unknown when
# COMMAND fails or its list cannot be read.
listed() {
    list_reader=$1 list_keys=$2 list_row=$3 list_has=unknown
    shift 3
    list_rows=$("$@" </dev/null 2>/dev/null) && list_rows=$(printf '%s\n' "$list_rows" | "$list_reader" "$list_keys") || return 0
    if printf '%s\n' "$list_rows" | grep -Fx "$list_row" >/dev/null; then list_has=yes; else list_has=no; fi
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
# sha256_check: whether every line "HASH  FILE" of standard input is right.
sha256_check() {
    if command -v sha256sum >/dev/null 2>&1; then sha256sum --status -c -; else shasum -a 256 --status -c -; fi
}
# check_package ROOT: whether the files of the package in ROOT are the ones of its inventory: names, bytes and executable
# bits. It starts nothing of the package. The inventory is read in the layout that the builder writes; any other one fails.
# Sets package_version, or package_fault.
check_package() {
    package_version='' package_fault=''
    if [ ! -f "$1/package-inventory.json" ] || [ -h "$1/package-inventory.json" ]; then
        package_fault='it has no package-inventory.json'
        return 1
    fi
    package_list=$(LC_ALL=C awk '
        function bad() { failed = 1; exit 1 }
        NR == 1 { if ($0 != "{") bad(); next }
        NR == 2 { if ($0 != "  \"files\": {") bad(); next }
        closed { tail = tail $0 "\n"; if (sub(/^  "version": "/, "")) { sub(/"$/, ""); version = $0 }; next }
        name == "" && /^    "[^"\\]+": [{]$/ { name = substr($0, 6, length($0) - 9); next }
        name == "" { if ($0 != "  },") bad(); closed = 1; next }
        /^      "executable": (true|false),$/ { executable = ($0 ~ /true/); next }
        /^      "sha256": "[0-9a-f]+",$/ && length($0) == 83 { hash = substr($0, 18, 64); next }
        /^      "sizeBytes": [0-9]+$/ { next }
        /^    [}],?$/ {
            if (hash == "") bad()
            print "file " hash "  ./" name
            if (executable) print "executable ./" name
            name = hash = ""; next
        }
        { bad() }
        END {
            if (failed || version !~ /^[0-9A-Za-z.+-]+$/) exit 1
            if (tail != "  \"schema\": \"agent-braid-plugin-package/v1\",\n  \"version\": \"" version "\"\n}\n") exit 1
            print "version " version
        }' "$1/package-inventory.json" 2>/dev/null) || { package_fault='its package-inventory.json cannot be read'; return 1; }
    package_found=$(cd "$1" && find . ! -type d ! -path ./package-inventory.json | LC_ALL=C sort) || package_found=
    package_named=$(printf '%s\n' "$package_list" | sed -n 's/^file [0-9a-f]*  //p' | LC_ALL=C sort)
    if [ "$package_found" != "$package_named" ] || [ -n "$(cd "$1" && find . ! -type d ! -type f)" ]; then
        package_fault='it has other files than its inventory'
        return 1
    fi
    package_found=$(cd "$1" && find . -type f ! -path ./package-inventory.json \( -perm -100 -o -perm -010 -o -perm -001 \) | LC_ALL=C sort)
    package_named=$(printf '%s\n' "$package_list" | sed -n 's/^executable //p' | LC_ALL=C sort)
    if [ "$package_found" != "$package_named" ]; then
        package_fault='other files are executable than its inventory says'
        return 1
    fi
    if ! (cd "$1" && printf '%s\n' "$package_list" | sed -n 's/^file //p' | sha256_check); then
        package_fault='a file is not the one of its inventory'
        return 1
    fi
    package_version=$(printf '%s\n' "$package_list" | sed -n 's/^version //p')
}
# same_package ROOT: whether ROOT is the package that was verified before.
same_package() {
    check_package "$1" || return 1
    cmp -s "$1/package-inventory.json" "$plugin_candidate/package-inventory.json" || {
        package_fault="it is another package, of version $package_version"
        return 1
    }
}
# verify_candidate ROOT HOST: refuse before any host changes, unless ROOT is a whole package of the selected release.
verify_candidate() {
    check_package "$1" || refuse "The package for $2 was not accepted: $package_fault. Nothing was installed"
    case "$plugin_ref" in
        agent-braid--v*) [ "$package_version" = "${plugin_ref#agent-braid--v}" ] ||
            refuse "The package of $plugin_ref says that its version is $package_version. Nothing was installed" ;;
    esac
}
# fetch_candidate URL: the package of URL and the selected ref, in $plugin_work/source.
fetch_candidate() {
    [ ! -d "$plugin_work/source" ] || return 0
    printf 'Downloading the package of %s to verify it before a host changes.\n' "$1${plugin_ref:+ ($plugin_ref)}"
    (
        unset GIT_DIR GIT_WORK_TREE GIT_INDEX_FILE GIT_OBJECT_DIRECTORY
        export GIT_TERMINAL_PROMPT=0
        exec </dev/null
        git init -q "$plugin_work/source" && cd "$plugin_work/source" &&
            git fetch -q --depth 1 --no-tags -- "$1" "${plugin_ref:-HEAD}" && git checkout -q FETCH_HEAD -- plugins/agent-braid
    ) || refuse 'Could not download the package; see the message of Git above. Nothing was installed'
}
# jsonc_values FILE: one line per string of a JSON file with comments: its path, a tab and the string. An object or an array
# gives its bracket. Status 1 if the file is not complete. FILE - is standard input.
jsonc_values() {
    LC_ALL=C awk '
        function bad() { failed = 1; exit 1 }
        function path(  i, text) { for (i = 1; i <= depth; i++) text = text "/" key[i]; return text }
        NR == 1 { sub(/^\357\273\277/, "") }
        {
            rest = $0
            while (rest != "") {
                if (comment) {
                    if (!(i = index(rest, "*/"))) break
                    rest = substr(rest, i + 2); comment = 0; continue
                }
                if (match(rest, /^[ \t\r]+/)) { rest = substr(rest, RLENGTH + 1); continue }
                if (substr(rest, 1, 2) == "//") break
                if (substr(rest, 1, 2) == "/*") { rest = substr(rest, 3); comment = 1; continue }
                if (match(rest, /^"([^"\\]|\\.)*"/)) {
                    text = substr(rest, 2, RLENGTH - 2); rest = substr(rest, RLENGTH + 1)
                    if (!depth) bad()
                    gsub(/\\\//, "/", text)
                    if (kind[depth] == "{" && !value) key[depth] = text
                    else print path() "\t" text
                    continue
                }
                mark = substr(rest, 1, 1)
                if (mark == "{" || mark == "[") {
                    if (depth) print path() "\t" mark
                    else if (seen++ || mark == "[") bad()
                    kind[++depth] = mark; key[depth] = (mark == "[" ? "[]" : ""); value = 0
                } else if (mark == "}" || mark == "]") {
                    if (!depth || kind[depth] != (mark == "}" ? "{" : "[")) bad()
                    depth--; value = 1
                } else if (!depth) bad()
                else if (mark == ":") value = 1
                else if (mark == ",") value = 0
                else if (match(rest, /^[-+.0-9A-Za-z]+/)) { rest = substr(rest, RLENGTH + 1); continue }
                else bad()
                rest = substr(rest, 2)
            }
        }
        END { if (failed || depth || comment || !seen) exit 1 }' "$1"
}
# opencode_second TEXT: one more line of what has to go first.
opencode_second() {
    opencode_others="$opencode_others  $1
"
}
# opencode_document WHERE NAME VALUES: judge one configuration, WHERE as the user reads it, NAME its path or variable, and
# VALUES as jsonc_values prints them.
opencode_document() {
    # The sources that plugin_opencode.py of the package also takes for this plugin.
    opencode_sources=$(printf '%s\n' "$3" | sed -nE 's#^/(plugins?)/\[\](/\[\]|/package)?'"$(printf '\t')"'#\1 #p' |
        grep -iE '^plugins? (agent-braid($|@)|.*jayanez/agent-braid($|[/#.@])|(.*[/:])?plugins/agent-braid/?$)' || :)
    while IFS= read -r opencode_entry; do
        [ -n "$opencode_entry" ] || continue
        opencode_source=${opencode_entry#* }
        if [ "${opencode_entry%% *}:$2" != "plugins:$opencode_file" ]; then
            opencode_second "delete the entry $(quote "$opencode_source") from $1"
        else
            opencode_removable="$opencode_removable$opencode_source
"
            if [ "$opencode_source:$opencode_own" = "$plugin_opencode_source:0" ]; then opencode_own=1
            else opencode_second "opencode plugin remove $(quote "$opencode_source")"
            fi
        fi
    done <<EOF
$opencode_sources
EOF
    if printf '%s\n' "$3" | grep -E "^/mcp/(servers/)?agent-braid$(printf '\t')" >/dev/null; then
        opencode_second "delete the MCP server \"agent-braid\" from $1, or run 'agent-braid tooling uninstall --host opencode' if a Python installation wrote it"
    fi
}
opencode_unreadable() {
    refuse "The OpenCode configuration $1 cannot be read, so a second source cannot be excluded. Correct it, then rerun this command. Nothing was changed"
}
# opencode_scan: what the user and system configuration of OpenCode loads of Agent Braid. opencode_own is 1 when the host has
# the selected source where its own command keeps it; opencode_others has a line for everything else, and opencode_removable
# the sources that the command of the host can remove.
opencode_scan() {
    opencode_own=0 opencode_others='' opencode_removable='' opencode_file=''
    # The file that `opencode plugin add` and `remove` edit is the first one that exists.
    for opencode_name in opencode.json opencode.jsonc .opencode/opencode.json .opencode/opencode.jsonc; do
        [ -n "$opencode_file" ] || [ ! -f "$opencode_config/$opencode_name" ] || opencode_file=$opencode_config/$opencode_name
    done
    case "$plugin_platform" in Darwin*) opencode_system='/Library/Application Support/opencode' ;; *) opencode_system=/etc/opencode ;; esac
    set -- "$opencode_config/opencode.json" "$opencode_config/opencode.jsonc" "$opencode_config/.opencode/opencode.json" \
        "$opencode_config/.opencode/opencode.jsonc" "$opencode_system/opencode.json" "$opencode_system/opencode.jsonc"
    # OPENCODE_CONFIG can name one of these files; that is one source, not two.
    opencode_explicit=${OPENCODE_CONFIG-}
    for opencode_path do
        # shellcheck disable=SC3013  # sh of macOS and dash have -ef
        [ ! "$opencode_path" -ef "$opencode_explicit" ] || opencode_explicit=
    done
    for opencode_path in "$@" "$opencode_explicit"; do
        [ -e "$opencode_path" ] || continue
        # A pipe would wait for a writer.
        [ -f "$opencode_path" ] || opencode_unreadable "$opencode_path"
        opencode_values=$(jsonc_values "$opencode_path" 2>/dev/null) || opencode_unreadable "$opencode_path"
        opencode_document "$(quote "$opencode_path")" "$opencode_path" "$opencode_values"
    done
    if [ -n "${OPENCODE_CONFIG_CONTENT-}" ]; then
        opencode_values=$(printf '%s\n' "$OPENCODE_CONFIG_CONTENT" | jsonc_values - 2>/dev/null) || opencode_unreadable OPENCODE_CONFIG_CONTENT
        opencode_document 'the variable OPENCODE_CONFIG_CONTENT' OPENCODE_CONFIG_CONTENT "$opencode_values"
    fi
    for opencode_skills in "$HOME/.claude/skills" "$HOME/.agents/skills" "$opencode_config/skills" "$opencode_config/skill" \
        "$opencode_system/skills" "$opencode_system/skill"; do
        for opencode_name in "$opencode_skills"/agent-braid-*/SKILL.md; do
            [ -f "$opencode_name" ] || continue
            opencode_second "delete the skills agent-braid-* from $(quote "$opencode_skills"), or run 'agent-braid tooling uninstall' if a Python installation wrote them"
            break
        done
    done
    # OpenCode loads what is in these directories without an entry in a configuration.
    for opencode_path in "$opencode_config/plugin"/* "$opencode_config/plugins"/* "$opencode_system/plugin"/* "$opencode_system/plugins"/*; do
        [ -e "$opencode_path" ] || continue
        case "${opencode_path##*/}" in
            agent-braid|agent-braid.js|agent-braid.ts) ;;
            *) [ -f "$opencode_path/package.json" ] || continue
                jsonc_values "$opencode_path/package.json" 2>/dev/null | grep -Fx "/name$(printf '\t')agent-braid" >/dev/null || continue ;;
        esac
        opencode_second "delete $(quote "$opencode_path")"
    done
}
# opencode_installed: the directory of the newest installation of the selected source; empty if there is none. OpenCode
# keeps it in npm/git-<name>-<first 12 digits of the SHA-256 of the source>/<time>/node_modules/<package>.
opencode_installed() {
    if command -v sha256sum >/dev/null 2>&1; then opencode_key=$(printf '%s' "$plugin_opencode_source" | sha256sum)
    else opencode_key=$(printf '%s' "$plugin_opencode_source" | shasum -a 256)
    fi
    opencode_key=$(printf '%.12s' "$opencode_key")
    opencode_newest=0 opencode_root=
    for opencode_path in "$plugin_cache/opencode/npm"/git-*-"$opencode_key"/*/node_modules/agent-braid; do
        opencode_time=${opencode_path%/node_modules/agent-braid}
        opencode_time=${opencode_time##*/}
        case "$opencode_time" in ''|*[!0-9]*) continue ;; esac
        [ -d "$opencode_path" ] && [ "$opencode_time" -gt "$opencode_newest" ] || continue
        opencode_newest=$opencode_time opencode_root=$opencode_path
    done
}
# opencode_current: whether the installed package is the one that was verified.
opencode_current() {
    opencode_installed
    [ -n "$opencode_root" ] || { package_fault="there is no installation of this source in $plugin_cache/opencode/npm"; return 1; }
    same_package "$opencode_root"
}
# opencode_update: update the selected source. The command starts the background service of the host, which says that the
# source is not configured until it has loaded the plugins (seen with 2.6.7); only that answer is asked again, for a minute.
opencode_update() {
    opencode_tries=1
    # Into a file: the service could hold a pipe open.
    until opencode plugin update "$plugin_opencode_source" </dev/null >"$plugin_work/update" 2>&1; do
        if [ "$opencode_tries" -ge 60 ] || ! grep -F 'not configured' "$plugin_work/update" >/dev/null; then
            cat "$plugin_work/update" >&2
            refuse 'Native manager failed; inspect its output. Earlier selected host operations may already have completed.'
        fi
        opencode_tries=$((opencode_tries + 1))
        sleep 1
    done
    cat "$plugin_work/update"
}
# host_version HOST NAME MINIMUM: refuse a host that is older, or that does not say its version.
host_version() {
    host_found=$("$1" --version </dev/null 2>/dev/null | sed -n '1s/^[^0-9]*\([0-9][0-9.]*\).*/\1/p') || host_found=
    [ -n "$host_found" ] || refuse "Could not read the $2 version from '$1 --version'; nothing was installed"
    at_least "$host_found" "$3" ||
        refuse "$2 $host_found is too old; this plugin needs $3 or later. Nothing was installed. Update $2, then rerun this command"
}
# uninstall_keep COMMAND...: name COMMAND at the end, as the user can type it.
uninstall_keep() {
    uninstall_left="$uninstall_left "
    for word do uninstall_left="$uninstall_left $(quote "$word")"; done
    uninstall_left="$uninstall_left
"
}
# uninstall_run COMMAND...: run COMMAND. One that fails is kept for the end, so that it does not stop the others.
uninstall_run() {
    if [ "$plugin_dry_run" = true ]; then run "$@"; else "$@" </dev/null || uninstall_keep "$@"; fi
}
# uninstall_listed ABSENT COMMAND...: run COMMAND when the last list has the entry, say ABSENT when it has not, and keep
# COMMAND for the end when nobody knows.
uninstall_listed() {
    uninstall_absent=$1
    shift
    case "$list_has" in
        yes) uninstall_run "$@" ;;
        no) printf '%s\n' "$uninstall_absent" ;;
        *) uninstall_keep "$@" ;;
    esac
}
# uninstall: remove the plugin from the selected hosts with their own commands. What is not there is no error; what is not
# known to be gone is one.
uninstall() {
    plugin_opencode_source='' uninstall_left=''
    [ "$plugin_do_opencode" = false ] || opencode_scan
    if [ "$plugin_do_codex" = true ]; then
        # Without a condition: Codex does not list a plugin whose marketplace is gone, and accepts to remove one that is not there.
        uninstall_run codex plugin remove agent-braid@agent-braid
        listed codex_rows name '"agent-braid"' codex plugin marketplace list --json
        uninstall_listed 'Codex does not list the marketplace agent-braid.' codex plugin marketplace remove agent-braid
    fi
    if [ "$plugin_do_claude" = true ]; then
        listed json_rows 'id scope' '"agent-braid@agent-braid" "user"' claude plugin list --json
        uninstall_listed 'Claude Code does not list the plugin agent-braid@agent-braid at user scope.' \
            claude plugin uninstall agent-braid@agent-braid --scope user
        listed json_rows name '"agent-braid"' claude plugin marketplace list --json
        uninstall_listed 'Claude Code does not list the marketplace agent-braid.' claude plugin marketplace remove agent-braid
    fi
    if [ "$plugin_do_opencode" = true ]; then
        [ -n "$opencode_removable$opencode_others" ] || printf '%s\n' 'The OpenCode user configuration has no source of Agent Braid.'
        # The command removes every entry with that source.
        while IFS= read -r opencode_source; do
            [ -z "$opencode_source" ] || uninstall_run opencode plugin remove "$opencode_source"
        done <<EOF
$(printf '%s' "$opencode_removable" | LC_ALL=C sort -u)
EOF
        if [ "$plugin_dry_run" = false ]; then
            # In a subshell: a configuration that cannot be read now must not end the script before the list is printed.
            uninstall_left=$uninstall_left$(opencode_scan 2>/dev/null; printf '%s' "$opencode_others") || uninstall_keep opencode plugin list
        fi
    fi
    printf '%s\n' 'Registered workspaces, results and consents were not changed. Restart the host, or run opencode reload.'
    [ -z "$uninstall_left" ] || {
        # A removal that failed and that the scan still finds is one line.
        printf '%s\n%s\n' 'Agent Braid installer: Not everything is known to be removed: a command failed, a host did not list what it has, or OpenCode still loads it. Do this by hand:' \
            "$(printf '%s' "$uninstall_left" | awk '!seen[$0]++')" >&2
        exit 2
    }
}
# Everything that acts is in main, and only the last line calls it, inside braces that must close: a download that was cut in
# the pipe form installs nothing.
main() {
    trap - EXIT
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
            --uninstall) plugin_uninstall=true; shift ;;
            --help|-h) usage; exit 0 ;;
            *) usage >&2; refuse "Unknown option: $1" ;;
        esac
    done
    case "$plugin_host" in auto|codex|claude|opencode|all|both) ;; *) refuse 'Select codex, claude, opencode or all' ;; esac
    [ -n "$plugin_marketplace" ] || refuse 'Marketplace cannot be empty'
    if [ "$plugin_uninstall" = true ]; then
        [ "$plugin_host" != auto ] || refuse 'Pass --host with --uninstall. Nothing was removed'
        [ "$plugin_marketplace:$plugin_ref_explicit:$plugin_notices" = https://github.com/jayanez/agent-braid.git:false:false ] ||
            refuse '--uninstall takes only --host and --dry-run. Nothing was removed'
    fi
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
        [ "$plugin_opencode:$plugin_host" != true:codex ] && [ "$plugin_opencode:$plugin_host" != true:claude ] ||
            printf '%s\n' 'Agent Braid installer: OpenCode is on PATH too and is not changed; pass --host opencode or --host all for it.' >&2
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
    if [ "$plugin_do_codex:$plugin_do_opencode" != false:false ]; then
        # The host directories. A relative one would be another directory for each program that starts elsewhere.
        case "${HOME-}" in /*) ;; *) refuse 'HOME is not an absolute path. Nothing was changed' ;; esac
        plugin_cache=${XDG_CACHE_HOME:-$HOME/.cache}
        plugin_codex_home=${CODEX_HOME:-$HOME/.codex}
        opencode_config=${OPENCODE_CONFIG_DIR-${XDG_CONFIG_HOME:-$HOME/.config}/opencode}
        # Only those of the selected hosts.
        set -- "$plugin_cache"
        [ "$plugin_do_codex" = false ] || set -- "$@" "$plugin_codex_home"
        [ "$plugin_do_opencode" = false ] || set -- "$@" "$opencode_config" "${OPENCODE_CONFIG:-/}"
        for plugin_directory do
            case "$plugin_directory" in /*) ;; *) refuse "XDG_CACHE_HOME, CODEX_HOME, OPENCODE_CONFIG, OPENCODE_CONFIG_DIR and XDG_CONFIG_HOME must be absolute paths, and one gives '$plugin_directory'. Nothing was changed" ;; esac
        done
    fi
    if [ "$plugin_uninstall" = true ]; then
        uninstall
        return
    fi
    [ "$plugin_do_codex" = false ] || host_version codex Codex "$plugin_codex_minimum"
    [ "$plugin_do_opencode" = false ] || host_version opencode OpenCode "$plugin_opencode_minimum"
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
    if [ "$plugin_do_codex:$plugin_do_opencode" != false:false ]; then
        # What both hosts and Git understand: a URL, or the absolute path of a directory.
        plugin_local=false
        plugin_url=$plugin_marketplace
        case "$plugin_marketplace" in
            *'#'*) refuse 'Give the ref with --ref, not in --marketplace. Nothing was installed' ;;
            /*|.|..|./*|../*)
                plugin_local=true
                plugin_url=$(CDPATH='' cd -- "$plugin_marketplace" 2>/dev/null && pwd -P) ||
                    refuse "There is no directory $plugin_marketplace. Nothing was installed" ;;
            *://*|*@*:*) ;;
            */*/*|'~'*) plugin_url= ;;
            */*) plugin_url=https://github.com/$plugin_marketplace.git ;;
            *) plugin_url= ;;
        esac
        [ -n "$plugin_url" ] ||
            refuse "--marketplace is not a URL, the path of a directory or OWNER/REPOSITORY: $plugin_marketplace. Nothing was installed"
        [ "$plugin_do_codex:$plugin_local:${plugin_ref:+ref}" != true:true:ref ] ||
            refuse 'Codex takes --ref only with a Git URL, not with a directory. Nothing was installed'
        if [ "$plugin_do_opencode" = true ]; then
            # OpenCode installs from a Git source, not a marketplace: map the marketplace to one.
            case "$plugin_url" in
                https://github.com/*/*) plugin_opencode_source=${plugin_url#https://github.com/}
                    plugin_opencode_source=github:${plugin_opencode_source%.git} ;;
                /*) plugin_opencode_source=git+file://$plugin_url
                    git ls-remote "$plugin_url" </dev/null >/dev/null 2>&1 ||
                        refuse "OpenCode installs only from Git, and $plugin_url is not a Git repository. Nothing was installed" ;;
                *) plugin_opencode_source=git+$plugin_url ;;
            esac
            plugin_opencode_source="$plugin_opencode_source#$plugin_ref::path:plugins/agent-braid"
            opencode_scan
            [ -z "$opencode_others" ] || {
                printf '%s\n%s%s\n%s\n%s\n' 'Agent Braid installer: OpenCode already loads Agent Braid from another source, and two would hide each other. Nothing was changed.' \
                    "To change the source, do this first:
$opencode_others" 'Then rerun this installer with the same options:' "  $plugin_rerun" \
                    'Registered workspaces, results and consents are stored outside the plugin and stay.' >&2
                exit 2
            }
        fi
        if [ "$plugin_dry_run" = true ]; then
            printf 'Would download and verify the package of %s before a host changes.\n' "$plugin_url${plugin_ref:+ ($plugin_ref)}"
        else
            trap '[ -z "$plugin_work" ] || rm -rf "$plugin_work"; rmdir "$plugin_cache/agent-braid" 2>/dev/null || :' EXIT
            trap 'exit 129' HUP
            trap 'exit 130' INT
            trap 'exit 143' TERM
            mkdir -p "$plugin_cache/agent-braid"
            # What a killed run left.
            find "$plugin_cache/agent-braid" -type d -name 'install.*' -mtime +1 -prune -exec rm -rf {} + 2>/dev/null || :
            plugin_work=$(mktemp -d "$plugin_cache/agent-braid/install.XXXXXX") || refuse "Could not write in $plugin_cache/agent-braid. Nothing was installed"
            # Codex reads a directory in place; everything else comes from Git.
            if [ "$plugin_do_opencode:$plugin_local" != false:true ]; then
                fetch_candidate "$plugin_url"
                verify_candidate "$plugin_work/source/plugins/agent-braid" "${plugin_ref:-the default branch}"
                [ "$plugin_do_opencode" = false ] || [ -f "$plugin_work/source/plugins/agent-braid/package.json" ] ||
                    refuse "Version $package_version has no OpenCode package; it needs 0.1.0-alpha.7 or later. Nothing was installed"
            fi
            [ "$plugin_do_codex:$plugin_local" != true:true ] || verify_candidate "$plugin_url/plugins/agent-braid" Codex
        fi
    fi
    if [ "$plugin_do_codex" = true ]; then
        plugin_candidate=$plugin_work/source/plugins/agent-braid
        [ "$plugin_local" = false ] || plugin_candidate=$plugin_url/plugins/agent-braid
        # As for Claude Code: a marketplace that is already there keeps its snapshot. When the list cannot be read, it counts
        # as there: then the snapshot is only refreshed once more.
        listed codex_rows name '"agent-braid"' codex plugin marketplace list --json
        plugin_codex_known=true
        [ "$list_has" != no ] || plugin_codex_known=false
        if [ "$plugin_codex_known:$plugin_dry_run" = true:false ]; then
            codex plugin marketplace add "$plugin_marketplace" ${plugin_ref:+--ref "$plugin_ref"} </dev/null || {
                printf '%s\n' 'Agent Braid installer: Codex already has a marketplace named agent-braid, or its marketplaces cannot be listed, and it did not accept this source; the installed plugin was not changed.' \
                    'If the message above says that it is already added from a different source, remove the old marketplace and rerun this installer with the same options:' \
                    '  codex plugin marketplace remove agent-braid' \
                    "  $plugin_rerun" \
                    'Registered workspaces, results and consents are stored outside the plugin and stay.' >&2
                exit 2
            }
        else
            run codex plugin marketplace add "$plugin_marketplace" ${plugin_ref:+--ref "$plugin_ref"}
        fi
        # Codex refuses to refresh a directory: it reads it in place.
        if [ "$plugin_codex_known:$plugin_local:$plugin_dry_run" = true:false:false ]; then
            codex plugin marketplace upgrade agent-braid </dev/null || {
                printf '%s\n' 'Agent Braid installer: Codex did not refresh its marketplace agent-braid; the installed plugin was not changed.' \
                    'Codex stops each Git command of a refresh after 30 seconds. It has no such limit when it adds a marketplace. If the message above says "timed out", run:' \
                    '  codex plugin marketplace remove agent-braid' \
                    "  $plugin_rerun" \
                    'The installed plugin stays in the cache of Codex until the new one replaces it.' >&2
                exit 2
            }
        elif [ "$plugin_codex_known:$plugin_local" = true:false ]; then
            run codex plugin marketplace upgrade agent-braid
        fi
        run codex plugin add agent-braid@agent-braid
        if [ "$plugin_dry_run" = false ]; then
            plugin_installed=$(codex plugin list --marketplace agent-braid --json </dev/null 2>/dev/null | codex_rows pluginId version |
                sed -n 's/^"agent-braid@agent-braid" "\([^"]*\)"$/\1/p')
            case "$plugin_installed" in
                ''|*/*) refuse "Could not confirm the installed version: 'codex plugin list --marketplace agent-braid --json' shows no version of agent-braid@agent-braid" ;;
            esac
            same_package "$plugin_codex_home/plugins/cache/agent-braid/agent-braid/$plugin_installed" ||
                refuse "Codex has installed version $plugin_installed, but it is not the package that was verified: $package_fault. Rerun this command. To remove it: codex plugin remove agent-braid@agent-braid"
            printf 'Installed for Codex: agent-braid %s\n' "$plugin_installed"
        fi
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
        plugin_candidate=$plugin_work/source/plugins/agent-braid
        run opencode plugin add "$plugin_opencode_source"
        if [ "$plugin_dry_run" = false ]; then
            # The host installs a source that it has in its cache without looking at Git again. The directory keeps the
            # configuration of a project out of the update.
            opencode_current || { cd "$opencode_config" && opencode_update; }
            opencode_current || {
                printf '%s\n' "Agent Braid installer: OpenCode has the source, but not the package that was verified: $package_fault." >&2
                # OpenCode keeps the copy that it has as long as the Git revision is the same, also after a removal.
                [ -z "$opencode_root" ] || printf '%s\n' 'An update does not replace a copy of the same Git revision. Delete the copy before the rerun:' \
                    "  rm -r $(quote "${opencode_root%/*/node_modules/agent-braid}")" >&2
                printf '%s\n' 'Then rerun this installer with the same options:' "  $plugin_rerun" \
                    "To remove the plugin: opencode plugin remove $(quote "$plugin_opencode_source")" >&2
                exit 2
            }
            opencode_scan
            [ "$opencode_own:$opencode_others" = 1: ] ||
                refuse "OpenCode installed the package, but $opencode_config does not have it as the only source; check it with 'opencode plugin list'"
            printf 'Installed for OpenCode: agent-braid %s\n' "$package_version"
        fi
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
