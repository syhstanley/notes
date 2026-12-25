# 筆記

個人技術筆記，用 [MkDocs](https://www.mkdocs.org/) + [Material for MkDocs](https://squidfunk.github.io/mkdocs-material/) 做成網站，有側邊欄、全文搜尋和深色模式。

線上版：https://note.yuhong.winlab.tw

## 目前有的筆記

- C/C++ → Build → [Compilation 流程](docs/c-cpp/build/compilation-process.md)、[Makefile](docs/c-cpp/build/makefile.md)
- Network → Linux → [RX Path](docs/network/linux/fundamental.md)、[TX Path](docs/network/linux/tx-path.md)、[iptables](docs/network/linux/iptables.md)、[eBPF](docs/network/linux/ebpf.md)；TLS → [Cert](docs/network/tls/cert.md)；VPN → [Hole Punch](docs/network/vpn/hole-punch.md)

## 結構

```text
notes/
├── README.md
├── CLAUDE.md              ← 給 Claude Code 的說明：架構、寫作規則、怎麼復刻
├── mkdocs.yml             ← 網站設定、側邊欄目錄（nav）
├── requirements.txt       ← MkDocs 套件版本
├── deploy/
│   └── notes.service      ← systemd user service
├── tools/                 ← 畫圖用的工具
│   ├── diagram.sh         ← 一次產生淺色 + 深色 PNG
│   ├── make-dark.py       ← 從淺色版原始檔換色產生深色版
│   └── render-diagram.cjs ← 用 Playwright 把 HTML/SVG 轉成 PNG
└── docs/
    ├── index.md           ← 首頁
    ├── stylesheets/extra.css
    ├── javascripts/mermaid-arrowhead.js  ← 深色模式 Mermaid 箭頭頭改白色
    ├── c-cpp/build/
    │   ├── compilation-process.md
    │   ├── makefile.md
    │   └── images/
    │       ├── compile-pipeline.src.html  ← 圖的原始檔（只改這個）
    │       ├── compile-pipeline.png       ← 淺色版
    │       └── compile-pipeline-dark.png  ← 深色版
    └── network/
        ├── tls/cert.md            ← 圖用 Mermaid，直接寫在 Markdown 裡
        └── vpn/hole-punch.md
```

## 本機跑起來

需要 Python 3.9 以上，建議用 [uv](https://docs.astral.sh/uv/)：

```bash
git clone https://github.com/syhstanley/notes.git
cd notes
uv venv .venv
uv pip install --python .venv/bin/python -r requirements.txt
.venv/bin/mkdocs serve            # http://127.0.0.1:8000，存檔自動重新整理
```

沒有 uv 的話用 `python3 -m venv .venv && .venv/bin/pip install -r requirements.txt`（Debian 要先裝 `python3-venv`）。

## 新增筆記

1. 在 `docs/` 對應的資料夾新增 `.md`，第一行寫 `# 標題`。新主題就開新資料夾，例如 `docs/go/`。
2. 在 `mkdocs.yml` 的 `nav` 加一行，側邊欄才會出現。
3. 在 `docs/index.md` 加上連結。

寫法規則（Dictionary、英文專有名詞、Example 收合區塊等）寫在 [CLAUDE.md](CLAUDE.md)。

## 畫圖

簡單的流程圖直接在 Markdown 寫 [Mermaid](https://mermaid.js.org/)，不用額外工具，深色模式自動換色：

````markdown
```mermaid
flowchart LR
    A[Root CA cert] -- "Root CA public key" --> B[驗 Intermediate CA cert 的 signature]
```
````

需要精細排版的大圖用 HTML + SVG 寫，再轉成 PNG。每張圖有淺色、深色兩版，網站會跟著深淺色模式自動切換。

第一次先裝 Playwright：

```bash
cd tools && npm install && npx playwright install chromium && cd ..
```

之後改完 `*.src.html` 就跑：

```bash
tools/diagram.sh docs/c-cpp/build/images/compile-pipeline.src.html
```

會產生 `compile-pipeline.png`、`compile-pipeline-dark.src.html`、`compile-pipeline-dark.png`。深色版是自動換色產生的，不要手改。

Markdown 裡兩張都放，Material 會依結尾的 `#only-light` / `#only-dark` 選一張顯示：

```markdown
![說明](images/compile-pipeline.png#only-light)
![說明](images/compile-pipeline-dark.png#only-dark)
```

`*.src.html` 已經用 `exclude_docs` 排除，不會出現在網站上。

## 部署

目前跑在一台 WinLab Carrel VM 上：

- `deploy/notes.service` 是 systemd user service，用 `mkdocs serve` 常駐在 port 8100，檔案改了自動重新 build。
- Carrel 的 HTTPS domain route 把 `note.yuhong.winlab.tw` 轉到這台的 8100。

```bash
systemctl --user status notes     # 狀態
systemctl --user restart notes    # 改了 mkdocs.yml 之後重啟
journalctl --user -u notes -f     # 看 log
```

從零架一台的完整步驟寫在 [CLAUDE.md](CLAUDE.md)。

`mkdocs serve` 是開發用伺服器，個人用沒問題。要給很多人看的話，改成 `mkdocs build` 再用 nginx 或 Caddy 提供 `site/`。

## 附註

Material for MkDocs 已進入維護模式，只修 bug。原團隊的新工具 [Zensical](https://zensical.org) 可以直接讀這份 `mkdocs.yml`：

```bash
uv tool run zensical serve
```
