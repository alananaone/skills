# Agent Skills

公開分享的 AI agent skills。English summary [below](#english).

| Skill | 用途 |
|---|---|
| [`multi-project-workspace`](skills/multi-project-workspace/SKILL.md)<br>多專案工作區 | 把一個組織的多個專案整理成層級清楚的本機資料夾，並用編輯紀錄讓不同 agent 接手彼此的進度 |

## multi-project-workspace｜多專案工作區

一個組織的資料夾裡有很多專案，又輪流使用 Claude Code、Codex、Gemini、Antigravity、Cursor 時，常見的狀況是檔案放得到處都是，下一個 agent 也不知道上一個做到哪。這個 skill 用三種檔案處理：

| 問題 | 看哪裡 |
|---|---|
| 東西在哪、誰能改？ | 編號資料夾與 `INDEX.md` |
| 現在做到哪、下一步是什麼？ | `STATUS.md`，只留現況 |
| 之前誰改了什麼、為什麼？ | `LOG.md` 與 `walkthroughs/`，保留經過 |

agent 每次編輯完檔案都會留下紀錄，寫明身分、改動、原因與未完成的事。紀錄存在資料夾裡，換一個 agent 也讀得到，等於共用的工作記憶。

**適合**：多個專案、多個 agent 共同維護的組織資料夾。
**不適合**：個人知識庫、單一程式碼倉庫，或只想整理下載資料夾。

### 建立後的結構

```
組織資料夾/
├── AGENTS.md               所有 agent 的共同規則
├── CLAUDE.md、GEMINI.md    指向 AGENTS.md
├── 00_指引與索引/
│   ├── INDEX.md            位置與權限
│   ├── STATUS.md           各專案現況
│   ├── LOG.md              最近的編輯紀錄，一個任務一列
│   ├── walkthroughs/       每次任務的細節
│   ├── log-archive/        按月封存的舊紀錄，LOG.md 超過 60 列時產生
│   └── workspace.json      檔名與上限設定
├── 01_核心參考/             定案內容，唯讀
├── 02_工作區/               一個專案一個資料夾
├── 03_素材庫/               跨專案共用的素材
├── 04_工具/                 跨專案共用的腳本
└── 99_封存/                 已結束或淘汰的檔案
```

### 安裝

```bash
npx skills add alananaone/skills --skill multi-project-workspace
```

也可以把 `skills/multi-project-workspace/` 整個資料夾複製到 agent 的 skills 目錄，例如 Claude Code 的 `~/.claude/skills/`。

內附的腳本需要 Python 3.9 以上，不需安裝其他套件，也不連網。

### 使用

安裝後，直接告訴 agent 想做的事，例如：

- 「規劃這個資料夾的層級，先提案，不要搬檔案」
- 「這個資料夾已經有結構了，加上索引、進度表和 log」
- 「接著上一個 agent 的進度做」
- 「檢查資料夾結構和 log 有沒有問題」

**已經有自己的資料夾結構**：可以沿用原本的層級、規則檔與 log，只補上缺少的部分。

**對既有檔案的影響**：建立前會先預覽，已存在的檔案不會被覆寫。腳本沒有搬移或刪除檔案的功能；skill 要求 agent 先提案，經您同意後才搬移。

### 限制

- **紀錄靠 agent 遵守指示**：agent 仍可能漏記。健康檢查會用檔案修改時間找出疑似漏記的檔案，雲端同步可能造成誤報。
- **多台電腦同時編輯**：寫入鎖定只在同一台電腦有效。透過雲端硬碟同步時，仍可能出現衝突複本。
- **機密資料**：金鑰偵測只涵蓋常見格式，公開或分享資料夾前需要人工檢查。
- **語言**：說明與範本使用繁體中文。

### 設計參考

核心做法來自實際維護一個多專案組織資料夾的經驗。另外對照過 [cowork-folder-organizer](https://www.skills.sh/onewave-ai/claude-skills/cowork-folder-organizer) 與 [memory-bank-skill](https://github.com/chuck-ma/memory-bank-skill) 來查漏補缺，沒有使用它們的程式碼或文字。

## English

`multi-project-workspace` organizes a local folder that holds many projects for one organization, and keeps a shared edit log so that one AI agent can pick up where another left off.

- **Where things are and who may change them**: numbered folders and `INDEX.md`
- **Where each project stands**: `STATUS.md`
- **What changed and why**: `LOG.md` and `walkthroughs/`

The bundled script previews before it creates anything, never overwrites existing files, and cannot move or delete them. It needs Python 3.9+ and nothing else. The skill and its templates are written in Traditional Chinese. It is not meant for personal knowledge bases or single code repositories.

```bash
npx skills add alananaone/skills --skill multi-project-workspace
```

## 開發

```bash
python3 -m unittest discover -s tests
```

## 授權

[MIT](LICENSE)
