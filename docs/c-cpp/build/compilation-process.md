# Compilation 流程

??? info "Dictionary"

    | English | 中文 |
    |---|---|
    | source code | 原始碼 |
    | text file | 文字檔 |
    | preprocess / preprocessor | 前處理 / 前處理器 |
    | compile / compiler | 編譯 / 編譯器 |
    | assemble / assembler | 組譯 / 組譯器 |
    | link / linker | 連結 / 連結器 |
    | archive | 打包 |
    | assembly | 組合語言（組語） |
    | machine code | 機器碼 |
    | object file（`.o`） | 目的檔 |
    | executable | 執行檔 |
    | header | 標頭檔 |
    | macro | 巨集 |
    | declaration | 宣告 |
    | definition | 定義 |
    | function | 函式 |
    | argument | 參數 |
    | type | 型別 |
    | syntax | 語法 |
    | optimization | 最佳化 |
    | front end / middle end / back end | 前端 / 中端 / 後端 |
    | instruction set | 指令集 |
    | register | 暫存器 |
    | file format | 檔案格式 |
    | ABI（Application Binary Interface） | 應用程式二進位介面 |
    | section | 區段 |
    | global variable | 全域變數 |
    | symbol / symbol table | 符號 / 符號表 |
    | relocation | 重定位 |
    | entry point | 程式入口 |
    | library | 函式庫 |
    | static library（`.a`） | 靜態函式庫 |
    | shared library（`.so`） | 動態函式庫 |
    | disassemble | 反組譯 |
    | dependency | 依賴 |

![C++ compilation 流程](images/compile-pipeline.png#only-light)
![C++ compilation 流程](images/compile-pipeline-dark.png#only-dark)

每個 `.cpp` 各自經過 **preprocess → compile → assemble** 變成 object file（`.o`），最後由 **linker** 把所有 `.o` 合成 executable。

## 四個階段

| 階段 | 輸入 → 輸出 | 單獨執行 |
|---|---|---|
| Preprocess | `.cpp` → `.ii` | `g++ -E` |
| Compile | `.ii` → `.s` | `g++ -S` |
| Assemble | `.s` → `.o` | `g++ -c` |
| Link | `.o` → executable | `g++ *.o -o app` |

```text
a.cpp → a.ii → a.s → a.o ─┐
b.cpp → b.ii → b.s → b.o ─┴─► ld ─► app
```

- 每個 `.cpp` 互不相干，可以平行 compile。
- 中間檔預設會刪掉，加 `-save-temps` 可以保留。

## Preprocess

Preprocess 把 `#include` 的 header 塞進去（header 裡 include 的 header 也一起塞），並展開 macro。

- Header 不寫在 g++ 指令上，只要用 `-I` 告訴它去哪找。
- **Declaration 放 `.h`、definition 放 `.cpp`**：declaration 可以重複出現，definition 只能有一份。
- 每個 header 加 `#pragma once`，避免重複 include。

```bash
g++ -Iinclude src/main.cpp src/math.cpp -o app
```

## Compile

- Front end（syntax、type）和 middle end（optimization）與 CPU 無關。
- Back end 依 **target** 產生對應的 assembly。target 包含 3 樣東西，各自決定不同的事：
    - **CPU**：決定 **instruction set** 和**有哪些 register**。

        ??? example "Example"
            x86-64 用 `mov`、`rax`；ARM64 用 `ldr`、`x0`，完全不同。

    - **OS**：決定 `.o` 的 **file format** 和 system call 的方式。

        ??? example "Example"
            Linux 用 ELF，Windows 用 COFF。

    - **ABI**（Application Binary Interface）：決定 **function argument 放在哪些 register**、type 多大。

        ??? example "Example"
            - 第 1 個整數 argument：Linux x86-64 放 `rdi`，Windows x64 放 `rcx`。
            - `long`：Linux 是 8 bytes，Windows 是 4 bytes。

- CPU、OS、ABI **任一個不一樣，`.o` 就不能混用**。

??? example "範例 .s"

    ```c
    long add(long a, long b) { return a + b; }
    ```

    === "x86-64 Linux"

        ```asm
        add:
        	leaq	(%rdi,%rsi), %rax
        	retq
        ```

    === "x86-64 Windows"

        ```asm
        add:
        	leal	(%rcx,%rdx), %eax
        	retq
        ```

    === "ARM64 Linux"

        ```asm
        add:
        	add	x0, x1, x0
        	ret
        ```

## Assemble

Assembler（`as`）把 assembly 一行一行翻成 machine code，存成 object file（`.o`）。

`.o` 裡有三樣東西：

- **Machine code**：分在 `.text`（程式）、`.data`（global variable）等 section。
- **Symbol table**：這個檔案提供了哪些 function，又需要哪些 function。
- **Relocation**：位址還不知道的地方先填 0，記下「之後要補什麼」。

```text
$ objdump -dr main.o
call 00 00 00 00
     R_X86_64_PLT32  _Z3addii-0x4    ← add 在別的檔案，等 linker 補
```

## Link

Linker 把所有 `.o` 合併，再把「需要的 symbol」和「提供的 symbol」配對，填上真正的位址。

- 找不到 definition：`undefined reference`
- Definition 重複：`multiple definition`
- 程式真正的 entry point 是 g++ 自動加入的 `_start`，它再呼叫 `main`。

## Library

| | static library（`.a`） | shared library（`.so`） |
|---|---|---|
| 怎麼做 | `ar rcs libfoo.a *.o` | `g++ -shared -fPIC` |
| link 時 | 程式碼複製進 executable | 只記下「需要這個 `.so`」 |
| 執行時 | 不需要 | 由 `ld.so` 載入 |

使用方式相同：

```bash
g++ main.cpp -Ithirdparty/include -Lthirdparty/lib -lfoo -o app
```

- `-l` 要放在 `.cpp` / `.o` **後面**。
- `.so` 執行時找不到：設定 `LD_LIBRARY_PATH`，或 link 時加上 `-Wl,-rpath,'$ORIGIN'`。
- Windows 對應：`.a` → `.lib`，`.so` → `.dll`（另外搭配一個 import `.lib`）。

## 速查

| 想看什麼 | 指令 |
|---|---|
| symbol | `nm a.o` |
| disassemble + relocation | `objdump -dr a.o` |
| `.a` 裡有哪些 `.o` | `ar t libfoo.a` |
| executable 依賴哪些 `.so` | `ldd ./app` |
| g++ 實際做了什麼 | `g++ -v ...` |
