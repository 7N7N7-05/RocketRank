#!/usr/bin/env python3
"""
RocketRank for Windows (x64)
Universal node scanner & purity ranker with native tkinter GUI.
Supports VLESS (REALITY/Vision), AnyTLS, Trojan, Shadowsocks share links
and Base64 subscription URLs. Uses bundled sing-box.exe bound to the
physical interface (skipping VPN/TUN adapters when possible).
"""
import base64
import concurrent.futures
import json
import locale
import os
import queue
import re
import shutil
import socket
import statistics
import subprocess
import sys
import tempfile
import threading
import time
import tkinter as tk
from tkinter import filedialog, messagebox, ttk
import urllib.parse
import urllib.request

HETZNER_URL = "https://ash-speed.hetzner.com/100MB.bin"
CF_SPEED_URL = "https://speed.cloudflare.com/__down?bytes=5000000"
UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/131.0.0.0 Safari/537.36"

APP_DATA_DIR = os.path.join(os.environ.get("APPDATA", os.path.expanduser("~")), "RocketRank")
HISTORY_PATH = os.path.join(APP_DATA_DIR, "history.json")
PURITY_PATH = os.path.join(APP_DATA_DIR, "purity_cache.json")
SETTINGS_PATH = os.path.join(APP_DATA_DIR, "settings.json")
NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)

LANG_OPTIONS = [
    ("zh", "中文"),
    ("en", "English"),
    ("fr", "Français"),
    ("es", "Español"),
    ("ja", "日本語"),
]
LANG_LABEL_TO_CODE = {lbl: code for code, lbl in LANG_OPTIONS}
LANG_CODE_TO_LABEL = {code: lbl for code, lbl in LANG_OPTIONS}

