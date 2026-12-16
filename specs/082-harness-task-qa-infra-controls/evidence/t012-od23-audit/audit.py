"""OD-23 audit: constants and names an oracle pins that the statement and addendum do not give.

A candidate is a string literal (>= 3 chars) or an identifier that
  1. appears on an added line of tests.patch inside a test module,
  2. appears on an added line of reference-solution.patch (the solution must introduce it),
  3. does not occur anywhere in the initial-state tree's Python, JSON or TOML files, and
  4. does not occur in statement.md (which includes the addendum).
Deterministic: no model, no network. Output: candidates per task.
"""
import ast, json, re, subprocess, sys
from pathlib import Path
WT = Path(sys.argv[1]); SPEC = WT / "specs/082-harness-task-qa-infra-controls/corpus"
LIT = re.compile(r"""(?<![A-Za-z0-9_])[rbuf]?('([^'\\\n]|\\.){3,}'|"([^"\\\n]|\\.){3,}")""")
IDENT = re.compile(r"\b[A-Za-z_][A-Za-z0-9_]{3,}\b")
KW = set(__import__("keyword").kwlist) | set(dir(__builtins__)) | {"self", "assert", "test", "tests"}

def added(patch, test_only=False):
    out, cur = [], None
    for line in patch.splitlines():
        if line.startswith("+++ "):
            cur = line[6:] if line.startswith("+++ b/") else line[4:]
        elif line.startswith("+") and not line.startswith("+++"):
            if cur and (not test_only or (cur.startswith("tests/") and cur.endswith(".py"))):
                out.append(line[1:])
    return out

def literals(lines):
    s = set()
    for l in lines:
        for m in LIT.finditer(l):
            tok = m.group(1)
            try: v = ast.literal_eval(tok)
            except Exception: continue
            if isinstance(v, str) and len(v.strip()) >= 3 and not v.isspace(): s.add(v)
    return s

def idents(lines):
    return {m.group(0) for l in lines for m in IDENT.finditer(l) if m.group(0) not in KW}

def in_tree(commit, token):
    r = subprocess.run(["git", "-C", str(WT), "grep", "-F", "-q", "-e", token, commit, "--", "*.py", "*.json", "*.toml"],
                       capture_output=True)
    return r.returncode == 0

res = {}
for rec_path in sorted(SPEC.glob("tasks/pr-*.json")):
    rec = json.loads(rec_path.read_text()); t = rec["taskId"]; d = SPEC / "tasks" / t
    tp, rp = (d / "tests.patch").read_text(), (d / "reference-solution.patch").read_text()
    stmt = (d / "statement.md").read_text()
    tl, rl = added(tp, True), added(rp)
    rtext = "\n".join(rl)
    cands = []
    for kind, toks in (("literal", literals(tl) & literals(rl)), ("name", idents(tl) & idents(rl))):
        for tok in sorted(toks):
            if tok in stmt: continue
            if in_tree(rec["initialStateCommit"], tok): continue
            cands.append({"kind": kind, "value": tok})
    res[t] = cands
json.dump(res, sys.stdout, indent=2, ensure_ascii=False)
