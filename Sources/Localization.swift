import Foundation
import SwiftUI

enum AppLanguage: String, CaseIterable, Identifiable {
    case zh = "zh"
    case en = "en"
    case fr = "fr"
    case es = "es"
    case ja = "ja"

    var id: String { rawValue }

    var nativeName: String {
        switch self {
        case .zh: return "中文"
        case .en: return "English"
        case .fr: return "Français"
        case .es: return "Español"
        case .ja: return "日本語"
        }
    }

    var shortCode: String {
        switch self {
        case .zh: return "中"
        case .en: return "EN"
        case .fr: return "FR"
        case .es: return "ES"
        case .ja: return "日"
        }
    }

    static func detectSystem() -> AppLanguage {
        for pref in Locale.preferredLanguages {
            let low = pref.lowercased()
            if low.hasPrefix("zh") { return .zh }
            if low.hasPrefix("ja") { return .ja }
            if low.hasPrefix("fr") { return .fr }
            if low.hasPrefix("es") { return .es }
            if low.hasPrefix("en") { return .en }
        }
        return .en
    }

    static func loadSaved() -> AppLanguage {
        if let raw = UserDefaults.standard.string(forKey: "appLanguage"),
           let lang = AppLanguage(rawValue: raw) {
            return lang
        }
        return detectSystem()
    }
}

struct L10n {
    let lang: AppLanguage

    private func t(_ zh: String, _ en: String, _ fr: String, _ es: String, _ ja: String) -> String {
        switch lang {
        case .zh: return zh
        case .en: return en
        case .fr: return fr
        case .es: return es
        case .ja: return ja
        }
    }

    // MARK: - Scan Modes
    func scanModeTitle(_ mode: ScanMode) -> String {
        switch mode {
        case .pinned: return t("晨间快扫", "Quick", "Rapide", "Rápido", "クイック")
        case .smart: return t("精选巡检", "Smart", "Malin", "Selecto", "スマート")
        case .full: return t("全量扫描", "Full", "Complet", "Completo", "全件")
        }
    }

    func scanModeHint(_ mode: ScanMode) -> String {
        switch mode {
        case .pinned:
            return t(
                "置顶节点 · 2 轮双源（约 35–60 秒）",
                "Pinned nodes · 2 dual-CDN rounds (~35–60s)",
                "Épinglés · 2 tours double CDN (~35–60s)",
                "Fijados · 2 rondas doble CDN (~35–60s)",
                "ピン留め · デュアルCDN×2回（約35–60秒）"
            )
        case .smart:
            return t(
                "置顶 + 各区抽样（约 1–2 分钟）",
                "Pinned + regional samples (~1–2 min)",
                "Épinglés + échantillons régionaux (~1–2 min)",
                "Fijados + muestras regionales (~1–2 min)",
                "ピン留め＋各地域サンプル（約1–2分）"
            )
        case .full:
            return t(
                "全部测通 + Top 15 双源（约 2–3 分钟）",
                "Probe all + Top 15 dual-CDN (~2–3 min)",
                "Tout sonder + Top 15 double CDN (~2–3 min)",
                "Sondear todo + Top 15 doble CDN (~2–3 min)",
                "全ノード疎通＋上位15件速度計測（約2–3分）"
            )
        }
    }

    // MARK: - Filters & Sort
    func filterTitle(_ mode: FilterMode) -> String {
        switch mode {
        case .all: return t("全部", "All", "Tous", "Todos", "すべて")
        case .pinned: return t("置顶", "Pinned", "Épinglés", "Fijados", "固定")
        case .good: return "T0/T1"
        case .pure: return t("干净IP", "Clean IP", "IP propre", "IP limpia", "クリーン")
        }
    }

    func sortTitle(_ mode: SortMode) -> String {
        switch mode {
        case .score: return t("综合分", "Score", "Score", "Puntos", "総合")
        case .speed: return t("当前速度", "Speed", "Débit", "Velocidad", "現在速度")
        case .histMed: return t("历史中位", "Median", "Médiane", "Mediana", "中央値")
        case .latency: return t("延迟", "Latency", "Latence", "Latencia", "遅延")
        }
    }

    // MARK: - Canonical Keys -> Display
    func tierLabel(_ canonical: String) -> String {
        switch canonical {
        case "慢": return t("慢", "Slow", "Lent", "Lento", "低速")
        case "断": return t("断", "Down", "HS", "Caído", "切断")
        case "待测": return t("待测", "New", "Nouv.", "Pend.", "未計測")
        default: return canonical // T0, T1, T2
        }
    }

