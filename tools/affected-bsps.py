#!/usr/bin/env python3
"""Print a JSON list of the machines whose build is changed by the commits
between a base revision of this layer and HEAD.

Many BSPs share recipes and configuration files and differ only by overrides,
so file paths can't tell which of them a change affects. Instead, compare the
task signatures bitbake computes for each machine before and after the change.

Run it in an initialized bitbake-setup build directory, with no uncommitted
changes in the layer. The base revision is checked out in the layer
temporarily. Only recipes needed by the target are compared.
"""
import argparse
import json
import os
import re
import subprocess
import sys
from pathlib import Path

LAYER = Path(__file__).resolve().parent.parent
SIG_RE = re.compile(r"^\s+(\S+):(\w+):([0-9a-f]{64}) \\$", re.MULTILINE)


def log(msg):
    print(msg, file=sys.stderr, flush=True)


def git(*args):
    return subprocess.run(["git", "-C", LAYER, *args], check=True, text=True,
                          stdout=subprocess.PIPE).stdout.strip()


def signatures(machine, target):
    """Return {(recipe, task): hash}, or None if bitbake fails."""
    sigs = Path("locked-sigs.inc")
    sigs.unlink(missing_ok=True)
    # Basic hashes depend only on the metadata, not on a hash equivalence server.
    env = dict(os.environ, BB_SIGNATURE_HANDLER="OEBasicHash")
    env["BB_ENV_PASSTHROUGH_ADDITIONS"] = (
        env.get("BB_ENV_PASSTHROUGH_ADDITIONS", "") + " BB_SIGNATURE_HANDLER")
    for cmd in (["bitbake-config-build", "enable-fragment", f"machine/{machine}"],
                ["bitbake", "-S", "lockedsigs", target]):
        p = subprocess.run(cmd, env=env, text=True, stdout=subprocess.PIPE,
                           stderr=subprocess.STDOUT)
        if p.returncode:
            log(p.stdout)
            return None
    return {(pn, task): h for pn, task, h in SIG_RE.findall(sigs.read_text())}


def main():
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--base", required=True, help="revision to compare HEAD with")
    parser.add_argument("--target", default="core-image-full-cmdline")
    parser.add_argument("machines", nargs="+")
    args = parser.parse_args()

    if git("status", "--porcelain", "--untracked-files=no"):
        sys.exit(f"{LAYER} has uncommitted changes")
    base = git("rev-parse", "--verify", f"{args.base}^{{commit}}")
    head = git("rev-parse", "--abbrev-ref", "HEAD")
    if head == "HEAD":
        head = git("rev-parse", "HEAD")

    affected = []
    for machine in args.machines:
        after = signatures(machine, args.target)
        before = None
        if after:
            try:
                git("checkout", "-q", "--detach", base)
                before = signatures(machine, args.target)
            finally:
                git("checkout", "-q", head)
        if not after or not before:
            # New or broken: let the build find out.
            log(f"{machine}: affected (no signatures to compare)")
            affected.append(machine)
            continue
        changed = {k[0] for k in before.keys() | after.keys() if before.get(k) != after.get(k)}
        log(f"{machine}: " + ("affected: " + " ".join(sorted(changed)) if changed else "not affected"))
        if changed:
            affected.append(machine)
    print(json.dumps(affected))


if __name__ == "__main__":
    main()