I18N = {
    "win_title": {
        "zh": "RocketRank · 代理节点实测与纯净度排行",
        "en": "RocketRank · Proxy Speed & Purity Ranker",
        "fr": "RocketRank · Classement débit et pureté proxy",
        "es": "RocketRank · Ranking de velocidad y pureza proxy",
        "ja": "RocketRank · プロキシ速度・純度ランキング",
    },
    "subtitle": {
        "zh": "  ·  双 CDN 实测 MB/s + IP 纯净度 + 历史达标率",
        "en": "  ·  Dual-CDN MB/s + IP Purity + History Pass Rate",
        "fr": "  ·  Double CDN MB/s + Pureté IP + Historique",
        "es": "  ·  Doble CDN MB/s + Pureza IP + Historial",
        "ja": "  ·  デュアルCDN MB/s + IP純度 + 達成率",
    },
    "copy_top6": {
        "zh": "复制 Top 6 链接", "en": "Copy Top 6", "fr": "Copier Top 6", "es": "Copiar Top 6", "ja": "Top 6 をコピー",
    },
    "scan": {
        "zh": "开始扫描", "en": "Scan", "fr": "Scanner", "es": "Escanear", "ja": "スキャン開始",
    },
    "stop": {
        "zh": "停止", "en": "Stop", "fr": "Arrêter", "es": "Detener", "ja": "停止",
    },
    "import_frame": {
        "zh": "导入订阅链接或节点分享链接（支持 vless:// anytls:// trojan:// ss:// 或 Base64 订阅）",
        "en": "Import subscription URL or node URIs (vless:// anytls:// trojan:// ss:// or Base64)",
        "fr": "Importer une URL d'abonnement ou liens (vless:// anytls:// trojan:// ss:// ou Base64)",
        "es": "Importar URL de suscripción o enlaces (vless:// anytls:// trojan:// ss:// o Base64)",
        "ja": "購読URLまたはノードリンクを読み込む（vless:// anytls:// trojan:// ss:// / Base64）",
    },
    "fetch_sub": {
        "zh": "拉取订阅", "en": "Fetch", "fr": "Charger", "es": "Cargar", "ja": "取得",
    },
    "import_file": {
        "zh": "导入文件", "en": "Import File", "fr": "Fichier", "es": "Archivo", "ja": "ファイル",
    },
    "ready": {
        "zh": "就绪 · 请先拉取订阅或导入节点文件",
        "en": "Ready · Fetch a subscription or import a node file",
        "fr": "Prêt · Chargez un abonnement ou importez un fichier",
        "es": "Listo · Cargue una suscripción o importe un archivo",
        "ja": "準備完了・購読URLを取得するかファイルを選択してください",
    },
    "col_tier": {"zh": "档位", "en": "Tier", "fr": "Rang", "es": "Nivel", "ja": "ランク"},
    "col_title": {"zh": "节点名", "en": "Node", "fr": "Nœud", "es": "Nodo", "ja": "ノード名"},
    "col_type": {"zh": "协议", "en": "Protocol", "fr": "Protocole", "es": "Protocolo", "ja": "方式"},
    "col_speed": {"zh": "均速 (MB/s)", "en": "Avg (MB/s)", "fr": "Moy. (MB/s)", "es": "Prom. (MB/s)", "ja": "平均 (MB/s)"},
    "col_hz_cf": {"zh": "HZ / CF", "en": "HZ / CF", "fr": "HZ / CF", "es": "HZ / CF", "ja": "HZ / CF"},
    "col_rtt": {"zh": "延迟", "en": "RTT", "fr": "Latence", "es": "Latencia", "ja": "遅延"},
    "col_purity": {"zh": "IP 属性 / ISP", "en": "IP Type / ISP", "fr": "Type IP / FAI", "es": "Tipo IP / ISP", "ja": "IP種別 / ISP"},
    "col_ip": {"zh": "出口 IP", "en": "Exit IP", "fr": "IP sortie", "es": "IP salida", "ja": "出口IP"},
    "col_hist": {"zh": "历史≥1.5M", "en": "Hist ≥1.5M", "fr": "Hist ≥1,5M", "es": "Hist ≥1,5M", "ja": "履歴≥1.5M"},
    "sb_found": {
        "zh": "已找到 sing-box · 双击任意行复制节点链接",
        "en": "sing-box detected · Double-click any row to copy node URI",
        "fr": "sing-box détecté · Double-cliquez pour copier le lien",
        "es": "sing-box detectado · Doble clic en una fila para copiar",
        "ja": "sing-box 検出済み・行をダブルクリックしてリンクをコピー",
    },
    "sb_missing": {
        "zh": "未检测到 sing-box.exe（请与 exe 放同目录） · 双击任意行复制节点链接",
        "en": "sing-box.exe not found (place beside executable) · Double-click row to copy URI",
        "fr": "sing-box.exe introuvable (placez-le à côté) · Double-cliquez pour copier",
        "es": "sing-box.exe no encontrado (colóquelo junto al exe) · Doble clic para copiar",
        "ja": "sing-box.exe が見つかりません（同じフォルダに配置）・ダブルクリックでコピー",
    },
    "pending": {"zh": "待测", "en": "New", "fr": "Nouv.", "es": "Pend.", "ja": "未計測"},
    "tier_slow": {"zh": "慢", "en": "Slow", "fr": "Lent", "es": "Lento", "ja": "低速"},
    "non_dc": {"zh": "非机房 · ", "en": "Non-DC · ", "fr": "Non-DC · ", "es": "No-DC · ", "ja": "非DC · "},
    "dc": {"zh": "机房 · ", "en": "DC · ", "fr": "DC · ", "es": "DC · ", "ja": "DC · "},
    "parsed": {
        "zh": "已解析 {n} 个节点链接", "en": "Parsed {n} node links", "fr": "{n} liens analysés", "es": "{n} enlaces analizados", "ja": "{n} 件のリンクを解析",
    },
    "fetching": {
        "zh": "正在拉取订阅...", "en": "Fetching subscription...", "fr": "Chargement de l'abonnement...", "es": "Cargando suscripción...", "ja": "購読を取得中...",
    },
    "fetch_fail": {
        "zh": "拉取失败: {e}", "en": "Fetch failed: {e}", "fr": "Échec : {e}", "es": "Error al cargar: {e}", "ja": "取得失敗：{e}",
    },
    "imported": {
        "zh": "已导入 {n} 个节点", "en": "Imported {n} nodes", "fr": "{n} nœuds importés", "es": "{n} nodos importados", "ja": "{n} 件を読み込みました",
    },
    "file_dlg": {
        "zh": "选择节点文本/订阅文件", "en": "Select node / subscription file", "fr": "Choisir un fichier de nœuds", "es": "Seleccionar archivo de nodos", "ja": "ノード/購読ファイルを選択",
    },
    "stopped": {"zh": "已停止扫描", "en": "Scan stopped", "fr": "Scan arrêté", "es": "Escaneo detenido", "ja": "スキャンを停止しました"},
    "tip_title": {"zh": "提示", "en": "Notice", "fr": "Info", "es": "Aviso", "ja": "お知らせ"},
    "tip_import_first": {
        "zh": "请先拉取订阅链接或导入节点文件",
        "en": "Fetch a subscription URL or import a node file first.",
        "fr": "Chargez d'abord un abonnement ou un fichier.",
        "es": "Primero cargue una suscripción o importe un archivo.",
        "ja": "先に購読URLを取得するかファイルを読み込んでください。",
    },
    "missing_core_title": {"zh": "缺少内核", "en": "Missing Core", "fr": "Noyau manquant", "es": "Falta núcleo", "ja": "コア不足"},
    "missing_core_msg": {
        "zh": "未找到 sing-box.exe，请下载 Releases 中的完整打包版或将其放在本程序同目录。",
        "en": "sing-box.exe not found. Download the full Release bundle or place it next to this app.",
        "fr": "sing-box.exe introuvable. Téléchargez la release complète ou placez-le à côté.",
        "es": "No se encontró sing-box.exe. Descargue la versión completa o colóquelo junto al exe.",
        "ja": "sing-box.exe が見つかりません。Releases の完全版を使うか同じフォルダに置いてください。",
    },
    "phase1": {
        "zh": "第 1 阶段：并发探测 {n} 个节点连通性与延迟...",
        "en": "Phase 1: Probing {n} nodes for reachability & RTT...",
        "fr": "Phase 1 : Test de {n} nœuds (latence)...",
        "es": "Fase 1: Probando {n} nodos (latencia)...",
        "ja": "フェーズ1：{n} ノードの疎通・遅延を確認中...",
    },
    "prog1": {
        "zh": "连通性 {d}/{n}", "en": "Probe {d}/{n}", "fr": "Sonde {d}/{n}", "es": "Sondeo {d}/{n}", "ja": "疎通 {d}/{n}",
    },
    "prog2": {
        "zh": "测速 {s}/{t} · {title} → {avg:.2f} MB/s",
        "en": "Speed {s}/{t} · {title} → {avg:.2f} MB/s",
        "fr": "Débit {s}/{t} · {title} → {avg:.2f} MB/s",
        "es": "Vel. {s}/{t} · {title} → {avg:.2f} MB/s",
        "ja": "計測 {s}/{t} · {title} → {avg:.2f} MB/s",
    },
    "loaded": {
        "zh": "已加载 {n} 个节点，点击「开始扫描」即可测速",
        "en": "Loaded {n} nodes. Click Scan to start.",
        "fr": "{n} nœuds chargés. Cliquez sur Scanner.",
        "es": "{n} nodos cargados. Pulse Escanear.",
        "ja": "{n} 件を読み込みました。「スキャン開始」を押してください。",
    },
    "done": {
        "zh": "完成 · 实测 Top {n} 节点（双击复制链接）",
        "en": "Done · Tested Top {n} nodes (double-click to copy)",
        "fr": "Terminé · Top {n} testés (double-clic pour copier)",
        "es": "Listo · Top {n} probados (doble clic para copiar)",
        "ja": "完了・上位 {n} 件計測済み（ダブルクリックでコピー）",
    },
    "error": {
        "zh": "出错：{e}", "en": "Error: {e}", "fr": "Erreur : {e}", "es": "Error: {e}", "ja": "エラー：{e}",
    },
    "copied_top": {
        "zh": "已复制最强 Top {n} 节点链接到剪贴板",
        "en": "Copied Top {n} node links to clipboard",
        "fr": "Liens Top {n} copiés dans le presse-papiers",
        "es": "Enlaces Top {n} copiados al portapapeles",
        "ja": "上位 {n} ノードのリンクをコピーしました",
    },
    "copied_one": {
        "zh": "已复制「{title}」分享链接",
        "en": "Copied \"{title}\" share link",
        "fr": "Lien « {title} » copié",
        "es": "Enlace «{title}» copiado",
        "ja": "「{title}」のリンクをコピーしました",
    },
    "dev_credit": {
        "zh": "开发者：Jack Chen (7N7N7-05)",
        "en": "By Jack Chen (7N7N7-05)",
        "fr": "Par Jack Chen (7N7N7-05)",
        "es": "Por Jack Chen (7N7N7-05)",
        "ja": "開発：Jack Chen (7N7N7-05)",
    },
}


