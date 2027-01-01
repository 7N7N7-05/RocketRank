# RocketRank

![RocketRank Social Preview](assets/social-preview-1280x640.png)

> 不中断 VPN、真测速、看纯净度、算历史达标率的跨端节点优选工具  
> Zero-disconnect proxy node ranker with real dual-CDN throughput, IP purity scoring, and longitudinal stability tracking.

**[中文](#中文) · [English](#english)** · **UI Languages:** 中文 / English / Français / Español / 日本語

---

## 中文

### 为什么做 RocketRank？

平时测速只看延迟（Ping），但实际用起来经常遇到：
- 延迟 50ms，看视频 / 下载只有 `0.2 MB/s`；
- 标着“住宅 IP”，其实是机房 IP 甚至高欺诈分；
- 某个节点上午飞快、下午直接 `0.00 MB/s`；
- 每次换节点要在一百多条列表里反复翻找。

**RocketRank** 点一下 **「开始扫描」** 即可自动完成：
1. **双源串行真测速**（`Hetzner` + `Cloudflare`，零抢带宽失真，直接展示 `MB/s`）；
2. **出口 IP 纯净度交叉核验**（`ip-api` + `proxycheck.io` + `Scamalytics`，区分非机房 / 住宅 / 机房段）；
3. **AI 服务解锁检测**（Gemini / OpenAI 区域可用性）；
4. **跨天 & 24 小时时段热力图累计**（支持「每小时巡检」开关，按 `00时 → 23时` 统计中位速度与 `≥ 1.5 MB/s` 达标率）；
5. **T0 / T1 / T2 自动分档**，直接推荐 **今日最强 / 最纯净 IP / 最低延迟**；
6. **五国语言界面**：内置 **中文 / English / Français / Español / 日本語**，默认跟随系统语言，支持应用内实时切换。

### 三端支持矩阵

| 平台 | 产物 | 核心能力 |
| --- | --- | --- |
| **macOS (arm64)** | `RocketRank-macOS-arm64.zip` | 原生 SwiftUI App；直接读取 Shadowrocket；内置 `sing-box` 绑定物理网卡直连（不中断 VPN）；双 CDN 实测 + AI 解锁 + Scamalytics + 24h 热力图 + 一键切换 / 置顶 Top 6 |
| **Windows (x64)** | `RocketRank-Windows-x64.exe` | 独立打包桌面 GUI（内置 `sing-box.exe`）；支持订阅链接 / Base64 / `vless://` `anytls://` `trojan://` `ss://`；双 CDN 实测 + IP 属性 + 历史达标率 + 一键复制 Top 6 |
| **Android (arm64)** | `RocketRank-Android-arm64.apk` | 原生 Kotlin App；订阅 / 分享链接解析、并发 TCP 延迟、批量 IP 属性（国家 / ISP / 机房标记）与一键复制 Top 6 *(v1.0 暂不含内置隧道吞吐测速，欢迎 PR 接入 `libbox`)* |

> 下载地址：前往 **[Releases](../../releases)** 或 **[Actions](../../actions)** 最新构建产物。

### 架构简图 (macOS)

```mermaid
flowchart LR
    A[RocketRank.app\nSwiftUI UI] -->|JSON Lines| B[scanner.py]
    B -->|只读读取| C[(Shadowrocket\nServerManager)]
    B -->|chmod 600 临时配置\n结束自动销毁| D[sing-box 内核]
    D -->|bind_interface: en0\n绕过 utun VPN| E[真实物理网络]
    E --> F[Hetzner + Cloudflare\n双源串行测速]
    E --> G[ip-api + proxycheck\n+ Scamalytics]
    B --> H[(本地 history.json\n跨天达标率统计)]
```

### 使用指南

#### macOS
1. 解压 `RocketRank-macOS-arm64.zip`，将 `RocketRank.app` 拖到「应用程序」。
2. 首次打开如遇“无法验证开发者”，右键打开或在「系统设置 → 隐私与安全性」点击 **仍要打开**。
3. 前往「系统设置 → 隐私与安全性 → **完全磁盘访问权限**」，点 `+` 添加 `RocketRank.app` 并开启（用于只读解析 Shadowrocket 数据库与一键置顶）。*重新编译覆盖 ad-hoc 签名后若权限失效，先 `-` 删除旧条目再重新 `+` 添加即可。*
4. 回到 App 点击 **「重试」→「开始扫描」**（支持 `晨间快扫` / `精选巡检` / `全量扫描` 三档）。

#### Windows
1. 下载 `RocketRank-Windows-x64.exe` 双击运行（已内置 `sing-box.exe`）。
2. 粘贴订阅链接或导入本地节点文本，点击 **「开始扫描」**。
3. 双击任意行复制节点链接，或点 **「复制 Top 6 链接」**。

#### Android
1. 安装 `RocketRank-Android-arm64.apk`（允许安装未知来源应用）。
2. 粘贴订阅链接或节点分享链接，点击 **「开始扫描」**。

### 安全与隐私
- **100% 本地运行**：无遥测、无后端、无上传。
- **不落盘凭据**：临时 `sing-box` 配置权限为 `0600`，扫描完成、取消或退出时立即销毁。
- **历史统计脱敏**：`history.json` 仅保存协议+端口标识、历史 `MB/s` 与出口 IP，不记录密码、UUID、REALITY 公钥或订阅链接。
- **写入前自动备份**：macOS 上「设为当前」或「置顶 Top 6」会先自动备份 `ServerManager` 至 `~/Library/Application Support/RocketRank/backups/`。

### 本地构建
```bash
# macOS
bash Scripts/build.sh

# Windows (PowerShell, put sing-box.exe into windows/ first)
pip install -r windows/requirements.txt
pyinstaller --onefile --windowed --name RocketRank-Windows-x64 --add-binary "windows/sing-box.exe;." windows/rocketrank_win.py

# Android
cd android && gradle assembleRelease
```

---

## English

### Why RocketRank?

Latency (Ping) alone rarely reflects real-world proxy quality:
- A 50ms node may only deliver `0.2 MB/s` in actual streaming or downloads;
- Nodes advertised as "residential" are often datacenter IPs or carry high fraud scores;
- Throughput can swing wildly between morning and evening hours;
- Switching manually across 100+ nodes is tedious.

With one click on **Scan**, **RocketRank** runs:
1. **Sequential dual-CDN throughput testing** (`Hetzner` + `Cloudflare`, zero bandwidth contention, reported in `MB/s`);
2. **Exit IP purity cross-checks** (`ip-api` + `proxycheck.io` + `Scamalytics`, distinguishing residential / non-DC / datacenter ranges);
3. **AI service unlock checks** (Gemini & OpenAI regional availability);
4. **Longitudinal & 24-hour stability tracking** (optional **Hourly** auto-scan builds a `00h → 23h` median speed heatmap and `≥ 1.5 MB/s` pass rate);
5. **Automatic T0 / T1 / T2 tiering**, highlighting **Top Overall**, **Cleanest IP**, and **Lowest Latency**;
6. **5-language UI**: built-in **中文 / English / Français / Español / 日本語**, auto-detecting system locale with live in-app switching.

### Platform Matrix

| Platform | Artifact | Capabilities |
| --- | --- | --- |
| **macOS (arm64)** | `RocketRank-macOS-arm64.zip` | Native SwiftUI app; reads Shadowrocket directly; bundled `sing-box` binds to the physical NIC (no VPN disconnect); dual-CDN speed, AI unlock, Scamalytics, 24h heatmap, one-click switch & **Pin Top 6** |
| **Windows (x64)** | `RocketRank-Windows-x64.exe` | Standalone GUI (`sing-box.exe` bundled); supports subscription URLs, Base64, `vless://`, `anytls://`, `trojan://`, `ss://`; dual-CDN speed, IP type, history pass rate & **Copy Top 6** |
| **Android (arm64)** | `RocketRank-Android-arm64.apk` | Native Kotlin app; parses subscriptions & share links, runs parallel TCP latency probes, batch IP type lookups & **Copy Top 6** *(v1.0 does not yet bundle a proxy tunnel for throughput; PRs integrating `libbox` are welcome)* |

> Downloads: check **[Releases](../../releases)** or the latest build artifacts in **[Actions](../../actions)**.

### Quick Start

- **macOS:** Unzip and drag `RocketRank.app` to `/Applications`. If Gatekeeper blocks the first launch, allow it under **System Settings → Privacy & Security**. Grant **Full Disk Access** to `RocketRank.app` so it can read Shadowrocket's node store and pin Top 6 nodes (after replacing with a locally rebuilt ad-hoc binary, remove the old entry with `-` and re-add it with `+`). Then click **Retry → Scan**.
- **Windows:** Run `RocketRank-Windows-x64.exe`, paste a subscription URL or import a node file, click **Scan**, and double-click any row or click **Copy Top 6**.
- **Android:** Install `RocketRank-Android-arm64.apk`, paste a subscription or share links, and tap **Scan**.

### Security & Privacy

- **100% local:** no telemetry, no backend, no data uploads.
- **No persisted credentials:** temporary `sing-box` configs are created with mode `0600` and deleted immediately when a scan finishes, stops, or the app quits.
- **Sanitized history:** `history.json` stores only protocol+port identifiers, historical `MB/s` samples, and exit IPs—never passwords, UUIDs, REALITY public keys, or subscription URLs.
- **Automatic backups:** before modifying Shadowrocket's `ServerManager`, a backup is saved under `~/Library/Application Support/RocketRank/backups/`.

### License & Credits

Licensed under the [MIT License](LICENSE).  
Developed by **Jack Chen (7N7N7-05)** — [github.com/7N7N7-05/RocketRank](https://github.com/7N7N7-05/RocketRank)

*Disclaimer: RocketRank is a network diagnostics & node ranking utility intended strictly for testing your own lawfully obtained network endpoints.*
