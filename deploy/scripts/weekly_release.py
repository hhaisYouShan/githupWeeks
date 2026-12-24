"""Ubuntu release runner for the registered github-weekly Compose project."""

from contextlib import closing
import datetime
import fcntl
import json
import os
from pathlib import Path
import re
import sqlite3
import subprocess
import sys
import tempfile
import urllib.request

CONFIG = Path("/srv/config/github-weekly/deploy.env")
COMPOSE = Path("/srv/apps/github-weekly/compose.yaml")
ROOT = Path("/srv/infrastructure/deployment/state/github-weekly")
STATE = ROOT / "versions.json"
PENDING = ROOT / "pending.json"
BACKUPS = Path("/srv/backups/github-weekly")
SERVICES = ("web", "api")
REV = "from github_weekly.infrastructure.database.verification import SCHEMA_REVISION; print(SCHEMA_REVISION)"


def require(ok, message):
    if not ok:
        raise RuntimeError(message)


def cmd(*args):
    return subprocess.check_output(args, text=True).strip()


def compose(*args):
    return cmd(
        "docker", "compose", "--env-file", str(CONFIG), "-f", str(COMPOSE), *args
    )


def save(path, value):
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as f:
        f.write(value.encode())
        f.flush()
        os.fsync(f.fileno())
    os.replace(f.name, path)


def record(state):
    save(STATE, json.dumps(state, indent=2))


def now():
    return datetime.datetime.now(datetime.timezone.utc).isoformat()


def db_path():
    root = dict(
        line.split("=", 1) for line in CONFIG.read_text().splitlines() if "=" in line
    )["DATA_DIR"]
    return Path(root) / "database/github_weekly.sqlite3"


def revision():
    with closing(sqlite3.connect(db_path().as_uri() + "?mode=ro", uri=True)) as db:
        rows = db.execute("SELECT version_num FROM alembic_version").fetchall()
        require(len(rows) == 1, "数据库版本异常")
        return rows[0][0]


def backup():
    BACKUPS.mkdir(mode=0o700, parents=True, exist_ok=True)
    path = BACKUPS / (now() + ".sqlite3")
    with (
        closing(sqlite3.connect(db_path().as_uri() + "?mode=ro", uri=True)) as src,
        closing(sqlite3.connect(path)) as dest,
    ):
        src.backup(dest)
        require(
            dest.execute("PRAGMA integrity_check").fetchall() == [("ok",)],
            "备份校验失败",
        )
    print("backup", path)


def inspect(tag):
    obj = json.loads(cmd("docker", "image", "inspect", tag))[0]
    require((obj["Os"], obj["Architecture"]) == ("linux", "amd64"), "镜像架构不符")
    return obj["Id"]


def metadata(service, tag):
    image = "github-weekly-" + service + ":" + tag
    item = {"image": image, "id": inspect(image), "time": now(), "protected": False}
    if service == "api":
        item["schema"] = cmd(
            "docker",
            "run",
            "--rm",
            "--pull",
            "never",
            "--network",
            "none",
            "--entrypoint",
            "python",
            item["id"],
            "-c",
            REV,
        )
    return item


def verify(service, item):
    require(inspect(item["image"]) == item["id"], "镜像 ID 已改变")
    if service == "api":
        require(revision() == item["schema"], "数据库版本不兼容，已阻止普通发布或回滚")


def health(service, item):
    container = json.loads(cmd("docker", "inspect", compose("ps", "-q", service)))[0]
    require(
        container["Image"] == item["id"]
        and container["State"]["Health"]["Status"] == "healthy",
        "运行镜像或健康状态异常",
    )
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    url = "http://127.0.0.1:" + (
        "18080/" if service == "web" else "18001/api/v1/system/status"
    )
    with opener.open(url, timeout=8) as response:
        if service == "api":
            data = json.load(response)["data"]
            require(
                data["ready"] is True and data["maintenance_mode"] is False,
                "API 未就绪",
            )
        else:
            require(b"<html" in response.read(4096).lower(), "前端未就绪")


def baseline():
    state = {"history": []}
    for s in SERVICES:
        tag = re.findall("^" + s.upper() + "_VERSION=(.+)$", CONFIG.read_text(), re.M)
        require(len(tag) == 1, "无法识别现有版本")
        item = metadata(s, tag[0])
        verify(s, item)
        health(s, item)
        state[s] = {"current": "1.0.0", "previous": None, "versions": {"1.0.0": item}}
    return state