def detect_system_lang():
    candidates = [os.environ.get("ROCKETRANK_LANG", ""), os.environ.get("LC_ALL", ""), os.environ.get("LANG", "")]
    try:
        loc = locale.getlocale()[0] or ""
        candidates.append(loc)
    except Exception:
        pass
    for c in candidates:
        low = c.lower()
        if any(k in low for k in ("zh", "chinese")):
            return "zh"
        if any(k in low for k in ("ja", "japanese")):
            return "ja"
        if any(k in low for k in ("fr", "french")):
            return "fr"
        if any(k in low for k in ("es", "spanish")):
            return "es"
        if any(k in low for k in ("en", "english")):
            return "en"
    return "en"


def detect_physical_interface_win():
    """Best-effort detection of non-TUN/non-TAP physical adapter on Windows."""
    if os.name != "nt":
        return None
    try:
        ps = (
            "Get-NetRoute -DestinationPrefix '0.0.0.0/0' | "
            "Sort-Object RouteMetric,InterfaceMetric | "
            "ForEach-Object { (Get-NetAdapter -InterfaceIndex $_.InterfaceIndex -ErrorAction SilentlyContinue) } | "
            "Where-Object { $_.Status -eq 'Up' -and $_.InterfaceDescription -notmatch 'TUN|TAP|Wintun|WireGuard|VPN|Meta|Clash|Loopback' } | "
            "Select-Object -First 1 -ExpandProperty Name"
        )
        out = subprocess.check_output(
            ["powershell", "-NoProfile", "-Command", ps],
            text=True, stderr=subprocess.DEVNULL, timeout=5, creationflags=NO_WINDOW,
        ).strip()
        return out or None
    except Exception:
        return None


