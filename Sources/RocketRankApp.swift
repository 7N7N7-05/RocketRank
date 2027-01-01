import SwiftUI
import AppKit
import Foundation

// MARK: - Models

enum ScanMode: String, CaseIterable, Identifiable {
    case pinned = "pinned"
    case smart = "smart"
    case full = "full"

    var id: String { rawValue }
    func title(_ l10n: L10n) -> String { l10n.scanModeTitle(self) }
    func hint(_ l10n: L10n) -> String { l10n.scanModeHint(self) }
}

enum FilterMode: String, CaseIterable, Identifiable {
    case all = "all"
    case pinned = "pinned"
    case good = "good"
    case pure = "pure"
    var id: String { rawValue }
    func title(_ l10n: L10n) -> String { l10n.filterTitle(self) }
}

enum SortMode: String, CaseIterable, Identifiable {
    case score = "score"
    case speed = "speed"
    case histMed = "histMed"
    case latency = "latency"
    var id: String { rawValue }
    func title(_ l10n: L10n) -> String { l10n.sortTitle(self) }
}

struct NodeItem: Identifiable, Hashable {
    var id: String { uuid }
    let uuid: String
    let hkey: String
    let title: String
    let type: String
    let flag: String
    let subName: String
    let isPinned: Bool
    var isActive: Bool
    let mult: Double
    let oldPing: Int
    let supported: Bool

    var ok: Bool?
    var exitIP: String
    var countryCode: String
    var warmMs: Int?
    var curMbs: Double
    var hzMbs: Double?
    var cfMbs: Double?
    var score: Double
    var tier: String
    var gemini: String
    var openai: String
    var isp: String
    var hosting: Bool?
    var pcRisk: Int?
    var pcType: String
    var scam: Int?

    var histCount: Int
    var histMedMbs: Double?
    var histMeanMbs: Double?
    var histPass15: Int
    var histPass15Pct: Int?
    var histZeros: Int
    var hourlyMed: [String: Double]
    var hoursTested: Int
    var hoursPass15: Int

    var err: String

    init?(dict: [String: Any]) {
        guard let uuid = dict["uuid"] as? String, !uuid.isEmpty else { return nil }
        self.uuid = uuid
        self.hkey = dict["hkey"] as? String ?? uuid
        self.title = dict["title"] as? String ?? ""
        self.type = dict["type"] as? String ?? ""
        self.flag = dict["flag"] as? String ?? ""
        self.subName = dict["sub_name"] as? String ?? ""
        self.isPinned = dict["is_pinned"] as? Bool ?? false
        self.isActive = dict["is_active"] as? Bool ?? false
        self.mult = dict["mult"] as? Double ?? 1.0
        self.oldPing = dict["old_ping"] as? Int ?? 0
        self.supported = dict["supported"] as? Bool ?? true

        self.ok = dict["ok"] as? Bool
        self.exitIP = (dict["exit_ip"] as? String) ?? (dict["last_ip"] as? String) ?? ""
        self.countryCode = (dict["countryCode"] as? String) ?? (dict["cached_cc"] as? String) ?? self.flag
        self.warmMs = dict["warm_ms"] as? Int
        self.curMbs = dict["cur_mbs"] as? Double ?? 0.0
        self.hzMbs = dict["hz_mbs"] as? Double
        self.cfMbs = dict["cf_mbs"] as? Double
        self.score = dict["score"] as? Double ?? 0.0
        self.tier = dict["tier"] as? String ?? ""
        self.gemini = dict["gemini"] as? String ?? ""
        self.openai = dict["openai"] as? String ?? ""
        self.isp = (dict["isp"] as? String) ?? (dict["cached_isp"] as? String) ?? ""
        self.hosting = (dict["ipapi_hosting"] as? Bool) ?? (dict["cached_hosting"] as? Bool)
        self.pcRisk = (dict["pc_risk"] as? Int) ?? (dict["cached_pc_risk"] as? Int)
        self.pcType = (dict["pc_type"] as? String) ?? (dict["cached_pc_type"] as? String) ?? ""
        self.scam = (dict["scam"] as? Int) ?? (dict["cached_scam"] as? Int)

        self.histCount = dict["hist_count"] as? Int ?? 0
        self.histMedMbs = dict["hist_med_mbs"] as? Double
        self.histMeanMbs = dict["hist_mean_mbs"] as? Double
        self.histPass15 = dict["hist_pass15"] as? Int ?? 0
        self.histPass15Pct = dict["hist_pass15_pct"] as? Int
        self.histZeros = dict["hist_zeros"] as? Int ?? 0
        if let hm = dict["hourly_med"] as? [String: Double] {
            self.hourlyMed = hm
        } else if let hmAny = dict["hourly_med"] as? [String: Any] {
            var tmp: [String: Double] = [:]
            for (k, v) in hmAny {
                if let d = v as? Double { tmp[k] = d }
                else if let i = v as? Int { tmp[k] = Double(i) }
            }
            self.hourlyMed = tmp
        } else {
            self.hourlyMed = [:]
        }
        self.hoursTested = dict["hours_tested"] as? Int ?? 0
        self.hoursPass15 = dict["hours_pass15"] as? Int ?? 0
        self.err = dict["err"] as? String ?? ""
    }

    var effectiveDisplayMbs: Double {
        if curMbs > 0 { return curMbs }
        return histMedMbs ?? 0.0
    }

    var displayPing: Int? {
        if let w = warmMs, w > 0 { return w }
        if oldPing > 0 { return oldPing }
        return nil
    }

    var isCleanIP: Bool {
        if let s = scam, s == 0 { return true }
        if pcRisk == 0 { return true }
        if hosting == false && (pcRisk ?? 99) == 0 { return true }
        return false
    }

    func purityLabel(_ l10n: L10n) -> String {
        l10n.purityLabel(scam: scam, pcRisk: pcRisk, pcType: pcType, hosting: hosting)
    }

    var flagEmoji: String {
        let code = (countryCode.isEmpty ? flag : countryCode).uppercased()
        guard code.count == 2 else { return "🌐" }
        let base: UInt32 = 127397
        var s = ""
        for scalar in code.unicodeScalars {
            guard scalar.value >= 65 && scalar.value <= 90,
                  let uni = UnicodeScalar(base + scalar.value) else { return "🌐" }
            s.unicodeScalars.append(uni)
        }
        return s
    }

    var computedTier: String {
        if !tier.isEmpty { return tier }
        if ok == false { return "断" }
        if let pct = histPass15Pct, let med = histMedMbs {
            if med >= 1.5 && pct >= 45 { return "T0" }
            if med >= 1.0 || (isCleanIP && med >= 0.6) { return "T1" }
            return "T2"
        }
        return "待测"
    }
}

// MARK: - ViewModel

@MainActor
final class ScannerViewModel: ObservableObject {
    @Published var language: AppLanguage = AppLanguage.loadSaved() {
        didSet {
            UserDefaults.standard.set(language.rawValue, forKey: "appLanguage")
            if !isScanning && !hasFreshScan {
                statusMessage = l10n.statusReady
            }
            if activeUUID.isEmpty && (activeIP == "检测中..." || activeIP == "Checking..." || activeIP == "Vérification..." || activeIP == "Comprobando..." || activeIP == "確認中...") {
                activeIP = l10n.checking
            }
        }
    }
    var l10n: L10n { L10n(lang: language) }

