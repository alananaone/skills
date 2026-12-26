#!/usr/bin/env python3
"""多專案工作區工具：map / init / recent / log / check / rotate。只用標準函式庫。"""
import argparse
import contextlib
import datetime as dt
import json
import os
import re
import sys
import tempfile
import time
import unicodedata
import urllib.parse
from pathlib import Path

DEFAULTS = {
    "index": "INDEX.md",
    "status": "STATUS.md",
    "log": "LOG.md",
    "walkthroughs": "walkthroughs",
    "archive": "log-archive",
    "keep_rows": 60,       # LOG.md 超過這個列數就輪替
    "max_summary": 160,    # 摘要字數上限
    "stale_days": 30,      # STATUS 幾天沒更新算過時
}
LAYERS = [
    ("00_指引與索引", "索引、進度、log", "依規則維護"),
    ("01_核心參考", "定案的規則與說法；衝突時以這層為準", "唯讀，使用者明說才改"),
    ("02_工作區", "各專案的日常檔案", "讀寫"),
    ("03_素材庫", "跨專案共用的素材原檔", "先查清單再取用，用複製"),
    ("04_工具", "跨專案共用的腳本", "讀寫"),
    ("99_封存", "結束或淘汰的東西", "凍結，要回溯才讀"),
]
ENTRY_FILES = ("AGENTS.md", "CLAUDE.md", "GEMINI.md")
TEMPLATES = Path(__file__).resolve().parent.parent / "assets" / "templates"
SKIP = {"node_modules", "__pycache__", "venv"}
ROW = re.compile(r"^\|\s*(20\d\d-\d\d-\d\d(?:[ T]\d\d:\d\d)?)")
SEPARATOR = re.compile(r"^\|(?:\s*:?-{3,}:?\s*\|)+\s*$")
LINK = re.compile(r"\]\(<?([^)>]+\.md)>?\)")
SECRET = re.compile(
    r"sk-[A-Za-z0-9_-]{16,}|gh[pousr]_[A-Za-z0-9]{20,}|github_pat_\w{20,}|AKIA[0-9A-Z]{16}"
    r"|AIza[0-9A-Za-z_-]{30,}|xox[abprs]-[\w-]{10,}|-----BEGIN [A-Z ]*PRIVATE KEY"
)
CONFLICT = re.compile(r"conflicted copy|衝突的複本|冲突副本|的衝突複本", re.I)


def nfc(text):
    """macOS 可能用分解形式存檔名，比對前先統一。"""
    return unicodedata.normalize("NFC", str(text))


def die(message):
    sys.exit(f"錯誤：{message}")


def read(path):
    return path.read_text(encoding="utf-8")


def write(path, text):
    """先寫暫存檔再替換，中斷時不會留下半份檔案。"""
    path.parent.mkdir(parents=True, exist_ok=True)
    mode = path.stat().st_mode & 0o777 if path.exists() else 0o644
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=".tmp-")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            handle.write(text)
        os.chmod(tmp, mode)
        os.replace(tmp, path)
    except BaseException:
        with contextlib.suppress(OSError):
            os.unlink(tmp)
        raise


def subdirs(path):
    try:
        found = [p for p in path.iterdir()
                 if p.is_dir() and not p.is_symlink() and not p.name.startswith(".") and p.name not in SKIP]
    except PermissionError:
        return []
    return sorted(found, key=lambda p: nfc(p.name))


class Workspace:
    def __init__(self, root):
        self.root = Path(root).expanduser().resolve()
        if not self.root.is_dir():
            die(f"找不到資料夾 {self.root}")
        configs = sorted(self.root.glob("00*/workspace.json"))
        if len(configs) > 1:
            die("找到多個 workspace.json：" + "、".join(str(c) for c in configs))
        self.ready = bool(configs)
        self.cfg = dict(DEFAULTS)
        if configs:
            self.home = configs[0].parent
            try:
                self.cfg.update(json.loads(read(configs[0])))
            except json.JSONDecodeError as error:
                die(f"{configs[0]} 不是有效的 JSON：{error}")
        else:
            existing = [d for d in subdirs(self.root) if d.name.startswith("00")]
            self.home = existing[0] if existing else self.root / LAYERS[0][0]

    def require(self):
        if not self.ready:
            die("這裡還沒有 workspace.json，請先執行 init。")

    def file(self, key):
        return self.home / self.cfg[key]

    def rel(self, path):
        return nfc(path.relative_to(self.root))

    @contextlib.contextmanager
    def lock(self):
        """同一台電腦上的 agent 不會同時改 log。雲端同步的兩台電腦之間不保證。"""
        path = self.home / ".log.lock"
        for _ in range(50):
            try:
                path.mkdir()
                break
            except FileExistsError:
                time.sleep(0.2)
        else:
            die(f"另一個程式正在寫 log。確定沒有的話，刪除空資料夾 {path} 再試。")
        try:
            yield
        finally:
            with contextlib.suppress(OSError):
                path.rmdir()