def resource_path(rel):
    base = getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(__file__)))
    return os.path.join(base, rel)


def find_singbox():
    for cand in (
        resource_path("sing-box.exe"),
        resource_path("sing-box"),
        shutil.which("sing-box.exe"),
        shutil.which("sing-box"),
    ):
        if cand and os.path.isfile(cand):
            return cand
    return None


def safe_b64decode(text):
    s = re.sub(r"\s+", "", text).replace("-", "+").replace("_", "/")
    s += "=" * ((4 - len(s) % 4) % 4)
    return base64.b64decode(s).decode("utf-8", errors="ignore")


def parse_share_uri(uri):
    uri = uri.strip()
    if not uri or uri.startswith("#"):
        return None
    try:
        parsed = urllib.parse.urlparse(uri)
        scheme = parsed.scheme.lower()
        title = urllib.parse.unquote(parsed.fragment or "").strip() or f"{parsed.hostname}:{parsed.port}"
        qs = urllib.parse.parse_qs(parsed.query)
        q1 = lambda k, d="": (qs.get(k, [d])[0] or d)

        if scheme == "vless":
            if not parsed.hostname or not parsed.port or not parsed.username:
                return None
            return {
                "type": "VLESS",
                "title": title,
                "host": parsed.hostname,
                "port": int(parsed.port),
                "password": urllib.parse.unquote(parsed.username),
                "sni": q1("sni", parsed.hostname),
                "flow": q1("flow", ""),
                "fp": q1("fp", "chrome"),
                "pbk": q1("pbk", ""),
                "sid": q1("sid", ""),
                "security": q1("security", "tls"),
                "uri": uri,
            }
        if scheme == "anytls":
            if not parsed.hostname or not parsed.port or not parsed.username:
                return None
            return {
                "type": "AnyTLS",
                "title": title,
                "host": parsed.hostname,
                "port": int(parsed.port),
                "password": urllib.parse.unquote(parsed.username),
                "sni": q1("sni", parsed.hostname),
                "insecure": q1("insecure", "0") in ("1", "true"),
                "uri": uri,
            }
        if scheme == "trojan":
            if not parsed.hostname or not parsed.port or not parsed.username:
                return None
            return {
                "type": "Trojan",
                "title": title,
                "host": parsed.hostname,
                "port": int(parsed.port),
                "password": urllib.parse.unquote(parsed.username),
                "sni": q1("sni", parsed.hostname),
                "insecure": q1("allowInsecure", q1("insecure", "0")) in ("1", "true"),
                "uri": uri,
            }
        if scheme == "ss":
            raw = uri[5:].split("#", 1)[0]
            if "@" not in raw:
                raw = safe_b64decode(raw)
            cred, hostport = raw.rsplit("@", 1)
            if ":" not in cred:
                cred = safe_b64decode(cred)
            method, pw = cred.split(":", 1)
            host, port_s = hostport.rsplit(":", 1)
            port_clean = port_s.split("/", 1)[0].split("?", 1)[0]
            return {
                "type": "Shadowsocks",
                "title": title,
                "host": host.strip("[]"),
                "port": int(port_clean),
                "method": method,
                "password": pw,
                "sni": "",
                "uri": uri,
            }
    except Exception:
        return None
    return None


def parse_subscription_text(text):
    text = text.strip()
    if not text:
        return []
    lines = text.splitlines()
    if len(lines) <= 2 and "://" not in text:
        try:
            decoded = safe_b64decode(text)
            if "://" in decoded:
                lines = decoded.splitlines()
        except Exception:
            pass
    nodes = []
    for line in lines:
        n = parse_share_uri(line)
        if n:
            nodes.append(n)
    return nodes


def fetch_subscription(url):
    req = urllib.request.Request(url, headers={"User-Agent": "Shadowrocket/2.2"})
    with urllib.request.urlopen(req, timeout=20) as resp:
        return resp.read().decode("utf-8", errors="ignore")


def build_outbound(n, tag, iface=None):
    t = n["type"]
    ob = None
    if t == "VLESS":
        ob = {
            "type": "vless",
            "tag": tag,
            "server": n["host"],
            "server_port": n["port"],
            "uuid": n["password"],
            "domain_resolver": "ali",
            "tls": {
                "enabled": n.get("security", "tls") != "none",
                "server_name": n["sni"] or n["host"],
                "utls": {"enabled": True, "fingerprint": n.get("fp") or "chrome"},
            },
        }
        if n.get("flow"):
            ob["flow"] = n["flow"]
        if n.get("pbk"):
            ob["tls"]["reality"] = {
                "enabled": True,
                "public_key": n["pbk"],
                "short_id": n.get("sid", ""),
            }
    elif t == "AnyTLS":
        ob = {
            "type": "anytls",
            "tag": tag,
            "server": n["host"],
            "server_port": n["port"],
            "password": n["password"],
            "domain_resolver": "ali",
            "tls": {"enabled": True, "server_name": n["sni"] or n["host"], "insecure": bool(n.get("insecure"))},
        }
    elif t == "Trojan":
        ob = {
            "type": "trojan",
            "tag": tag,
            "server": n["host"],
            "server_port": n["port"],
            "password": n["password"],
            "domain_resolver": "ali",
            "tls": {"enabled": True, "server_name": n["sni"] or n["host"], "insecure": bool(n.get("insecure"))},
        }
    elif t == "Shadowsocks":
        ob = {
            "type": "shadowsocks",
            "tag": tag,
            "server": n["host"],
            "server_port": n["port"],
            "method": n.get("method", "aes-128-gcm"),
            "password": n["password"],
            "domain_resolver": "ali",
        }
    if ob and iface:
        ob["bind_interface"] = iface
    return ob


