# Cert

!!! abstract "TL;DR"

    Client 從本機信任的 root CA 開始，一層一層驗 cert 的 signature，最後確認 server 的 public key 真的屬於這個 domain。

    - **Digital signature**：`decrypt(signature, public key) == hash(document)` 就代表 document 沒被改，而且是 private key 持有者簽的。
    - **Purpose**：TLS 確認你連到的 server 真的擁有這個 domain，不然加密也只是在跟中間人加密。
    - **Cert**：把「domain + public key」綁在一起，由 CA 簽名。
    - **Trust chain**：Root CA（預裝在 trust store）→ intermediate CA → server，每一層用上一層的 public key 驗 signature。
    - 驗完拿到 server 的 public key，用它確認 key exchange 的對象就是 server。

??? info "Dictionary"

    | English | 中文 |
    |---|---|
    | TLS（Transport Layer Security） | 傳輸層安全協定 |
    | digital signature | 數位簽章 |
    | hash | 雜湊 |
    | private key / public key | 私鑰 / 公鑰 |
    | sign / verify | 簽章 / 驗證 |
    | certificate（cert） | 憑證 |
    | CA（Certificate Authority） | 憑證機構 |
    | root CA / intermediate CA | 根憑證機構 / 中繼憑證機構 |
    | trust chain | 信任鏈 |
    | trust store | 系統信任的 root CA 清單 |
    | subject / issuer | 憑證的主人 / 簽發者 |
    | SAN（Subject Alternative Name） | 憑證適用的 domain 清單 |
    | self-signed | 自己簽自己 |
    | handshake | 交握（建立連線的協商過程） |
    | key exchange | 金鑰交換 |
    | session key | 這次連線用的對稱金鑰 |
    | MITM（Man-in-the-Middle） | 中間人攻擊 |

??? note "Digital Signature Recap"

    用 private key 簽，用 public key 驗。

    ```mermaid
    flowchart TB
        subgraph Sender
            D1[document] --> H1["hash(document)"]
            H1 --> S["sign(hash, private key)<br/>= signature"]
        end
        subgraph Receiver
            D2[document] --> H2["hash(document)"]
            SIG[signature] --> V["decrypt(signature, public key)"]
            H2 --> C{"=="}
            V --> C
        end
        D1 -- send --> D2
        S -- send --> SIG
    ```

    | | Input | Output |
    |---|---|---|
    | Sign | document、private key | signature |
    | Verify | document、signature、public key | 對 / 錯 |

    - 驗過代表：document 沒被改過，而且 signature 是 private key 持有者做的。
    - 驗過**不代表**這個 public key 是誰的。這就是 cert 要解決的問題。
    - 「用 public key decrypt」是 RSA 的講法；ECDSA 不是解密，但一樣是用 public key 檢查 signature 和 hash 對不對得上。

## Purpose

TLS 讓 client 確認連到的 server 真的擁有這個 domain，再和它建立加密連線。

- 只加密不驗證的話，MITM 可以假裝是 server，給你他自己的 public key；你跟他 key exchange，加密的內容他全看得到。
- Server 的 cert 寫了 **domain（SAN）** 和 **server 的 public key**，由 CA 簽名。
- Client 驗得過 CA 的 signature，就相信「這個 public key 屬於這個 domain」。
- Cert 本身是公開的，誰都能拿去用；要證明自己是 server，還得有對應的 private key。

??? example "Example"

    github.com 的 cert 只對 `github.com`、`www.github.com` 有效：

    ```text
    $ openssl x509 -in server.pem -noout -subject -issuer -ext subjectAltName
    subject=CN=github.com
    issuer=C=GB, O=Sectigo Limited, CN=Sectigo Public Server Authentication CA DV E36
    X509v3 Subject Alternative Name:
        DNS:github.com, DNS:www.github.com
    ```

    拿它冒充別的 domain 會失敗：

    ```text
    $ openssl verify -CAfile root.pem -untrusted intermediate.pem -verify_hostname evil.com server.pem
    CN=github.com
    error 62 at 0 depth lookup: hostname mismatch
    error server.pem: verification failed
    ```

## Trust Chain

Client 從 trust store 裡的 root CA 開始，用上一層的 public key 驗下一層 cert 的 signature，一路驗到 server。

```mermaid
flowchart LR
    R["Root CA cert<br/>（trust store）"]
    V1["驗 Intermediate CA cert<br/>的 signature"]
    V2["驗 Server cert<br/>的 signature"]
    K["Key exchange"]
    R -- "Root CA<br/>public key" --> V1
    V1 -- "Intermediate CA<br/>public key" --> V2
    V2 -- "Server<br/>public key" --> K
```

1. **Root CA** 的 cert 預先裝在 host 的 trust store（Debian：`/etc/ssl/certs`）。它是 self-signed，信任它是因為 OS / 瀏覽器幫你裝了。
2. Server 在 handshake 時送出自己的 cert 和 **intermediate CA** 的 cert。
3. 用 root CA 的 public key 驗 intermediate CA cert 的 signature。通過就相信 intermediate CA 的 public key。
4. 用 intermediate CA 的 public key 驗 server cert 的 signature。通過就相信 server 的 public key，同時檢查 domain 和有效期限。
5. 用 server 的 public key 確認 key exchange 的對象就是 server，之後用算出來的 session key 加密。

<!-- end of steps -->

- 中間多一層 intermediate CA，是為了讓 root CA 的 private key 可以離線保存；intermediate 出事只要撤銷它，不用換掉所有 host 的 root。
- 任一層驗不過，連線就失敗（瀏覽器顯示「你的連線不是私人連線」）。

??? example "Example"

    github.com 的 chain，root 在本機，另外兩張由 server 送：

    ```text
    $ openssl x509 -in root.pem -noout -subject -issuer
    subject=C=GB, O=Sectigo Limited, CN=Sectigo Public Server Authentication Root E46
    issuer=C=GB, O=Sectigo Limited, CN=Sectigo Public Server Authentication Root E46

    $ openssl x509 -in intermediate.pem -noout -subject -issuer
    subject=C=GB, O=Sectigo Limited, CN=Sectigo Public Server Authentication CA DV E36
    issuer=C=GB, O=Sectigo Limited, CN=Sectigo Public Server Authentication Root E46

    $ openssl x509 -in server.pem -noout -subject -issuer
    subject=CN=github.com
    issuer=C=GB, O=Sectigo Limited, CN=Sectigo Public Server Authentication CA DV E36
    ```

    每張的 issuer 就是上一張的 subject。只有 root 時驗不過 server，補上 intermediate 才通過：

    ```text
    $ openssl verify -CAfile root.pem server.pem
    CN=github.com
    error 20 at 0 depth lookup: unable to get local issuer certificate
    error server.pem: verification failed

    $ openssl verify -CAfile root.pem -untrusted intermediate.pem server.pem
    server.pem: OK
    ```

??? example "Key exchange 細節（TLS 1.3）"

    Server 的 public key 不直接拿來加密 session key：

    - 雙方用 ECDHE（這次是 X25519）算出 session key，每次連線都換新的。
    - Server 用 private key 對 handshake 內容簽名，client 用 cert 裡的 public key 驗。驗過代表跟你 key exchange 的真的是 cert 的主人。

    ```text
    $ openssl s_client -connect github.com:443 -servername github.com   # 節錄
    Peer signature type: ecdsa_secp256r1_sha256
    Peer Temp Key: X25519, 253 bits
    New, TLSv1.3, Cipher is TLS_AES_128_GCM_SHA256
    ```
