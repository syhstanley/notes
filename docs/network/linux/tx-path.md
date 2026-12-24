# Linux TX Path

!!! abstract "TL;DR"

    App `send()` 時 kernel 把資料 copy 進 skb，過 protocol stack 和 qdisc 加 header、排隊，driver 把 skb 的資料掛進 TX ring，NIC 用 DMA 讀出來送上線，最後 NIC 發 interrupt 通知 kernel 釋放。

    - **App**：`send()` 進 kernel，資料 copy 進 skb（整條路徑唯一的一次 copy）。
    - **Protocol stack**：切 segment、加 TCP、IP、Eth header。
    - **Qdisc**：送出前排隊。
    - **Driver**：填 TX descriptor，敲 doorbell。
    - **NIC**：DMA 讀 descriptor 和 bytes，送上線。
    - **Hard IRQ / Softirq**：NIC 送完發 interrupt，softirq 清 TX ring、釋放 skb。

??? info "Dictionary"

    | English | 中文 |
    |---|---|
    | NIC（Network Interface Card） | 網卡 |
    | DMA（Direct Memory Access） | NIC 不經 CPU 直接讀寫 RAM |
    | TX ring（descriptor） | 發送用的環狀 descriptor 陣列，只記 TX buffer 的位址和長度 |
    | TX buffer | 放要送的封包 bytes 的記憶體（skb 的資料） |
    | descriptor | 一格 TX ring 的內容：TX buffer 位址、len、DD |
    | doorbell | driver 寫進 NIC register，通知「有新 descriptor」 |
    | skb（`sk_buff`） | kernel 描述一個封包的結構 |
    | `sk_write_queue` | socket 的發送 queue，放還沒被 ACK 的資料 |
    | MSS（Maximum Segment Size） | 一個 TCP segment 最大的 payload |
    | qdisc（queueing discipline） | 送出前的排隊和排程層 |
    | TSO（TCP Segmentation Offload） | 大 skb 交給 NIC 切成 MSS 大小 |
    | GSO（Generic Segmentation Offload） | NIC 不支援 TSO 時，進 driver 前用軟體切 |
    | hard IRQ / top half | interrupt handler，要極短 |
    | softirq / bottom half | 延後處理的主要工作 |
    | NAPI（New API） | interrupt 加 polling 的收發包機制 |
    | `NAPI_STATE_SCHED` | NAPI 的旗標 bit，設著代表已排程或正在 poll（等於鎖） |
    | syscall | app 呼叫 kernel 的入口，例如 `send()` |
    | `copy_from_user()` | kernel 把 user space 的資料複製進來的函式 |

## Overview

誰在做什麼，資料就變成什麼。方塊是資料的樣子，箭頭是誰做了什麼動作。

```mermaid
flowchart TB
    U["User buffer"]
    S["skb<br/>（payload）"]
    F["skb<br/>（Eth|IP|TCP|payload）"]
    subgraph Mem["Host memory"]
        direction LR
        B["Bytes<br/>（TX buffer）"]
        D["Descriptor<br/>（TX ring）"]
    end
    subgraph NICBox["NIC"]
        W["Frame<br/>（線上的 bits）"]
    end
    U -->|"① App：send() copy 進 kernel"| S
    S -->|"② 過 protocol stack、qdisc：加 header、排隊"| F
    F -->|"③ Driver：填 descriptor、敲 doorbell"| Mem
    W -.->|"⑤ NIC：發 interrupt<br/>Hard IRQ：鎖 NAPI<br/>Softirq：清 TX ring、解鎖"| Mem
    Mem -->|"④ NIC：DMA 讀出<br/>送上線"| W
```

| 階段 | 誰 | 資料形式 |
|---|---|---|
| ① | App | user buffer → skb 的 payload |
| ② | Protocol stack、qdisc | payload → 完整 frame 的 skb |
| ③ | Driver | skb 的資料 → TX buffer + TX ring 的 descriptor |
| ④ | NIC | TX buffer 的 bytes → frame |
| ⑤ | NIC、Hard IRQ、Softirq | 釋放 skb 和 DMA mapping |

## User Space

`send()` 進 kernel，在 app 的 process context 裡把資料 copy 進 skb。

```text
n = send(fd, buf, len, 0)        ← app 傳進自己的 buffer 位址和大小
 └─ syscall（進 kernel）
     └─ tcp_sendmsg()            ← copy_from_user(skb, buf)，放進 sk_write_queue
         └─ 回傳 n（收下幾 bytes）
```

- `send()` 回來只代表資料進了 send buffer，不代表已經送出或對方收到。
- Send buffer 滿了（`SO_SNDBUF`），process 睡著，等 ACK 騰出空間。

## Protocol Stack

TCP 把資料切成 segment，逐層加 header：TCP → IP → Eth。

- TCP 保留原本的 skb 在 `sk_write_queue` 等 ACK（重傳用），送出去的是 clone。
- 大 skb 先走完 stack，最後才切成 MSS 大小：NIC 支援 TSO 就交給 NIC 切，不支援就在進 driver 前用 GSO 軟體切。

## Qdisc

Driver 前面的排隊層，決定 skb 什麼時候被送出去（預設 `fq_codel` 之類）。

- Queue 滿了或 driver 忙，skb 就留在 qdisc 裡排隊。

## TX Ring（descriptor）

TX ring 是 descriptor 組成的環狀陣列，只放指向 TX buffer 的 ptr 和長度；封包 bytes 在另一塊 TX buffer。方向跟 RX 相反：driver 填，NIC 讀。

```mermaid
flowchart LR
    subgraph Ring["TX ring（descriptor）"]
        D0["D0：ptr、len"]
        D1["D1：ptr、len"]
    end
    subgraph Buf["TX buffer（packet bytes）"]
        B0["Packet bytes"]
        B1["Packet bytes"]
    end
    D0 --> B0
    D1 --> B1
    Drv["Driver"] -->|"填 ptr、len，敲 doorbell"| Ring
    NIC -->|"DMA 讀 descriptor"| Ring
    NIC -->|"DMA 讀 bytes"| Buf
    NIC -->|"DMA 回寫 DD（送完了）"| Ring
```

- **Driver**：把 skb 的資料 DMA map，填進 descriptor，寫 doorbell。
- **NIC**：全部用 DMA，讀 descriptor、讀 bytes、回寫 `DD`（Descriptor Done，這格送完了）。
- **Ring 滿了**（沒有空 descriptor）：driver 停掉這個 TX queue，skb 留在 qdisc，等 ⑤ 清出空位再喚醒。

## TX Completion

NIC 送完回寫 `DD` 並發 interrupt，之後跟 RX 一樣：hard IRQ 鎖 NAPI，softirq 解鎖。

- Softirq 的 `poll()` 清 TX ring：unmap DMA、釋放 skb、喚醒被停掉的 TX queue。
- 釋放的是 clone；原本的 skb 要等 ACK 回來才從 `sk_write_queue` 釋放。