def pick_free_ports(count):
    socks, ports = [], []
    try:
        for _ in range(count):
            s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            s.bind(("127.0.0.1", 0))
            ports.append(s.getsockname()[1])
            socks.append(s)
    finally:
        for s in socks:
            s.close()
    return ports


def curl_download_mbs(port, url, max_t=4):
    proxy = f"http://127.0.0.1:{port}"
    p = subprocess.run(
        ["curl", "-sS", "--max-time", str(max_t), "-x", proxy, "-o", os.devnull,
         "-w", "%{http_code}|%{size_download}|%{speed_download}", url],
        capture_output=True, text=True, creationflags=NO_WINDOW,
    )
    parts = p.stdout.strip().split("|")
    if len(parts) == 3 and parts[0] == "200" and float(parts[1]) > 0:
        return round(float(parts[2]) / 1e6, 2)
    return 0.0


def probe_node(port):
    proxy = f"http://127.0.0.1:{port}"
    p = subprocess.run(
        ["curl", "-sS", "--max-time", "7", "-x", proxy, "https://1.1.1.1/cdn-cgi/trace"],
        capture_output=True, text=True, creationflags=NO_WINDOW,
    )
    if p.returncode != 0 or "ip=" not in p.stdout:
        return {"ok": False}
    kv = dict(line.split("=", 1) for line in p.stdout.strip().splitlines() if "=" in line)
    p2 = subprocess.run(
        ["curl", "-sS", "--max-time", "7", "-x", proxy, "-o", os.devnull,
         "-w", "%{http_code}:%{time_total}\n", "https://cp.cloudflare.com/generate_204",
         "-o", os.devnull,
         "-w", "%{http_code}:%{time_total}\n", "https://cp.cloudflare.com/generate_204"],
        capture_output=True, text=True, creationflags=NO_WINDOW,
    )
    rtts = []
    for line in p2.stdout.strip().splitlines():
        if ":" in line:
            c, t = line.split(":", 1)
            if c == "204":
                try:
                    rtts.append(int(float(t) * 1000))
                except Exception:
                    pass
    return {
        "ok": True,
        "exit_ip": kv.get("ip", ""),
        "loc": kv.get("loc", ""),
        "rtt": rtts[-1] if rtts else None,
    }


def lookup_purity(ips, cache):
    need = [ip for ip in set(ips) if ip and ip not in cache]
    if need:
        for i in range(0, len(need), 100):
            chunk = need[i:i + 100]
            try:
                req = urllib.request.Request(
                    "http://ip-api.com/batch?fields=status,countryCode,isp,hosting,proxy,query",
                    data=json.dumps(chunk).encode(),
                    headers={"Content-Type": "application/json"},
                )
                with urllib.request.urlopen(req, timeout=15) as resp:
                    for item in json.loads(resp.read().decode()):
                        q = item.get("query")
                        if q:
                            cache[q] = item
            except Exception:
                pass
    return cache