    func subNameLabel(_ raw: String) -> String {
        switch raw {
        case "本地置顶": return t("本地置顶", "Local Pinned", "Épinglé local", "Fijado local", "ローカル固定")
        case "其他": return t("其他", "Other", "Autre", "Otro", "その他")
        default: return raw
        }
    }

    func purityLabel(scam: Int?, pcRisk: Int?, pcType: String, hosting: Bool?) -> String {
        if let s = scam {
            if s == 0 {
                return hosting == false
                    ? t("Scam 0 · 非机房", "Scam 0 · Non-DC", "Scam 0 · Non-DC", "Scam 0 · No-DC", "Scam 0 · 非DC")
                    : "Scam 0"
            }
            if s <= 5 { return "Scam \(s)" }
            return t("Scam \(s) 偏高", "Scam \(s) High", "Scam \(s) Élevé", "Scam \(s) Alto", "Scam \(s) 高め")
        }
        if let risk = pcRisk {
            if risk == 0 {
                if pcType == "Residential" {
                    return t("住宅 · 低风险", "Residential · Low", "Résid. · Faible", "Resid. · Bajo", "住宅 · 低リスク")
                }
                return hosting == false
                    ? t("非机房 · 风险0", "Non-DC · Risk 0", "Non-DC · Risque 0", "No-DC · Riesgo 0", "非DC · リスク0")
                    : t("风险 0", "Risk 0", "Risque 0", "Riesgo 0", "リスク 0")
            }
            return t("机房 · 风险\(risk)", "DC · Risk \(risk)", "DC · Risque \(risk)", "DC · Riesgo \(risk)", "DC · リスク\(risk)")
        }
        return t("待测", "Pending", "En att.", "Pend.", "未計測")
    }

    // MARK: - Header & Controls
    var directBypassBadge: String {
        t("直连 · 不中断 VPN", "Direct · No VPN drop", "Direct · Sans couper VPN", "Directo · Sin cortar VPN", "直結・VPN維持")
    }
    func interfaceBadge(_ iface: String) -> String {
        t("物理网卡 \(iface) 直连 · 不解 VPN", "NIC \(iface) Direct · Zero-disconnect", "NIC \(iface) Direct · Sans coupure", "NIC \(iface) Directo · Sin corte", "物理NIC \(iface) 直結・VPN維持")
    }
    func currentExit(_ ip: String, loc: String) -> String {
        let suffix = loc.isEmpty ? "" : " (\(loc))"
        return t("当前出口：\(ip)\(suffix)", "Active Exit: \(ip)\(suffix)", "Sortie active : \(ip)\(suffix)", "Salida actual: \(ip)\(suffix)", "現在の出口：\(ip)\(suffix)")
    }
    func lastScan(_ clock: String) -> String {
        t("· 上次扫描 \(clock)", "· Last scan \(clock)", "· Dernier scan \(clock)", "· Último escaneo \(clock)", "· 前回 \(clock)")
    }
    var checking: String { t("检测中...", "Checking...", "Vérification...", "Comprobando...", "確認中...") }
    var noProxyDetected: String { t("未检测到代理", "No proxy detected", "Aucun proxy détecté", "Proxy no detectado", "プロキシ未検出") }
    var hourlyScan: String { t("每小时巡检", "Hourly", "Horaire", "Por hora", "毎時巡回") }
    func hourlyRunning(_ label: String) -> String {
        t("巡检中 \(label)", "Next \(label)", "Dans \(label)", "Próx. \(label)", "次回 \(label)")
    }
    var hourlyHelp: String {
        t("开启后每隔 60 分钟自动扫描置顶节点并记录进 24 小时热力图", "Auto-scans pinned nodes every 60 min into the 24h heatmap", "Scanne les nœuds épinglés toutes les 60 min dans la carte 24h", "Escanea nodos fijados cada 60 min para el mapa de 24h", "60分ごとにピン留めノードを自動計測し24hヒートマップに記録")
    }
    var startScan: String { t("开始扫描", "Scan", "Scanner", "Escanear", "スキャン開始") }
    var stopScan: String { t("停止", "Stop", "Arrêter", "Detener", "停止") }