    @Published var nodes: [NodeItem] = []
    @Published var scanMode: ScanMode = .pinned
    @Published var filterMode: FilterMode = .all
    @Published var sortMode: SortMode = .score
    @Published var searchText: String = ""

    @Published var isScanning: Bool = false
    @Published var statusMessage: String = L10n(lang: AppLanguage.loadSaved()).statusReady
    @Published var phaseText: String = ""
    @Published var progressCurrent: Int = 0
    @Published var progressTotal: Int = 0
    @Published var elapsedSeconds: Int = 0

    @Published var physicalInterface: String = "en0"
    @Published var activeIP: String = L10n(lang: AppLanguage.loadSaved()).checking
    @Published var activeLoc: String = ""
    @Published var activeUUID: String = ""
    @Published var totalNodesCount: Int = 0
    @Published var pinnedCount: Int = 0
    @Published var lastScanTime: String = ""
    @Published var hasFreshScan: Bool = false

    @Published var bestOverall: NodeItem?
    @Published var bestPure: NodeItem?
    @Published var bestLatency: NodeItem?

    @Published var toastMessage: String?
    @Published var showPinConfirm: Bool = false
    @Published var showHeatmapSheet: Bool = false
    @Published var errorMessage: String?
    @Published var hourlyAutoScan: Bool = UserDefaults.standard.bool(forKey: "hourlyAutoScan") {
        didSet {
            UserDefaults.standard.set(hourlyAutoScan, forKey: "hourlyAutoScan")
            if hourlyAutoScan {
                startHourlyScheduler()
            } else {
                stopHourlyScheduler()
            }
        }
    }
    @Published var nextHourlyScanSec: Int = 3600

    private var scanProcess: Process?
    private var activeRunMode: ScanMode = .pinned
    private var timer: Timer?
    private var hourlyTimer: Timer?
    private var toastWorkItem: DispatchWorkItem?
    private var streamBuffer = Data()

    private var scannerScriptPath: String {
        if let res = Bundle.main.resourceURL?.appendingPathComponent("scanner.py").path,
           FileManager.default.fileExists(atPath: res) {
            return res
        }
        return URL(fileURLWithPath: FileManager.default.currentDirectoryPath)
            .appendingPathComponent("Resources/scanner.py").path
    }

    private var singboxPath: String {
        if let res = Bundle.main.resourceURL?.appendingPathComponent("sing-box").path,
           FileManager.default.fileExists(atPath: res) {
            return res
        }
        return URL(fileURLWithPath: FileManager.default.currentDirectoryPath)
            .appendingPathComponent("Resources/sing-box").path
    }

    var filteredNodes: [NodeItem] {
        var list = nodes
        switch filterMode {
        case .all:
            if !hasFreshScan && searchText.isEmpty && pinnedCount > 0 {
                // On initial launch, show pinned nodes first (and all others below)
            }
        case .pinned:
            list = list.filter { $0.isPinned }
        case .good:
            list = list.filter { ["T0", "T1"].contains($0.computedTier) }
        case .pure:
            list = list.filter { $0.isCleanIP }
        }
        let q = searchText.trimmingCharacters(in: .whitespacesAndNewlines).lowercased()
        if !q.isEmpty {
            list = list.filter {
                $0.title.lowercased().contains(q) ||
                $0.isp.lowercased().contains(q) ||
                $0.exitIP.lowercased().contains(q) ||
                $0.flag.lowercased().contains(q)
            }
        }
        switch sortMode {
        case .score:
            list.sort { a, b in
                if hasFreshScan {
                    let aTested = (a.hzMbs != nil || a.cfMbs != nil)
                    let bTested = (b.hzMbs != nil || b.cfMbs != nil)
                    if aTested != bTested { return aTested }
                    if a.score != b.score { return a.score > b.score }
                    return a.effectiveDisplayMbs > b.effectiveDisplayMbs
                } else {
                    if a.isPinned != b.isPinned { return a.isPinned }
                    if a.histMedMbs != b.histMedMbs { return (a.histMedMbs ?? -1) > (b.histMedMbs ?? -1) }
                    return (a.displayPing ?? 9999) < (b.displayPing ?? 9999)
                }
            }
        case .speed:
            list.sort { $0.effectiveDisplayMbs > $1.effectiveDisplayMbs }
        case .histMed:
            list.sort { ($0.histMedMbs ?? -1) > ($1.histMedMbs ?? -1) }
        case .latency:
            list.sort { ($0.displayPing ?? 9999) < ($1.displayPing ?? 9999) }
        }
        return list
    }

    var progressFraction: Double {
        guard progressTotal > 0 else { return 0 }
        return min(1.0, max(0.0, Double(progressCurrent) / Double(progressTotal)))
    }

    var nextHourlyLabel: String {
        let m = max(0, nextHourlyScanSec) / 60
        let s = max(0, nextHourlyScanSec) % 60
        return String(format: "%02d:%02d", m, s)
    }

    var dayChampion: NodeItem? {
        let pool = nodes.filter { $0.hoursTested > 0 }
        return pool.max { a, b in
            if a.hoursPass15 != b.hoursPass15 { return a.hoursPass15 < b.hoursPass15 }
            return (a.histMedMbs ?? 0) < (b.histMedMbs ?? 0)
        }
    }

    func bootstrap() {
        refreshList()
        checkActiveProxy()
        if hourlyAutoScan {
            startHourlyScheduler()
        }
    }

    private func startHourlyScheduler() {
        hourlyTimer?.invalidate()
        nextHourlyScanSec = 3600
        hourlyTimer = Timer.scheduledTimer(withTimeInterval: 1.0, repeats: true) { [weak self] _ in
            Task { @MainActor in
                guard let self = self, self.hourlyAutoScan else { return }
                if self.isScanning { return }
                self.nextHourlyScanSec -= 1
                if self.nextHourlyScanSec <= 0 {
                    self.nextHourlyScanSec = 3600
                    self.showToast(self.l10n.hourlyAutoStartToast)
                    self.startScan(overrideMode: .pinned)
                }
            }
        }
        showToast(l10n.hourlyEnabledToast)
    }

    private func stopHourlyScheduler() {
        hourlyTimer?.invalidate()
        hourlyTimer = nil
        showToast(l10n.hourlyDisabledToast)
    }

    func refreshList() {
        runOneShot(args: ["list"]) { [weak self] json in
            guard let self = self else { return }
            let evt = json["event"] as? String ?? ""
            if evt == "list" {
                self.physicalInterface = json["interface"] as? String ?? "en0"
                self.activeUUID = json["active_uuid"] as? String ?? ""
                self.totalNodesCount = json["total_nodes"] as? Int ?? 0
                self.pinnedCount = json["pinned_count"] as? Int ?? 0
                if let rawNodes = json["nodes"] as? [[String: Any]] {
                    self.nodes = rawNodes.compactMap { NodeItem(dict: $0) }
                    if !self.hasFreshScan {
                        self.computeInitialHeroes()
                    }
                }
            } else if evt == "error" {
                self.errorMessage = json["msg"] as? String ?? self.l10n.listLoadFailed
            }
        }
    }