def linked_names(row):
    return {nfc(os.path.basename(urllib.parse.unquote(link))) for link in LINK.findall(row)}


def log_rows(ws, include_archive=True):
    files = [ws.file("log")]
    if include_archive and ws.file("archive").is_dir():
        files += sorted(ws.file("archive").glob("*.md"), reverse=True)
    rows = [line for f in files if f.exists() for line in read(f).splitlines() if ROW.match(line)]
    return sorted(rows, key=lambda r: ROW.match(r).group(1), reverse=True)


def cells(row):
    return [c.strip().replace("\\|", "|") for c in re.split(r"(?<!\\)\|", row.strip())[1:-1]]


# ---------- map ----------

def cmd_map(ws, args):
    start = (ws.root / args.path).resolve()
    if start != ws.root and ws.root not in start.parents:
        die("路徑必須在工作區內。")
    if not start.is_dir():
        die(f"找不到資料夾 {args.path}")

    def show(path, depth):
        for child in subdirs(path):
            try:
                files = sum(1 for p in child.iterdir() if p.is_file() and not p.name.startswith("."))
            except PermissionError:
                files = "?"
            repo = (child / ".git").exists()
            inner = subdirs(child)
            note = f"{files} 個檔案" + (f"、{len(inner)} 個資料夾" if inner else "") + ("、git repo" if repo else "")
            print("  " * depth + f"{nfc(child.name)}/  （{note}）")
            if depth + 1 < args.depth and not repo:
                show(child, depth + 1)

    print(f"{nfc(start.name)}/")
    show(start, 0)
    names = sorted(nfc(p.name) for p in start.iterdir() if p.is_file() and not p.name.startswith("."))
    for name in names[:40]:
        print(name)
    if len(names) > 40:
        print(f"…另有 {len(names) - 40} 個檔案")


# ---------- init ----------

def cmd_init(ws, args):
    home = nfc(ws.home.name)
    existing = subdirs(ws.root)
    layers = [(home, *LAYERS[0][1:])]
    if args.adopt:
        known = {name[:2]: (what, who) for name, what, who in LAYERS}
        layers += [(nfc(d.name), *known.get(d.name[:2], ("（待填）", "（待填）")))
                   for d in existing if d != ws.home]
    else:
        for name, what, who in LAYERS[1:]:
            match = next((nfc(d.name) for d in existing if d.name.startswith(name[:3])), name)
            layers.append((match, what, who))

    plan = [(ws.root / name, None) for name, _, _ in layers if not (ws.root / name).exists()]
    table = "\n".join(f"| `{n}/` | {what} | {who} |" for n, what, who in layers)
    for key in ("index", "status", "log"):
        body = read(TEMPLATES / DEFAULTS[key]).replace("{{LAYERS}}", table)
        plan.append((ws.file(key), body))
    plan.append((ws.file("walkthroughs"), None))
    if not ws.ready:
        plan.append((ws.home / "workspace.json", json.dumps(DEFAULTS, ensure_ascii=False, indent=2) + "\n"))
    for name in ENTRY_FILES:
        plan.append((ws.root / name, read(TEMPLATES / name).replace("{{DIR}}", home)))

    print("建立中：" if args.apply else "預覽（加 --apply 才會建立）：")
    for path, body in plan:
        if path.exists():
            if body is not None:
                hint = "，請手動加上指向 AGENTS.md 的一行" if path.name in ("CLAUDE.md", "GEMINI.md") else ""
                hint = f"，請確認裡面有指向 {home}/ 的開工與收工規則" if path.name == "AGENTS.md" else hint
                print(f"  略過（已存在）{ws.rel(path)}{hint}")
            continue
        print(f"  新增 {ws.rel(path)}{'/' if body is None else ''}")
        if args.apply:
            path.mkdir(parents=True, exist_ok=True) if body is None else write(path, body)


# ---------- recent ----------

