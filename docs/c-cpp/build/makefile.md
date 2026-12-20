# Makefile

!!! abstract "TL;DR"

    Make 照 Makefile 裡的 rule 建出檔案，只重建有變動的部分。

??? info "Dictionary"

    | English | 中文 |
    |---|---|
    | build system | 建置系統 |
    | rule | 規則 |
    | target | 目標（要產生的檔案或動作） |
    | prerequisite | 前置條件（target 依賴的檔案） |
    | recipe | 產生 target 的指令 |
    | default goal | 預設目標 |
    | dependency | 依賴關係 |
    | timestamp | 修改時間（mtime） |
    | variable | 變數 |
    | automatic variable | 自動變數 |
    | pattern rule | 樣式規則 |
    | implicit rule | 內建規則 |
    | function | 函式 |
    | phony target | 假目標（不是檔案的 target） |
    | header dependency | header 依賴 |
    | order-only prerequisite | 只管順序的前置條件 |
    | conditional | 條件判斷 |
    | shell | 命令列直譯器 |
    | escape | 跳脫 |
    | parallel build | 平行建置 |
    | dry run | 只印不跑 |
    | object file | 目的檔 |

??? abstract "Summary"

    - **核心**：Make 把 target 當檔名，檔案不存在或 prerequisite 比它新才跑 recipe。
    - **Rule**：`target: prerequisite`，下一行 **TAB** + recipe；第一個 target 是 `make` 預設建的。
    - **Variable**：一般用 `:=`；`make VAR=value` 可以蓋掉。
    - **Automatic variable**：`$@` target、`$<` 第一個 prerequisite、`$^` 全部 prerequisite。
    - **Pattern rule**：`%.o: %.cpp`，一條 rule 套所有檔案。
    - **.PHONY**：`clean`、`all` 這種不是檔案的 target 要宣告，不然同名檔案存在就不跑。
    - **Header**：加 `-MMD -MP` 和 `-include $(DEPS)`，改 header 才會重編。
    - **Recipe**：每行是獨立的 shell；shell 變數寫 `$$`。
    - 要寫新的 Makefile，直接抄 [Template](#template)。

!!! note ""

    看完一週後可能就忘了，忘了再回來看。

## Make vs Script

Script 每次照順序全部跑一遍；Make 只跑需要的部分。

| | Script | Make |
|---|---|---|
| 改一個 `.cpp` | 全部重編 | 只重編那個 `.o`，再 link |
| 改一個 header | 全部重編 | 只重編 include 它的 `.o` |
| 執行順序 | 自己排 | 依 dependency 自動排 |
| 平行編譯 | 自己寫 `&`、`wait` | `make -j8` |
| 多種動作 | 多支 script，或自己 parse 參數 | 一個 Makefile 多個 target（`make clean`、`make test`） |

- 判斷方式：target 不存在，或任一 prerequisite 的 **timestamp** 比 target 新，就跑 recipe。
- 檔案少、一下就編完時，script 就夠了；檔案一多，每次全部重編的時間會很明顯。
- CMake 不是取代 Make：CMake 產生 Makefile（或 Ninja 的 build file），實際編譯還是 Make 跑。

??? example "Example"

    三個 `.cpp`，改了 `add.cpp`：

    === "build.sh"

        ```sh
        g++ -c main.cpp -o main.o
        g++ -c add.cpp -o add.o
        g++ -c mul.cpp -o mul.o
        g++ main.o add.o mul.o -o app
        ```

        每次都跑這 4 行。

    === "make"

        ```text
        $ touch add.cpp
        $ make
        g++ -c add.cpp -o add.o
        g++ main.o add.o mul.o -o app
        ```

        只重編 `add.o`，再 link。

## Rule

Rule 說明 target 怎麼從 prerequisite 做出來。

```text
target: prerequisite1 prerequisite2
<TAB>recipe
```

- Recipe 開頭必須是 **TAB**，用空格會報 `missing separator`。
- 第一個 rule 的 target 是 **default goal**，只打 `make` 就是建它。
- Make 從 default goal 往回追 prerequisite，只跑需要的 recipe。

??? example "Example"

    ```make
    app: main.o add.o mul.o
    	g++ main.o add.o mul.o -o app

    main.o: main.cpp add.h mul.h
    	g++ -c main.cpp -o main.o

    add.o: add.cpp add.h
    	g++ -c add.cpp -o add.o

    mul.o: mul.cpp mul.h
    	g++ -c mul.cpp -o mul.o
    ```

    ```text
    $ make
    g++ -c main.cpp -o main.o
    g++ -c add.cpp -o add.o
    g++ -c mul.cpp -o mul.o
    g++ main.o add.o mul.o -o app

    $ make
    make: 'app' is up to date.

    $ touch add.h
    $ make
    g++ -c main.cpp -o main.o
    g++ -c add.cpp -o add.o
    g++ main.o add.o mul.o -o app
    ```

## Variable

`NAME = value` 定義，`$(NAME)` 取值。

- `=`：用到時才展開，可以引用後面才定義的變數。
- `:=`：定義當下就展開，比較好預測，一般用這個。
- `?=`：還沒定義才設。
- `+=`：接在原本的值後面。
- Command line 給的值會蓋掉 Makefile 裡的：`make CXXFLAGS=-O0`。
- `CXX`、`CC` 有內建預設值（`g++`、`cc`），所以 `CXX ?= clang++` 不會生效，要用 `:=` 或 command line 指定。

??? example "Example"

    ```make
    A  = $(B)
    C := $(B)
    B  = hello

    CXX ?= clang++
    CXXFLAGS := -Wall
    CXXFLAGS += -O2

    all:
    	@echo "A=$(A) C=$(C)"
    	@echo "CXX=$(CXX)"
    	@echo "CXXFLAGS=$(CXXFLAGS)"
    ```

    ```text
    $ make
    A=hello C=
    CXX=g++
    CXXFLAGS=-Wall -O2

    $ make CXXFLAGS=-O0
    A=hello C=
    CXX=g++
    CXXFLAGS=-O0
    ```

## Automatic Variable

Recipe 裡代表目前這條 rule 的 target 和 prerequisite。

- `$@`：target。
- `$<`：第一個 prerequisite。
- `$^`：所有 prerequisite（去掉重複）。
- `$?`：比 target 新的 prerequisite。

??? example "Example"

    ```make
    app: main.o add.o mul.o
    	@echo "@ = $@"
    	@echo "< = $<"
    	@echo "^ = $^"
    ```

    ```text
    $ make
    @ = app
    < = main.o
    ^ = main.o add.o mul.o
    ```

## Pattern Rule

用 `%` 讓一條 rule 套用到所有同樣形式的檔案。

- `%.o: %.cpp`：任何 `X.o` 都從 `X.cpp` 做出來，兩邊的 `%` 是同一段字。
- 檔名不固定，所以 recipe 要用 automatic variable。

??? example "Example"

    ```make
    CXX      := g++
    CXXFLAGS := -Wall -O2
    OBJS     := main.o add.o mul.o

    app: $(OBJS)
    	$(CXX) $^ -o $@

    %.o: %.cpp
    	$(CXX) $(CXXFLAGS) -c $< -o $@
    ```

    ```text
    $ make
    g++ -Wall -O2 -c main.cpp -o main.o
    g++ -Wall -O2 -c add.cpp -o add.o
    g++ -Wall -O2 -c mul.cpp -o mul.o
    g++ main.o add.o mul.o -o app
    ```

## Implicit Rule

Make 內建常見的 rule，例如 `.cpp` → `.o`，沒寫也會編。

- 內建 rule 用的是 `$(CXX)`、`$(CXXFLAGS)`、`$(CPPFLAGS)`，設好變數就好。
- `make -p` 印出所有內建 rule 和變數。
- 不寫 rule 比較不直觀，通常還是明寫 pattern rule。

??? example "Example"

    ```make
    CXXFLAGS = -Wall -O2

    app: main.o add.o mul.o
    	$(CXX) $^ -o $@
    ```

    ```text
    $ make
    g++ -Wall -O2   -c -o main.o main.cpp
    g++ -Wall -O2   -c -o add.o add.cpp
    g++ -Wall -O2   -c -o mul.o mul.cpp
    g++ main.o add.o mul.o -o app
    ```

## Function

`$(name args)` 處理字串和檔名。

- `$(wildcard src/*.cpp)`：找符合的檔案。
- `$(patsubst src/%.cpp,build/%.o,$(SRCS))`：照 pattern 替換。
- `$(SRCS:.cpp=.o)`：只換結尾的簡寫，也可以帶 `%`。
- `$(shell cmd)`：跑 shell 指令，拿它的輸出。
- `$(info ...)`：印訊息，debug 變數用。

??? example "Example"

    ```make
    SRCS := $(wildcard src/*.cpp)
    $(info SRCS = $(SRCS))
    $(info OBJS = $(patsubst src/%.cpp,build/%.o,$(SRCS)))
    $(info DEPS = $(SRCS:src/%.cpp=build/%.d))
    $(info ARCH = $(shell uname -m))

    all: ;
    ```

    ```text
    $ make
    SRCS = src/add.cpp src/main.cpp src/mul.cpp
    OBJS = build/add.o build/main.o build/mul.o
    DEPS = build/add.d build/main.d build/mul.d
    ARCH = x86_64
    make: 'all' is up to date.
    ```

## .PHONY

宣告不是檔案的 target，例如 `clean`、`all`、`test`。PHONY 不是縮寫，是英文的 phony（假的）。

- Make 把每個 target 都當成檔名：檔案不存在，或任一 prerequisite 比它新，才跑 recipe。
- `clean` 沒有 prerequisite：沒有叫 `clean` 的檔案時，每次都會跑；剛好有這個檔案時，Make 判定它已經是最新的，不跑 recipe。
- 宣告成 `.PHONY` 後，Make 不看檔案，每次都跑。

??? example "Example"

    ```make
    .PHONY: clean
    clean:
    	rm -f *.o app
    ```

    === "沒有 .PHONY"

        ```text
        $ touch clean
        $ make clean
        make: 'clean' is up to date.
        ```

    === "有 .PHONY"

        ```text
        $ touch clean
        $ make clean
        rm -f *.o app
        ```

## Header Dependency

讓 Make 知道 `.o` 依賴哪些 header，改 header 才會重編。

- 只寫 `%.o: %.cpp` 時，改 header 不會重編，因為 Make 不知道 `.cpp` include 了什麼。
- `-MMD`：compile 時順便產生 `.d` 檔，內容是這個 `.o` 依賴的 header（不含 system header）。
- `-MP`：替每個 header 加一條空 rule，header 被刪掉時才不會報錯。
- `-include $(DEPS)`：把 `.d` 讀進來；開頭的 `-` 讓第一次 build（還沒有 `.d`）不報錯。

??? example "Example"

    ```make
    CXXFLAGS := -Wall -O2 -MMD -MP
    DEPS     := $(OBJS:.o=.d)

    # ...rule 省略

    -include $(DEPS)
    ```

    === "main.d"

        ```make
        build/main.o: src/main.cpp include/add.h include/mul.h
        include/add.h:
        include/mul.h:
        ```

    === "沒有 -MMD"

        ```text
        $ touch include/add.h
        $ make
        make: 'build/app' is up to date.
        ```

    === "有 -MMD"

        ```text
        $ touch include/add.h
        $ make
        g++ -Wall -O2 -Iinclude -MMD -MP -c src/add.cpp -o build/add.o
        g++ -Wall -O2 -Iinclude -MMD -MP -c src/main.cpp -o build/main.o
        g++ build/add.o build/main.o build/mul.o -o build/app
        ```

## Order-only Prerequisite

`|` 右邊的 prerequisite 只要存在就好，不比 timestamp。

- 常用在 output 目錄：目錄裡每多一個檔案，目錄的 timestamp 就會更新，當一般 prerequisite 會讓所有 `.o` 一直重編。

??? example "Example"

    ```make
    build/%.o: src/%.cpp | build
    	$(CXX) $(CXXFLAGS) -c $< -o $@

    build:
    	mkdir -p $@
    ```

    === "一般 prerequisite"

        ```text
        $ touch build/newfile
        $ make
        g++ -Wall -O2 -Iinclude -MMD -MP -c src/add.cpp -o build/add.o
        g++ -Wall -O2 -Iinclude -MMD -MP -c src/main.cpp -o build/main.o
        g++ -Wall -O2 -Iinclude -MMD -MP -c src/mul.cpp -o build/mul.o
        g++ build/add.o build/main.o build/mul.o -o build/app
        ```

    === "Order-only"

        ```text
        $ touch build/newfile
        $ make
        make: 'build/app' is up to date.
        ```

## Conditional

依變數選不同設定。

- `ifeq (a,b)` / `else` / `endif`，另外有 `ifneq`、`ifdef`、`ifndef`。
- 搭配 command line 變數切換 build mode：`make DEBUG=1`。
- 這是 Make 讀 Makefile 時判斷的，不是 shell 的 `if`；recipe 裡要判斷要用 shell 語法。

??? example "Example"

    ```make
    DEBUG ?= 0
    ifeq ($(DEBUG),1)
      CXXFLAGS := -g -O0
    else
      CXXFLAGS := -O2
    endif

    all:
    	@echo $(CXXFLAGS)
    ```

    ```text
    $ make
    -O2

    $ make DEBUG=1
    -g -O0
    ```

## Recipe

Recipe 每一行交給 shell 執行，有幾個和 shell script 不一樣的地方。

- 每一行是**獨立的 shell**，上一行的 `cd` 不會帶到下一行；要寫在同一行：`cd dir && cmd`。
- 一行寫不下用 `\` 接下一行，會在同一個 shell 跑。
- `$` 是 Make 的，shell 變數要 escape 成 `$$`（`$$f`）。
- `@` 開頭：不印指令本身。
- `-` 開頭：指令失敗也繼續。

??? example "Example"

    ```make
    all:
    	cd /tmp
    	pwd
    	cd /tmp && pwd
    	for f in a b; do \
    	  echo $$f; \
    	done
    	@echo "no echo"
    	-false
    	@echo "still running"
    ```

    ```text
    $ make
    cd /tmp
    pwd
    /tmp/mk
    cd /tmp && pwd
    /tmp
    for f in a b; do \
      echo $f; \
    done
    a
    b
    no echo
    false
    make: [Makefile:7: all] Error 1 (ignored)
    still running
    ```

## 常用指令

| 指令 | 作用 |
|---|---|
| `make` | 建 default goal |
| `make <target>` | 建指定 target，例如 `make clean` |
| `make -j8` | 最多 8 個 recipe 同時跑 |
| `make -n` | Dry run：只印指令，不執行 |
| `make -B` | 不管 timestamp，全部重建 |
| `make -s` | 不印指令 |
| `make -C <dir>` | 先切到 `<dir>` 再跑 |
| `make -f <file>` | 指定 Makefile |
| `make VAR=value` | 蓋掉 Makefile 裡的變數 |
| `make -p` | 印出所有 rule 和變數 |

## Template

上面的語法組起來，一般 C++ 專案可以直接用。

??? example "Makefile"

    ```text
    .
    ├── Makefile
    ├── include/
    │   ├── add.h
    │   └── mul.h
    └── src/
        ├── add.cpp
        ├── main.cpp
        └── mul.cpp
    ```

    ```make
    CXX      := g++
    CXXFLAGS := -Wall -O2 -Iinclude -MMD -MP
    BUILD    := build

    SRCS := $(wildcard src/*.cpp)
    OBJS := $(patsubst src/%.cpp,$(BUILD)/%.o,$(SRCS))
    DEPS := $(OBJS:.o=.d)

    $(BUILD)/app: $(OBJS)
    	$(CXX) $^ -o $@

    $(BUILD)/%.o: src/%.cpp | $(BUILD)
    	$(CXX) $(CXXFLAGS) -c $< -o $@

    $(BUILD):
    	mkdir -p $@

    .PHONY: clean
    clean:
    	rm -rf $(BUILD)

    -include $(DEPS)
    ```

    ```text
    $ make -j4
    mkdir -p build
    g++ -Wall -O2 -Iinclude -MMD -MP -c src/add.cpp -o build/add.o
    g++ -Wall -O2 -Iinclude -MMD -MP -c src/main.cpp -o build/main.o
    g++ -Wall -O2 -Iinclude -MMD -MP -c src/mul.cpp -o build/mul.o
    g++ build/add.o build/main.o build/mul.o -o build/app
    ```
