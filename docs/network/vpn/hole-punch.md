# Hole Punch

!!! abstract "TL;DR"

    兩邊都在 NAT（把內部 IP:port 換成自己 public IP:port 的 router）後面時，先透過 server 知道對方的 public IP:port，再互相打 UDP，讓兩邊的 NAT 都開出 mapping（「內部 IP:port ↔ 外部 IP:port」的對應紀錄），之後就能直連。

    - **Problem**：兩邊都沒有 public IP，又不動 router，要怎麼連。
    - **Flow**：STUN（問 server「我在外面是哪個 IP:port」的 protocol）問出自己的 public endpoint（外面看到的 IP:port）→ signaling server（幫兩邊交換 endpoint 的 server）交換 → 互打 UDP，第一包被丟沒關係，mapping 已經開了。
    - **NAT type**：關鍵是 mapping。Cone（同一個 port 對所有目的地）好打；symmetric（每個目的地換 port）難打。
    - **Fail**：打不通就 fallback 到 relay（第三台有 public IP 的機器幫忙轉送），能通但比較慢。
    - **Keepalive**：UDP mapping 閒置一陣子就會被清掉，要定期送封包。

??? info "Dictionary"

    | English | 中文 |
    |---|---|
    | NAT（Network Address Translation） | 網路位址轉譯 |
    | CGNAT（Carrier-Grade NAT） | 電信業者的 NAT（你的 router 外面再一層 NAT） |
    | hole punching | 打洞 |
    | port forwarding | 通訊埠轉發 |
    | relay | 中繼（流量經過第三台機器轉送） |
    | STUN（Session Traversal Utilities for NAT） | 問 server 自己 public endpoint 的協定 |
    | TURN（Traversal Using Relays around NAT） | 標準的 relay 協定 |
    | ICE（Interactive Connectivity Establishment） | WebRTC 用來挑連線路徑的流程 |
    | signaling server | 幫兩邊交換資訊的 server |
    | EIM（Endpoint-Independent Mapping） | 不管目的地，都用同一個外部 port |
    | hairpinning | 同一個 NAT 後面的兩台，透過 public endpoint 互連 |
    | keepalive | 定期送封包，讓 mapping 不被清掉 |
    | DERP（Designated Encrypted Relay for Packets） | Tailscale 的 relay protocol |

## Problem

兩邊都沒有 public IP，又不動 router，要怎麼連？

兩種做法：

- **Relay**：兩邊都連到一台有 public IP 的 server，由它轉送。一定通，但繞路、比較慢。
- **Hole punch**（P2P connection，peer-to-peer，兩邊直接連、不經過 server）：讓兩邊的 NAT 都開出 mapping，直接互連。不一定打得通。

```mermaid
flowchart TB
    subgraph P2P["Hole punch（P2P）"]
        direction LR
        A2[A] <-- "直連" --> B2[B]
    end
    subgraph Relay
        direction LR
        A1[A] <--> R[Relay server] <--> B1[B]
    end
```

## Hole Punch Flow

```mermaid
sequenceDiagram
    participant A
    participant NA as NAT A
    participant ST as STUN server
    participant SG as Signaling server
    participant NB as NAT B
    participant B
    A->>ST: Binding Request
    ST-->>A: 你是 203.0.113.1:40001
    B->>ST: Binding Request
    ST-->>B: 你是 198.51.100.2:50002
    A->>SG: 我是 203.0.113.1:40001，要找 B
    B->>SG: 我是 198.51.100.2:50002，要找 A
    SG-->>A: B 是 198.51.100.2:50002
    SG-->>B: A 是 203.0.113.1:40001
    A-xNB: UDP → 198.51.100.2:50002
    Note over NA: 記下 A ↔ 198.51.100.2:50002
    Note over NB: 5-tuple src IP mismatch，丟掉
    B->>A: UDP → 203.0.113.1:40001
    Note over NA: 5-tuple match，放行
    A->>B: 之後兩邊直接互傳
```