def cmd_recent(ws, args):
    ws.require()
    needle = nfc(args.match or "").lower()
    hits = [r for r in log_rows(ws) if needle in nfc(urllib.parse.unquote(r)).lower()]
    for row in hits[:args.n]:
        c = cells(row) + [""] * 5
        names = "、".join(sorted(linked_names(row)))
        print(f"- {c[0]}｜{c[1]}\n  {c[2]}\n  範圍：{c[3]}\n  紀錄：{names or '無'}")
    print(f"（符合 {len(hits)} 筆，顯示 {min(args.n, len(hits))} 筆）")


# ---------- log ----------

def slug(text, limit=40):
    return re.sub(r"[^\w\-]+", "_", nfc(text)).strip("_")[:limit].rstrip("_") or "未命名"


def cell(text):
    return re.sub(r"\s+", " ", text).strip().replace("|", "\\|")


def bullets(title, items, level, empty=None):
    items = items or ([empty] if empty else [])
    return f"\n{'#' * level} {title}\n\n" + "\n".join(f"- {i}" for i in items) + "\n" if items else ""


def cmd_log(ws, args):
    ws.require()
    if len(args.summary) > ws.cfg["max_summary"]:
        die(f"摘要 {len(args.summary)} 字，上限 {ws.cfg['max_summary']} 字。細節請用 --change 寫進 walkthrough。")
    everything = "\n".join([args.agent, args.model, args.session, args.task, args.summary]
                           + args.path + args.change + args.why + args.verified + args.todo)
    if SECRET.search(everything):
        die("內容看起來含有金鑰或 token，沒有寫入。請移除後再登錄。")
    log = ws.file("log")
    if not log.exists():
        die(f"找不到 {ws.rel(log)}")
    try:
        now = dt.datetime.strptime(args.time, "%Y-%m-%d %H:%M") if args.time else dt.datetime.now()
    except ValueError:
        die("--time 格式是 YYYY-MM-DD HH:MM")
    stamp = now.strftime("%Y-%m-%d %H:%M")
    folder = ws.file("walkthroughs")
    folder.mkdir(exist_ok=True)

    def body(level):
        return (f"\n{args.summary}\n"
                + bullets("改動範圍", [f"`{p}`" for p in args.path], level)
                + bullets("做了什麼", args.change, level)
                + bullets("決定與理由", args.why, level)
                + bullets("驗證", args.verified, level, "未驗證")
                + bullets("待辦", args.todo, level, "無"))

    with ws.lock():
        lines = read(log).splitlines()
        if args.cont:
            target = folder / os.path.basename(args.cont)
            if not target.exists():
                die(f"找不到 walkthrough：{args.cont}")
            old = read(target)
            turn = len(re.findall(r"^## 第 \d+ 輪", old, re.M)) + 2
            text = old.rstrip() + (f"\n\n## 第 {turn} 輪（{stamp}）\n\n{args.agent}／{args.model}／`{args.session}`\n"
                                   + body(3))
            key = nfc(target.name)
            lines = [l for l in lines if not (ROW.match(l) and key in linked_names(l))]
        else:
            base = f"{now:%Y-%m-%d_%H%M}_{slug(args.agent, 20)}_{slug(args.task)}"
            target, count = folder / f"{base}.md", 2
            while target.exists():
                target, count = folder / f"{base}-{count}.md", count + 1
            text = (f"# {args.task}\n\n- Agent：{args.agent}\n- 模型：{args.model}\n- 對話 ID：`{args.session}`\n"
                    f"- 時間：{stamp}\n" + body(2))

        row = "| " + " | ".join([
            stamp, cell(f"{args.agent}／{args.model}／`{args.session}`"), cell(args.summary),
            cell("、".join(f"`{p}`" for p in args.path)),
            f"[{target.stem}]({ws.cfg['walkthroughs']}/{target.name})"]) + " |"
        first = next((i for i, l in enumerate(lines) if ROW.match(l)), None)
        if first is None:
            separators = [i for i, l in enumerate(lines) if SEPARATOR.match(l)]
            if not separators:
                die(f"{ws.rel(log)} 裡沒有表格，請照範本補上表頭。")
            first = separators[-1] + 1
        lines.insert(first, row)
        write(target, text)
        write(log, "\n".join(lines) + "\n")
        moved = rotate(ws)
    print(f"已登錄：{ws.rel(target)}")
    if moved:
        print(f"已把 {moved} 筆舊紀錄移到 {ws.cfg['archive']}/")
    print(f"接著更新 {ws.cfg['status']} 裡這個專案的那一列。")


# ---------- rotate ----------