def expired(block):
    keep = {block["current"], block["previous"], *list(block["versions"])[-5:]}
    return [
        v
        for v, x in block["versions"].items()
        if v not in keep and not x["protected"] and not x.get("removed")
    ]


def switch(items, original):
    text = original
    for s, item in items.items():
        verify(s, item)
        name = s.upper() + "_VERSION="
        text, n = re.subn(
            "^" + name + ".+$", name + item["image"].split(":")[1], text, flags=re.M
        )
        require(n == 1, "版本配置缺失或重复")
    save(CONFIG, text)
    compose(
        "up",
        "-d",
        "--no-deps",
        "--pull",
        "never",
        "--wait",
        "--wait-timeout",
        "150",
        *items,
    )
    for s, item in items.items():
        health(s, item)


def release(state, action, version, services):
    original = CONFIG.read_text()
    old = {}
    new = {}
    rollback = action.startswith("rollback")
    upgrade = action == "db-upgrade"
    for s in services:
        block = state[s]
        current = block["versions"][block["current"]]
        old[s] = current
        require(
            s.upper() + "_VERSION=" + current["image"].split(":")[1]
            in original.splitlines(),
            "配置漂移",
        )
        verify(s, current)
        if not rollback:
            health(s, current)
        if rollback:
            version = block["previous"] if version == "-" else version
            require(
                version in block["versions"] and version != block["current"],
                "无可回滚版本",
            )
            item = block["versions"][version]
            require(not item.get("removed"), "目标已清理")
        else:
            require(version not in block["versions"], "版本号已使用")
            prefix = "github-weekly-" + s + "-"
            files = list(Path.cwd().glob(prefix + "*.tar.gz"))
            require(len(files) == 1, "发布镜像数量错误")
            tag = files[0].name[len(prefix) : -7]
            require(re.fullmatch(r"[A-Za-z0-9_.-]+", tag), "镜像标签异常")
            cmd("docker", "load", "-i", str(files[0]))
            item = metadata(s, tag)
        if upgrade:
            require(
                int(item["schema"].split("_")[0]) > int(revision().split("_")[0]),
                "专项升级仅接受更高的 Schema 版本",
            )
        else:
            verify(s, item)
        new[s] = item

    save(
        PENDING,
        json.dumps({"old": old, "new": new, "version": version, "action": action}),
    )
    try:
        if upgrade:
            compose("stop", "api")
            backup()
            cmd(
                "docker",
                "run",
                "--rm",
                "--network",
                "none",
                "--pull",
                "never",
                "--entrypoint",
                "python",
                "-v",
                str(db_path().parents[1]) + ":/data",
                new["api"]["id"],
                "-c",
                "from pathlib import Path; from github_weekly.infrastructure.database.schema_upgrade import upgrade_database; upgrade_database(Path('/data/database/github_weekly.sqlite3'),Path('/data/recovery'))",
            )
        switch(new, original)
    except Exception:
        for s, item in old.items():
            verify(s, item)
        switch(old, original)
        PENDING.unlink()
        print("已恢复上一版本")
        raise
    for s, item in new.items():
        b = state[s]
        b["previous"], b["current"] = b["current"], version
        b["versions"][version] = item
    state["history"].append([now(), action, version, services])
    record(state)
    PENDING.unlink()


def api_identity():
    return cmd(
        "docker",
        "inspect",
        "--format",
        "{{.Id}} {{.State.StartedAt}}",
        compose("ps", "-q", "api"),
    )


def backup_report():
    # A running timer alone does not establish database coverage.
    timer = "home-server-backup-daily"
    for unit, fields in (
        (".timer", "ActiveState,LastTriggerUSec,NextElapseUSecRealtime"),
        (".service", "Result,ExecMainStatus,ExecMainExitTimestamp"),
    ):
        try:
            print(
                timer + unit,
                cmd("systemctl", "show", timer + unit, "--property=" + fields),
            )
        except subprocess.CalledProcessError:
            print("无法确认定时任务", timer + unit)
    candidates = sorted(BACKUPS.glob("*.sqlite3"), reverse=True)
    if not candidates:
        print("尚无独立 SQLite 副本可核验，需检查服务器备份覆盖范围")
        return
    path = candidates[0]
    try:
        with closing(
            sqlite3.connect(path.as_uri() + "?mode=ro&immutable=1", uri=True)
        ) as db:
            require(
                db.execute("PRAGMA integrity_check").fetchall() == [("ok",)],
                "副本完整性检查失败",
            )
            schema = db.execute("SELECT version_num FROM alembic_version").fetchall()
            print("最近独立副本", path.name, "完整性通过，Schema", schema)
    except sqlite3.Error:
        print("最近独立副本不可验证")


