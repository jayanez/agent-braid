#!/bin/sh
# SPEC-091 T005 laboratory hook arm (REQ-007, REQ-008), copied only into claude-code laboratory builds.
# Claude Code runs it on UserPromptSubmit and adds its standard output to the session as context. The event,
# which holds the user prompt, arrives on standard input: it is read to the end and discarded, never stored,
# logged or sent. The only output is the frozen OD-4 context file beside this script.
cat > /dev/null
exec cat -- "$(dirname -- "$0")/context.txt"