def rotate(ws):
    """保留最新 keep_rows 列，其餘按月封存。先寫封存再改 log，中斷只會重複、不會遺失。"""
    log = ws.file("log")
    lines = read(log).splitlines()
    rows = [(i, l) for i, l in enumerate(lines) if ROW.match(l)]
    if len(rows) <= ws.cfg["keep_rows"]:
        return 0
    ranked = sorted(rows, key=lambda x: ROW.match(x[1]).group(1), reverse=True)
    old = ranked[ws.cfg["keep_rows"]:]
    months = {}
    for _, line in old:
        fixed = re.sub(r"\]\((<?)(?:\./)?" + re.escape(ws.cfg["walkthroughs"]) + "/",
                       rf"](\1../{ws.cfg['walkthroughs']}/", line)
        months.setdefault(ROW.match(line).group(1)[:7], []).append(fixed)
    for month, items in months.items():
        path = ws.file("archive") / f"{month}.md"
        if path.exists():
            items = [l for l in read(path).splitlines() if ROW.match(l)] + items
        items = sorted(dict.fromkeys(items), key=lambda r: ROW.match(r).group(1), reverse=True)
        write(path, f"# {month} 編輯紀錄\n\n| 時間 | 誰 | 摘要 | 改動範圍 | 紀錄 |\n|---|---|---|---|---|\n"
              + "\n".join(items) + "\n")
    drop = {i for i, _ in old}
    write(log, "\n".join(l for i, l in enumerate(lines) if i not in drop) + "\n")
    return len(old)


def cmd_rotate(ws, args):
    ws.require()
    with ws.lock():
        moved = rotate(ws)
    print(f"移動 {moved} 筆。" if moved else f"沒有超過 {ws.cfg['keep_rows']} 筆，不需要輪替。")


# ---------- check ----------

def walk_files(top):
    for base, dirs, files in os.walk(top):
        dirs[:] = [d for d in dirs if not d.startswith(".") and d not in SKIP]
        for name in files:
            if not name.startswith("."):
                yield Path(base) / name


