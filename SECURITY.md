# Security Policy

## Current status

Agent Braid contains a read-only analyzer and a bounded experimental private Git runtime. The accepted execution domain, authorization and trust assumptions are recorded in [SPEC-020](specs/020-m4-local-git-runtime/spec.md) and [SPEC-021](specs/021-m4-alpha-runtime/spec.md). Production readiness and whole-M4 acceptance are not established. Source-ref promotion, arbitrary repository-code execution and external write adapters remain excluded; owned POSIX filesystem and Git are trusted, and hostile same-UID interference is outside the stated boundary.

The latest release, `0.1.0-alpha.10`, has two medium defects with directories that another account can change. Its
[release page](https://github.com/jayanez/agent-braid/releases/tag/agent-braid--v0.1.0-alpha.10) says what they are and what to do. The
corrections that this page describes as "after `0.1.0-alpha.10`" are in `develop` and in no release.

## Reporting a vulnerability

Do not disclose an exploitable vulnerability in a public issue. Use GitHub's private vulnerability reporting for this repository when enabled. If that channel is unavailable, contact the repository owner through a private channel listed on the owner's GitHub profile.

Do not include credentials, private repositories, proprietary code, personal data, or live exploit targets in a report.

## Security principles

- Unknown effects are not assumed safe.
- Destructive and externally visible operations require explicit policy.
- Declared tool metadata is evidence, not a trust boundary.
- Replay artifacts must avoid secrets and minimize sensitive state.
- Isolation strength is reported, not implied.
- Model output never grants authorization.
- Certificates must bind to versions and hashes to prevent evidence substitution.
- Adapters follow least privilege and restrict effect domains where possible.

## What the Git analysis still trusts

A Git analysis starts the user's own Git in a repository that the user registered. It reads no user or system configuration except the place of the user's ignore file, and it starts no program that the repository names (Git 2.31 or later; for `analyze` and `prepare`, Git 2.45 or later). It still trusts these. A report with a working-tree source names the first two in its `limits`:

- the repository's own configuration, for what neither starts a program nor hides a submodule, such as line endings and `core.fileMode`: with `core.fileMode` false, a change of the executable bit alone is not seen;
- ignored files: they are looked at only on the paths that the other source changes;
- the Git program that the absolute entries of the `PATH` of the session name.
- the directories on the way to a registered checkout and to its Git data, against a process of the same user while a call runs. Such a process can put another repository of that user there for the time of the call, and the answer then has commit ids and file names of that one. An exchange that the analysis sees is refused; it does not see every one.

Registration, the tools `analyze-work` (kind `git`), `analyze`, `prepare` and `execute`, the commands `agent-braid analyze-git`, `plan-git`, `prototype-git`, `check-ownership`, `report-recovery`, `expand-ownership` and `audit-isolation`, and the hook checks also look at what another user of the computer, other than root, can change. They refuse a checkout when such a user can change one of these and no directory above keeps him out, and `plugin doctor` names the place of a registered one and what to do (`audit-isolation` calls the repository `unknown` instead, and `report-recovery` a unit whose working tree it is):

- a directory on the way to the checkout or to its Git data; one with the sticky bit, such as `/tmp`, is accepted there;
- the top directory of the checkout and its `.git` entry;
- the Git directory, each file and directory at its top, and the same for each linked worktree in it;
- what is below `refs`, `reftable` and `logs`, and the directories below `objects`.

They do not look at the files below `objects`, at what is in another directory of the Git directory (such as `info/exclude`), or at what is in the checkout below its top directory. Another user who may write there can change an answer: make sure that nobody else can. The check does not see an account that only a directory service knows and does not list, an access list of another kind on a network file system, or, on macOS, a service account on a volume that ignores ownership. Such a volume is refused when another account of the Mac is in the group `staff`, which macOS gives to the account of every person that it makes. In a sandbox with its own numbers for users the check can take the owner of a file for root, and it does not see what another process already has open.

The path is looked at as it was given, before its links are followed, so a link that such a user can exchange is refused also when it leads to a checkout that is in order. After `0.1.0-alpha.10` that holds for these commands and tools, for `plugin register`, `plugin setup` and `plugin discover`, and for the directories that `agent-braid tooling` gets as `--source-root`, `--worktree-root` and `--result-root`. `tooling serve` starts with a path without links also where such a user can change the place, because a run that was started must stay visible; its tools then refuse as described here.

A command that gets a relative path, such as `--repository .`, looks at the way by which the shell came to the current directory, as the shell keeps it in `PWD`. Where `PWD` is missing, has no links (after `cd -P`) or no longer leads to the current directory, a command cannot know that way: when it went through a link of another user, the repository that the link led to is read and not refused. Give an absolute path when another user can write in a directory on the way.

`status`, `verify` and `recover` make the same check and go on, with the reason in the `limits` of the answer: a run that was started before the place was refused must stay visible, and the user must be able to finish it. They make the plan again from the source and refuse when it is not exactly the plan of the call, so a changed source can stop them and cannot change what they answer or write. The other [experimental commands](docs/tooling/COMPATIBILITY.md#commands) for Git evidence and for a private run (`verify-git`, `verify-plan` and those with `git-run`, `policy-run` or `policy-plan` in the name) do not refuse such a place. They take only full commit ids, so another repository in its place can make them fail and cannot bring its names into an answer. The older endpoint `python -m agent_braid.mcp_runtime` takes only full commit ids too, and does not look at the path as it was given.

After `0.1.0-alpha.10` these commands also look at the directory in which they make something new, and at the way there as it was typed. They refuse when another user can exchange what they make: a directory with mode 777 or a shared group that may write, without the sticky bit, or his link on the way.

- `prepare-git-run`, `execute-git-run`, `prepare-policy-run`, `grant-policy-run` for `execute`, `execute-policy-run`, and the tools `prepare` and `execute`: the directory above the run, and above the grant store when one is used. A run that was started can be inspected and finished also when that directory was opened to others afterwards; close it first, because such a user can then read what the run writes, or have a file replaced. `verify-policy-plan` starts nothing and does not ask.
- `analyze-git`, `plan-git`, `propose-exchange`, `prototype-git`, `analyze-trace` and `check-ownership`: the directory of the output. The first three also refuse a file of another user and one with a second name, and they follow a symbolic link at the name of the output only where nobody but this user and root can have put it, such as `/dev/stdout` or your own link in a directory of your own. In a directory with the sticky bit they refuse it. What the link leads to is asked the same.
- `agent-braid tooling configure`, `install` and `update`: the directories of the host configuration and of the skills.

A directory of this user or of root with the sticky bit, such as `/tmp`, is accepted. In `0.1.0-alpha.10`, `analyze-git`, `plan-git` and `propose-exchange` follow every link at the name of the output and replace the file that it leads to. Another user who can put a link at a name that he foresees makes you lose a file so. On Linux he cannot do that in `/tmp` or another directory of root with the sticky bit, where the system does not follow his link. macOS does follow it (so it is documented; not tried here with a second account), so there do not write the output of that version to `/tmp` either; use a directory of your own.

The other commands that write an export or a report make new files that only this user can read, and do not ask. Neither does any command ask it of the temporary directory: do not set `TMPDIR` to a directory where others can write, unless it has the sticky bit.

The details, and what leaves the machine, are in [the privacy document of the plugin](docs/tooling/PLUGIN_PRIVACY.md).

## What the activity viewer keeps from another user

`agent-braid view serve` listens on a port of this computer, where any user of it can connect, and where any program can listen once the viewer has stopped. After `0.1.0-alpha.10`, against another user, other than root:

- what the hooks, the inbox sender and `view open` send goes through a socket file in a directory that only the user of the viewer can use, and never to the port. Hooks that `0.1.0-alpha.10` or earlier printed still use the port: [print them again](docs/tooling/COMPATIBILITY.md#migration-notes);
- the port gives what the viewer observed only to a page that was opened with a link of the viewer, and that page uses only answers of the viewer that opened it. The code of the 3D map is loaded when the map is chosen, and the browser runs it only if it is the packaged code. A browser older than Chrome 127, Edge 127, Firefox 138 or Safari 18 does not check that, so there the viewer must not stop during that load.

It does not stop another user from holding the connections of the port, so that the page does not load. After the viewer has stopped, a reload or an old link shows whatever has the port. A process of the same user is outside the boundary. The [contract of the viewer](specs/061-activity-viewer/contracts/ui-security-privacy.md) has the details.

## Anticipated threat model

The project expects to address:

- prompt or tool-description injection into effect analysis;
- false or incomplete effect declarations;
- time-of-check/time-of-use races;
- stale reads and lost updates;
- duplicated non-idempotent calls;
- unsafe replay of external effects;
- malicious or compromised agents;
- trace tampering and certificate confusion;
- secret leakage through logs, diffs, fixtures, or model context;
- sandbox and worktree escape;
- denial of service through schedule explosion.

Security claims will be versioned with the implementation and tested boundaries.
