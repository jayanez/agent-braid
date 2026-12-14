# Try the Switchboard pilot
Use Python 3.12+ from this checkout and an OpenCode 2.1.4 server bound to 127.0.0.1. Obtain its port, password and the session IDs to supervise through the native host. Start the pilot in an interactive terminal:

```sh
python3 -m agent_braid.switchboard --port PORT --session SESSION_A --session SESSION_B
```

Replace the placeholders before running. Enter the host password at the hidden prompt. Ask the native agent to present an option question. Refresh with Enter, inspect the session and options, then confirm the selected answer. Verify in OpenCode that the original turn continues. To compare, answer a second question in OpenCode and refresh the pilot. Press q to disconnect. A host error requires a fresh successful pending list before another attempt. Keep free-text answers and permission dialogs in OpenCode.

Run `python3 -m unittest tests.test_switchboard` for the offline boundary tests. See [the probe](probe.md) for observed native behavior, [the boundary proposal](boundary-proposal.md) for authority, and [the acceptance matrix](tasks.md) for pending checks.

See the [qualification handoff](../../docs/development/loom-switchboard-qualification-handoff.md) for the observed terminal comparison, owner walkthrough, Desktop GUI, real-provider and transport-loss checks.
