# iptables

!!! abstract "TL;DR"

    iptables 是設定 netfilter 的工具。Netfilter 在 [RX Path](fundamental.md) 和 [TX Path](tx-path.md) 的 protocol stack 裡放了 5 個 hook，封包經過時依序跑規則，決定放行、丟掉或改 IP / port。

    - **PREROUTING**：進 IP layer、routing 前。DNAT 在這。
    - **INPUT**：目的地是本機，進 TCP / UDP 前。
    - **FORWARD**：目的地不是本機，轉發。
    - **OUTPUT**：本機 App 產生的封包。
    - **POSTROUTING**：離開 IP layer、進 qdisc 前。SNAT 在這。
    - **進來**：PREROUTING → routing → INPUT（給本機）或 FORWARD → POSTROUTING（轉發）。
    - **出去**：OUTPUT → POSTROUTING。

??? info "Dictionary"

    | English | 中文 |
    |---|---|
    | iptables | 設定 netfilter 規則的 user space 工具 |
    | netfilter | kernel 裡的封包過濾框架，在 protocol stack 放 hook |
    | hook | protocol stack 上的固定檢查點，封包經過時會跑掛在這的規則 |
    | table | 規則的分類：raw、mangle、nat、filter |
    | DNAT（Destination NAT） | 改目的 IP / port |
    | SNAT（Source NAT） | 改來源 IP / port |
    | MASQUERADE | SNAT 的一種，來源 IP 自動用出口網卡的 IP |
    | conntrack（connection tracking） | kernel 記錄每條連線狀態的表 |
    | routing decision | 依目的 IP 決定封包是給本機還是轉發、走哪張網卡 |
    | `ip_forward` | sysctl 開關，沒開的話 kernel 不轉發封包 |
    | softirq | 延後處理的主要工作 |
    | skb（`sk_buff`） | kernel 描述一個封包的結構 |
    | qdisc（queueing discipline） | 送出前的排隊和排程層 |
    | socket | App 收發資料的 kernel 物件 |
    | L2 / L3 / L4 | Ethernet / IP / TCP、UDP 層 |
    | IHL（Internet Header Length） | IP header 的長度欄位，單位 4 bytes |
    | ARP（Address Resolution Protocol） | 用 IP 查 MAC address |
    | NIC（Network Interface Card） | 網卡 |
    | DMA（Direct Memory Access） | NIC 不經 CPU 直接讀寫 RAM |
    | RX ring / TX ring | 收 / 送用的環狀 descriptor 陣列 |
    | RX buffer / TX buffer | 放封包 bytes 的記憶體 |
    | hard IRQ | interrupt handler，要極短 |
    | NAPI（New API） | interrupt 加 polling 的收發包機制 |
    | doorbell | driver 寫進 NIC register，通知「有新 descriptor」 |
    | `sk_receive_queue` | socket 的接收 queue |

## Overview

把 [RX Path](fundamental.md) 和 [TX Path](tx-path.md) 的 protocol stack 那一步展開，圓角方塊是 iptables 的 hook。其他階段（NIC、driver、qdisc）iptables 看不到。

**進來（RX Path）**

```mermaid
flowchart TB
    W["Frame<br/>（線上的 bits）"]
    subgraph Mem["Host memory"]
        direction LR
        B["Bytes<br/>（RX buffer）"]
        D["Descriptor<br/>（RX ring）"]
    end
    S["skb"]
    subgraph Stack["③ 過 protocol stack"]
        L3["L3：parse IP header"]
        PRE(["PREROUTING"])
        R{"Routing<br/>dst 是本機？"}
        IN(["INPUT"])
        TCP["L4：parse TCP / UDP、找 socket"]
        FW(["FORWARD"])
        POST(["POSTROUTING"])
        L2["L2：換新的 Eth header"]
    end
    P["Payload<br/>（sk_receive_queue）"]
    U["User buffer"]
    TX["Qdisc → TX Path"]
    W -->|"① NIC：DMA 寫入 memory"| Mem
    Mem -->|"② Hard IRQ：鎖 NAPI<br/>Softirq：包 skb、parse L2、解鎖"| S
    S --> Stack
    L3 --> PRE --> R
    R -->|"是"| IN --> TCP
    R -->|"否"| FW --> POST
    TCP --> P
    POST --> L2 --> TX
    P -->|"④ App：recv() copy"| U
```

**出去（TX Path）**

```mermaid
flowchart TB
    U["User buffer"]
    S["skb<br/>（payload）"]
    subgraph Stack["② 過 protocol stack、qdisc"]
        TCP["L4：加 TCP / UDP header"]
        R{"Routing<br/>選出口、src IP"}
        L3["L3：加 IP header"]
        OUT(["OUTPUT"])
        POST(["POSTROUTING"])
        L2["L2：ARP 查 MAC、加 Eth header"]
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
    TCP --> R --> L3 --> OUT --> POST --> L2 --> Q
    Q -->|"③ Driver：填 descriptor、敲 doorbell"| Mem
    W -.->|"⑤ NIC：發 interrupt<br/>Hard IRQ：鎖 NAPI<br/>Softirq：清 TX ring、解鎖"| Mem
    Mem -->|"④ NIC：DMA 讀出<br/>送上線"| W
```

- Hook 都在 L3：進來時 L2 已經處理完，出去時 Eth header 還沒加。
- 這時 L4 還沒 parse，所以 `--dport` 這類規則是跳過 IP header（offset = `ihl × 4`）直接讀 port。

## Hook

5 個 hook 各在固定的位置，同一個封包只會經過其中幾個。

| Hook | 位置 | 常見用途 |
|---|---|---|
| PREROUTING | 進 IP layer、routing 前 | DNAT、port forwarding |
| INPUT | routing 後，目的地是本機 | 本機防火牆 |
| FORWARD | routing 後，目的地不是本機 | 轉發過濾（router、Docker），要 `ip_forward=1` |
| OUTPUT | 本機產生的封包，出 IP layer 前 | 限制本機對外連線 |
| POSTROUTING | 出 IP layer、進 qdisc 前 | SNAT、MASQUERADE |

## Table

同一個 hook 上掛不同 table，依序跑：raw → mangle → nat → filter。每個 hook 只掛有意義的 table。

| Table | 做什麼 | PREROUTING | INPUT | FORWARD | OUTPUT | POSTROUTING |
|---|---|---|---|---|---|---|
| raw | 跳過 conntrack | ✓ | | | ✓ | |
| mangle | 改封包欄位（mark、TTL、TOS） | ✓ | ✓ | ✓ | ✓ | ✓ |
| nat | 改 IP / port | DNAT | | | DNAT | SNAT |
| filter | 放行或丟掉 | | ✓ | ✓ | ✓ | |

## Conntrack

NAT 靠 conntrack 運作，所以 PREROUTING 和 OUTPUT 在最前面就會先建立或查找連線 entry。

- nat 規則只看一條連線的第一個封包，之後的封包直接照 entry 改。
- 回程封包照 entry 自動反向改回來，不用再寫規則。
