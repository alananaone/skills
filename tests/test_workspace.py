import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parent.parent / "skills/multi-project-workspace/scripts/workspace.py"


class WorkspaceTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.home = self.root / "00_指引與索引"

    def tearDown(self):
        self.tmp.cleanup()

    def run_cli(self, *args, code=0):
        result = subprocess.run([sys.executable, str(SCRIPT), "--root", str(self.root), *args],
                                capture_output=True, text=True, encoding="utf-8")
        self.assertEqual(result.returncode, code, result.stdout + result.stderr)
        return result.stdout + result.stderr

    def log(self, *extra, task="改首頁", summary="改了首頁", code=0):
        return self.run_cli("log", "--agent", "Agent A", "--model", "M", "--session", "s1", "--task", task,
                            "--summary", summary, "--path", "02_工作區/網站", *extra, code=code)

    def rows(self, path=None):
        return [l for l in (path or self.home / "LOG.md").read_text("utf-8").splitlines() if l.startswith("| 20")]

    def test_init_previews_then_creates_and_never_overwrites(self):
        self.run_cli("init")
        self.assertEqual(list(self.root.iterdir()), [])
        (self.root / "CLAUDE.md").write_text("mine", "utf-8")
        self.run_cli("init", "--apply")
        self.assertEqual((self.root / "CLAUDE.md").read_text("utf-8"), "mine")
        self.assertIn("CLAUDE.md 沒有指向", self.run_cli("check", code=1))

    def test_fresh_workspace_is_healthy(self):
        self.run_cli("init", "--apply")
        self.assertIn("沒有發現問題", self.run_cli("check"))

    def test_adopt_adds_no_other_layers(self):
        (self.root / "客戶專案").mkdir()
        self.run_cli("init", "--adopt", "--apply")
        self.assertEqual({p.name for p in self.root.iterdir() if p.is_dir()}, {"客戶專案", self.home.name})
        self.assertIn("沒有發現問題", self.run_cli("check"))

    def test_log_newest_first_and_continue_keeps_one_row(self):
        self.run_cli("init", "--apply")
        self.log("--time", "2030-01-01 09:00", summary="第一筆 a|b")
        self.log("--time", "2030-01-01 10:00", task="別的", summary="第二筆")
        self.assertIn("第二筆", self.rows()[0])
        first = next(p for p in (self.home / "walkthroughs").iterdir() if "改首頁" in p.name)
        self.log("--time", "2030-01-01 11:00", "--continue", first.name, summary="第三筆")
        rows = self.rows()
        self.assertEqual(len(rows), 2)
        self.assertIn("第三筆", rows[0])
        text = first.read_text("utf-8")
        self.assertIn("第一筆 a|b", text)
        self.assertIn("## 第 2 輪", text)

    def test_same_minute_does_not_overwrite(self):
        self.run_cli("init", "--apply")
        for _ in range(3):
            self.log("--time", "2030-01-01 09:00")
        self.assertEqual(len(list((self.home / "walkthroughs").iterdir())), 3)
        self.assertEqual(len(self.rows()), 3)

    def test_rejects_secret_and_long_summary(self):
        self.run_cli("init", "--apply")
        self.log("--change", "token ghp_" + "a" * 36, code=1)
        self.log(summary="長" * 161, code=1)
        self.assertEqual(self.rows(), [])

    def test_rotation_loses_nothing_and_links_resolve(self):
        self.run_cli("init", "--apply")
        config = self.home / "workspace.json"
        config.write_text(config.read_text("utf-8").replace('"keep_rows": 60', '"keep_rows": 2'), "utf-8")
        for month in range(1, 6):
            self.log("--time", f"2030-0{month}-01 09:00", task=f"任務{month}", summary=f"摘要{month}")
        self.assertEqual(len(self.rows()), 2)
        archived = self.home / "log-archive" / "2030-01.md"
        link = self.rows(archived)[0].split("](")[1].split(")")[0]
        self.assertTrue((archived.parent / link).exists())
        self.assertIn("符合 5 筆", self.run_cli("recent"))
        self.assertIn("摘要1", self.run_cli("recent", "--match", "任務1"))
        self.assertIn("沒有發現問題", self.run_cli("check"))

    def test_parallel_agents_do_not_lose_rows(self):
        self.run_cli("init", "--apply")
        base = [sys.executable, str(SCRIPT), "--root", str(self.root), "log", "--agent", "A", "--model", "M",
                "--summary", "x", "--path", "02_工作區"]
        jobs = [subprocess.Popen(base + ["--task", f"t{i}"], stdout=subprocess.DEVNULL) for i in range(8)]
        self.assertEqual([j.wait() for j in jobs], [0] * 8)
        self.assertEqual(len(self.rows()), 8)

    def test_index_paths_may_be_relative_to_a_layer(self):
        self.run_cli("init", "--apply")
        (self.root / "02_工作區" / "網站" / "repo").mkdir(parents=True)
        with (self.home / "INDEX.md").open("a", encoding="utf-8") as handle:
            handle.write("\n`網站/repo` `網站/沒有這個`\n")
        out = self.run_cli("check", code=1)
        self.assertIn("不存在的路徑：網站/沒有這個", out)
        self.assertNotIn("網站/repo", out)

    def test_rules_may_live_in_any_entry_file(self):
        self.run_cli("init", "--apply")
        (self.root / "GEMINI.md").write_text(f"規則：讀 {self.home.name}/", "utf-8")
        (self.root / "CLAUDE.md").write_text("@GEMINI.md", "utf-8")
        (self.root / "AGENTS.md").write_text("先讀 CLAUDE.md", "utf-8")
        self.assertIn("沒有發現問題", self.run_cli("check"))
        (self.root / "GEMINI.md").write_text("先讀 AGENTS.md", "utf-8")
        self.assertIn("沒有指向", self.run_cli("check", code=1))

    def test_commands_and_date_only_rows_are_not_false_alarms(self):
        self.run_cli("init", "--apply")
        with (self.home / "INDEX.md").open("a", encoding="utf-8") as handle:
            handle.write("\n`python3 ~/tools/a.py --root . check`\n")
        with (self.home / "LOG.md").open("a", encoding="utf-8") as handle:
            for stamp in ("2030-01-02", "2030-01-02 10:00", "2030-01-02", "2030-01-01 09:00"):
                handle.write(f"| {stamp} | a | b | c | d |\n")
        self.assertIn("沒有發現問題", self.run_cli("check"))
        with (self.home / "LOG.md").open("a", encoding="utf-8") as handle:
            handle.write("| 2030-01-03 | a | b | c | d |\n")
        self.assertIn("1 處時間順序顛倒", self.run_cli("check", code=1))

    def test_check_finds_real_problems(self):
        self.run_cli("init", "--apply")
        self.log("--time", "2020-01-01 09:00")
        (self.root / "02_工作區" / "01_甲").mkdir()
        (self.root / "02_工作區" / "01_乙").mkdir()
        (self.root / "02_工作區" / "01_甲" / "稿.md").write_text("x", "utf-8")
        (self.home / "walkthroughs" / "孤兒.md").write_text("x", "utf-8")
        with (self.home / "STATUS.md").open("a", encoding="utf-8") as handle:
            handle.write("| 網站 | 進行中 | a | b | - | 2020-01-01 |\n| 舊案 | 完成 | a | - | - | 2020-01-01 |\n")
        out = self.run_cli("check", code=1)
        for text in ("索引漏列資料夾：02_工作區/01_甲", "編號重複", "可能漏登錄", "孤兒.md", "沒更新：網站"):
            self.assertIn(text, out)
        self.assertNotIn("舊案", out)


if __name__ == "__main__":
    unittest.main()