    func checkActiveProxy() {
        runOneShot(args: ["check-active"]) { [weak self] json in
            guard let self = self else { return }
            if json["ok"] as? Bool == true {
                self.activeIP = json["ip"] as? String ?? "—"
                self.activeLoc = json["loc"] as? String ?? ""
            } else {
                self.activeIP = self.l10n.noProxyDetected
                self.activeLoc = ""
            }
        }
    }

    private func computeInitialHeroes() {
        let pool = nodes.filter { $0.histCount > 0 }
        bestOverall = pool.max { ($0.histMedMbs ?? 0) * Double($0.histPass15Pct ?? 0) < ($1.histMedMbs ?? 0) * Double($1.histPass15Pct ?? 0) }
        bestPure = pool.filter { $0.isCleanIP }.max { ($0.histMedMbs ?? 0) < ($1.histMedMbs ?? 0) }
        bestLatency = pool.min { ($0.displayPing ?? 9999) < ($1.displayPing ?? 9999) }
    }

    func startScan(overrideMode: ScanMode? = nil) {
        guard !isScanning else { return }
        let runMode = overrideMode ?? scanMode
        activeRunMode = runMode
        errorMessage = nil
        isScanning = true
        hasFreshScan = false
        progressCurrent = 0
        progressTotal = 1
        elapsedSeconds = 0
        phaseText = l10n.statusStarting
        statusMessage = l10n.statusScanning

        // Keep existing pinned list visible; clear old transient results when scan starts
        for i in nodes.indices {
            nodes[i].ok = nil
            nodes[i].hzMbs = nil
            nodes[i].cfMbs = nil
            nodes[i].curMbs = 0.0
            nodes[i].score = 0.0
            nodes[i].tier = ""
        }

        timer?.invalidate()
        timer = Timer.scheduledTimer(withTimeInterval: 1.0, repeats: true) { [weak self] _ in
            Task { @MainActor in
                self?.elapsedSeconds += 1
            }
        }

        let proc = Process()
        proc.executableURL = URL(fileURLWithPath: "/usr/bin/python3")
        proc.arguments = [scannerScriptPath, "--lang", language.rawValue, "scan", "--mode", runMode.rawValue, "--singbox", singboxPath]

        let pipe = Pipe()
        proc.standardOutput = pipe
        proc.standardError = Pipe()
        scanProcess = proc

        let handle = pipe.fileHandleForReading
        streamBuffer.removeAll(keepingCapacity: false)

        handle.readabilityHandler = { [weak self] fh in
            let chunk = fh.availableData
            if chunk.isEmpty { return }
            Task { @MainActor in
                self?.consumeStreamChunk(chunk)
            }
        }

        proc.terminationHandler = { [weak self] p in
            handle.readabilityHandler = nil
            Task { @MainActor in
                guard let self = self else { return }
                self.timer?.invalidate()
                self.timer = nil
                self.scanProcess = nil
                if self.isScanning {
                    self.isScanning = false
                    if p.terminationStatus == 0 {
                        self.statusMessage = self.l10n.statusDone
                    } else if p.terminationStatus == 130 || p.terminationReason == .uncaughtSignal {
                        self.statusMessage = self.l10n.statusStopped
                    } else if self.errorMessage == nil {
                        self.statusMessage = self.l10n.statusEndedCode(p.terminationStatus)
                    }
                }
            }
        }

        do {
            try proc.run()
        } catch {
            timer?.invalidate()
            isScanning = false
            errorMessage = l10n.startFailedErr(error.localizedDescription)
            statusMessage = l10n.statusStartFailed
        }
    }

    func stopScan() {
        if let proc = scanProcess, proc.isRunning {
            proc.terminate()
        }
        timer?.invalidate()
        timer = nil
        isScanning = false
        phaseText = ""
        statusMessage = l10n.statusCancelled
    }

    private func consumeStreamChunk(_ chunk: Data) {
        streamBuffer.append(chunk)
        while let nlRange = streamBuffer.range(of: Data([0x0A])) {
            let lineData = streamBuffer.subdata(in: streamBuffer.startIndex..<nlRange.lowerBound)
            streamBuffer.removeSubrange(streamBuffer.startIndex...nlRange.lowerBound)
            if let obj = try? JSONSerialization.jsonObject(with: lineData) as? [String: Any] {
                handleScanEvent(obj)
            }
        }
    }

    private func handleScanEvent(_ obj: [String: Any]) {
        guard let evt = obj["event"] as? String else { return }
        switch evt {
        case "start":
            physicalInterface = obj["interface"] as? String ?? physicalInterface
            phaseText = obj["msg"] as? String ?? l10n.preparing
        case "phase":
            phaseText = obj["msg"] as? String ?? ""
            progressCurrent = 0
        case "progress":
            progressCurrent = obj["current"] as? Int ?? progressCurrent
            progressTotal = max(1, obj["total"] as? Int ?? progressTotal)
            phaseText = obj["msg"] as? String ?? phaseText
        case "node_update":
            if let nd = obj["node"] as? [String: Any], let item = NodeItem(dict: nd) {
                if let idx = nodes.firstIndex(where: { $0.uuid == item.uuid }) {
                    nodes[idx] = item
                } else {
                    nodes.append(item)
                }
            }
        case "done":
            isScanning = false
            hasFreshScan = true
            timer?.invalidate()
            timer = nil
            let testedCount = obj["tested_count"] as? Int ?? 0
            lastScanTime = Self.nowClock()
            phaseText = ""
            statusMessage = l10n.statusDoneCount(testedCount, lastScanTime)
            if let arr = obj["nodes"] as? [[String: Any]] {
                let updated = arr.compactMap { NodeItem(dict: $0) }
                // Merge updated nodes into full list while keeping untouched nodes
                var map = Dictionary(uniqueKeysWithValues: nodes.map { ($0.uuid, $0) })
                for u in updated { map[u.uuid] = u }
                nodes = Array(map.values)
            }
            if let bo = obj["best_overall"] as? [String: Any] { bestOverall = NodeItem(dict: bo) }
            if let bp = obj["best_pure"] as? [String: Any] { bestPure = NodeItem(dict: bp) }
            if let bl = obj["best_latency"] as? [String: Any] { bestLatency = NodeItem(dict: bl) }
            sortMode = .score
            if activeRunMode == .pinned {
                filterMode = .pinned
            } else {
                filterMode = .all
            }
            if let bo = bestOverall {
                showToast(l10n.scanDoneToast(bo.title, bo.curMbs))
            }
        case "error":
            let msg = obj["msg"] as? String ?? l10n.unknownError
            errorMessage = msg
            statusMessage = l10n.errorPrefix(msg)
            isScanning = false
            timer?.invalidate()
        default:
            break
        }
    }