    // MARK: - Permission & Errors
    var permTitle: String {
        t("需要 macOS「完全磁盘访问权限」才能直接读取 Shadowrocket 节点",
          "macOS Full Disk Access is required to read Shadowrocket nodes",
          "L'accès complet au disque macOS est requis pour lire Shadowrocket",
          "Se requiere Acceso total al disco en macOS para leer Shadowrocket",
          "Shadowrocketのノードを読み取るにはmacOSのフルディスクアクセスが必要です")
    }
    var permSubtitle: String {
        t("打开系统设置 → 隐私与安全性 → 完全磁盘访问权限，勾选 RocketRank 后点「重试」即可（支持实时同步 + 一键切换/置顶）。",
          "Open System Settings → Privacy & Security → Full Disk Access, enable RocketRank, then click Retry.",
          "Ouvrez Réglages Système → Confidentialité et sécurité → Accès complet au disque, activez RocketRank puis Réessayer.",
          "Abra Ajustes del Sistema → Privacidad y seguridad → Acceso total al disco, active RocketRank y pulse Reintentar.",
          "システム設定 → プライバシーとセキュリティ → フルディスクアクセスで RocketRank を有効にして「再試行」を押してください。")
    }
    var openSettings: String { t("打开系统设置", "Open Settings", "Ouvrir Réglages", "Abrir Ajustes", "設定を開く") }
    var retry: String { t("重试", "Retry", "Réessayer", "Reintentar", "再試行") }
    var close: String { t("关闭", "Close", "Fermer", "Cerrar", "閉じる") }

    // MARK: - Hero Cards
    var heroBestOverall: String { t("今日最强", "Top Overall", "Meilleur global", "Mejor global", "本日の総合1位") }
    var heroBestPure: String { t("最纯净 IP", "Cleanest IP", "IP la plus propre", "IP más limpia", "最高クリーンIP") }
    var heroBestLatency: String { t("最低延迟", "Lowest Latency", "Latence minimale", "Menor latencia", "最低レイテンシ") }
    var setActive: String { t("设为当前", "Use Now", "Activer", "Usar", "切替") }
    var waitingScan: String { t("等待扫描", "Awaiting scan", "En attente", "Esperando escaneo", "スキャン待ち") }
    var clickStartHint: String {
        t("点击右上角「开始扫描」", "Click \"Scan\" in the top right", "Cliquez sur « Scanner » en haut", "Pulse «Escanear» arriba", "右上の「スキャン開始」をクリック")
    }
    func histPassInline(_ pct: Int) -> String {
        t(" · 历史\(pct)%达标", " · \(pct)% pass", " · \(pct)% réussi", " · \(pct)% cumple", " · 達成\(pct)%")
    }

    // MARK: - Filter / Action Bar
    var searchPlaceholder: String {
        t("搜索节点 / 国家 / ISP / IP...", "Search node / country / ISP / IP...", "Rechercher nœud / pays / FAI / IP...", "Buscar nodo / país / ISP / IP...", "ノード / 国 / ISP / IP で検索...")
    }
    var sortLabel: String { t("排序", "Sort", "Trier", "Ordenar", "並替") }
    var heatmapBtn: String { t("24h 稳定度", "24h Heatmap", "Stabilité 24h", "Estab. 24h", "24h 安定度") }
    var heatmapHelp: String {
        t("查看每个节点在一天 24 小时各时段的实测中位速度热力图", "View hourly median throughput heatmap for each node", "Voir la carte thermique horaire des débits médians", "Ver el mapa térmico horario de velocidad mediana", "各ノードの24時間ごとの中央値速度ヒートマップを表示")
    }
    var pinTop6Btn: String { t("置顶 Top 6", "Pin Top 6", "Épingler Top 6", "Fijar Top 6", "Top 6 を固定") }
    var pinTop6Help: String {
        t("将当前排序前 6 名写入 Shadowrocket 顶部「本地节点」（自动备份并折叠订阅）", "Pin top 6 nodes to Shadowrocket (auto-backs up & folds subscriptions)", "Épingler les 6 meilleurs nœuds dans Shadowrocket (sauvegarde auto)", "Fijar los 6 mejores nodos en Shadowrocket (respaldo automático)", "上位6ノードをShadowrocket上部に固定（自動バックアップ＆購読折畳み）")
    }

    // MARK: - Table Headers & Rows
    var colTier: String { t("档位", "Tier", "Rang", "Nivel", "ランク") }
    var colNode: String { t("节点 / 出口 IP", "Node / Exit IP", "Nœud / IP sortie", "Nodo / IP salida", "ノード / 出口IP") }
    var colSpeed: String { t("实测速率 (MB/s)", "Speed (MB/s)", "Débit (MB/s)", "Velocidad (MB/s)", "実測速度 (MB/s)") }
    var colLatency: String { t("延迟", "RTT", "Latence", "Latencia", "遅延") }
    var colPurity: String { t("纯净度 / ISP", "Purity / ISP", "Pureté / FAI", "Pureza / ISP", "純度 / ISP") }
    var colHistory: String { t("历史达标", "History", "Historique", "Historial", "過去達成") }
    var colAction: String { t("操作", "Action", "Action", "Acción", "操作") }