def drill(state, version, confirm):
    require(version != "-" and confirm == version, "演练需要明确确认")
    require(version not in state["web"]["versions"], "演练版本已使用")
    for s in SERVICES:
        block = state[s]
        require(block["current"] == "1.0.0", "仅适用于首次 1.0.0 基线演练")
        item = block["versions"]["1.0.0"]
        verify(s, item)
        health(s, item)
        item["protected"] = True
    record(state)
    print("已保护 web/api 1.0.0", flush=True)
    before = api_identity()
    schema = revision()
    release(state, "deploy-web", version, ("web",))
    try:
        require(
            state["web"]["versions"][version]["id"]
            != state["web"]["versions"]["1.0.0"]["id"],
            "镜像未变化",
        )
        require(api_identity() == before, "后端实例发生变化")
    finally:
        release(state, "rollback-web", "1.0.0", ("web",))
    require(api_identity() == before and revision() == schema, "后端或 Schema 发生变化")
    health("api", state["api"]["versions"]["1.0.0"])
    print("前端发布和回滚通过，已恢复 1.0.0，后端未重启，Schema", schema)
    backup_report()


def main(action, version, service, confirm):
    require(
        not PENDING.exists(), "上次发布未完成，核查 pending.json、容器及数据库后再继续"
    )
    if action == "db-status":
        print(revision())
        return
    if action == "db-backup":
        backup()
        return
    state = json.loads(STATE.read_text()) if STATE.exists() else baseline()
    if not STATE.exists():
        record(state)
    selected = SERVICES if service == "all" else (service,)
    if action == "deploy-history":
        print(json.dumps(state, indent=2))
        return
    if action == "deploy-verify":
        drill(state, version, confirm)
    elif action == "deploy-status":
        print(compose("ps"))
        for s in SERVICES:
            item = state[s]["versions"][state[s]["current"]]
            verify(s, item)
            health(s, item)
            print(s, item["image"], "healthy")
    elif action in ("deploy-protect", "deploy-unprotect"):
        matches = [
            state[s]["versions"][version]
            for s in selected
            if version in state[s]["versions"]
        ]
        require(matches and not any(x.get("removed") for x in matches), "无可保护版本")
        for x in matches:
            x["protected"] = action == "deploy-protect"
        record(state)
    elif action == "deploy-clean":
        for s in selected:
            for v in expired(state[s]):
                item = state[s]["versions"][v]
                print("清理候选", s, v, item["image"])
                if confirm == "clean":
                    require(inspect(item["image"]) == item["id"], "标签已变化")
                    require(
                        not cmd(
                            "docker", "ps", "-aq", "--filter", "ancestor=" + item["id"]
                        ),
                        "镜像仍被引用",
                    )
                    cmd("docker", "image", "rm", "--no-prune", item["image"])
                    item["removed"] = True
                    record(state)
    else:
        require(
            action
            in (
                "deploy-web",
                "deploy-api",
                "deploy-all",
                "rollback-web",
                "rollback-api",
                "db-upgrade",
            ),
            "未知操作",
        )
        if action == "db-upgrade":
            require(confirm == version and version != "-", "数据库升级需要明确确认")
        services = (
            SERVICES
            if action == "deploy-all"
            else ("api" if action == "db-upgrade" else action.split("-")[1],)
        )
        release(state, action, version, services)
    for s in SERVICES:
        print(s, state[s]["current"], "previous", state[s]["previous"])


if __name__ == "__main__":
    os.umask(0o077)
    ROOT.mkdir(parents=True, exist_ok=True)
    with (ROOT / "release.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        with (ROOT / "operations.log").open("a") as log:
            print(now(), sys.argv[1:], "start", file=log, flush=True)
            try:
                main(*sys.argv[1:])
            except Exception:
                print(now(), "failed", file=log)
                raise
            print(now(), "ok", file=log)
