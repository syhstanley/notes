# Linux RX Path

!!! abstract "TL;DR"

    封包進 NIC 後，NIC 用 DMA 把 bytes 寫進 RAM，hard IRQ 只負責叫醒 softirq，softirq 才把 bytes 包成 skb、交給 protocol stack，最後掛進 socket queue 等 app 來拿。

    - **NIC**：DMA 寫 bytes 進 RX buffer，回寫 descriptor，發 interrupt。
    - **Hard IRQ**：鎖住 NAPI、排程 softirq，馬上返回，不碰資料。
    - **Softirq**：poll RX ring、包 skb、GRO（Generic Receive Offload）合併、往 stack 送，poll 完解鎖 NAPI。
    - **Protocol stack**：一層層剝 header，找到 socket。
    - **Socket**：payload 掛進 `sk_receive_queue`，喚醒 app。
    - **資料只在最後一步 `recv()` 被 copy 一次**，前面都是同一塊 RX buffer。

??? info "Dictionary"

    | English | 中文 |
    |---|---|
    | NIC（Network Interface Card） | 網卡 |
    | DMA（Direct Memory Access） | NIC 不經 CPU 直接讀寫 RAM |
    | RX ring（descriptor） | 接收用的環狀 descriptor 陣列，只記 RX buffer 的位址和狀態 |
    | RX buffer | 放封包 bytes 的記憶體，descriptor 指向它 |
    | descriptor | 一格 RX ring 的內容：RX buffer 位址、len、DD、hash |
    | hard IRQ / top half | interrupt handler，要極短 |
    | softirq / bottom half | 延後處理的主要工作 |
    | NAPI（New API） | interrupt 加 polling 的收包機制 |
    | `NAPI_STATE_SCHED` | NAPI 的旗標 bit，設著代表已排程或正在 poll（等於鎖） |
    | budget | 一輪 poll 最多處理的封包數 / 時間 |
    | skb（`sk_buff`） | kernel 描述一個封包的結構 |
    | GRO（Generic Receive Offload） | 把同一 flow 的小封包合併成大 skb |
    | `sk_receive_queue` | socket 的接收 queue |
    | syscall | app 呼叫 kernel 的入口，例如 `recv()` |
    | `copy_to_user()` | kernel 把資料複製到 user space 的函式 |

## Overview

誰在做什麼，資料就變成什麼。方塊是資料的樣子，箭頭是誰做了什麼動作。

```mermaid
flowchart TB
    W["Frame<br/>（線上的 bits）"]
    subgraph Mem["Host memory"]
        direction LR
        B["Bytes<br/>（RX buffer）"]
        D["Descriptor<br/>（RX ring）"]
    end
    S["skb"]
    P["Payload<br/>（sk_receive_queue）"]
    U["User buffer"]
    W -->|"① NIC：DMA 寫入 memory"| Mem
    Mem -->|"② Hard IRQ：鎖 NAPI<br/>Softirq：包 skb、解鎖"| S
    S -->|"③ 過 protocol stack：剝 header、找 socket"| P
    P -->|"④ App：recv() copy"| U
```

| 階段 | 誰 | 資料形式 |
|---|---|---|
| ① | NIC | frame → RX buffer 的 bytes + RX ring 的 descriptor |
| ② | Hard IRQ | 不碰資料，鎖 NAPI、排程 softirq |
| ② | Softirq | bytes → skb，poll 完解鎖 NAPI |
| ③ | Protocol stack | skb → payload |
| ③ | Socket | payload 在 `sk_receive_queue` |
| ④ | App | payload → user buffer |

## RX Ring（descriptor）

RX ring 是 descriptor 組成的環狀陣列，只放指向 RX buffer 的 ptr 和狀態；封包 bytes 在另一塊 RX buffer。

```mermaid
flowchart LR
    subgraph Ring["RX ring（descriptor）"]
        D0["D0：ptr、len、DD=1"]
        D1["D1：ptr、DD=0"]
    end
    subgraph Buf["RX buffer（packet bytes）"]
        B0["Packet bytes"]
        B1["空 RX buffer"]
    end
    D0 --> B0
    D1 --> B1
    NIC -->|"DMA 寫 bytes"| Buf
    NIC -->|"DMA 讀 descriptor、回寫 len、DD"| Ring
    Drv["Driver"] -->|"填 ptr、refill"| Ring
```

- **Driver**：配好 RX buffer、把位址填進 descriptor；收完後 refill。
- **NIC**：全部用 DMA，讀 descriptor、寫 bytes、回寫 `len` 和 `DD`（Descriptor Done，這格有封包了）。
- **Ring 滿了**（沒有空 descriptor）：NIC 直接丟封包。

## NAPI

為什麼需要：流量大時每包一個 hard IRQ，CPU 會全花在 interrupt 上，所以改成第一包用 interrupt 通知，之後 polling 一次吃一批。

```mermaid
flowchart LR
    I["IRQ 模式<br/>IRQ 開著"] -->|"封包來了<br/>hard IRQ：關 IRQ、設 SCHED（鎖）"| P["Polling 模式<br/>IRQ 關掉"]
    P -->|"RX ring 清空<br/>softirq：清 SCHED、開 IRQ（解鎖）"| I
    P -->|"budget 用完<br/>下一輪繼續"| P
```

## Hard IRQ

NIC 發 interrupt 後 CPU 跑的 handler，只做最少的事就返回。

- 關這個 queue 的 IRQ，設 `NAPI_STATE_SCHED`（鎖住 NAPI，不會重複排程）。
- `napi_schedule()` 排程 NAPI，raise `NET_RX` softirq。

## Softirq

`net_rx_action` 呼叫 driver 的 `poll()`，一次吃一批，受 `netdev_budget` 限制。

- `poll()` 讀 `DD=1` 的 descriptor，用 RX buffer 包成 skb（不 copy），GRO 合併後往 protocol stack 送，並 refill RX buffer。
- 收完呼叫 `napi_complete_done()` 解鎖（清 `SCHED`、開 IRQ）；budget 用完則不解鎖，下一輪繼續。

## Protocol Stack

逐層剝 header：Eth → IP → TCP，決定轉發還是交給本機，最後用 4-tuple 找到 socket。

## Socket

payload 掛進 `sk_receive_queue`，`sk_data_ready()` 喚醒等待的 app。

## User Space

資料到 user space 是 app 自己的 process 在 syscall 裡 copy 的。

```text
n = recv(fd, buf, len, 0)        ← app 傳進自己的 user buffer 位址和大小
 └─ syscall（進 kernel）
     └─ tcp_recvmsg()            ← 從 sk_receive_queue 取 skb
         └─ copy_to_user(buf, payload)   → 回傳 n（copy 了幾 bytes）
```

- 只有 app 的 process 能安全寫它自己的 user buffer，所以由它自己做。
- Queue 是空的，process 就睡著，等 `sk_data_ready()` 喚醒（用 epoll 的話，喚醒的是 epoll，copy 仍在 `recv()` 裡）。

## Packet Drop

- **RX ring 滿**：NIC 丟，看 `ethtool -S` 的 `rx_missed`、`rx_fifo`。
- **Socket buffer 滿**：`SO_RCVBUF` 滿了丟，看 `nstat` 的 `UdpRcvbufErrors`。
