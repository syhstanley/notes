# CLAUDE.md

個人技術筆記網站。MkDocs + Material，跑在一台 Linux VM 上，用 systemd user service 常駐，前面由 WinLab Carrel 的 HTTPS domain route 對外。

這份檔案有三部分：架構、從零復刻、寫筆記的規則。改筆記時一定要遵守第三部分。

## 1. 架構

```text
瀏覽器
  │ https://note.yuhong.winlab.tw
  ▼
Carrel gateway（終結 TLS，轉 plain HTTP，保留 Host header）
  │ http://<VM>:8100
  ▼
notes.service（systemd --user）
  └─ .venv/bin/mkdocs serve --dev-addr 0.0.0.0:8100
       └─ 讀 mkdocs.yml + docs/，檔案改了自動重新 build
```

| 元件 | 位置 |
|---|---|
| 網站設定、側邊欄 | `mkdocs.yml`（`nav` 要手動加；含 Mermaid custom fence） |
| 筆記 | `docs/**/*.md` |
| 自訂樣式 | `docs/stylesheets/extra.css`（Example 收合區塊改素色、Mermaid 箭頭頭顏色） |
| 自訂 JS | `docs/javascripts/mermaid-arrowhead.js`（Mermaid 在 closed shadow root 裡，CSS 進不去，靠它塞 stylesheet；深色模式箭頭頭變白） |
| Python 套件 | `requirements.txt`，裝在 `.venv/`（不進 git） |
| 服務檔 | `deploy/notes.service` → 安裝到 `~/.config/systemd/user/` |
| 畫圖工具 | `tools/`（Playwright，`node_modules/` 不進 git） |

重點：

- repo 必須放在 `~/notes`，因為服務檔用 `%h/notes` 當工作目錄。放別處就改 `deploy/notes.service`。
- 改 `docs/` 不用重啟，`mkdocs serve` 會自己重新 build。改 `mkdocs.yml`（尤其是 `markdown_extensions`）後要 `systemctl --user restart notes`。
- 對外只有一個 domain、一個 port。新主題一律在 `docs/` 開資料夾，不要另開 service 或 domain。

## 2. 從零復刻

在一台全新的 Debian/Ubuntu VM 上，照順序做。

### 2.1 裝工具

```bash
curl -LsSf https://astral.sh/uv/install.sh | sh     # uv，裝到 ~/.local/bin
# Node.js 18+ 只有要畫圖才需要
```

Debian 13 的 `python3 -m venv` 預設沒有 `ensurepip`，會失敗。用 uv 建 venv 就不用裝 `python3-venv`。

### 2.2 取得 repo、裝套件

```bash
git clone https://github.com/syhstanley/notes.git ~/notes
cd ~/notes
uv venv .venv
uv pip install --python .venv/bin/python -r requirements.txt
.venv/bin/mkdocs build -q -d /tmp/notes-site   # 確認能 build
```

### 2.3 裝成常駐服務

```bash
mkdir -p ~/.config/systemd/user
cp deploy/notes.service ~/.config/systemd/user/
systemctl --user daemon-reload
systemctl --user enable --now notes.service
sudo loginctl enable-linger "$USER"     # 登出後服務也繼續跑
curl -sI http://127.0.0.1:8100/ | head -1   # 應該是 200
```

不要在前景跑 `mkdocs serve`，它不會結束。一律用 service，或 `nohup ... &`。

### 2.4 對外 HTTPS（WinLab Carrel）

VM 是 Carrel 機器時，用 Carrel MCP 的 `domain_create` 把 domain 指到 VM 的 port：

```json
{"name": "note.yuhong.winlab.tw", "machine": "<carrel 機器名>", "target_port": 8100}
```

- `name` 要在 tenant 已核准的 special domain 底下（這裡是 `*.yuhong.winlab.tw`）。沒有的話改用 `sub`，會變成 `<sub>.<tenant>.winlab.tw`。
- DNS 和 TLS 自動處理，回傳 `reachability.state: reachable` 就完成。
- 用 `domain_list` 查現有 route，`domain_delete` 移除。
- 網站沒有登入保護，domain 一開就是公開的。

不是 Carrel 的話，任何 reverse proxy（Caddy、nginx、Cloudflare Tunnel）指到 `:8100` 都可以。

### 2.5 畫圖工具（需要時才裝）

```bash
cd ~/notes/tools && npm install && npx playwright install chromium
```

字型要有 Noto Sans CJK TC（Debian：`fonts-noto-cjk`），不然中文會變豆腐。

## 3. 寫筆記的規則

Stanley 對格式很在意，以下規則都是他明確要求過的。新筆記和修改舊筆記都要照做。

### 頁面結構

1. `# 標題`：短，專有名詞用英文，例如 `# Compilation 流程`、`# Cert`。
2. **TL;DR**：不收合，一句話講完這頁在幹嘛。
3. **Dictionary**：收合區塊，English → 中文對照表，列出這頁用到的所有專有名詞。
4. 然後才是 recap、圖和內文。

```markdown
!!! abstract "TL;DR"

    Make 照 Makefile 裡的 rule 建出檔案，只重建有變動的部分。

??? info "Dictionary"

    | English | 中文 |
    |---|---|
    | preprocess / preprocessor | 前處理 / 前處理器 |
```

TL;DR 的形式**每篇自己決定**，兩種都可以：