    func histSpeed(_ med: Double) -> String {
        String(format: t("历史 %.2f MB/s", "Hist %.2f MB/s", "Hist. %.2f MB/s", "Hist. %.2f MB/s", "履歴 %.2f MB/s"), med)
    }
    var connFailed: String { t("连接失败", "Failed", "Échec", "Falló", "接続失敗") }
    var pendingSpeed: String { t("待测速", "Pending", "En attente", "Pendiente", "未計測") }
    func passPct(_ pct: Int) -> String {
        t("\(pct)% 达标", "\(pct)% pass", "\(pct)% OK", "\(pct)% OK", "\(pct)% 達成")
    }
    func passCount(_ pass: Int, _ total: Int) -> String {
        t("\(pass)/\(total)次 ≥1.5M", "\(pass)/\(total) ≥1.5M", "\(pass)/\(total) ≥1,5M", "\(pass)/\(total) ≥1,5M", "\(pass)/\(total)回 ≥1.5M")
    }
    var activeBtn: String { t("当前", "Active", "Actif", "Activo", "使用中") }
    var selectBtn: String { t("选用", "Use", "Choisir", "Elegir", "選択") }
    var untestedShort: String { t("未测", "N/A", "N/A", "N/D", "未計測") }

    // MARK: - Footer & Dialogs
    func footerCount(_ total: Int, _ pinned: Int) -> String {
        t("共 \(total) 节点 · 置顶 \(pinned)", "\(total) nodes · \(pinned) pinned", "\(total) nœuds · \(pinned) épinglés", "\(total) nodos · \(pinned) fijados", "全\(total)件 · 固定\(pinned)件")
    }
    var openShadowrocket: String { t("打开 Shadowrocket", "Open Shadowrocket", "Ouvrir Shadowrocket", "Abrir Shadowrocket", "Shadowrocket を開く") }
    var pinConfirmTitle: String {
        t("确认将当前最优前 6 名置顶到 Shadowrocket？",
          "Pin the top 6 ranked nodes to Shadowrocket?",
          "Épingler les 6 meilleurs nœuds dans Shadowrocket ?",
          "¿Fijar los 6 mejores nodos en Shadowrocket?",
          "上位6ノードを Shadowrocket に固定しますか？")
    }
    var pinConfirmAction: String { t("备份并置顶 Top 6", "Backup & Pin Top 6", "Sauvegarder et épingler Top 6", "Respaldar y fijar Top 6", "バックアップして固定") }
    var cancel: String { t("取消", "Cancel", "Annuler", "Cancelar", "キャンセル") }
    var pinConfirmMsg: String {
        t("会自动备份 ServerManager 到 Application Support/RocketRank/backups/，并折叠原订阅。完成后请在 Shadowrocket 关→开一次总开关生效。",
          "ServerManager will be backed up to Application Support/RocketRank/backups/ and subscriptions folded. Toggle Shadowrocket off→on afterwards.",
          "ServerManager sera sauvegardé dans Application Support/RocketRank/backups/ et les abonnements repliés. Désactivez puis réactivez Shadowrocket ensuite.",
          "ServerManager se respaldará en Application Support/RocketRank/backups/ y se plegarán las suscripciones. Apague y encienda Shadowrocket después.",
          "ServerManager は Application Support/RocketRank/backups/ に自動バックアップされ、購読が折りたたまれます。完了後にShadowrocketのスイッチを入れ直してください。")
    }

