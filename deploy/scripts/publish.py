"""Mac client. Upload only the selected images and a one-use deployment runner."""

import hashlib
import fcntl
import json
import os
from pathlib import Path
import re
import shlex
import subprocess
import sys

HOST = "home-server"


def run(*args):
    subprocess.run(args, check=True)


def output(*args):
    return subprocess.check_output(args, text=True).strip()


def main(action):
    os.chdir(Path(__file__).resolve().parents[2])
    if output("git", "branch", "--show-current") != "master":
        sys.exit("需要 master 分支")
    version = os.getenv("VERSION") or "-"
    service = os.getenv("SERVICE") or "all"
    confirm = os.getenv("CONFIRM") or "-"
    mode = {
        "deploy-web": "web",
        "deploy-verify": "web",
        "deploy-api": "api",
        "deploy-all": "all",
        "db-upgrade": "api",
    }.get(action)
    if mode or version != "-" or action in ("deploy-protect", "deploy-unprotect"):
        if not re.fullmatch(r"(?:0|[1-9]\d*)(?:\.(?:0|[1-9]\d*)){2}", version):
            sys.exit("请指定 VERSION=x.y.z")
    if action == "deploy-verify" and confirm != version:
        sys.exit("演练会切换线上前端并回滚，请显式指定 CONFIRM=目标版本号")
    if action == "db-upgrade" and confirm != version:
        sys.exit("数据库升级将停服并备份。确认后指定 CONFIRM=目标版本号")
    if service not in ("web", "api", "all") or confirm not in ("-", version, "clean"):
        sys.exit("无效参数")
    files = [Path("deploy/scripts/weekly_release.py")]
    if mode:
        run("./deploy/scripts/build.sh", mode)
        manifest = json.loads(Path("release/manifest.json").read_text())
        if not manifest["complete"] or manifest["requested"] != mode:
            sys.exit("发布包不完整")
        files += [Path("release") / x["file"] for x in manifest["images"].values()]
    target = output("ssh", HOST, "mktemp -d /tmp/weekly.XXXXXXXXXX")
    if not re.fullmatch(r"/tmp/weekly\.[a-zA-Z0-9]{10}", target):
        sys.exit("远程临时路径异常")
    try:
        hashes = {}
        for path in files:
            with path.open("rb") as stream:
                digest = hashlib.sha256()
                for block in iter(lambda: stream.read(1048576), b""):
                    digest.update(block)
                hashes[path.name] = digest.hexdigest()
        run("scp", *map(str, files), HOST + ":" + target + "/")
        # SSH carries checksums separately from SCP. No database or secrets are transferred.
        checks = "".join(f"{h}  {n}\n" for n, h in hashes.items())
        command = shlex.join(
            [
                "sudo",
                "python3",
                "-I",
                "weekly_release.py",
                action,
                version,
                service,
                confirm,
            ]
        )
        run(
            "ssh",
            "-t",
            HOST,
            f"cd {target} && printf %s {shlex.quote(checks)} | sha256sum -c - && {command}",
        )
    finally:
        run("ssh", HOST, "rm -rf -- " + target)


if __name__ == "__main__":
    with open(__file__, "rb") as handle:
        fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
        main(sys.argv[1])
