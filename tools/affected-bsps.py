#!/usr/bin/env python3
"""Print a JSON list of the machines whose build is changed by the commits
between a base revision of this layer and HEAD.

Many BSPs share recipes and configuration files and differ only by overrides,
so file paths can't tell which of them a change affects. Instead, compare the
task signatures bitbake computes for each machine before and after the change.

Run it in an initialized bitbake-setup build directory, with no uncommitted
changes in the layer. Machines are checked in parallel, each worker with its
own copy of the build directory and a clone of the layer, in which the base
revision is checked out temporarily. Only recipes needed by the target are
compared.
"""
import argparse
import json
import os
import queue
import re
import shutil
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

LAYER = Path(__file__).resolve().parent.parent
SIG_RE = re.compile(r"^\s+(\S+):(\w+):([0-9a-f]{64}) \\$", re.MULTILINE)
# The first bitbake run after a machine change sets BB_CONSOLELOG to a value
# with a timestamp, which then counts in the configuration hash. Ignore it, so
# that the run for the base revision can reuse the parse cache.
POSTREAD = 'BB_HASHCONFIG_IGNORE_VARS:append = " BB_CONSOLELOG"\n'


def log(msg):
    print(msg, file=sys.stderr, flush=True)


def git(layer, *args):
    return subprocess.run(["git", "-C", layer, *args], check=True, text=True,
                          stdout=subprocess.PIPE).stdout.strip()


class Worker:
    """A copy of the build directory using its own clone of the layer."""

    def __init__(self, root, builddir, head):
        self.layer = root / "layer"
        self.build = root / "build"
        git(LAYER, "clone", "-q", "--shared", "--no-checkout", ".", self.layer)
        git(self.layer, "checkout", "-q", "--detach", head)
        shutil.copytree(builddir / "conf", self.build / "conf")  # follows the site.conf link
        bblayers = self.build / "conf" / "bblayers.conf"
        bblayers.write_text(re.sub(
            r"\S+", lambda m: str(self.layer) if Path(m[0]).resolve() == LAYER else m[0],
            bblayers.read_text()))
        self.postread = self.build / "conf" / "affected-bsps.conf"
        self.postread.write_text(POSTREAD)
        # Basic hashes depend only on the metadata, not on a hash equivalence server.
        self.env = dict(os.environ, BBPATH=str(self.build), BUILDDIR=str(self.build),
                        BB_SIGNATURE_HANDLER="OEBasicHash")
        self.env["BB_ENV_PASSTHROUGH_ADDITIONS"] = (
            self.env.get("BB_ENV_PASSTHROUGH_ADDITIONS", "") + " BB_SIGNATURE_HANDLER")

    def signatures(self, machine, target):
        """Return {(recipe, task): hash}, or None if bitbake fails."""
        sigs = self.build / "locked-sigs.inc"
        sigs.unlink(missing_ok=True)
        for cmd in (["bitbake-config-build", "enable-fragment", f"machine/{machine}"],
                    ["bitbake", "-R", str(self.postread), "-S", "lockedsigs", target]):
            p = subprocess.run(cmd, cwd=self.build, env=self.env, text=True,
                               stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
            if p.returncode:
                log(p.stdout)
                return None
        return {(pn, task): h for pn, task, h in SIG_RE.findall(sigs.read_text())}

    def changed(self, machine, target, base, head):
        """Return the recipes whose signatures changed, or None if unknown."""
        after = self.signatures(machine, target)
        if not after:
            return None
        git(self.layer, "checkout", "-q", "--detach", base)
        try:
            before = self.signatures(machine, target)
        finally:
            git(self.layer, "checkout", "-q", "--detach", head)
        if not before:
            return None
        return {k[0] for k in before.keys() | after.keys() if before.get(k) != after.get(k)}


def main():
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--base", required=True, help="revision to compare HEAD with")
    parser.add_argument("--target", default="core-image-minimal")
    parser.add_argument("--jobs", type=int, default=1, help="machines to check at once")
    parser.add_argument("machines", nargs="+")
    args = parser.parse_args()

    if "BUILDDIR" not in os.environ:
        sys.exit("Source the build directory's init-build-env first")
    builddir = Path(os.environ["BUILDDIR"])
    if git(LAYER, "status", "--porcelain", "--untracked-files=no"):
        sys.exit(f"{LAYER} has uncommitted changes")
    base = git(LAYER, "rev-parse", "--verify", f"{args.base}^{{commit}}")
    head = git(LAYER, "rev-parse", "HEAD")

    workdir = builddir / "affected-bsps"
    shutil.rmtree(workdir, ignore_errors=True)
    workers = queue.Queue()
    for i in range(min(args.jobs, len(args.machines))):
        workers.put(Worker(workdir / str(i), builddir, head))

    def check(machine):
        worker = workers.get()
        try:
            changed = worker.changed(machine, args.target, base, head)
        finally:
            workers.put(worker)
        if changed is None:
            # New or broken: let the build find out.
            log(f"{machine}: affected (no signatures to compare)")
            return True
        log(f"{machine}: " + ("affected: " + " ".join(sorted(changed)) if changed else "not affected"))
        return bool(changed)

    try:
        with ThreadPoolExecutor(args.jobs) as pool:
            results = list(pool.map(check, args.machines))
    finally:
        shutil.rmtree(workdir, ignore_errors=True)
    print(json.dumps([m for m, affected in zip(args.machines, results) if affected]))


if __name__ == "__main__":
    main()