    // MARK: - Status / Toasts
    var statusReady: String {
        t("就绪 · 不中断 VPN，直接绑定物理网卡扫描",
          "Ready · Zero-disconnect scan bound to physical NIC",
          "Prêt · Scan sans coupure VPN lié à l'interface physique",
          "Listo · Escaneo sin cortar VPN en interfaz física",
          "準備完了・VPNを維持したまま物理NICに直結計測")
    }
    var statusStarting: String {
        t("正在启动隔离内核（不中断 VPN）...",
          "Starting isolated sing-box core (no VPN drop)...",
          "Démarrage du noyau sing-box isolé (sans coupure VPN)...",
          "Iniciando núcleo sing-box aislado (sin cortar VPN)...",
          "分離型 sing-box コアを起動中（VPN維持）...")
    }
    var statusScanning: String { t("扫描进行中...", "Scanning...", "Scan en cours...", "Escaneando...", "スキャン実行中...") }
    var statusDone: String { t("扫描完成", "Scan complete", "Scan terminé", "Escaneo completo", "スキャン完了") }
    func statusDoneCount(_ count: Int, _ clock: String) -> String {
        t("完成 · 实测 \(count) 个节点（\(clock)）", "Done · Tested \(count) nodes (\(clock))", "Terminé · \(count) nœuds testés (\(clock))", "Listo · \(count) nodos probados (\(clock))", "完了・\(count)ノード計測（\(clock)）")
    }
    var statusStopped: String { t("已停止扫描", "Scan stopped", "Scan arrêté", "Escaneo detenido", "スキャンを停止しました") }
    func statusEndedCode(_ code: Int32) -> String {
        t("扫描结束（状态码 \(code)）", "Scan finished (exit \(code))", "Scan terminé (code \(code))", "Escaneo finalizado (código \(code))", "スキャン終了（コード \(code)）")
    }
    var statusCancelled: String {
        t("已取消扫描，临时配置已清理", "Scan cancelled; temp config removed", "Scan annulé ; config temporaire supprimée", "Escaneo cancelado; configuración temporal limpiada", "キャンセルしました。一時設定を削除済み")
    }
    var statusStartFailed: String { t("扫描启动失败", "Failed to start scan", "Échec du lancement", "Error al iniciar", "起動に失敗しました") }
    func startFailedErr(_ msg: String) -> String {
        t("启动扫描失败：\(msg)", "Failed to start scan: \(msg)", "Échec du scan : \(msg)", "Error al iniciar escaneo: \(msg)", "スキャン起動エラー：\(msg)")
    }
    var preparing: String { t("准备中...", "Preparing...", "Préparation...", "Preparando...", "準備中...") }
    var unknownError: String { t("未知错误", "Unknown error", "Erreur inconnue", "Error desconocido", "不明なエラー") }
    func errorPrefix(_ msg: String) -> String { t("出错：\(msg)", "Error: \(msg)", "Erreur : \(msg)", "Error: \(msg)", "エラー：\(msg)") }
    var noOutput: String { t("无输出", "No output", "Aucune sortie", "Sin salida", "出力なし") }
    func scriptParseError(_ cmd: String, _ detail: String) -> String {
        t("脚本解析失败 (\(cmd)): \(detail)", "Script error (\(cmd)): \(detail)", "Erreur script (\(cmd)) : \(detail)", "Error de script (\(cmd)): \(detail)", "スクリプト解析エラー (\(cmd)): \(detail)")
    }
    var listLoadFailed: String { t("读取节点列表失败", "Failed to load node list", "Échec de lecture des nœuds", "Error al leer los nodos", "ノード一覧の読み込みに失敗") }
    var switchFailed: String { t("切换失败", "Failed to switch node", "Échec du changement", "Error al cambiar nodo", "切替に失敗しました") }
    var switchSuccessFallback: String {
        t("已切换节点，请在 Shadowrocket 关→开总开关生效", "Node switched; toggle Shadowrocket off→on", "Nœud changé ; relancez l'interrupteur Shadowrocket", "Nodo cambiado; apague y encienda Shadowrocket", "ノード切替完了。Shadowrocketのスイッチを入れ直してください")
    }
    var pinNeedScan: String { t("请先完成一次扫描再置顶", "Run a scan before pinning Top 6", "Lancez un scan avant d'épingler", "Ejecute un escaneo antes de fijar", "先にスキャンを実行してください") }
    var pinSuccessFallback: String { t("已置顶今日 Top 6", "Pinned Top 6 nodes", "Top 6 épinglé", "Top 6 fijado", "本日の Top 6 を固定しました") }
    var pinFailed: String { t("置顶失败", "Failed to pin nodes", "Échec de l'épinglage", "Error al fijar nodos", "固定に失敗しました") }
    func scanDoneToast(_ title: String, _ mbs: Double) -> String {
        String(format: t("扫描完成！今日最强：%@（%.2f MB/s）", "Done! Best: %@ (%.2f MB/s)", "Terminé ! Meilleur : %@ (%.2f MB/s)", "¡Listo! Mejor: %@ (%.2f MB/s)", "完了！総合1位：%@（%.2f MB/s）"), title, mbs)
    }
    var hourlyAutoStartToast: String {
        t("每小时自动巡检开始（仅测置顶节点，不中断 VPN）", "Hourly auto-scan started (pinned nodes, no VPN drop)", "Scan horaire démarré (épinglés, sans coupure VPN)", "Escaneo por hora iniciado (fijados, sin cortar VPN)", "毎時自動巡回を開始（ピン留めのみ・VPN維持）")
    }
    var hourlyEnabledToast: String {
        t("已开启每小时自动巡检：每 60 分钟记录一次 24h 时段稳定度", "Hourly auto-scan enabled: records 24h stability every 60 min", "Scan horaire activé : stabilité 24h toutes les 60 min", "Escaneo por hora activado: cada 60 min para mapa 24h", "毎時自動巡回をオン：60分ごとに24h安定度を記録")
    }
    var hourlyDisabledToast: String {
        t("已关闭每小时自动巡检", "Hourly auto-scan disabled", "Scan horaire désactivé", "Escaneo por hora desactivado", "毎時自動巡回をオフにしました")
    }