    func selectNode(_ node: NodeItem) {
        runOneShot(args: ["select", "--uuid", node.uuid]) { [weak self] json in
            guard let self = self else { return }
            if json["ok"] as? Bool == true {
                self.activeUUID = node.uuid
                for i in self.nodes.indices {
                    self.nodes[i].isActive = (self.nodes[i].uuid == node.uuid)
                }
                self.showToast(json["msg"] as? String ?? self.l10n.switchSuccessFallback)
                DispatchQueue.main.asyncAfter(deadline: .now() + 2.0) {
                    self.checkActiveProxy()
                }
            } else {
                self.errorMessage = json["msg"] as? String ?? self.l10n.switchFailed
            }
        }
    }

    func pinTodayTop6() {
        // Always rank from ALL nodes (never limited by active search/filter pills!)
        let candidates = nodes
            .filter { $0.ok != false && $0.supported && ($0.hzMbs != nil || $0.cfMbs != nil || ($0.histMedMbs ?? 0) > 0) }
            .sorted { a, b in
                if a.score != b.score { return a.score > b.score }
                return a.effectiveDisplayMbs > b.effectiveDisplayMbs
            }
        let top6 = Array(candidates.prefix(6))
        guard !top6.isEmpty else {
            showToast(l10n.pinNeedScan)
            return
        }
        let specs: [[String: Any]] = top6.enumerated().map { idx, n in
            let baseName = n.title
                .replacingOccurrences(of: #"^T[0-2]｜"#, with: "", options: .regularExpression)
                .components(separatedBy: " · ").first ?? n.title
            let speedStr = String(format: "%.1f", n.effectiveDisplayMbs)
            let tier = n.computedTier == "待测" ? (idx < 2 ? "T0" : (idx < 4 ? "T1" : "T2")) : n.computedTier
            let scamTag = (n.scam == 0) ? " Scam0" : ""
            let label = "\(tier)｜\(baseName) · \(speedStr)MB/s\(scamTag)"
            return [
                "uuid": n.uuid,
                "label": label,
                "ping": n.displayPing ?? 0,
            ]
        }
        guard let data = try? JSONSerialization.data(withJSONObject: specs),
              let str = String(data: data, encoding: .utf8) else { return }

        runOneShot(args: ["pin-top", "--items-json", str]) { [weak self] json in
            guard let self = self else { return }
            if json["ok"] as? Bool == true {
                self.showToast(json["msg"] as? String ?? self.l10n.pinSuccessFallback)
                DispatchQueue.main.asyncAfter(deadline: .now() + 2.0) {
                    self.refreshList()
                }
            } else {
                self.errorMessage = json["msg"] as? String ?? self.l10n.pinFailed
            }
        }
    }

    func openShadowrocket() {
        NSWorkspace.shared.open(URL(fileURLWithPath: "/Applications/Shadowrocket.app"))
    }

    func showToast(_ text: String) {
        toastWorkItem?.cancel()
        toastMessage = text
        let item = DispatchWorkItem { [weak self] in
            self?.toastMessage = nil
        }
        toastWorkItem = item
        DispatchQueue.main.asyncAfter(deadline: .now() + 5.0, execute: item)
    }

    func cleanupBeforeQuit() {
        hourlyTimer?.invalidate()
        hourlyTimer = nil
        if let proc = scanProcess, proc.isRunning {
            proc.terminate()
        }
    }

    private func runOneShot(args: [String], completion: @escaping ([String: Any]) -> Void) {
        let script = scannerScriptPath
        let langCode = language.rawValue
        let noOutputText = l10n.noOutput
        DispatchQueue.global(qos: .userInitiated).async {
            let proc = Process()
            proc.executableURL = URL(fileURLWithPath: "/usr/bin/python3")
            proc.arguments = [script, "--lang", langCode] + args
            let pipe = Pipe()
            let errPipe = Pipe()
            proc.standardOutput = pipe
            proc.standardError = errPipe
            do {
                try proc.run()
                let data = pipe.fileHandleForReading.readDataToEndOfFile()
                let errData = errPipe.fileHandleForReading.readDataToEndOfFile()
                proc.waitUntilExit()
                let logMsg = "args=\(args) rc=\(proc.terminationStatus) out=\(data.count) err=\(String(data: errData, encoding: .utf8) ?? "")\n"
                if let dir = FileManager.default.urls(for: .applicationSupportDirectory, in: .userDomainMask).first?.appendingPathComponent("RocketRank") {
                    try? FileManager.default.createDirectory(at: dir, withIntermediateDirectories: true)
                    let lf = dir.appendingPathComponent("debug.log")
                    if let d = logMsg.data(using: .utf8) {
                        if FileManager.default.fileExists(atPath: lf.path), let fh = try? FileHandle(forWritingTo: lf) {
                            fh.seekToEndOfFile(); fh.write(d); try? fh.close()
                        } else {
                            try? d.write(to: lf)
                        }
                    }
                }
                if let text = String(data: data, encoding: .utf8),
                   let lastLine = text.split(separator: "\n").last,
                   let ld = lastLine.data(using: .utf8),
                   let obj = try? JSONSerialization.jsonObject(with: ld) as? [String: Any] {
                    Task { @MainActor in completion(obj) }
                } else {
                    let errStr = String(data: errData, encoding: .utf8) ?? noOutputText
                    Task { @MainActor in
                        self.errorMessage = self.l10n.scriptParseError(args.first ?? "", String(errStr.prefix(120)))
                    }
                }
            } catch {
                Task { @MainActor in
                    self.errorMessage = error.localizedDescription
                }
            }
        }
    }

    private static func nowClock() -> String {
        let f = DateFormatter()
        f.dateFormat = "HH:mm:ss"
        return f.string(from: Date())
    }
}

// MARK: - UI Components

struct TierBadge: View {
    let tier: String
    let l10n: L10n
    var color: Color {
        switch tier {
        case "T0": return .green
        case "T1": return .blue
        case "T2": return .secondary
        case "慢": return .orange
        case "断": return .red
        default: return .gray
        }
    }
    var body: some View {
        Text(l10n.tierLabel(tier))
            .font(.system(size: 11, weight: .bold, design: .rounded))
            .foregroundColor(color)
            .padding(.horizontal, 7)
            .padding(.vertical, 3)
            .background(color.opacity(0.14))
            .clipShape(RoundedRectangle(cornerRadius: 6, style: .continuous))
            .frame(minWidth: 38)
            .lineLimit(1)
    }
}

struct HeroCard: View {
    let icon: String
    let label: String
    let accent: Color
    let node: NodeItem?
    let metricText: String
    let subText: String
    let l10n: L10n
    let onSelect: (NodeItem) -> Void