def cmd_check(ws, args):
    ws.require()
    problems = []
    add = problems.append

    entries = {n: nfc(read(ws.root / n)) for n in ENTRY_FILES if (ws.root / n).exists()}
    # 規則寫在哪一份都可以，其他入口檔能一路指到它就算通
    reached = {n for n, text in entries.items() if nfc(ws.home.name) in text}
    for _ in entries:
        reached |= {n for n, text in entries.items() if any(r in text for r in reached if r != n)}
    for name in ENTRY_FILES:
        if name not in entries:
            add(f"缺少入口檔 {name}，讀這個檔名的 agent 不會看到規則")
        elif name not in reached:
            add(f"{name} 沒有指向 {nfc(ws.home.name)}/，也沒有指向其他入口檔")

    top = subdirs(ws.root)
    work = [d for d in top if d.name.startswith("02")]
    index = ws.file("index")
    if index.exists():
        text = nfc(read(index))
        for folder in top + [s for w in work for s in subdirs(w)]:
            if nfc(folder.name) not in text:
                add(f"索引漏列資料夾：{ws.rel(folder)}")
        for ref in sorted(set(re.findall(r"`([^`\n]+/[^`\n]*)`", text))):
            if re.search(r"[<>*{}]|://|^[/~]|YYYY|\s[~/-]", ref):
                continue
            if not any((base / ref).exists() for base in [ws.root, ws.home, *top]):
                add(f"索引指向不存在的路徑：{ref}")
    else:
        add(f"缺少 {ws.cfg['index']}")

    for parent in [ws.root] + top:
        seen = {}
        for folder in subdirs(parent):
            number = re.match(r"\d\d(?=_)", folder.name)
            if number:
                seen.setdefault(number.group(), []).append(nfc(folder.name))
        for names in seen.values():
            if len(names) > 1:
                add("同一層編號重複：" + "、".join(names))

    status = ws.file("status")
    if status.exists():
        for line in read(status).splitlines():
            dates = re.findall(r"20\d\d-\d\d-\d\d", line)
            if line.startswith("|") and dates and not re.search(r"完成|暫停|done|paused", line, re.I):
                try:
                    age = (dt.date.today() - dt.date.fromisoformat(dates[-1])).days
                except ValueError:
                    add(f"進度表日期無效：{dates[-1]}")
                    continue
                if age > ws.cfg["stale_days"]:
                    add(f"進度 {age} 天沒更新：{cells(line)[0]}")
    else:
        add(f"缺少 {ws.cfg['status']}，看不出各專案現在做到哪")

    log = ws.file("log")
    latest = None
    if log.exists():
        rows = [l for l in read(log).splitlines() if ROW.match(l)]
        stamps = [ROW.match(r).group(1) for r in rows]
        if len(rows) > ws.cfg["keep_rows"]:
            add(f"log 有 {len(rows)} 列，超過 {ws.cfg['keep_rows']}，請執行 rotate")
        # 只寫日期的紀錄不知道時間，同一天內不算顛倒
        swapped = sum(a[:len(b)] < b[:len(a)] for a, b in zip(stamps, stamps[1:]))
        if swapped:
            add(f"log 有 {swapped} 處時間順序顛倒")
        long_rows = sum(len(cells(r)[2]) > ws.cfg["max_summary"] for r in rows if len(cells(r)) > 2)
        if long_rows:
            add(f"log 有 {long_rows} 列摘要超過 {ws.cfg['max_summary']} 字")
        everything = log_rows(ws)
        linked = set().union(*(linked_names(r) for r in everything)) if everything else set()
        folder = ws.file("walkthroughs")
        have = {nfc(p.name) for p in folder.glob("*.md")} if folder.is_dir() else set()
        for name in sorted(have - linked):
            add(f"walkthrough 沒有登錄在 log：{name}")
        for name in sorted(linked - have):
            add(f"log 連到不存在的 walkthrough：{name}")
        full = [s for s in (ROW.match(r).group(1) for r in everything) if len(s) > 10]
        if full:
            latest = dt.datetime.strptime(full[0].replace("T", " "), "%Y-%m-%d %H:%M").timestamp()
    else:
        add(f"缺少 {ws.cfg['log']}")

    unlogged = []
    for layer in top:
        if layer == ws.home or layer.name.startswith("99"):
            continue
        for path in walk_files(layer):
            if CONFLICT.search(nfc(path.name)):
                add(f"雲端同步的衝突複本：{ws.rel(path)}")
            with contextlib.suppress(OSError):
                if latest and path.stat().st_mtime > latest + 600:
                    unlogged.append(ws.rel(path))
    if unlogged:
        add(f"最後一筆 log 之後有 {len(unlogged)} 個檔案變動，可能漏登錄：" + "、".join(sorted(unlogged)[:5]))

    for path in walk_files(ws.home):
        if path.suffix in (".md", ".json") and SECRET.search(path.read_text(encoding="utf-8", errors="ignore")):
            add(f"疑似含有金鑰：{ws.rel(path)}")

    if not problems:
        print("沒有發現問題。")
        return
    print(f"發現 {len(problems)} 個問題：")
    for problem in problems:
        print(f"- {problem}")
    sys.exit(1)


def main():
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", default=".", help="工作區根目錄")
    sub = parser.add_subparsers(dest="command", required=True)

    p = sub.add_parser("map", help="只列資料夾與檔案數")
    p.add_argument("path", nargs="?", default=".")
    p.add_argument("--depth", type=int, default=2)
    p.set_defaults(run=cmd_map)

    p = sub.add_parser("init", help="建立 00 層與入口檔")
    p.add_argument("--apply", action="store_true", help="真的建立；不加只預覽")
    p.add_argument("--adopt", action="store_true", help="沿用現有資料夾，不建立其他層")
    p.set_defaults(run=cmd_init)

    p = sub.add_parser("recent", help="取 log 的一片")
    p.add_argument("--match", help="專案名、路徑或關鍵字")
    p.add_argument("-n", type=int, default=8)
    p.set_defaults(run=cmd_recent)

    p = sub.add_parser("log", help="收工登錄")
    for name in ("agent", "model", "task", "summary"):
        p.add_argument(f"--{name}", required=True)
    p.add_argument("--session", default="未提供")
    for name in ("path", "change", "why", "verified", "todo"):
        p.add_argument(f"--{name}", action="append", default=[], required=name == "path")
    p.add_argument("--continue", dest="cont", metavar="WALKTHROUGH", help="同一任務的後續修改")
    p.add_argument("--time", help="YYYY-MM-DD HH:MM，預設現在")
    p.set_defaults(run=cmd_log)

    sub.add_parser("rotate", help="舊紀錄按月封存").set_defaults(run=cmd_rotate)
    sub.add_parser("check", help="健康檢查，只讀不改").set_defaults(run=cmd_check)

    args = parser.parse_args()
    args.run(Workspace(args.root), args)


if __name__ == "__main__":
    main()
