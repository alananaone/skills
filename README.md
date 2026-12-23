# Skills

我公開的 agent skills。目前有一個。

## layered-workspace｜分層工作區

給「一個組織、底下很多專案、好幾個 agent 一起做」的大型本機資料夾。

- **層級清楚**：用 `00_`～`99_` 分層，依據是「誰能改、多久改一次」。
- **一次只看一片**：agent 從索引走到專案、再走到檔案，不必把整個資料夾讀進來。
- **編輯完就留 log**：每次動過檔案都記下是誰、改了什麼、為什麼、還剩什麼。下一個 agent 讀 log 就能接手，不論它是哪一家的。
- **進度和歷史分開**：`STATUS.md` 只留現在，`LOG.md` 留經過，舊紀錄自動按月封存。

它不是知識庫，也不會替你的檔案寫摘要。

### 建立出來的樣子

```
組織資料夾/
├── AGENTS.md              規則只寫在這裡
├── CLAUDE.md, GEMINI.md   只負責指向 AGENTS.md
├── 00_指引與索引/
│   ├── INDEX.md           東西在哪、誰能改
│   ├── STATUS.md          每個專案現在做到哪
│   ├── LOG.md             最近的編輯紀錄（一列一筆）
│   ├── log-archive/       按月封存的舊紀錄
│   ├── walkthroughs/      每次任務的細節
│   └── workspace.json     檔名與上限設定
├── 01_核心參考/            定案內容，唯讀
├── 02_工作區/              一個專案一個資料夾
├── 03_素材庫/
├── 04_工具/
└── 99_封存/                淘汰的移到這裡，不直接刪
```

已經有自己的層級？用 `init --adopt`，只補索引和 log，不搬任何檔案。檔名不同就改 `workspace.json`。

### 安裝

```bash
npx skills add alananaone/skills --skill layered-workspace
```

或手動把 `skills/layered-workspace` 整個資料夾複製到你的 agent 讀取 skills 的位置，例如 Claude Code 的 `~/.claude/skills/`。

腳本需要 Python 3.9 以上，不需安裝其他套件，也不會連網。

### 使用

直接對 agent 說：

- 「幫我規劃這個資料夾的層級，先提案不要搬」
- 「這個資料夾已經有結構了，幫我加上索引和 log」
- 「接著上一個 agent 的進度做」
- 「檢查一下資料夾結構和 log 有沒有問題」

### 限制

- 寫 log 的鎖定只在同一台電腦有效。兩台電腦透過雲端同步同時寫入，仍可能產生衝突複本；`check` 會找常見的衝突檔名。
- 金鑰偵測只認得常見格式，不能取代人工檢查。
- `check` 用檔案修改時間判斷漏登錄，雲端同步可能造成誤報。
- skill 是指示，不是強制機制。agent 忘了登錄時，靠 `check` 補抓。

### 參考

核心做法來自實際營運一個多專案組織資料夾的經驗。設計時對照過 [cowork-folder-organizer](https://www.skills.sh/onewave-ai/claude-skills/cowork-folder-organizer) 和 [memory-bank-skill](https://github.com/chuck-ma/memory-bank-skill) 來查漏補缺，沒有使用它們的程式碼或文字。

## In English

`layered-workspace` gives a large multi-project folder a clear hierarchy and a shared edit log, so any coding agent can pick up where another left off. It separates *where things are* (`INDEX.md`), *what is happening now* (`STATUS.md`) and *what happened* (`LOG.md` plus walkthroughs). It never moves or deletes your files without approval. The skill is written in Traditional Chinese; agents can apply it in any language.

## 開發

```bash
python3 -m unittest discover -s tests
```

MIT License