    var body: some View {
        VStack(alignment: .leading, spacing: 8) {
            HStack(spacing: 6) {
                Image(systemName: icon)
                    .font(.system(size: 13, weight: .semibold))
                    .foregroundColor(accent)
                Text(label)
                    .font(.system(size: 12, weight: .semibold))
                    .foregroundColor(.secondary)
                    .lineLimit(1)
                Spacer()
                if let n = node {
                    TierBadge(tier: n.computedTier, l10n: l10n)
                }
            }
            if let n = node {
                Text("\(n.flagEmoji) \(shortName(n.title))")
                    .font(.system(size: 14, weight: .semibold))
                    .lineLimit(1)
                    .truncationMode(.tail)
                HStack(alignment: .firstTextBaseline) {
                    Text(metricText)
                        .font(.system(size: 21, weight: .bold, design: .rounded))
                        .foregroundColor(accent)
                        .lineLimit(1)
                        .minimumScaleFactor(0.75)
                    Spacer()
                    Button(l10n.setActive) {
                        onSelect(n)
                    }
                    .buttonStyle(.borderedProminent)
                    .tint(accent)
                    .controlSize(.small)
                }
                Text(subText)
                    .font(.system(size: 11))
                    .foregroundColor(.secondary)
                    .lineLimit(1)
            } else {
                Text(l10n.waitingScan)
                    .font(.system(size: 14, weight: .medium))
                    .foregroundColor(.secondary)
                Text("—")
                    .font(.system(size: 22, weight: .bold, design: .rounded))
                    .foregroundColor(.secondary.opacity(0.5))
                Text(l10n.clickStartHint)
                    .font(.system(size: 11))
                    .foregroundColor(.secondary)
                    .lineLimit(1)
            }
        }
        .padding(14)
        .frame(maxWidth: .infinity, alignment: .leading)
        .background(
            RoundedRectangle(cornerRadius: 14, style: .continuous)
                .fill(Color(nsColor: .controlBackgroundColor))
                .overlay(
                    RoundedRectangle(cornerRadius: 14, style: .continuous)
                        .stroke(accent.opacity(0.28), lineWidth: 1)
                )
        )
    }

    private func shortName(_ s: String) -> String {
        s.replacingOccurrences(of: #"^T[0-2]｜"#, with: "", options: .regularExpression)
            .components(separatedBy: " · ").first ?? s
    }
}

struct NodeRowView: View {
    let node: NodeItem
    let l10n: L10n
    let onSelect: () -> Void

    var rttColor: Color {
        guard let r = node.displayPing else { return .secondary }
        if r < 80 { return .green }
        if r < 180 { return .primary }
        return .orange
    }

    var speedBarFraction: Double {
        min(1.0, max(0.0, node.effectiveDisplayMbs / 5.0))
    }

    var speedBarColor: Color {
        let v = node.effectiveDisplayMbs
        if v >= 2.0 { return .green }
        if v >= 1.5 { return .blue }
        if v >= 0.8 { return .orange }
        return .red.opacity(0.8)
    }

    var body: some View {
        HStack(spacing: 12) {
            // Tier + active dot
            HStack(spacing: 6) {
                Circle()
                    .fill(node.isActive ? Color.green : Color.clear)
                    .frame(width: 7, height: 7)
                TierBadge(tier: node.computedTier, l10n: l10n)
            }
            .frame(width: 58, alignment: .leading)

            // Name & protocol
            VStack(alignment: .leading, spacing: 2) {
                HStack(spacing: 5) {
                    Text(node.flagEmoji)
                        .font(.system(size: 14))
                    Text(node.title)
                        .font(.system(size: 13, weight: node.isActive ? .semibold : .medium))
                        .lineLimit(1)
                    if node.mult > 1.01 {
                        Text("\(String(format: "%.1g", node.mult))x")
                            .font(.system(size: 10, weight: .bold))
                            .foregroundColor(.orange)
                            .padding(.horizontal, 4)
                            .padding(.vertical, 1)
                            .background(Color.orange.opacity(0.14))
                            .clipShape(RoundedRectangle(cornerRadius: 4))
                    }
                }
                HStack(spacing: 6) {
                    Text(node.type)
                        .font(.system(size: 10, weight: .medium))
                        .foregroundColor(.secondary)
                    Text("·")
                        .foregroundColor(.secondary.opacity(0.5))
                    Text(l10n.subNameLabel(node.subName))
                        .font(.system(size: 10))
                        .foregroundColor(.secondary)
                    if !node.exitIP.isEmpty {
                        Text("· \(node.exitIP)")
                            .font(.system(size: 10, design: .monospaced))
                            .foregroundColor(.secondary.opacity(0.8))
                            .lineLimit(1)
                    }
                }
            }
            .frame(minWidth: 210, maxWidth: .infinity, alignment: .leading)

            // Speed bar + dual CDN
            VStack(alignment: .leading, spacing: 3) {
                HStack(spacing: 4) {
                    if node.curMbs > 0 {
                        Text(String(format: "%.2f MB/s", node.curMbs))
                            .font(.system(size: 12.5, weight: .bold, design: .rounded))
                            .foregroundColor(speedBarColor)
                    } else if let med = node.histMedMbs {
                        Text(l10n.histSpeed(med))
                            .font(.system(size: 11.5, weight: .medium, design: .rounded))
                            .foregroundColor(.secondary)
                            .lineLimit(1)
                    } else if node.ok == false {
                        Text(l10n.connFailed)
                            .font(.system(size: 11.5, weight: .medium))
                            .foregroundColor(.red)
                    } else {
                        Text(l10n.pendingSpeed)
                            .font(.system(size: 11.5))
                            .foregroundColor(.secondary)
                    }
                }
                GeometryReader { geo in
                    ZStack(alignment: .leading) {
                        RoundedRectangle(cornerRadius: 2.5)
                            .fill(Color.secondary.opacity(0.15))
                        RoundedRectangle(cornerRadius: 2.5)
                            .fill(speedBarColor)
                            .frame(width: geo.size.width * speedBarFraction)
                    }
                }
                .frame(height: 5)
                if let hz = node.hzMbs {
                    let cfStr = node.cfMbs != nil ? String(format: " / CF %.1f", node.cfMbs!) : ""
                    Text(String(format: "HZ %.1f%@", hz, cfStr))
                        .font(.system(size: 9.5, design: .monospaced))
                        .foregroundColor(.secondary)
                }
            }
            .frame(width: 128, alignment: .leading)

            // RTT
            Text(node.displayPing.map { "\($0) ms" } ?? "—")
                .font(.system(size: 12, weight: .semibold, design: .rounded))
                .foregroundColor(rttColor)
                .frame(width: 58, alignment: .trailing)

            // Purity badge
            VStack(alignment: .leading, spacing: 2) {
                Text(node.purityLabel(l10n))
                    .font(.system(size: 10.5, weight: .semibold))
                    .foregroundColor(node.isCleanIP ? .teal : ((node.scam ?? 0) >= 15 ? .red : .secondary))
                    .padding(.horizontal, 6)
                    .padding(.vertical, 2)
                    .background((node.isCleanIP ? Color.teal : Color.secondary).opacity(0.12))
                    .clipShape(RoundedRectangle(cornerRadius: 5))
                    .lineLimit(1)
                if !node.isp.isEmpty {
                    Text(node.isp)
                        .font(.system(size: 9.5))
                        .foregroundColor(.secondary)
                        .lineLimit(1)
                }
            }
            .frame(width: 124, alignment: .leading)
            .help(node.isp.isEmpty ? node.exitIP : "\(node.isp) (\(node.exitIP))")

            // AI badges
            HStack(spacing: 4) {
                aiPill("G", status: node.gemini, tooltip: "Gemini")
                aiPill("O", status: node.openai, tooltip: "OpenAI")
            }
            .frame(width: 44, alignment: .center)

            // Historical pass rate
            VStack(alignment: .trailing, spacing: 1) {
                if node.histCount > 0, let pct = node.histPass15Pct {
                    Text(l10n.passPct(pct))
                        .font(.system(size: 11, weight: .semibold, design: .rounded))
                        .foregroundColor(pct >= 50 ? .green : (pct >= 35 ? .primary : .orange))
                        .lineLimit(1)
                    Text(l10n.passCount(node.histPass15, node.histCount))
                        .font(.system(size: 9.5))
                        .foregroundColor(.secondary)
                        .lineLimit(1)
                } else {
                    Text("—")
                        .font(.system(size: 11))
                        .foregroundColor(.secondary)
                }
            }
            .frame(width: 84, alignment: .trailing)

            // Action
            Button(node.isActive ? l10n.activeBtn : l10n.selectBtn) {
                onSelect()
            }
            .buttonStyle(.bordered)
            .controlSize(.small)
            .disabled(node.isActive || node.ok == false)
            .frame(width: 68, alignment: .trailing)
        }
        .padding(.horizontal, 12)
        .padding(.vertical, 8)
        .background(
            RoundedRectangle(cornerRadius: 10, style: .continuous)
                .fill(node.isActive ? Color.accentColor.opacity(0.08) : Color.clear)
        )
    }