class RocketRankWinApp:
    def __init__(self, root):
        self.root = root
        self.nodes = []
        self.results = []
        self.q = queue.Queue()
        self.stop_flag = False
        self.sb_proc = None
        self.tmp_dir = None

        os.makedirs(APP_DATA_DIR, exist_ok=True)
        self.history = self._load_json(HISTORY_PATH, {})
        self.purity_cache = self._load_json(PURITY_PATH, {})
        self.settings = self._load_json(SETTINGS_PATH, {})
        saved_lang = self.settings.get("lang")
        self.lang = saved_lang if saved_lang in LANG_CODE_TO_LABEL else detect_system_lang()

        self.root.title(self._t("win_title"))
        self.root.geometry("1020x660")
        self.root.minsize(840, 520)

        self._build_ui()
        self.root.after(150, self._poll_queue)
        self.root.protocol("WM_DELETE_WINDOW", self._on_close)

    def _t(self, key, **kwargs):
        entry = I18N.get(key, {})
        tpl = entry.get(self.lang) or entry.get("en") or key
        return tpl.format(**kwargs) if kwargs else tpl

    def _tier_display(self, tier):
        if tier == "慢":
            return self._t("tier_slow")
        return tier

    def _purity_display(self, hosting, isp):
        prefix = self._t("non_dc") if hosting is False else (self._t("dc") if hosting else "")
        return (prefix + (isp or "")[:18]).strip(" ·")

    def _load_json(self, path, default):
        try:
            with open(path, "r", encoding="utf-8") as f:
                return json.load(f)
        except Exception:
            return default

    def _save_json(self, path, data):
        tmp = path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
        os.replace(tmp, path)

    def _build_ui(self):
        top = ttk.Frame(self.root, padding=12)
        top.pack(fill="x")

        ttk.Label(top, text="RocketRank", font=("Segoe UI", 16, "bold")).pack(side="left")
        self.lbl_subtitle = ttk.Label(top, text=self._t("subtitle"), foreground="#666")
        self.lbl_subtitle.pack(side="left")

        self.btn_export = ttk.Button(top, text=self._t("copy_top6"), command=self._copy_top6, state="disabled")
        self.btn_export.pack(side="right", padx=4)
        self.btn_scan = ttk.Button(top, text=self._t("scan"), command=self._toggle_scan)
        self.btn_scan.pack(side="right", padx=4)

        self.lang_var = tk.StringVar(value=LANG_CODE_TO_LABEL[self.lang])
        self.lang_box = ttk.Combobox(top, textvariable=self.lang_var, values=[lbl for _, lbl in LANG_OPTIONS], width=9, state="readonly")
        self.lang_box.pack(side="right", padx=(4, 8))
        self.lang_box.bind("<<ComboboxSelected>>", self._on_lang_change)

        self.imp_frame = ttk.LabelFrame(self.root, text=self._t("import_frame"), padding=10)
        self.imp_frame.pack(fill="x", padx=12, pady=(0, 8))

        self.sub_var = tk.StringVar()
        ttk.Entry(self.imp_frame, textvariable=self.sub_var).pack(side="left", fill="x", expand=True, padx=(0, 6))
        self.btn_fetch = ttk.Button(self.imp_frame, text=self._t("fetch_sub"), command=self._load_sub_url)
        self.btn_fetch.pack(side="left", padx=2)
        self.btn_import = ttk.Button(self.imp_frame, text=self._t("import_file"), command=self._load_file)
        self.btn_import.pack(side="left", padx=2)

        self.status_var = tk.StringVar(value=self._t("ready"))
        self.prog = ttk.Progressbar(self.root, mode="determinate")
        self.prog.pack(fill="x", padx=12, pady=(0, 4))
        ttk.Label(self.root, textvariable=self.status_var, foreground="#555").pack(anchor="w", padx=14, pady=(0, 6))

        cols = ("tier", "title", "type", "speed", "hz_cf", "rtt", "purity", "ip", "hist")
        self.tree = ttk.Treeview(self.root, columns=cols, show="headings", height=18)
        self.col_specs = [
            ("tier", "col_tier", 62),
            ("title", "col_title", 210),
            ("type", "col_type", 82),
            ("speed", "col_speed", 102),
            ("hz_cf", "col_hz_cf", 100),
            ("rtt", "col_rtt", 72),
            ("purity", "col_purity", 156),
            ("ip", "col_ip", 118),
            ("hist", "col_hist", 96),
        ]
        for key, label_key, w in self.col_specs:
            self.tree.heading(key, text=self._t(label_key))
            self.tree.column(key, width=w, anchor="w" if key in ("title", "purity") else "center")
        self.tree.pack(fill="both", expand=True, padx=12, pady=(0, 10))

        self.tree.bind("<Double-1>", self._copy_selected_uri)

        footer = ttk.Frame(self.root)
        footer.pack(fill="x", padx=14, pady=(0, 8))
        sb_key = "sb_found" if find_singbox() else "sb_missing"
        self.lbl_footer = ttk.Label(footer, text=self._t(sb_key), foreground="#777")
        self.lbl_footer.pack(side="left")
        self.lbl_credit = ttk.Label(footer, text=self._t("dev_credit"), foreground="#999", font=("Segoe UI", 8))
        self.lbl_credit.pack(side="right")

    def _on_lang_change(self, event=None):
        code = LANG_LABEL_TO_CODE.get(self.lang_var.get())
        if not code or code == self.lang:
            return
        self.lang = code
        self.settings["lang"] = code
        self._save_json(SETTINGS_PATH, self.settings)
        self._apply_language()

    def _apply_language(self):
        self.root.title(self._t("win_title"))
        self.lbl_subtitle.config(text=self._t("subtitle"))
        self.btn_export.config(text=self._t("copy_top6"))
        self.btn_scan.config(text=self._t("stop") if self.sb_proc is not None else self._t("scan"))
        self.imp_frame.config(text=self._t("import_frame"))
        self.btn_fetch.config(text=self._t("fetch_sub"))
        self.btn_import.config(text=self._t("import_file"))
        for key, label_key, _ in self.col_specs:
            self.tree.heading(key, text=self._t(label_key))
        sb_key = "sb_found" if find_singbox() else "sb_missing"
        self.lbl_footer.config(text=self._t(sb_key))
        self.lbl_credit.config(text=self._t("dev_credit"))
        if self.results:
            self._render_results(self.results)
        elif self.nodes:
            self._render_initial()
        if self.sb_proc is None and not self.results and not self.nodes:
            self.status_var.set(self._t("ready"))

    def _render_results(self, rows):
        self.tree.delete(*self.tree.get_children())
        for i, r in enumerate(rows):
            self.tree.insert("", "end", iid=str(i), values=(
                self._tier_display(r["tier"]), r["title"], r["type"], f"{r['avg']:.2f}",
                f"{r['hz']:.1f} / {r['cf']:.1f}", f"{r['rtt']}ms" if r["rtt"] else "—",
                self._purity_display(r.get("hosting"), r.get("isp", "")), r["ip"], r["hist"]
            ))

    def _load_sub_url(self):
        url = self.sub_var.get().strip()
        if not url:
            return
        if "://" in url and not url.startswith(("http://", "https://")):
            nodes = parse_subscription_text(url)
            self.nodes = nodes
            self.status_var.set(self._t("parsed", n=len(nodes)))
            self._render_initial()
            return
        self.status_var.set(self._t("fetching"))
        def worker():
            try:
                text = fetch_subscription(url)
                nodes = parse_subscription_text(text)
                self.q.put(("loaded", nodes))
            except Exception as e:
                self.q.put(("error", self._t("fetch_fail", e=e)))
        threading.Thread(target=worker, daemon=True).start()

    def _load_file(self):
        path = filedialog.askopenfilename(title=self._t("file_dlg"), filetypes=[("Text/All", "*.*")])
        if not path:
            return
        with open(path, "r", encoding="utf-8", errors="ignore") as f:
            nodes = parse_subscription_text(f.read())
        self.nodes = nodes
        self.status_var.set(self._t("imported", n=len(nodes)))
        self._render_initial()

    def _render_initial(self):
        self.tree.delete(*self.tree.get_children())
        for i, n in enumerate(self.nodes):
            self.tree.insert("", "end", iid=str(i), values=(self._t("pending"), n["title"], n["type"], "—", "—", "—", "—", "—", "—"))

    def _toggle_scan(self):
        if self.sb_proc is not None:
            self.stop_flag = True
            self._cleanup_sb()
            self.btn_scan.config(text=self._t("scan"))
            self.status_var.set(self._t("stopped"))
            return
        if not self.nodes:
            messagebox.showinfo(self._t("tip_title"), self._t("tip_import_first"))
            return
        sb = find_singbox()
        if not sb:
            messagebox.showerror(self._t("missing_core_title"), self._t("missing_core_msg"))
            return
        self.stop_flag = False
        self.btn_scan.config(text=self._t("stop"))
        threading.Thread(target=self._scan_worker, args=(sb, list(self.nodes)), daemon=True).start()

    def _cleanup_sb(self):
        if self.sb_proc is not None:
            try:
                self.sb_proc.terminate()
                self.sb_proc.wait(timeout=2)
            except Exception:
                try:
                    self.sb_proc.kill()
                except Exception:
                    pass
            self.sb_proc = None
        if self.tmp_dir:
            shutil.rmtree(self.tmp_dir, ignore_errors=True)
            self.tmp_dir = None

    def _scan_worker(self, sb_bin, nodes):
        try:
            iface = detect_physical_interface_win()
            ports = pick_free_ports(len(nodes))
            inbounds, rules, port_map = [], [], {}
            direct_ob = {"type": "direct", "tag": "direct"}
            if iface:
                direct_ob["bind_interface"] = iface
            outbounds = [direct_ob]
            for i, (n, port) in enumerate(zip(nodes, ports)):
                ob = build_outbound(n, f"n{i:03d}", iface=iface)
                if not ob:
                    continue
                inbounds.append({"type": "mixed", "tag": f"in{i:03d}", "listen": "127.0.0.1", "listen_port": port})
                outbounds.append(ob)
                rules.append({"inbound": [f"in{i:03d}"], "outbound": f"n{i:03d}"})
                port_map[i] = port

            cfg = {
                "log": {"level": "error"},
                "dns": {"servers": [{"type": "udp", "tag": "ali", "server": "223.5.5.5", "detour": "direct"}], "final": "ali"},
                "inbounds": inbounds,
                "outbounds": outbounds,
                "route": {"rules": rules, "final": "direct", "default_domain_resolver": "ali"},
            }
            self.tmp_dir = tempfile.mkdtemp(prefix="rocketrank_win_")
            cfg_path = os.path.join(self.tmp_dir, "sb.json")
            with open(cfg_path, "w", encoding="utf-8") as f:
                json.dump(cfg, f)
            self.sb_proc = subprocess.Popen(
                [sb_bin, "run", "-c", cfg_path],
                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, creationflags=NO_WINDOW,
            )
            time.sleep(0.8)

            self.q.put(("status", (0, len(port_map), self._t("phase1", n=len(port_map)))))
            probe_res = {}
            with concurrent.futures.ThreadPoolExecutor(max_workers=min(12, max(len(port_map), 1))) as ex:
                futs = {ex.submit(probe_node, port): idx for idx, port in port_map.items()}
                done = 0
                for fut in concurrent.futures.as_completed(futs):
                    if self.stop_flag:
                        return
                    idx = futs[fut]
                    probe_res[idx] = fut.result()
                    done += 1
                    self.q.put(("status", (done, len(port_map), self._t("prog1", d=done, n=len(port_map)))))

            ok_idxs = [i for i, r in probe_res.items() if r.get("ok")]
            ips = [probe_res[i]["exit_ip"] for i in ok_idxs if probe_res[i].get("exit_ip")]
            self.purity_cache = lookup_purity(ips, self.purity_cache)
            self._save_json(PURITY_PATH, self.purity_cache)

            # Speed test up to 15 lowest-RTT nodes sequentially
            spd_idxs = sorted(ok_idxs, key=lambda i: probe_res[i].get("rtt") or 9999)[:15]
            rows = []
            for step, idx in enumerate(spd_idxs, 1):
                if self.stop_flag:
                    return
                n = nodes[idx]
                port = port_map[idx]
                pr = probe_res[idx]
                hz = curl_download_mbs(port, HETZNER_URL, 4)
                cf = curl_download_mbs(port, CF_SPEED_URL, 5)
                avg = round((hz + cf) / 2.0, 2)
                hkey = f"{n['type']}|{n['host']}:{n['port']}"
                h = self.history.get(hkey, {"samples": []})
                h["samples"] = (h["samples"] + [hz, cf])[-60:]
                self.history[hkey] = h
                p15 = sum(1 for x in h["samples"] if x >= 1.5)
                pct = int(round(p15 / len(h["samples"]) * 100))
                pur = self.purity_cache.get(pr.get("exit_ip", ""), {})
                hosting = pur.get("hosting")
                isp = pur.get("isp") or ""
                tier = "T0" if (avg >= 1.5 and pct >= 45) else ("T1" if avg >= 1.0 else ("慢" if avg < 0.3 else "T2"))
                rows.append({
                    "tier": tier, "title": n["title"], "type": n["type"],
                    "avg": avg, "hz": hz, "cf": cf, "rtt": pr.get("rtt"),
                    "hosting": hosting, "isp": isp, "ip": pr.get("exit_ip", ""),
                    "hist": f"{p15}/{len(h['samples'])} ({pct}%)", "uri": n["uri"],
                })
                self.q.put(("status", (step, len(spd_idxs), self._t("prog2", s=step, t=len(spd_idxs), title=n["title"], avg=avg))))
            self._save_json(HISTORY_PATH, self.history)
            rows.sort(key=lambda r: r["avg"], reverse=True)
            self.q.put(("done", rows))
        except Exception as e:
            self.q.put(("error", str(e)))
        finally:
            self._cleanup_sb()

    def _poll_queue(self):
        try:
            while True:
                kind, payload = self.q.get_nowait()
                if kind == "loaded":
                    self.nodes = payload
                    self.status_var.set(self._t("loaded", n=len(payload)))
                    self._render_initial()
                elif kind == "status":
                    cur, tot, msg = payload
                    self.prog["maximum"] = max(tot, 1)
                    self.prog["value"] = cur
                    self.status_var.set(msg)
                elif kind == "done":
                    self.results = payload
                    self._render_results(payload)
                    self.btn_scan.config(text=self._t("scan"))
                    self.btn_export.config(state="normal" if payload else "disabled")
                    self.status_var.set(self._t("done", n=len(payload)))
                elif kind == "error":
                    self.btn_scan.config(text=self._t("scan"))
                    self.status_var.set(self._t("error", e=payload))
        except queue.Empty:
            pass
        self.root.after(150, self._poll_queue)

    def _copy_top6(self):
        top = [r["uri"] for r in self.results[:6]]
        if not top:
            return
        self.root.clipboard_clear()
        self.root.clipboard_append("\n".join(top))
        self.status_var.set(self._t("copied_top", n=len(top)))

    def _copy_selected_uri(self, event):
        sel = self.tree.selection()
        if not sel:
            return
        idx = int(sel[0])
        if 0 <= idx < len(self.results):
            self.root.clipboard_clear()
            self.root.clipboard_append(self.results[idx]["uri"])
            self.status_var.set(self._t("copied_one", title=self.results[idx]["title"]))

    def _on_close(self):
        self.stop_flag = True
        self._cleanup_sb()
        self.root.destroy()


if __name__ == "__main__":
    root = tk.Tk()
    RocketRankWinApp(root)
    root.mainloop()
