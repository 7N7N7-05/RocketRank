# RocketRank

> 不中断 VPN、真测速、看纯净度、算历史达标率的跨端节点优选工具  
> Zero-disconnect proxy node ranker with real dual-CDN throughput, IP purity scoring, and longitudinal stability tracking.

## 为什么做 RocketRank？

平时机场测速只看一个延迟（Ping），但实际用起来经常出现：
- 延迟 50ms，看视频 / 下文件只有 `0.2 MB/s`；
- 标着“住宅 IP”，其实是机房 IP 甚至 GeoIP 分裂 / 高欺诈分；
- 某个节点上午飞快、下午直接 `0.00 MB/s`；
- 每次换节点要在一百多条列表里划来划去。

**RocketRank** 每天打开点一下 **「开始扫描」**，自动帮你完成：
1. **双源串行真测速**（`Hetzner` + `Cloudflare`，零抢带宽失真，直接展示 `MB/s`）；
2. **出口 IP 纯净度交叉核验**（`ip-api` + `proxycheck.io` + `Scamalytics`，区分真宽带 / 非机房 / 机房段）；
3. **AI 服务解锁检测**（Gemini / OpenAI 区域可用性）；
4. **跨天 & 24 小时时段热力图累计**（支持「每小时巡检」开关，按 `00时 → 23时` 统计各节点中位速度与 `≥ 1.5 MB/s` 达标率，直接推选全天最稳冠军）；
5. **T0 / T1 / T2 自动分档**，并直接推荐 **今日最强 / 最纯净 IP / 最低延迟**。

---

## 三端支持矩阵 / Platform Matrix

| 平台 | 产物 | 核心能力 |
| --- | --- | --- |
| **macOS (arm64)** | `RocketRank-macOS-arm64.zip` | 原生 SwiftUI App；**直接读取 Shadowrocket**；内置 `sing-box` **绑定物理网卡 `en0` 直连（完全不用关 VPN）**；双 CDN 实测 + AI 解锁 + Scamalytics + 历史达标率 + **一键切换 / 置顶 Top 6** |
| **Windows (x64)** | `RocketRank-Windows-x64.exe` | 独立打包桌面 GUI（内置 `sing-box.exe`）；支持 **订阅链接 / Base64 / `vless://` `anytls://` `trojan://` `ss://`** 导入；双 CDN 实测 + IP 属性 + 历史达标率 + 一键复制 Top 6 |
| **Android (arm64)** | `RocketRank-Android-arm64.apk` | 原生 Kotlin App；支持订阅链接 / 分享链接解析、并发 TCP 握手延迟、批量 IP 属性（国家 / ISP / 机房标记）与一键复制 Top 6 *(注：v1.0 Android 暂不含内置代理隧道测吞吐，欢迎 PR 接入 `libbox`!)* |

> 下载地址：前往本仓库右侧 **[Releases](../../releases)** 页面，或查看 **[Actions](../../actions)** 最新构建产物。

---

## 架构简图 / Architecture (macOS)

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

---

## 使用指南 / Usage

### macOS
1. 解压 `RocketRank-macOS-arm64.zip`，将 `RocketRank.app` 拖到桌面或「应用程序」。
2. 首次打开如遇“无法验证开发者”，右键打开或在「系统设置 → 隐私与安全性」点击 **仍要打开**。
3. 前往「系统设置 → 隐私与安全性 → **完全磁盘访问权限**」，点左下角 **`+`** 选择 `/Applications/RocketRank.app` 并开启开关（用于合法读取 Shadowrocket 节点数据库与一键置顶）。  
   *(提示：自己本地重新编译覆盖 ad-hoc 签名版本后，macOS 可能会让旧授权失效，只需 `-` 删掉旧条目再重新 `+` 添加即可。)*
4. 回到 App 点 **「重试」→「开始扫描」**（支持 `晨间快扫` / `精选巡检` / `全量扫描` 三档）。

### Windows
1. 下载 `RocketRank-Windows-x64.exe` 双击运行（已内置 `sing-box.exe`）。
2. 粘贴订阅链接或导入本地节点文本，点击 **「开始扫描」**。
3. 完成后可双击任意行复制节点链接，或点 **「复制 Top 6 链接」**。

### Android
1. 下载并安装 `RocketRank-Android-arm64.apk`（允许安装未知来源应用）。
2. 粘贴订阅链接或节点分享链接，点击 **「开始扫描」**。

---

## 安全与隐私 / Security & Privacy

- **100% 本地运行**：无任何遥测、无云端后端、无上传。
- **不落盘凭据**：临时生成的 `sing-box` 配置文件权限为 `0600`，扫描完成、取消或退出 App 时**立即销毁**。
- **历史统计脱敏**：`history.json` 仅保存节点协议+端口标识、历史 `MB/s` 样本数组与出口 IP，绝不记录密码、UUID、REALITY 公钥或订阅链接。
- **写入前自动备份**：在 macOS 上点击「设为当前」或「置顶 Top 6」时，会先自动备份 `ServerManager` 到 `~/Library/Application Support/RocketRank/backups/`。

---

## 本地构建 / Build from Source

### macOS
```bash
bash Scripts/build.sh
# 生成 RocketRank.app（首次运行会自动下载官方 sing-box darwin-arm64）
```

### Windows
```powershell
pip install -r windows/requirements.txt
# 将官方 sing-box.exe 放入 windows/ 目录后运行：
pyinstaller --onefile --windowed --name RocketRank-Windows-x64 --add-binary "windows/sing-box.exe;." windows/rocketrank_win.py
```

### Android
```bash
cd android
gradle assembleRelease
```

---

## 开源协议 / License

[MIT License](LICENSE)

*Disclaimer: RocketRank is a network diagnostics & node ranking utility intended strictly for testing your own lawfully obtained network endpoints.*
