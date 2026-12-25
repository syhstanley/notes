# eBPF

!!! abstract "TL;DR"

    eBPF 讓你把自己寫的小程式掛到 kernel 的 hook 上跑，不用改 kernel 或寫 module。網路上用來在封包路徑上丟包、改包、redirect。

    - **XDP**：driver 收到封包、skb 還沒建之前，最早、最快。
    - **tc**：skb 建好後，進出 protocol stack 的邊界，收和送都有。
    - **cgroup_skb**：靠近 socket，按 cgroup 過濾。
    - **Verifier**：載入時檢查程式安全，過了才能跑。
    - **Map**：program 和 user space 共享資料的地方。

??? info "Dictionary"

    | English | 中文 |
    |---|---|
    | eBPF（extended Berkeley Packet Filter） | 在 kernel 裡跑使用者程式的機制 |
    | hook | kernel 裡可以掛 program 的固定位置 |
    | XDP（eXpress Data Path） | driver 裡最早的封包 hook |
    | tc（traffic control） | qdisc 那一層，可以掛 ingress / egress program |
    | cgroup（control group） | process 的分組 |
    | netfilter | iptables 用的封包過濾框架 |
    | verifier | 載入時檢查 program 安全性的元件 |
    | JIT（Just-In-Time） | 把 bytecode 編成 native machine code |
    | bytecode | eBPF 的虛擬指令 |
    | map | kernel 裡的 key-value 儲存 |
    | AF_XDP | 讓 XDP 把封包直接交給 user space 的 socket |
    | skb（`sk_buff`） | kernel 描述一個封包的結構 |
    | qdisc（queueing discipline） | 送出前的排隊和排程層 |
    | socket | App 收發資料的 kernel 物件 |
    | L2 / L3 / L4 | Ethernet / IP / TCP、UDP 層 |
    | NIC（Network Interface Card） | 網卡 |
    | DMA（Direct Memory Access） | NIC 不經 CPU 直接讀寫 RAM |
    | RX ring / TX ring | 收 / 送用的環狀 descriptor 陣列 |
    | RX buffer / TX buffer | 放封包 bytes 的記憶體 |
    | hard IRQ | interrupt handler，要極短 |
    | softirq | 延後處理的主要工作 |
    | NAPI（New API） | interrupt 加 polling 的收發包機制 |
    | doorbell | driver 寫進 NIC register，通知「有新 descriptor」 |
    | `sk_receive_queue` | socket 的接收 queue |

## Overview

沿用 [RX Path](fundamental.md) 和 [TX Path](tx-path.md) 的圖，圓角方塊是 eBPF 的 hook。Netfilter 那格的細節在 [iptables](iptables.md)。

**進來（RX Path）**

```mermaid
flowchart TB
    W["Frame<br/>（線上的 bits）"]
    subgraph Mem["Host memory"]
        direction LR
        B["Bytes<br/>（RX buffer）"]
        D["Descriptor<br/>（RX ring）"]
    end
    X(["XDP"])
    DROP["丟掉"]
    RED["送回 NIC、轉其他 NIC、<br/>AF_XDP socket"]
    S["skb"]
    subgraph Stack["③ 過 protocol stack"]
        TC(["tc ingress"])
        L3["L3：parse IP header"]
        NF["netfilter"]
        L4["L4：parse TCP / UDP、找 socket"]
        CG(["cgroup_skb ingress"])
    end
    P["Payload<br/>（sk_receive_queue）"]
    U["User buffer"]
    W -->|"① NIC：DMA 寫入 memory"| Mem
    Mem -->|"② Hard IRQ：鎖 NAPI<br/>Softirq：poll()"| X
    X -->|"XDP_DROP"| DROP
    X -->|"XDP_TX、XDP_REDIRECT"| RED
    X -->|"XDP_PASS：包 skb、parse L2"| S
    S --> Stack
    TC --> L3 --> NF --> L4 --> CG
    CG --> P
    P -->|"④ App：recv() copy"| U
```

**出去（TX Path）**

```mermaid
flowchart TB
    U["User buffer"]
    S["skb<br/>（payload）"]
    subgraph Stack["② 過 protocol stack、qdisc"]
        L4["L4：加 TCP / UDP header"]
        L3["L3：加 IP header"]
        NF["netfilter"]
        CG(["cgroup_skb egress"])
        L2["L2：加 Eth header"]
        TC(["tc egress"])
        Q["Qdisc：排隊"]
    end
    subgraph Mem["Host memory"]
        direction LR
        B["Bytes<br/>（TX buffer）"]
        D["Descriptor<br/>（TX ring）"]
    end
    subgraph NICBox["NIC"]
        W["Frame<br/>（線上的 bits）"]
    end
    U -->|"① App：send() copy 進 kernel"| S
    S --> Stack
    L4 --> L3 --> NF --> CG --> L2 --> TC --> Q
    Q -->|"③ Driver：填 descriptor、敲 doorbell"| Mem
    W -.->|"⑤ NIC：發 interrupt<br/>Hard IRQ：鎖 NAPI<br/>Softirq：清 TX ring、解鎖"| Mem
    Mem -->|"④ NIC：DMA 讀出<br/>送上線"| W
```

- XDP 跑的時候還沒有 skb，看到的是 RX buffer 裡的 raw bytes，Eth、IP、TCP 都要自己用 offset parse。
- Driver 不支援 XDP 時退到 generic XDP，skb 建好才跑，比較慢。
- 送出方向沒有 XDP，要掛在 tc egress。

## Hook

掛的位置決定 program 看得到什麼、能做什麼。

| Hook | 看到什麼 | 常見用途 |
|---|---|---|
| XDP | raw bytes | 擋 DDoS、load balancer |
| tc | skb | 改封包、redirect、container networking |
| cgroup_skb | skb（L3 開始） | 按 cgroup 過濾、統計流量 |
| kprobe / tracepoint | 函式參數、事件欄位 | 觀測，不在封包路徑上 |

## Action

XDP 和 tc 的 program 用 return value 決定封包下一步。

| 動作 | XDP | tc |
|---|---|---|
| 繼續往下走 | `XDP_PASS` | `TC_ACT_OK` |
| 丟掉 | `XDP_DROP` | `TC_ACT_SHOT` |
| 從原 NIC 送回 | `XDP_TX` | |
| 轉到別的地方 | `XDP_REDIRECT` | `TC_ACT_REDIRECT` |

## Load

Program 要通過 verifier 才能掛上 hook。

```mermaid
flowchart TB
    C["C code"] -->|"clang 編譯"| BC["eBPF bytecode"]
    BC -->|"bpf() syscall"| V{"Verifier"}
    V -->|"不安全"| R["拒絕載入"]
    V -->|"通過"| J["JIT：machine code"]
    J -->|"attach"| H(["Hook"])
```

- **Verifier**：確認記憶體存取都有邊界檢查、程式一定會結束，避免弄掛 kernel。

## Map

Program 每次執行都是獨立的，要留下的狀態放在 map。

- Program 和 user space 都能讀寫，例如 user space 更新黑名單，不用重新載入 program。
- 常見類型：hash、array、ring buffer（把事件送到 user space）。