1. A、B 各自用**同一個 UDP socket** 送 Binding Request（STUN 的查詢封包）給 STUN server，server 回答它看到的 src IP:port，也就是 NAT 後的 public endpoint。
2. 兩邊透過 signaling server 交換 public endpoint。STUN 和 signaling 可以是同一台，也可以分開。
3. A 先打給 B。NAT A 因此記下「A 在跟 B 講話」；但 NAT B 只有跟 STUN server 的紀錄，5-tuple（protocol、src IP、src port、dst IP、dst port）的 src IP 對不上，這包被丟掉。
4. B 打給 A。NAT B 也記下 mapping，而 NAT A 已經有了，所以放行。
5. 兩邊的 NAT 都有 mapping 了，之後直接互傳，不經過 server。

<!-- end of steps -->

- 誰先打都可以，順序反過來也一樣：先打的那包被對方 NAT 丟掉，後打的那包就會通。
- 實務上兩邊會一直重送，直到收到對方的封包為止。
- 前提是 NAT 對 B 用的外部 port 和對 STUN server 用的**一樣**，不然告訴 B 的 endpoint 就是錯的。這就是下一節的 NAT type。

## NAT Types

NAT 的行為分兩個面向（RFC 4787，NAT 行為的標準文件）：

- **Mapping**：同一個內部 socket 打不同目的地時，外部 port 一不一樣。
    - Endpoint-independent（EIM）：都用同一個 port，STUN 問到的 port 對 B 也有效。
    - Endpoint-dependent：每個目的地換一個 port，STUN 問到的 port 對 B 沒用。
- **Filtering**：外面進來的封包要符合什麼才放行。
    - Endpoint-independent：誰打進來都放行。
    - Address-dependent：只放行我打過的 IP。
    - Address and port-dependent：只放行我打過的 IP:port。

舊的名稱（RFC 3489，舊版 STUN 標準）就是這兩個面向的組合：

| 舊名稱 | Mapping | Filtering |
|---|---|---|
| Full cone | Endpoint-independent | Endpoint-independent |
| Restricted cone | Endpoint-independent | Address-dependent |
| Port-restricted cone | Endpoint-independent | Address and port-dependent |
| Symmetric | Endpoint-dependent | Address and port-dependent |

兩邊組合起來，打不打得通：

| | Full cone | Restricted | Port-restricted | Symmetric |
|---|---|---|---|---|
| **Full cone** | ✅ | ✅ | ✅ | ✅ |
| **Restricted** | ✅ | ✅ | ✅ | ✅ |
| **Port-restricted** | ✅ | ✅ | ✅ | ❌ |
| **Symmetric** | ✅ | ✅ | ❌ | ❌ |

- 家用 router 大多是 cone（通常是 port-restricted）；symmetric 比較常出現在公司防火牆、部分 CGNAT（電信業者的 NAT，你的 router 外面再一層）和行動網路。Tailscale（建在 WireGuard 這個 VPN protocol 上的 VPN 服務）把前者叫 easy NAT，後者叫 hard NAT。

??? example "Restricted with Symmetric and Port-restricted with Symmetric"

    A 是 symmetric，B 是 restricted / port-restricted。A 問 STUN 拿到 `203.0.113.1:40001`，但這個 port 只對 STUN server 有效，signaling server 轉給 B 的就是這個錯的 port。

    === "Restricted with Symmetric"

        1. B 打給 `203.0.113.1:40001`。NAT A 的 40001 只對 STUN server 開，丟掉；但 NAT B 記下「打過 `203.0.113.1`」。
        2. A 打給 B 的 `198.51.100.2:50002`（B 是 EIM，這個 endpoint 是對的），NAT A 開一個新 port `40099`。
        3. NAT B 只檢查 src IP，`203.0.113.1` 打過，放行。B 看到 src 是 `203.0.113.1:40099`，這才知道 A 真正的 port。
        4. B 改回 `40099`，NAT A 的 5-tuple 對得上，打通。

    === "Port-restricted with Symmetric"

        1. B 打給 `203.0.113.1:40001`，一樣被 NAT A 丟掉；NAT B 記下「打過 `203.0.113.1:40001`」。
        2. A 打給 `198.51.100.2:50002`，NAT A 開新 port `40099`。
        3. NAT B 要對 src port：記的是 `40001`，來的是 `40099`，丟掉。
        4. B 一包都收不到，永遠不知道 `40099`，打不通。

    實作上一律回覆「實際收到封包的 src」，不信 signaling server 給的 port。WebRTC（瀏覽器即時影音的標準）的 ICE（挑連線路徑的流程）把這種收到才知道的 endpoint 叫 peer-reflexive candidate。