    // MARK: - Heatmap Sheet
    var heatmapTitle: String {
        t("24 小时时段稳定度热力图", "24h Stability Heatmap", "Carte de stabilité 24h", "Mapa de estabilidad 24h", "24時間 安定度ヒートマップ")
    }
    var heatmapSubtitle: String {
        t("开启「每小时巡检」后，每小时自动落盘各节点中位速率，一眼看出全天谁最稳。",
          "Enable Hourly scan to record each node's median speed every hour.",
          "Activez le scan horaire pour enregistrer le débit médian chaque heure.",
          "Active el escaneo por hora para registrar la mediana cada hora.",
          "「毎時巡回」をオンにすると毎時の中央値速度を自動記録します。")
    }
    var doneBtn: String { t("完成", "Done", "OK", "Listo", "閉じる") }
    func championLabel(_ flag: String, _ title: String) -> String {
        t("全天最稳冠军：\(flag) \(title)", "All-Day Champion: \(flag) \(title)", "Champion du jour : \(flag) \(title)", "Campeón del día: \(flag) \(title)", "終日ベスト：\(flag) \(title)")
    }
    func championPass(_ pass: Int, _ tested: Int) -> String {
        t("\(pass)/\(tested) 个时段 ≥ 1.5 MB/s", "\(pass)/\(tested) hours ≥ 1.5 MB/s", "\(pass)/\(tested) h ≥ 1,5 MB/s", "\(pass)/\(tested) h ≥ 1,5 MB/s", "\(pass)/\(tested) 時間帯 ≥ 1.5 MB/s")
    }
    var legendUntested: String { t("未测", "N/A", "N/A", "N/D", "未計測") }
    var hourRange: String { t("00时 → 23时", "00h → 23h", "00h → 23h", "00h → 23h", "00時 → 23時") }
    var heatmapNodeCol: String { t("节点", "Node", "Nœud", "Nodo", "ノード") }
    var heatmapPassCol: String { t("达标时段", "Pass", "Réussi", "Cumple", "達成枠") }
    func hourTooltip(_ hour: Int, _ val: Double?) -> String {
        if let v = val {
            return String(format: t("%02d时：中位 %.2f MB/s", "%02dh: median %.2f MB/s", "%02dh : médiane %.2f MB/s", "%02dh: mediana %.2f MB/s", "%02d時：中央値 %.2f MB/s"), hour, v)
        }
        return String(format: t("%02d时：暂无数据", "%02dh: no data", "%02dh : aucune donnée", "%02dh: sin datos", "%02d時：データなし"), hour)
    }
    var heatmapEmpty: String {
        t("还没有分时段样本。点击右上角「每小时巡检」并让 App 保持运行，或先点一次「开始扫描」，就会开始填充这里。",
          "No hourly samples yet. Enable Hourly scan or run a Scan to start populating this chart.",
          "Pas encore de données horaires. Activez le scan horaire ou lancez un scan.",
          "Aún no hay datos horarios. Active el escaneo por hora o ejecute un escaneo.",
          "時間帯データはまだありません。「毎時巡回」をオンにするか一度スキャンを実行してください。")
    }

    var devCredit: String {
        t("开发者：Jack Chen (7N7N7-05)",
          "Developed by Jack Chen (7N7N7-05)",
          "Développé par Jack Chen (7N7N7-05)",
          "Desarrollado por Jack Chen (7N7N7-05)",
          "開発：Jack Chen (7N7N7-05)")
    }
}