    @ViewBuilder
    private func aiPill(_ text: String, status: String, tooltip: String) -> some View {
        let col: Color = status == "OK" ? .green : (status == "NO" ? .red : .secondary.opacity(0.45))
        Text(text)
            .font(.system(size: 9.5, weight: .bold))
            .foregroundColor(status == "OK" || status == "NO" ? col : .secondary)
            .frame(width: 18, height: 18)
            .background(col.opacity(0.14))
            .clipShape(RoundedRectangle(cornerRadius: 4))
            .help("\(tooltip): \(status.isEmpty ? l10n.untestedShort : status)")
    }
}

// MARK: - Main Content View

struct ContentView: View {
    @ObservedObject var vm: ScannerViewModel

    var body: some View {
        VStack(spacing: 0) {
            // Header
            headerView
                .padding(.horizontal, 20)
                .padding(.top, 16)
                .padding(.bottom, 12)

            if vm.isScanning {
                progressBanner
                    .padding(.horizontal, 20)
                    .padding(.bottom, 10)
            }

            if let err = vm.errorMessage {
                let isPerm = err.contains("Operation not permitted") || err.contains("Errno 1") || err.contains("PermissionError")
                HStack(spacing: 10) {
                    Image(systemName: isPerm ? "lock.shield.fill" : "exclamationmark.triangle.fill")
                        .foregroundColor(isPerm ? .orange : .red)
                        .font(.system(size: 16))
                    VStack(alignment: .leading, spacing: 2) {
                        Text(isPerm ? vm.l10n.permTitle : err)
                            .font(.system(size: 12, weight: .semibold))
                        if isPerm {
                            Text(vm.l10n.permSubtitle)
                                .font(.system(size: 11))
                                .foregroundColor(.secondary)
                        }
                    }
                    Spacer()
                    if isPerm {
                        Button(vm.l10n.openSettings) {
                            if let url = URL(string: "x-apple.systempreferences:com.apple.preference.security?Privacy_AllFiles") {
                                NSWorkspace.shared.open(url)
                            }
                        }
                        .buttonStyle(.borderedProminent)
                        .tint(.orange)
                        .controlSize(.small)
                        Button(vm.l10n.retry) {
                            vm.errorMessage = nil
                            vm.refreshList()
                        }
                        .buttonStyle(.bordered)
                        .controlSize(.small)
                    }
                    Button(vm.l10n.close) { vm.errorMessage = nil }.controlSize(.small)
                }
                .padding(12)
                .background((isPerm ? Color.orange : Color.red).opacity(0.11))
                .clipShape(RoundedRectangle(cornerRadius: 12, style: .continuous))
                .padding(.horizontal, 20)
                .padding(.bottom, 10)
            }

            // Hero cards
            HStack(spacing: 12) {
                HeroCard(
                    icon: "trophy.fill",
                    label: vm.l10n.heroBestOverall,
                    accent: .green,
                    node: vm.bestOverall,
                    metricText: vm.bestOverall.map { String(format: "%.2f MB/s", $0.effectiveDisplayMbs) } ?? "—",
                    subText: vm.bestOverall.map {
                        let pct = $0.histPass15Pct.map { vm.l10n.histPassInline($0) } ?? ""
                        let rtt = $0.displayPing.map { " · \($0)ms" } ?? ""
                        return "\($0.purityLabel(vm.l10n))\(rtt)\(pct)"
                    } ?? "",
                    l10n: vm.l10n,
                    onSelect: vm.selectNode
                )
                HeroCard(
                    icon: "shield.checkered",
                    label: vm.l10n.heroBestPure,
                    accent: .teal,
                    node: vm.bestPure,
                    metricText: vm.bestPure.map { $0.purityLabel(vm.l10n) } ?? "—",
                    subText: vm.bestPure.map {
                        String(format: "%.2f MB/s · %@ · %@", $0.effectiveDisplayMbs, $0.displayPing.map { "\($0)ms" } ?? "-", $0.isp.isEmpty ? $0.exitIP : $0.isp)
                    } ?? "",
                    l10n: vm.l10n,
                    onSelect: vm.selectNode
                )
                HeroCard(
                    icon: "bolt.fill",
                    label: vm.l10n.heroBestLatency,
                    accent: .orange,
                    node: vm.bestLatency,
                    metricText: vm.bestLatency?.displayPing.map { "\($0) ms" } ?? "—",
                    subText: vm.bestLatency.map {
                        String(format: "%.2f MB/s · Gemini %@ · OpenAI %@", $0.effectiveDisplayMbs, $0.gemini.isEmpty ? "-" : $0.gemini, $0.openai.isEmpty ? "-" : $0.openai)
                    } ?? "",
                    l10n: vm.l10n,
                    onSelect: vm.selectNode
                )
            }
            .padding(.horizontal, 20)
            .padding(.bottom, 14)

            // Filter & Sort Bar
            HStack(spacing: 10) {
                Picker("", selection: $vm.filterMode) {
                    ForEach(FilterMode.allCases) { m in
                        Text(m.title(vm.l10n)).tag(m)
                    }
                }
                .pickerStyle(.segmented)
                .frame(width: 280)

                TextField(vm.l10n.searchPlaceholder, text: $vm.searchText)
                    .textFieldStyle(.roundedBorder)
                    .frame(maxWidth: 230)

                Spacer()

                Text(vm.l10n.sortLabel)
                    .font(.system(size: 12))
                    .foregroundColor(.secondary)
                Picker("", selection: $vm.sortMode) {
                    ForEach(SortMode.allCases) { s in
                        Text(s.title(vm.l10n)).tag(s)
                    }
                }
                .frame(width: 118)

                Button {
                    vm.showHeatmapSheet = true
                } label: {
                    Label(vm.l10n.heatmapBtn, systemImage: "chart.bar.xaxis")
                }
                .buttonStyle(.bordered)
                .help(vm.l10n.heatmapHelp)

                Button {
                    vm.showPinConfirm = true
                } label: {
                    Label(vm.l10n.pinTop6Btn, systemImage: "pin.fill")
                }
                .buttonStyle(.bordered)
                .disabled(vm.isScanning || vm.filteredNodes.isEmpty)
                .help(vm.l10n.pinTop6Help)
            }
            .padding(.horizontal, 20)
            .padding(.bottom, 8)

            // Table header
            HStack(spacing: 12) {
                Text(vm.l10n.colTier).frame(width: 58, alignment: .leading)
                Text(vm.l10n.colNode).frame(minWidth: 210, maxWidth: .infinity, alignment: .leading)
                Text(vm.l10n.colSpeed).frame(width: 128, alignment: .leading)
                Text(vm.l10n.colLatency).frame(width: 58, alignment: .trailing)
                Text(vm.l10n.colPurity).frame(width: 124, alignment: .leading)
                Text("AI").frame(width: 44, alignment: .center)
                Text(vm.l10n.colHistory).frame(width: 84, alignment: .trailing)
                Text(vm.l10n.colAction).frame(width: 68, alignment: .trailing)
            }
            .font(.system(size: 11, weight: .semibold))
            .foregroundColor(.secondary)
            .padding(.horizontal, 32)
            .padding(.vertical, 6)

            Divider().padding(.horizontal, 20)

            // Node list
            ScrollView {
                LazyVStack(spacing: 2) {
                    ForEach(vm.filteredNodes) { node in
                        NodeRowView(node: node, l10n: vm.l10n) {
                            vm.selectNode(node)
                        }
                        Divider().padding(.horizontal, 14).opacity(0.45)
                    }
                }
                .padding(.horizontal, 14)
                .padding(.vertical, 6)
            }

            Divider()

            // Footer
            HStack(spacing: 10) {
                Circle()
                    .fill(Color.green)
                    .frame(width: 8, height: 8)
                Text(vm.statusMessage)
                    .font(.system(size: 11.5))
                    .foregroundColor(.secondary)
                    .lineLimit(1)
                Spacer()
                if let toast = vm.toastMessage {
                    Text(toast)
                        .font(.system(size: 11.5, weight: .medium))
                        .foregroundColor(.accentColor)
                        .lineLimit(1)
                        .transition(.opacity)
                }
                Text(vm.l10n.footerCount(vm.totalNodesCount, vm.pinnedCount))
                    .font(.system(size: 11))
                    .foregroundColor(.secondary)
                Button(vm.l10n.openShadowrocket) {
                    vm.openShadowrocket()
                }
                .buttonStyle(.borderless)
                .font(.system(size: 11.5, weight: .medium))
                Text("·")
                    .font(.system(size: 10))
                    .foregroundColor(.secondary.opacity(0.4))
                Link(vm.l10n.devCredit, destination: URL(string: "https://github.com/7N7N7-05/RocketRank")!)
                    .font(.system(size: 10))
                    .foregroundColor(.secondary.opacity(0.75))
            }
            .padding(.horizontal, 20)
            .padding(.vertical, 9)
            .background(Color(nsColor: .windowBackgroundColor))
        }
        .frame(minWidth: 960, minHeight: 620)
        .onAppear {
            vm.bootstrap()
        }
        .sheet(isPresented: $vm.showHeatmapSheet) {
            HourlyHeatmapSheet(vm: vm)
        }
        .confirmationDialog(
            vm.l10n.pinConfirmTitle,
            isPresented: $vm.showPinConfirm,
            titleVisibility: .visible
        ) {
            Button(vm.l10n.pinConfirmAction) {
                vm.pinTodayTop6()
            }
            Button(vm.l10n.cancel, role: .cancel) {}
        } message: {
            Text(vm.l10n.pinConfirmMsg)
        }
    }