## When It Fails

- **兩邊都是 symmetric**，或 symmetric 配 port-restricted：照上面的流程打不通。
- **CGNAT**：多一層 NAT 本身不一定有問題，但電信業者的 NAT 常常是 symmetric，而且沒辦法 port forwarding（在 router 設定「打到某個 port 就轉給內部某台」）。
- **防火牆擋 UDP**：有些公司網路只開 TCP 80/443，UDP 怎麼打都沒用。
- **同一個 NAT 後面**：要 NAT 支援 hairpinning（從裡面打 NAT 自己的 public endpoint，再繞回裡面）才能用 public endpoint 互連；不支援的話，要改用 LAN IP 直連。

打不通的時候：

- **Fallback 到 relay**：TURN（標準的 relay protocol）、Tailscale 的 DERP（Tailscale 自己的 relay protocol，見 In VPN）。
- **猜 port**：hard NAT 那邊一次開很多個 port，easy NAT 那邊對 hard NAT 的 IP 隨機亂打一堆 port。靠 birthday paradox（23 個人裡就有一半機率出現同一天生日），撞到其中一個的機率比直覺高很多，Tailscale 就有用這招。
- 實作通常是先走 relay，背景繼續打洞，打通了再切到直連。

## Keepalive

- NAT 的 UDP mapping 閒置一段時間就會被清掉。RFC 4787 要求至少 2 分鐘，但很多 NAT 只留 30 秒左右。
- Mapping 被清掉後，對方再打進來就會被丟掉，等於洞又被補起來了。
- 所以要定期送小封包，讓 mapping 一直有流量，例如 WireGuard 的 `PersistentKeepalive = 25`（每 25 秒送一次）。

## Why UDP

- UDP 沒有連線狀態，送出去就會在 NAT 開出 mapping，收到對方的封包就算通了。
- TCP 理論上也能打洞（兩邊同時送 SYN，叫 simultaneous open），但很多 NAT 和防火牆看到外面來的 SYN 會直接擋，OS 的 socket API 也不好處理，所以實務上幾乎都用 UDP。

## In VPN

- **WireGuard** 本身不會打洞，只會打到設定檔裡的 `Endpoint`。不過收到對方合法的封包時，它會更新成對方最新的來源 endpoint（roaming）。
- **Tailscale** 在 WireGuard 外面幫你處理打洞：
    - 用 STUN 問出自己的 public endpoint。
    - 透過 coordination server（Tailscale 的 signaling server，也負責交換各台的 WireGuard public key）交換所有 peer 的 endpoint。
    - 先走 DERP，同時打洞；打通了就切到直連。
    - **DERP**（Designated Encrypted Relay for Packets）：Tailscale 的 relay protocol。封包已經是 WireGuard 加密過的，DERP server 只照 public key 轉送，看不到內容；走 HTTPS，只開 TCP 443 的網路也能通。
- **Headscale** 是自己架的 Tailscale coordination server，打洞的部分一樣。
- **ZeroTier**（另一套 P2P VPN）、**WebRTC**（ICE + STUN + TURN）都是同一套概念：先收集候選 endpoint，互相試，選最好的那條。