- **一句 + 重點直接放進 TL;DR**（`network/tls/cert.md`）：重點少、想一眼看完時用。
- **一句 + 收合的 Summary**（`c-cpp/build/makefile.md`）：重點多時，Summary 放在 Dictionary 後面：

    ```markdown
    ??? abstract "Summary"

        - **Rule**：`target: prerequisite`，下一行 **TAB** + recipe。
    ```

其他開頭元件，視那篇需要才加：

- **Banner**：沒有標題的提示框，例如 Makefile 那篇的「看完一週後可能就忘了，忘了再回來看。」不是每篇都要。

    ```markdown
    !!! note ""

        看完一週後可能就忘了，忘了再回來看。
    ```

- **Recap**：讀這篇需要的前置知識（例如 Cert 的 Digital Signature），用收合的 `??? note "<主題> Recap"` 放在內文之前，只講 input / output 和驗過代表什麼。

### 用字

- **專有名詞能用英文就用英文**（compile、linker、object file、register、ABI……），句子本身用繁體中文。新出現的英文詞要加進 Dictionary。
- 縮寫第一次出現時給全名，例如 `ABI（Application Binary Interface）`。
- **句子要精簡**。能一句講完就不要兩句，不要「就是」「其實」這類贅字。範例：`Preprocess 把 #include 的 header 塞進去（header 裡 include 的 header 也一起塞），並展開 macro。`
- 寫得明確：說「指令集和 register 不同」，不要只說「不能混用」。條件類的寫成「任一個不一樣就……」。

### 標題

- `##` 只放名詞，例如 `## Preprocess`、`## Link`。不要寫成 `## Preprocess：#include 就是貼上`。
- 原本想放在標題的說明，改成標題下面第一行的一句描述。每個階段類的 `##` 底下都要有這一行。

### 清單

- Bullet 第一個字是英文時要大寫（`- Front end ……`、`- **Machine code**：……`）。開頭是程式碼的（`` `-l` ``、`` `.so` ``）不改。
- 表格第一欄是名詞時也大寫（`Preprocess`、`Compile`）。
- 表格只留必要的欄，沒用的欄（例如「工具」）就砍。

### 範例一律收合

- 概念的例子不要塞在 bullet 裡，放在底下的收合區塊，預設收起來：

    ```markdown
    - **CPU**：決定 **instruction set** 和**有哪些 register**。

        ??? example "Example"
            x86-64 用 `mov`、`rax`；ARM64 用 `ldr`、`x0`。
    ```

    放在 list item 裡時，`???` 要縮排 8 格，內容再縮 4 格（共 12 格）。

- 多個平行版本（不同 target、不同 OS）用收合 + tab：

    ````markdown
    ??? example "範例 .s"

        === "x86-64 Linux"

            ```asm
            add:
            	leaq	(%rdi,%rsi), %rax
            	retq
            ```
    ````

- 程式碼範例要短，只留重點（例如 `.s` 只留 3 行），不要附比較表或解說註解。
- 範例輸出要真的跑出來，不要憑記憶寫。例如 `.s` 用 `clang --target=<triple> -O2 -S -o - foo.c` 產生，TLS 用 `openssl s_client` / `openssl verify` 對真實網站跑。節錄的輸出要標 `# 節錄`。
- `example` 類收合區塊在 `extra.css` 裡改成素色（沒有紫色外框和底色），不要拿掉這段 CSS。

### 圖

兩種畫法，依圖的複雜度選：

| 用哪個 | 什麼時候 |
|---|---|
| Mermaid | 流程圖、箭頭關係，幾個方塊就講得完（例如 trust chain、數位簽章） |
| HTML/SVG → PNG | 需要精細排版的大圖（例如 compilation pipeline） |

圖上的字都照「用字」規則：專有名詞英文，句子中文。

**Mermaid**

- 直接寫在 Markdown 的 ` ```mermaid ` code block，`mkdocs.yml` 已經設好 custom fence，深色模式自動跟著換色。
- **字要少**：方塊裡只寫一件事（名稱或動作，例如「驗 Server cert 的 signature」），箭頭上寫傳過去的東西（例如「Root CA public key」）。不要在方塊裡塞三行說明，細節寫在圖下面的文字。
- 要換行用 `<br/>`，含括號或特殊字元的 label 用雙引號包起來。
- 4 個以上方塊的橫向圖字會變小；太寬就改 `flowchart TB`。
- 放在收合區塊裡也能正常 render，但要打開截圖確認。

**HTML/SVG → PNG**

- 原始檔是 `images/<name>.src.html`（HTML 裡一個 `<svg>`）。**只改淺色版**，然後跑 `tools/diagram.sh <path>`，深色版會自動產生。
- Markdown 裡兩張都要放：

    ```markdown
    ![說明](images/<name>.png#only-light)
    ![說明](images/<name>-dark.png#only-dark)
    ```

- 原始檔用了新顏色時，`make-dark.py` 會列出沒有對應的顏色，要補進 `COLORS`。

### 其他格式坑

- 有序清單（`1.`）後面緊接 bullet（`-`）時，Python-Markdown 會把兩個併成同一個清單。中間插一行 `<!-- -->` 隔開。
- Code block 裡的 TAB 會被轉成空格。Makefile 範例從網頁複製出來不能直接跑，目前沒處理。

## 4. 改完要檢查

1. `.venv/bin/mkdocs build -q -d /tmp/notes-site` 沒有 error。
2. 用 Playwright 截圖實際看一次（收合區塊、tab、深色模式），不要只看 HTML。`curl` 只能確認 200。
3. 新頁面有加進 `mkdocs.yml` 的 `nav` 和 `docs/index.md`。
4. 改了 `mkdocs.yml` 就重啟 `notes.service`。