    private var headerView: some View {
        HStack(spacing: 14) {
            ZStack {
                RoundedRectangle(cornerRadius: 12, style: .continuous)
                    .fill(LinearGradient(colors: [.blue, .cyan], startPoint: .topLeading, endPoint: .bottomTrailing))
                    .frame(width: 42, height: 42)
                Image(systemName: "paperplane.fill")
                    .font(.system(size: 19, weight: .semibold))
                    .foregroundColor(.white)
            }
            VStack(alignment: .leading, spacing: 2) {
                HStack(spacing: 8) {
                    Text("RocketRank")
                        .font(.system(size: 18, weight: .bold))
                    Text(vm.l10n.interfaceBadge(vm.physicalInterface))
                        .font(.system(size: 10.5, weight: .semibold))
                        .foregroundColor(.green)
                        .padding(.horizontal, 7)
                        .padding(.vertical, 2)
                        .background(Color.green.opacity(0.13))
                        .clipShape(Capsule())
                        .lineLimit(1)
                }
                HStack(spacing: 8) {
                    Text(vm.l10n.currentExit(vm.activeIP, loc: vm.activeLoc))
                        .font(.system(size: 11.5))
                        .foregroundColor(.secondary)
                        .lineLimit(1)
                    if !vm.lastScanTime.isEmpty {
                        Text(vm.l10n.lastScan(vm.lastScanTime))
                            .font(.system(size: 11.5))
                            .foregroundColor(.secondary)
                            .lineLimit(1)
                    }
                }
            }
            Spacer()
            VStack(alignment: .trailing, spacing: 3) {
                HStack(spacing: 8) {
                    Menu {
                        ForEach(AppLanguage.allCases) { lang in
                            Button {
                                vm.language = lang
                            } label: {
                                HStack {
                                    Text(lang.nativeName)
                                    if vm.language == lang {
                                        Image(systemName: "checkmark")
                                    }
                                }
                            }
                        }
                    } label: {
                        HStack(spacing: 4) {
                            Image(systemName: "globe")
                            Text(vm.language.shortCode)
                                .font(.system(size: 11.5, weight: .semibold))
                        }
                    }
                    .menuStyle(.borderlessButton)
                    .fixedSize()
                    .help("Language / 语言")

                    Picker("", selection: $vm.scanMode) {
                        ForEach(ScanMode.allCases) { m in
                            Text(m.title(vm.l10n)).tag(m)
                        }
                    }
                    .pickerStyle(.segmented)
                    .frame(width: 245)
                    .disabled(vm.isScanning)

                    Button {
                        vm.hourlyAutoScan.toggle()
                    } label: {
                        HStack(spacing: 4) {
                            Image(systemName: vm.hourlyAutoScan ? "clock.badge.checkmark.fill" : "clock")
                            Text(vm.hourlyAutoScan ? vm.l10n.hourlyRunning(vm.nextHourlyLabel) : vm.l10n.hourlyScan)
                        }
                    }
                    .buttonStyle(.bordered)
                    .tint(vm.hourlyAutoScan ? .green : .secondary)
                    .controlSize(.large)
                    .help(vm.l10n.hourlyHelp)

                    if vm.isScanning {
                        Button(role: .destructive) {
                            vm.stopScan()
                        } label: {
                            Label(vm.l10n.stopScan, systemImage: "stop.fill")
                                .frame(minWidth: 74)
                        }
                        .buttonStyle(.borderedProminent)
                        .tint(.red)
                        .controlSize(.large)
                    } else {
                        Button {
                            vm.startScan()
                        } label: {
                            Label(vm.l10n.startScan, systemImage: "waveform.path.ecg")
                                .frame(minWidth: 88)
                        }
                        .buttonStyle(.borderedProminent)
                        .controlSize(.large)
                    }
                }
                Text(vm.scanMode.hint(vm.l10n))
                    .font(.system(size: 10.5))
                    .foregroundColor(.secondary)
            }
        }
    }

    private var progressBanner: some View {
        VStack(alignment: .leading, spacing: 6) {
            HStack {
                ProgressView().scaleEffect(0.65).frame(width: 14, height: 14)
                Text(vm.phaseText)
                    .font(.system(size: 12, weight: .medium))
                    .lineLimit(1)
                Spacer()
                Text("\(vm.elapsedSeconds)s")
                    .font(.system(size: 11, design: .monospaced))
                    .foregroundColor(.secondary)
            }
            ProgressView(value: vm.progressFraction)
                .progressViewStyle(.linear)
        }
        .padding(.horizontal, 14)
        .padding(.vertical, 10)
        .background(Color.accentColor.opacity(0.08))
        .clipShape(RoundedRectangle(cornerRadius: 10, style: .continuous))
    }
}

// MARK: - 24h Stability Heatmap Sheet

struct HourlyHeatmapSheet: View {
    @ObservedObject var vm: ScannerViewModel
    @Environment(\.dismiss) private var dismiss

    private var trackedNodes: [NodeItem] {
        let withHours = vm.nodes.filter { $0.hoursTested > 0 || $0.isPinned }
        return withHours.sorted { a, b in
            if a.hoursPass15 != b.hoursPass15 { return a.hoursPass15 > b.hoursPass15 }
            if a.hoursTested != b.hoursTested { return a.hoursTested > b.hoursTested }
            return (a.histMedMbs ?? -1) > (b.histMedMbs ?? -1)
        }
    }

    private func cellColor(_ val: Double?) -> Color {
        guard let v = val else { return Color.secondary.opacity(0.14) }
        if v >= 2.0 { return .green }
        if v >= 1.5 { return .blue }
        if v >= 0.8 { return .orange }
        return .red.opacity(0.85)
    }

    var body: some View {
        VStack(alignment: .leading, spacing: 14) {
            HStack {
                VStack(alignment: .leading, spacing: 2) {
                    Text(vm.l10n.heatmapTitle)
                        .font(.system(size: 17, weight: .bold))
                    Text(vm.l10n.heatmapSubtitle)
                        .font(.system(size: 12))
                        .foregroundColor(.secondary)
                }
                Spacer()
                Button(vm.l10n.doneBtn) { dismiss() }
                    .keyboardShortcut(.cancelAction)
            }

            if let champ = vm.dayChampion {
                HStack(spacing: 10) {
                    Image(systemName: "crown.fill").foregroundColor(.orange)
                    Text(vm.l10n.championLabel(champ.flagEmoji, champ.title))
                        .font(.system(size: 13, weight: .semibold))
                    Spacer()
                    Text(vm.l10n.championPass(champ.hoursPass15, champ.hoursTested))
                        .font(.system(size: 12, weight: .semibold))
                        .foregroundColor(.green)
                }
                .padding(10)
                .background(Color.green.opacity(0.10))
                .clipShape(RoundedRectangle(cornerRadius: 10))
            }

            // Legend
            HStack(spacing: 14) {
                legendDot(.green, "≥2.0 MB/s")
                legendDot(.blue, "1.5–2.0 MB/s")
                legendDot(.orange, "0.8–1.5 MB/s")
                legendDot(.red.opacity(0.85), "<0.8 MB/s")
                legendDot(.secondary.opacity(0.25), vm.l10n.legendUntested)
                Spacer()
                Text(vm.l10n.hourRange)
                    .font(.system(size: 10.5))
                    .foregroundColor(.secondary)
            }

            // Hour header
            HStack(spacing: 3) {
                Text(vm.l10n.heatmapNodeCol)
                    .frame(width: 210, alignment: .leading)
                    .font(.system(size: 11, weight: .semibold))
                    .foregroundColor(.secondary)
                ForEach(0..<24, id: \.self) { h in
                    Text(h % 3 == 0 ? String(format: "%02d", h) : "")
                        .font(.system(size: 9, design: .monospaced))
                        .foregroundColor(.secondary)
                        .frame(maxWidth: .infinity)
                }
                Text(vm.l10n.heatmapPassCol)
                    .frame(width: 68, alignment: .trailing)
                    .font(.system(size: 11, weight: .semibold))
                    .foregroundColor(.secondary)
            }

            Divider()

            ScrollView {
                VStack(spacing: 8) {
                    ForEach(trackedNodes) { n in
                        HStack(spacing: 3) {
                            Text("\(n.flagEmoji) \(n.title)")
                                .font(.system(size: 12, weight: .medium))
                                .lineLimit(1)
                                .frame(width: 210, alignment: .leading)
                            ForEach(0..<24, id: \.self) { h in
                                let val = n.hourlyMed[String(h)]
                                RoundedRectangle(cornerRadius: 3)
                                    .fill(cellColor(val))
                                    .frame(height: 18)
                                    .help(vm.l10n.hourTooltip(h, val))
                            }
                            Text(n.hoursTested > 0 ? "\(n.hoursPass15)/\(n.hoursTested)" : "—")
                                .font(.system(size: 11.5, weight: .semibold, design: .rounded))
                                .foregroundColor(n.hoursPass15 > 0 ? .green : .secondary)
                                .frame(width: 68, alignment: .trailing)
                        }
                    }
                    if trackedNodes.allSatisfy({ $0.hoursTested == 0 }) {
                        Text(vm.l10n.heatmapEmpty)
                            .font(.system(size: 12))
                            .foregroundColor(.secondary)
                            .padding(.top, 20)
                    }
                }
            }
        }
        .padding(20)
        .frame(width: 820, height: 420)
    }

    private func legendDot(_ col: Color, _ text: String) -> some View {
        HStack(spacing: 4) {
            RoundedRectangle(cornerRadius: 2).fill(col).frame(width: 11, height: 11)
            Text(text).font(.system(size: 11)).foregroundColor(.secondary)
        }
    }
}

// MARK: - App Entry

@MainActor
final class AppDelegate: NSObject, NSApplicationDelegate {
    let vm = ScannerViewModel()

    func applicationDidFinishLaunching(_ notification: Notification) {
        NSApp.setActivationPolicy(.regular)
        NSApp.activate(ignoringOtherApps: true)
    }

    func applicationWillTerminate(_ notification: Notification) {
        vm.cleanupBeforeQuit()
    }

    func applicationShouldTerminateAfterLastWindowClosed(_ sender: NSApplication) -> Bool {
        true
    }
}

@main
struct RocketRankApp: App {
    @NSApplicationDelegateAdaptor(AppDelegate.self) var appDelegate

    var body: some Scene {
        WindowGroup("RocketRank") {
            ContentView(vm: appDelegate.vm)
        }
        .defaultSize(width: 1060, height: 740)
        .windowResizability(.contentMinSize)
        .commands {
            CommandGroup(replacing: .newItem) {}
        }
    }
}
