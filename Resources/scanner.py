#!/usr/bin/env python3
"""
RocketRank Scanner Engine
Reads Shadowrocket ServerManager (read-only during scan), launches an isolated
sing-box instance bound directly to the physical network interface (e.g. en0)
to bypass VPN/TUN without disconnecting Shadowrocket, and emits JSONL events.
Never logs or persists passwords, UUIDs-as-secrets, publicKeys, or sub URLs.
"""
import argparse
import collections
import concurrent.futures
from datetime import datetime
import json
import os
import plistlib
import re
import shutil
import signal
import socket
import statistics
import subprocess
import sys
import tempfile
import time
import urllib.parse
import urllib.request
import uuid as uuid_mod

SR_DIR = os.path.expanduser("~/Library/Group Containers/group.com.liguangming.Shadowrocket")
SR_PATH = os.path.join(SR_DIR, "ServerManager")
SR_META_PATH = os.path.join(SR_DIR, "ServerManager.meta")
SR_NOTIFY_PATH = os.path.join(SR_DIR, "DLWServerNotify.nosync")

APP_DATA_DIR = os.path.expanduser("~/Library/Application Support/RocketRank")
HISTORY_PATH = os.path.join(APP_DATA_DIR, "history.json")
PURITY_CACHE_PATH = os.path.join(APP_DATA_DIR, "purity_cache.json")
BACKUP_DIR = os.path.join(APP_DATA_DIR, "backups")

HETZNER_URL = "https://ash-speed.hetzner.com/100MB.bin"
CF_SPEED_URL = "https://speed.cloudflare.com/__down?bytes=5000000"
UA = "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"

PURITY_TTL_SEC = 7 * 24 * 3600
MAX_HISTORY_SAMPLES = 60

_sb_proc = None
_tmp_dir = None
_stop_requested = False


def _detect_lang():
    for env_k in ("ROCKETRANK_LANG", "LC_ALL", "LANG"):
        val = (os.environ.get(env_k) or "").lower()
        if val.startswith("zh"):
            return "zh"
        if val.startswith("ja"):
            return "ja"
        if val.startswith("fr"):
            return "fr"
        if val.startswith("es"):
            return "es"
        if val.startswith("en"):
            return "en"
    return "en"


_LANG = _detect_lang()

_STRS = {
    "no_singbox": {
        "zh": "未找到内置 sing-box 内核",
        "en": "Bundled sing-box binary not found",
        "fr": "Binaire sing-box intégré introuvable",
        "es": "No se encontró el binario sing-box integrado",
        "ja": "内蔵 sing-box バイナリが見つかりません",
    },
    "no_sr": {
        "zh": "找不到 Shadowrocket 数据文件：{path}",
        "en": "Shadowrocket data file not found: {path}",
        "fr": "Fichier Shadowrocket introuvable : {path}",
        "es": "Archivo de Shadowrocket no encontrado: {path}",
        "ja": "Shadowrocket のデータファイルが見つかりません：{path}",
    },
    "sb_check_fail": {
        "zh": "sing-box 配置校验失败: {err}",
        "en": "sing-box config validation failed: {err}",
        "fr": "Échec de validation sing-box : {err}",
        "es": "Error al validar config de sing-box: {err}",
        "ja": "sing-box 設定の検証に失敗しました：{err}",
    },
    "sb_start_fail": {
        "zh": "sing-box 启动失败: {err}",
        "en": "sing-box failed to start: {err}",
        "fr": "Échec du démarrage de sing-box : {err}",
        "es": "Error al iniciar sing-box: {err}",
        "ja": "sing-box の起動に失敗しました：{err}",
    },
    "active_err": {
        "zh": "无法连接当前代理端口",
        "en": "Cannot reach active proxy port",
        "fr": "Impossible de joindre le port proxy actif",
        "es": "No se puede conectar al puerto proxy activo",
        "ja": "現在のプロキシポートに接続できません",
    },
    "scan_start": {
        "zh": "绑定物理网卡 {iface} 直连扫描（不中断 VPN）...",
        "en": "Scanning directly via {iface} (VPN stays connected)...",
        "fr": "Scan direct via {iface} (VPN maintenu)...",
        "es": "Escaneo directo vía {iface} (sin cortar VPN)...",
        "ja": "物理NIC {iface} に直結してスキャン中（VPN維持）...",
    },
    "phase_conn": {
        "zh": "第 1 阶段：探测 {total} 个节点连通性、延迟与出口 IP...",
        "en": "Phase 1: Probing {total} nodes for reachability, RTT & exit IP...",
        "fr": "Phase 1 : Test de {total} nœuds (latence et IP de sortie)...",
        "es": "Fase 1: Probando {total} nodos (latencia e IP de salida)...",
        "ja": "フェーズ1：{total} ノードの疎通・遅延・出口IPを確認中...",
    },
    "prog_conn": {
        "zh": "连通性 {cur}/{total} · {title}",
        "en": "Probe {cur}/{total} · {title}",
        "fr": "Sonde {cur}/{total} · {title}",
        "es": "Sondeo {cur}/{total} · {title}",
        "ja": "疎通 {cur}/{total} · {title}",
    },
    "phase_purity": {
        "zh": "第 2 阶段：核验 {total} 个独立出口 IP 纯净度...",
        "en": "Phase 2: Checking purity for {total} unique exit IPs...",
        "fr": "Phase 2 : Vérification de la pureté de {total} IP uniques...",
        "es": "Fase 2: Verificando pureza de {total} IP únicas...",
        "ja": "フェーズ2：{total} 個の出口IPの純度を確認中...",
    },
    "phase_speed": {
        "zh": "第 3 阶段：串行双源测速（第 {rnum}/{rounds} 轮，共 {total} 个节点）...",
        "en": "Phase 3: Sequential dual-CDN speed test (round {rnum}/{rounds}, {total} nodes)...",
        "fr": "Phase 3 : Test de débit séquentiel double CDN (tour {rnum}/{rounds}, {total} nœuds)...",
        "es": "Fase 3: Prueba de velocidad doble CDN secuencial (ronda {rnum}/{rounds}, {total} nodos)...",
        "ja": "フェーズ3：直列デュアルCDN速度計測（第{rnum}/{rounds}回・{total}件）...",
    },
    "prog_speed": {
        "zh": "测速 {step}/{total} · {title} → HZ {hz:.2f} / CF {cf:.2f} MB/s",
        "en": "Speed {step}/{total} · {title} → HZ {hz:.2f} / CF {cf:.2f} MB/s",
        "fr": "Débit {step}/{total} · {title} → HZ {hz:.2f} / CF {cf:.2f} MB/s",
        "es": "Vel. {step}/{total} · {title} → HZ {hz:.2f} / CF {cf:.2f} MB/s",
        "ja": "計測 {step}/{total} · {title} → HZ {hz:.2f} / CF {cf:.2f} MB/s",
    },
    "phase_ai": {
        "zh": "第 4 阶段：检测 {total} 个节点的 Gemini / OpenAI 解锁与 Scamalytics...",
        "en": "Phase 4: Checking Gemini / OpenAI unlock & Scamalytics for {total} nodes...",
        "fr": "Phase 4 : Test Gemini / OpenAI et Scamalytics pour {total} nœuds...",
        "es": "Fase 4: Comprobando Gemini / OpenAI y Scamalytics en {total} nodos...",
        "ja": "フェーズ4：{total} ノードの Gemini / OpenAI 判定と Scamalytics を確認中...",
    },
    "node_not_found": {
        "zh": "未在 Shadowrocket 中找到该节点",
        "en": "Node not found in Shadowrocket",
        "fr": "Nœud introuvable dans Shadowrocket",
        "es": "Nodo no encontrado en Shadowrocket",
        "ja": "Shadowrocket 内に該当ノードが見つかりません",
    },
    "selected_ok": {
        "zh": "已选中「{title}」并重启 Shadowrocket 界面。请点一下 Shadowrocket 开关（关→开）让底层隧道生效。",
        "en": "Selected \"{title}\" and relaunched Shadowrocket. Toggle Shadowrocket off→on to apply.",
        "fr": "« {title} » sélectionné et Shadowrocket relancé. Désactivez puis réactivez l'interrupteur.",
        "es": "«{title}» seleccionado y Shadowrocket reiniciado. Apague y encienda el interruptor.",
        "ja": "「{title}」を選択して Shadowrocket を再起動しました。スイッチを入れ直して反映してください。",
    },
    "pin_empty": {
        "zh": "没有要置顶的节点",
        "en": "No nodes to pin",
        "fr": "Aucun nœud à épingler",
        "es": "No hay nodos para fijar",
        "ja": "固定するノードがありません",
    },
    "pin_no_uuid_cls": {
        "zh": "未找到有效的 Shadowrocket 节点 UUID 结构",
        "en": "Valid Shadowrocket UUID class not found",
        "fr": "Structure UUID Shadowrocket valide introuvable",
        "es": "No se encontró estructura UUID válida en Shadowrocket",
        "ja": "有効な Shadowrocket UUID 構造が見つかりません",
    },
    "pin_unmatched": {
        "zh": "未匹配到可置顶的节点",
        "en": "No matching nodes found to pin",
        "fr": "Aucun nœud correspondant à épingler",
        "es": "No se encontraron nodos coincidentes para fijar",
        "ja": "固定対象に一致するノードがありません",
    },
    "pin_ok": {
        "zh": "已置顶 {count} 个今日推荐节点并折叠订阅。请在 Shadowrocket 开关（关→开）切换生效。",
        "en": "Pinned {count} recommended nodes and folded subscriptions. Toggle Shadowrocket off→on.",
        "fr": "{count} nœuds recommandés épinglés et abonnements repliés. Relancez l'interrupteur Shadowrocket.",
        "es": "Se fijaron {count} nodos recomendados y se plegaron las suscripciones. Reinicie el interruptor.",
        "ja": "おすすめ {count} ノードを固定し購読を折りたたみました。Shadowrocket のスイッチを入れ直してください。",
    },
}


def tr(key: str, **kwargs) -> str:
    entry = _STRS.get(key, {})
    tpl = entry.get(_LANG) or entry.get("en") or key
    return tpl.format(**kwargs) if kwargs else tpl


def emit(event: str, **kwargs):
    payload = {"event": event, **kwargs}
    sys.stdout.write(json.dumps(payload, ensure_ascii=False) + "\n")
    sys.stdout.flush()


def cleanup():
    global _sb_proc, _tmp_dir
    if _sb_proc is not None:
        try:
            _sb_proc.terminate()
            _sb_proc.wait(timeout=3)
        except Exception:
            try:
                _sb_proc.kill()
            except Exception:
                pass
        _sb_proc = None
    if _tmp_dir is not None:
        try:
            shutil.rmtree(_tmp_dir, ignore_errors=True)
        except Exception:
            pass
        _tmp_dir = None


def _handle_signal(signum, frame):
    global _stop_requested
    _stop_requested = True
    cleanup()
    sys.exit(130)


signal.signal(signal.SIGTERM, _handle_signal)
signal.signal(signal.SIGINT, _handle_signal)


def ensure_dirs():
    os.makedirs(APP_DATA_DIR, exist_ok=True)
    os.makedirs(BACKUP_DIR, exist_ok=True)


def find_singbox_bin(explicit=None):
    if explicit and os.path.isfile(explicit) and os.access(explicit, os.X_OK):
        return explicit
    here = os.path.dirname(os.path.abspath(__file__))
    cand = os.path.join(here, "sing-box")
    if os.path.isfile(cand) and os.access(cand, os.X_OK):
        return cand
    found = shutil.which("sing-box")
    if found:
        return found
    raise FileNotFoundError(tr("no_singbox"))


def detect_physical_interface():
    """Find active non-TUN physical interface with an IPv4 address (e.g. en0)."""
    candidates = []
    try:
        out = subprocess.check_output(["netstat", "-rn", "-f", "inet"], text=True, stderr=subprocess.DEVNULL)
        for line in out.splitlines():
            parts = line.split()
            if len(parts) >= 4 and parts[0] == "default":
                iface = parts[3]
                if not iface.startswith(("utun", "lo", "gif", "stf", "bridge", "awdl", "llw")):
                    if iface not in candidates:
                        candidates.append(iface)
    except Exception:
        pass
    for fallback in ("en0", "en1", "en2", "en3", "en4", "en5"):
        if fallback not in candidates:
            candidates.append(fallback)
    for iface in candidates:
        try:
            out = subprocess.check_output(["ifconfig", iface], text=True, stderr=subprocess.DEVNULL)
            if "status: active" in out and "inet " in out:
                return iface
        except Exception:
            continue
    return "en0"


def detect_system_http_proxy():
    try:
        out = subprocess.check_output(["scutil", "--proxy"], text=True, stderr=subprocess.DEVNULL)
        en = re.search(r"HTTPEnable\s*:\s*(\d+)", out)
        host = re.search(r"HTTPProxy\s*:\s*(\S+)", out)
        port = re.search(r"HTTPPort\s*:\s*(\d+)", out)
        if en and en.group(1) == "1" and host and port:
            return f"http://{host.group(1)}:{port.group(1)}"
    except Exception:
        pass
    return None


def load_json(path, default):
    try:
        if os.path.isfile(path):
            with open(path, "r", encoding="utf-8") as f:
                return json.load(f)
    except Exception:
        pass
    return default


def save_json(path, obj):
    ensure_dirs()
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(obj, f, ensure_ascii=False, indent=2)
    os.replace(tmp, path)


def read_active_uuid():
    for path, skip in ((SR_META_PATH, 1), (SR_NOTIFY_PATH, 0)):
        try:
            with open(path, "rb") as f:
                raw = f.read()
            if skip and len(raw) > 1:
                raw = raw[1:]
            s = raw.decode("utf-8", errors="ignore").strip()
            if len(s) >= 32:
                return s
        except Exception:
            pass
    return ""


def parse_mult(title):
    m = re.search(r"\*(\d+(?:\.\d+)?)\s*(?:倍|x|X)", title or "")
    return float(m.group(1)) if m else 1.0


def map_fp(profile):
    if not profile or profile == "$null":
        return "chrome"
    p = str(profile).lower()
    for k in ("chrome", "ios", "safari", "firefox", "edge", "android", "random"):
        if k in p:
            return k
    return "chrome"


def node_history_key(node):
    return f"{node['type']}|{node['host']}:{node['port']}|{node['sni']}"


SNAPSHOT_PATH = os.path.join(APP_DATA_DIR, "ServerManager.snapshot")


def resolve_server_manager_path(for_write=False):
    if for_write:
        return SR_PATH
    try:
        with open(SR_PATH, "rb"):
            return SR_PATH, False
    except PermissionError:
        if os.path.isfile(SNAPSHOT_PATH):
            return SNAPSHOT_PATH, True
        raise
    except FileNotFoundError:
        if os.path.isfile(SNAPSHOT_PATH):
            return SNAPSHOT_PATH, True
        raise


def load_shadowrocket_nodes():
    sr_path, using_snapshot = resolve_server_manager_path(for_write=False)
    if not os.path.isfile(sr_path):
        raise FileNotFoundError(tr("no_sr", path=sr_path))
    with open(sr_path, "rb") as f:
        data = plistlib.loads(f.read())
    objs = data["$objects"]
    root = objs[data["$top"]["root"].data]
    arr = root["NS.objects"]

    def resolve(ref):
        return objs[ref.data] if isinstance(ref, plistlib.UID) else ref

    active_uuid = read_active_uuid()
    nodes = []
    subs = []
    for idx, ref in enumerate(arr):
        o = resolve(ref)
        if not isinstance(o, dict):
            continue
        t = str(resolve(o.get("type")) or "")
        if t == "Subscribe":
            host = str(resolve(o.get("host")) or "")
            dom = urllib.parse.urlparse(host).netloc or host
            subs.append({"name": dom, "folded": bool(resolve(o.get("folded")))})
            continue
        title = str(resolve(o.get("title")) or "")
        flag = str(resolve(o.get("flag")) or "")
        host = str(resolve(o.get("host")) or "")
        port = int(resolve(o.get("port")) or 0)
        pw = str(resolve(o.get("password")) or "")
        peer = resolve(o.get("peer"))
        sni = str(peer) if peer and peer != "$null" else host
        sdata = resolve(o.get("data"))
        sdata_str = str(sdata) if sdata and sdata != "$null" else ""
        is_pinned = (sdata_str == "")
        sub_dom = urllib.parse.urlparse(sdata_str).netloc if sdata_str.startswith("http") else ("本地置顶" if is_pinned else "其他")
        u_obj = resolve(o.get("uuid"))
        node_uuid = u_obj.get("NS.string", "") if isinstance(u_obj, dict) else str(u_obj or "")
        old_ping = int(resolve(o.get("ping")) or 0)
        tls = bool(resolve(o.get("tls")))
        xtls = int(resolve(o.get("xtls")) or 0)
        ai = bool(resolve(o.get("allowInsecure")))
        tls_prof = resolve(o.get("tlsProfile"))
        pk = resolve(o.get("publicKey"))
        sid = resolve(o.get("shortId"))
        method = str(resolve(o.get("method")) or "")
        obfs = str(resolve(o.get("obfs")) or "")
        supported = t in ("VLESS", "AnyTLS", "Trojan", "Shadowsocks")

        nodes.append({
            "index": idx,
            "uuid": node_uuid,
            "title": title,
            "type": t,
            "flag": flag,
            "host": host,
            "port": port,
            "sni": sni,
            "is_pinned": is_pinned,
            "sub_name": sub_dom,
            "is_active": (node_uuid == active_uuid and active_uuid != ""),
            "mult": parse_mult(title),
            "old_ping": old_ping,
            "supported": supported,
            # internal-only secret fields (stripped before emitting JSON!)
            "_password": pw,
            "_tls": tls,
            "_xtls": xtls,
            "_allow_insecure": ai,
            "_tls_profile": str(tls_prof) if tls_prof and tls_prof != "$null" else "",
            "_public_key": str(pk) if pk and pk != "$null" else "",
            "_short_id": str(sid) if sid and sid != "$null" else "",
            "_method": method,
            "_obfs": obfs,
        })
    return nodes, subs, active_uuid


def public_node_view(n, history=None, purity_cache=None):
    hk = node_history_key(n)
    h = (history or {}).get(hk, {})
    samples = h.get("samples", [])
    hourly_raw = h.get("hourly", {})
    hourly_med = {}
    hours_pass15 = 0
    for hr_k, arr in hourly_raw.items():
        if arr:
            med = round(statistics.median(arr), 2)
            hourly_med[str(hr_k)] = med
            if med >= 1.5:
                hours_pass15 += 1
    last_ip = h.get("last_ip", "")
    pur = (purity_cache or {}).get(last_ip, {}) if last_ip else {}
    h_med = round(statistics.median(samples), 2) if samples else None
    h_mean = round(statistics.mean(samples), 2) if samples else None
    h_pass15 = sum(1 for v in samples if v >= 1.5)
    h_zeros = sum(1 for v in samples if v == 0.0)
    return {
        "uuid": n["uuid"],
        "hkey": hk,
        "title": n["title"],
        "type": n["type"],
        "flag": n["flag"],
        "sub_name": n["sub_name"],
        "is_pinned": n["is_pinned"],
        "is_active": n["is_active"],
        "mult": n["mult"],
        "old_ping": n["old_ping"],
        "supported": n["supported"],
        "last_ip": last_ip,
        "hist_count": len(samples),
        "hist_med_mbs": h_med,
        "hist_mean_mbs": h_mean,
        "hist_pass15": h_pass15,
        "hist_pass15_pct": round(h_pass15 / len(samples) * 100) if samples else None,
        "hist_zeros": h_zeros,
        "hourly_med": hourly_med,
        "hours_tested": len(hourly_med),
        "hours_pass15": hours_pass15,
        "cached_scam": pur.get("scam"),
        "cached_pc_risk": pur.get("pc_risk"),
        "cached_pc_type": pur.get("pc_type"),
        "cached_hosting": pur.get("ipapi_hosting"),
        "cached_isp": pur.get("isp"),
        "cached_cc": pur.get("countryCode"),
    }


def build_outbound(node, tag, iface):
    t = node["type"]
    if t == "VLESS":
        ob = {
            "type": "vless",
            "tag": tag,
            "server": node["host"],
            "server_port": node["port"],
            "uuid": node["_password"],
            "bind_interface": iface,
            "domain_resolver": "ali",
            "tls": {
                "enabled": True,
                "server_name": node["sni"],
                "utls": {"enabled": True, "fingerprint": map_fp(node["_tls_profile"])},
            },
        }
        if node["_xtls"] == 2:
            ob["flow"] = "xtls-rprx-vision"
        if node["_public_key"]:
            ob["tls"]["reality"] = {
                "enabled": True,
                "public_key": node["_public_key"],
                "short_id": node["_short_id"],
            }
        if node["_allow_insecure"]:
            ob["tls"]["insecure"] = True
        return ob
    if t == "AnyTLS":
        return {
            "type": "anytls",
            "tag": tag,
            "server": node["host"],
            "server_port": node["port"],
            "password": node["_password"],
            "bind_interface": iface,
            "domain_resolver": "ali",
            "tls": {
                "enabled": True,
                "server_name": node["sni"],
                "insecure": node["_allow_insecure"],
            },
        }
    if t == "Trojan":
        return {
            "type": "trojan",
            "tag": tag,
            "server": node["host"],
            "server_port": node["port"],
            "password": node["_password"],
            "bind_interface": iface,
            "domain_resolver": "ali",
            "tls": {
                "enabled": True,
                "server_name": node["sni"],
                "insecure": node["_allow_insecure"],
            },
        }
    if t == "Shadowsocks":
        return {
            "type": "shadowsocks",
            "tag": tag,
            "server": node["host"],
            "server_port": node["port"],
            "method": node["_method"] or "aes-128-gcm",
            "password": node["_password"],
            "bind_interface": iface,
            "domain_resolver": "ali",
        }
    return None


def pick_free_ports(count):
    socks = []
    ports = []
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


def start_singbox(nodes, sb_bin, iface):
    global _sb_proc, _tmp_dir
    ports = pick_free_ports(len(nodes))
    inbounds = []
    outbounds = [{"type": "direct", "tag": "direct", "bind_interface": iface}]
    rules = []
    port_map = {}

    for i, (n, port) in enumerate(zip(nodes, ports)):
        tag = f"n{i:03d}"
        in_tag = f"in{i:03d}"
        ob = build_outbound(n, tag, iface)
        if ob is None:
            continue
        inbounds.append({"type": "mixed", "tag": in_tag, "listen": "127.0.0.1", "listen_port": port})
        outbounds.append(ob)
        rules.append({"inbound": [in_tag], "outbound": tag})
        port_map[n["uuid"]] = port

    cfg = {
        "log": {"level": "error"},
        "dns": {
            "servers": [
                {"type": "udp", "tag": "ali", "server": "223.5.5.5", "detour": "direct"},
                {"type": "udp", "tag": "dnspod", "server": "119.29.29.29", "detour": "direct"},
            ],
            "final": "ali",
        },
        "inbounds": inbounds,
        "outbounds": outbounds,
        "route": {"rules": rules, "final": "direct", "default_domain_resolver": "ali"},
    }
    _tmp_dir = tempfile.mkdtemp(prefix="rocketrank_")
    cfg_path = os.path.join(_tmp_dir, "sb.json")
    with open(cfg_path, "w", encoding="utf-8") as f:
        json.dump(cfg, f)
    os.chmod(cfg_path, 0o600)

    chk = subprocess.run([sb_bin, "check", "-c", cfg_path], capture_output=True, text=True)
    if chk.returncode != 0:
        raise RuntimeError(tr("sb_check_fail", err=(chk.stderr or chk.stdout)[:200]))

    _sb_proc = subprocess.Popen(
        [sb_bin, "run", "-c", cfg_path],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.PIPE,
    )
    # Wait up to 4s for first port to listen
    sample_port = next(iter(port_map.values()), None)
    if sample_port:
        deadline = time.time() + 4.0
        while time.time() < deadline:
            if _sb_proc.poll() is not None:
                err = _sb_proc.stderr.read().decode("utf-8", errors="ignore")[:200]
                raise RuntimeError(tr("sb_start_fail", err=err))
            try:
                with socket.create_connection(("127.0.0.1", sample_port), timeout=0.2):
                    break
            except OSError:
                time.sleep(0.08)
    return port_map


def probe_trace_and_rtt(port, timeout=7):
    proxy = f"http://127.0.0.1:{port}"
    p = subprocess.run(
        ["curl", "-sS", "--max-time", str(timeout), "-x", proxy, "https://1.1.1.1/cdn-cgi/trace"],
        capture_output=True, text=True,
    )
    if p.returncode != 0 or "ip=" not in p.stdout:
        return {"ok": False, "err": (p.stderr or f"rc={p.returncode}").strip()[:80]}
    kv = dict(line.split("=", 1) for line in p.stdout.strip().splitlines() if "=" in line)
    p2 = subprocess.run(
        [
            "curl", "-sS", "--max-time", "8", "-x", proxy, "-o", "/dev/null",
            "-w", "%{http_code}:%{time_total}\n", "https://cp.cloudflare.com/generate_204",
            "-o", "/dev/null", "-w", "%{http_code}:%{time_total}\n", "https://cp.cloudflare.com/generate_204",
            "-o", "/dev/null", "-w", "%{http_code}:%{time_total}\n", "https://cp.cloudflare.com/generate_204",
        ],
        capture_output=True, text=True,
    )
    rtts = []
    if p2.returncode == 0:
        for line in p2.stdout.strip().splitlines():
            if ":" in line:
                c, t = line.split(":", 1)
                if c == "204":
                    try:
                        rtts.append(int(float(t) * 1000))
                    except Exception:
                        pass
    warm_ms = sorted(rtts[1:])[0] if len(rtts) >= 3 else (rtts[1] if len(rtts) == 2 else (rtts[0] if rtts else None))
    return {
        "ok": True,
        "exit_ip": kv.get("ip", ""),
        "cf_loc": kv.get("loc", ""),
        "cf_colo": kv.get("colo", ""),
        "warm_ms": warm_ms,
    }


def speed_download_mbs(port, url, max_time=4):
    proxy = f"http://127.0.0.1:{port}"
    p = subprocess.run(
        [
            "curl", "-sS", "--max-time", str(max_time), "-x", proxy, "-o", "/dev/null",
            "-w", "%{http_code}|%{size_download}|%{time_starttransfer}|%{time_total}|%{speed_download}",
            url,
        ],
        capture_output=True, text=True,
    )
    parts = p.stdout.strip().split("|")
    if len(parts) == 5 and parts[0] == "200" and float(parts[1]) > 0:
        sz, ttfb, tot, spd = map(float, parts[1:])
        xt = max(tot - ttfb, 0.05)
        return round(spd / 1e6, 2), round((sz / xt) / 1e6, 2)
    return 0.0, 0.0


def check_ai_unlock(port):
    proxy = f"http://127.0.0.1:{port}"
    # Gemini
    pg = subprocess.run(
        ["curl", "-sSL", "--max-time", "6", "-x", proxy, "-A", UA, "-o", "/dev/null",
         "-w", "%{http_code}|%{url_effective}", "https://gemini.google.com/app"],
        capture_output=True, text=True,
    )
    gem = "ERR"
    if pg.returncode == 0 and "|" in pg.stdout:
        c, eff = pg.stdout.strip().split("|", 1)
        if "faq" in eff.lower() or "not-supported" in eff.lower() or "sorry" in eff.lower():
            gem = "NO"
        elif c in ("200", "302"):
            gem = "OK"
        else:
            gem = c
    # OpenAI
    po = subprocess.run(
        ["curl", "-sS", "--max-time", "5", "-x", proxy, "-o", "/dev/null",
         "-w", "%{http_code}", "https://api.openai.com/v1/models"],
        capture_output=True, text=True,
    )
    co = po.stdout.strip() if po.returncode == 0 else "ERR"
    oai = "OK" if co == "401" else ("NO" if co == "403" else co)
    return gem, oai


def fetch_purity_for_ips(ips, purity_cache, fetch_scam_ips=None):
    now = time.time()
    need = [ip for ip in sorted(set(ips)) if ip and (now - purity_cache.get(ip, {}).get("ts", 0) > PURITY_TTL_SEC)]
    sys_proxy = detect_system_http_proxy()
    opener = urllib.request.build_opener(
        urllib.request.ProxyHandler({"http": sys_proxy, "https": sys_proxy})
    ) if sys_proxy else urllib.request.build_opener()

    if need:
        # 1. ip-api.com batch
        fields = "status,countryCode,city,isp,org,as,mobile,proxy,hosting,query"
        for i in range(0, len(need), 100):
            chunk = need[i:i + 100]
            try:
                req = urllib.request.Request(
                    f"http://ip-api.com/batch?fields={fields}",
                    data=json.dumps(chunk).encode(),
                    headers={"Content-Type": "application/json", "User-Agent": "curl/8.4.0"},
                )
                with opener.open(req, timeout=15) as resp:
                    arr = json.loads(resp.read().decode())
                for item in arr:
                    ip = item.get("query")
                    if not ip:
                        continue
                    cur = purity_cache.get(ip, {})
                    cur.update({
                        "ts": now,
                        "countryCode": item.get("countryCode", ""),
                        "city": item.get("city", ""),
                        "isp": item.get("isp", ""),
                        "org": item.get("org", ""),
                        "as": item.get("as", ""),
                        "ipapi_hosting": item.get("hosting"),
                        "ipapi_proxy": item.get("proxy"),
                        "ipapi_mobile": item.get("mobile"),
                    })
                    purity_cache[ip] = cur
            except Exception:
                pass

        # 2. proxycheck.io POST batch
        for i in range(0, len(need), 20):
            chunk = need[i:i + 20]
            try:
                data = urllib.parse.urlencode({"ips": ",".join(chunk)}).encode()
                req = urllib.request.Request(
                    "https://proxycheck.io/v2/?vpn=1&asn=1&risk=1",
                    data=data,
                    headers={"User-Agent": "curl/8.4.0"},
                )
                with opener.open(req, timeout=18) as resp:
                    obj = json.loads(resp.read().decode())
                for ip in chunk:
                    if ip in obj and isinstance(obj[ip], dict):
                        p = obj[ip]
                        cur = purity_cache.get(ip, {"ts": now})
                        cur.update({
                            "ts": now,
                            "pc_type": p.get("type"),
                            "pc_risk": p.get("risk"),
                            "pc_proxy": p.get("proxy"),
                        })
                        if not cur.get("isp") and p.get("provider"):
                            cur["isp"] = p.get("provider")
                        if not cur.get("countryCode") and p.get("isocode"):
                            cur["countryCode"] = p.get("isocode")
                        purity_cache[ip] = cur
            except Exception:
                pass

    # 3. Scamalytics (only for top requested IPs missing scam score)
    scam_targets = [ip for ip in (fetch_scam_ips or []) if ip and (purity_cache.get(ip, {}).get("scam") is None or now - purity_cache.get(ip, {}).get("scam_ts", 0) > PURITY_TTL_SEC)]
    for ip in sorted(set(scam_targets))[:10]:
        try:
            req = urllib.request.Request(
                f"https://scamalytics.com/ip/{ip}",
                headers={"User-Agent": UA},
            )
            with opener.open(req, timeout=7) as resp:
                html = resp.read().decode("utf-8", errors="ignore")
            m = re.search(r"Fraud Score:\s*(\d+)", html)
            if m:
                cur = purity_cache.get(ip, {"ts": now})
                cur["scam"] = int(m.group(1))
                cur["scam_ts"] = now
                purity_cache[ip] = cur
        except Exception:
            pass

    save_json(PURITY_CACHE_PATH, purity_cache)
    return purity_cache


def compute_score_and_tier(item):
    if not item.get("ok"):
        return 0.0, "断"
    cur_mbs = item.get("cur_mbs", 0.0)
    med_mbs = item.get("hist_med_mbs")
    pass_pct = item.get("hist_pass15_pct")
    rtt = item.get("warm_ms") or 999
    scam = item.get("scam")
    pc_risk = item.get("pc_risk")
    hosting = item.get("ipapi_hosting")
    gem = item.get("gemini", "")
    oai = item.get("openai", "")

    # Blended speed (current scan 55% + historical median 45% if history exists)
    eff_mbs = (0.55 * cur_mbs + 0.45 * med_mbs) if med_mbs is not None else cur_mbs
    spd_pts = min(eff_mbs, 4.5) / 4.5 * 46.0
    stab_pts = ((pass_pct / 100.0) * 18.0) if pass_pct is not None else (min(cur_mbs / 2.0, 1.0) * 12.0)
    lat_pts = max(0.0, 1.0 - min(rtt, 350) / 350.0) * 14.0
    if scam is not None and scam == 0 and hosting is False:
        pur_pts = 14.0
    elif pc_risk == 0:
        pur_pts = 12.0
    elif scam is not None and scam <= 5:
        pur_pts = 8.0
    else:
        pur_pts = 3.0
    ai_pts = (4.0 if gem == "OK" else 0.0) + (4.0 if oai == "OK" else 0.0)
    if item.get("mult", 1.0) > 1.2:
        spd_pts = max(0.0, spd_pts - 4.0)
    score = round(spd_pts + stab_pts + lat_pts + pur_pts + ai_pts, 1)

    if cur_mbs < 0.3 and (med_mbs is None or med_mbs < 0.5):
        tier = "慢"
    elif (cur_mbs >= 1.5 and (pass_pct is None or pass_pct >= 45)) or (score >= 65 and cur_mbs >= 1.2):
        tier = "T0"
    elif cur_mbs >= 1.0 or (score >= 52 and (scam == 0 or pc_risk == 0) and gem == "OK"):
        tier = "T1"
    else:
        tier = "T2"
    return score, tier


def select_smart_candidates(all_nodes):
    supported = [n for n in all_nodes if n["supported"]]
    chosen = []
    seen_uuids = set()
    # Always include all pinned nodes first
    for n in supported:
        if n["is_pinned"] and n["uuid"] not in seen_uuids:
            chosen.append(n)
            seen_uuids.add(n["uuid"])
    # Exclude duplicates by host:port+sni of pinned nodes
    pinned_keys = {node_history_key(n) for n in chosen}
    # Add diverse candidates from subscription (prioritize JP/TW/US/HK/SG/KR, max 4 per flag, up to 18 extra)
    pref_flags = ("US", "TW", "JP", "HK", "SG", "KR")
    flag_counts = collections.Counter()
    extras = []
    for n in supported:
        if n["is_pinned"] or node_history_key(n) in pinned_keys:
            continue
        if n["flag"] in pref_flags and flag_counts[n["flag"]] < 3:
            extras.append(n)
            flag_counts[n["flag"]] += 1
            if len(extras) >= 18:
                break
    return chosen + extras


def cmd_list(args):
    ensure_dirs()
    nodes, subs, active_uuid = load_shadowrocket_nodes()
    history = load_json(HISTORY_PATH, {})
    purity_cache = load_json(PURITY_CACHE_PATH, {})
    iface = detect_physical_interface()
    views = [public_node_view(n, history, purity_cache) for n in nodes]
    pinned = [v for v in views if v["is_pinned"]]
    emit(
        "list",
        interface=iface,
        active_uuid=active_uuid,
        total_nodes=len(nodes),
        pinned_count=len(pinned),
        subs=subs,
        nodes=views,
        proxy_detected=bool(detect_system_http_proxy()),
    )


def cmd_check_active(args):
    sys_proxy = detect_system_http_proxy() or "http://127.0.0.1:1082"
    p = subprocess.run(
        ["curl", "-sS", "--max-time", "5", "-x", sys_proxy, "https://1.1.1.1/cdn-cgi/trace"],
        capture_output=True, text=True,
    )
    if p.returncode == 0 and "ip=" in p.stdout:
        kv = dict(line.split("=", 1) for line in p.stdout.strip().splitlines() if "=" in line)
        emit("active", ok=True, ip=kv.get("ip", ""), loc=kv.get("loc", ""), colo=kv.get("colo", ""), active_uuid=read_active_uuid())
    else:
        emit("active", ok=False, err=tr("active_err"), active_uuid=read_active_uuid())


def cmd_scan(args):
    ensure_dirs()
    mode = args.mode
    sb_bin = find_singbox_bin(args.singbox)
    iface = detect_physical_interface()
    all_nodes, subs, active_uuid = load_shadowrocket_nodes()
    history = load_json(HISTORY_PATH, {})
    purity_cache = load_json(PURITY_CACHE_PATH, {})

    if mode == "pinned":
        targets = [n for n in all_nodes if n["is_pinned"] and n["supported"]]
        if not targets:
            targets = select_smart_candidates(all_nodes)[:8]
        rounds = 2
        do_cf = True
    elif mode == "smart":
        targets = select_smart_candidates(all_nodes)
        rounds = 1
        do_cf = True
    else:  # full
        targets = [n for n in all_nodes if n["supported"]]
        rounds = 1
        do_cf = True

    emit("start", mode=mode, interface=iface, total=len(targets), active_uuid=active_uuid, msg=tr("scan_start", iface=iface))

    try:
        port_map = start_singbox(targets, sb_bin, iface)
        valid_targets = [n for n in targets if n["uuid"] in port_map]
        results_map = {}

        # Phase 1: Connectivity + warm RTT + Exit IP (parallel!)
        emit("phase", phase="connectivity", msg=tr("phase_conn", total=len(valid_targets)))
        done = 0
        workers = 16 if len(valid_targets) > 20 else min(8, max(len(valid_targets), 1))
        with concurrent.futures.ThreadPoolExecutor(max_workers=workers) as ex:
            futs = {ex.submit(probe_trace_and_rtt, port_map[n["uuid"]]): n for n in valid_targets}
            for fut in concurrent.futures.as_completed(futs):
                if _stop_requested:
                    return
                n = futs[fut]
                pr = fut.result()
                done += 1
                item = public_node_view(n, history, purity_cache)
                item.update(pr)
                item.setdefault("hz_samples", [])
                item.setdefault("cf_samples", [])
                item["cur_mbs"] = 0.0
                item["hz_mbs"] = None
                item["cf_mbs"] = None
                item["gemini"] = ""
                item["openai"] = ""
                results_map[n["uuid"]] = item
                emit("progress", current=done, total=len(valid_targets), phase="connectivity",
                     msg=tr("prog_conn", cur=done, total=len(valid_targets), title=n["title"]))
                if mode == "full":
                    emit("node_update", node=item)

        ok_nodes = [n for n in valid_targets if results_map[n["uuid"]].get("ok")]

        # Phase 2: Batch IP purity lookup
        unique_ips = sorted({results_map[n["uuid"]]["exit_ip"] for n in ok_nodes if results_map[n["uuid"]].get("exit_ip")})
        if unique_ips:
            emit("phase", phase="purity", msg=tr("phase_purity", total=len(unique_ips)))
            purity_cache = fetch_purity_for_ips(unique_ips, purity_cache)
            for n in ok_nodes:
                it = results_map[n["uuid"]]
                p = purity_cache.get(it["exit_ip"], {})
                it["countryCode"] = p.get("countryCode") or it.get("cf_loc") or n["flag"]
                it["isp"] = p.get("isp", "")
                it["ipapi_hosting"] = p.get("ipapi_hosting")
                it["pc_risk"] = p.get("pc_risk")
                it["pc_type"] = p.get("pc_type")
                it["scam"] = p.get("scam")

        # Choose speed-test set (in full mode, take top 14 lowest-RTT + all pinned unique exits)
        if mode == "full" and len(ok_nodes) > 15:
            speed_nodes = []
            seen_ip = set()
            for n in sorted(ok_nodes, key=lambda x: (not x["is_pinned"], results_map[x["uuid"]].get("warm_ms") or 9999)):
                ip = results_map[n["uuid"]]["exit_ip"]
                if n["is_pinned"] or ip not in seen_ip:
                    speed_nodes.append(n)
                    seen_ip.add(ip)
                if len(speed_nodes) >= 15:
                    break
        else:
            speed_nodes = list(ok_nodes)

        # Phase 3: Sequential dual-CDN speed test (zero bandwidth contention!)
        total_spd_steps = len(speed_nodes) * rounds
        step = 0
        for rnum in range(1, rounds + 1):
            emit("phase", phase="speed", msg=tr("phase_speed", rnum=rnum, rounds=rounds, total=len(speed_nodes)))
            for n in speed_nodes:
                if _stop_requested:
                    return
                port = port_map[n["uuid"]]
                it = results_map[n["uuid"]]
                hz_avg, _ = speed_download_mbs(port, HETZNER_URL, 4)
                it["hz_samples"].append(hz_avg)
                if do_cf:
                    cf_avg, _ = speed_download_mbs(port, CF_SPEED_URL, 5)
                    it["cf_samples"].append(cf_avg)
                it["hz_mbs"] = round(statistics.mean(it["hz_samples"]), 2)
                it["cf_mbs"] = round(statistics.mean(it["cf_samples"]), 2) if it["cf_samples"] else None
                all_cur = it["hz_samples"] + it["cf_samples"]
                it["cur_mbs"] = round(statistics.mean(all_cur), 2) if all_cur else 0.0
                it["score"], it["tier"] = compute_score_and_tier(it)
                step += 1
                emit("progress", current=step, total=total_spd_steps, phase="speed",
                     msg=tr("prog_speed", step=step, total=total_spd_steps, title=n["title"], hz=hz_avg, cf=(it["cf_samples"][-1] if do_cf else 0.0)))
                emit("node_update", node=it)

        # Phase 4: AI unlock checks (parallel) + Scamalytics for top candidates
        if speed_nodes:
            emit("phase", phase="ai", msg=tr("phase_ai", total=len(speed_nodes)))
            with concurrent.futures.ThreadPoolExecutor(max_workers=8) as ex:
                futs = {ex.submit(check_ai_unlock, port_map[n["uuid"]]): n for n in speed_nodes}
                for fut in concurrent.futures.as_completed(futs):
                    n = futs[fut]
                    gem, oai = fut.result()
                    results_map[n["uuid"]]["gemini"] = gem
                    results_map[n["uuid"]]["openai"] = oai
            top_ips = [results_map[n["uuid"]]["exit_ip"] for n in sorted(speed_nodes, key=lambda x: results_map[x["uuid"]]["cur_mbs"], reverse=True)[:10]]
            purity_cache = fetch_purity_for_ips([], purity_cache, fetch_scam_ips=top_ips)
            for n in speed_nodes:
                it = results_map[n["uuid"]]
                p = purity_cache.get(it["exit_ip"], {})
                if p.get("scam") is not None:
                    it["scam"] = p["scam"]

        # Persist history samples + 24-hour bucket stats for speed-tested nodes & finalize scores
        now_ts = datetime.now().astimezone().isoformat(timespec="seconds")
        hour_key = str(datetime.now().hour)
        for n in speed_nodes:
            it = results_map[n["uuid"]]
            hk = it["hkey"]
            h = history.get(hk, {"title": n["title"], "samples": [], "hourly": {}, "last_ip": ""})
            h["title"] = n["title"]
            h["last_ip"] = it["exit_ip"]
            h["last_ts"] = now_ts
            new_vals = it["hz_samples"] + it["cf_samples"]
            h["samples"].extend(new_vals)
            h["samples"] = h["samples"][-MAX_HISTORY_SAMPLES:]
            hourly = h.setdefault("hourly", {})
            hr_list = hourly.get(hour_key, [])
            hr_list.extend(new_vals)
            hourly[hour_key] = hr_list[-20:]
            history[hk] = h
            # refresh view metrics with newly appended samples
            samples = h["samples"]
            it["hist_count"] = len(samples)
            it["hist_med_mbs"] = round(statistics.median(samples), 2)
            it["hist_mean_mbs"] = round(statistics.mean(samples), 2)
            it["hist_pass15"] = sum(1 for v in samples if v >= 1.5)
            it["hist_pass15_pct"] = round(it["hist_pass15"] / len(samples) * 100)
            it["hist_zeros"] = sum(1 for v in samples if v == 0.0)
            hourly_med = {hk_: round(statistics.median(arr), 2) for hk_, arr in hourly.items() if arr}
            it["hourly_med"] = hourly_med
            it["hours_tested"] = len(hourly_med)
            it["hours_pass15"] = sum(1 for v in hourly_med.values() if v >= 1.5)
            it["score"], it["tier"] = compute_score_and_tier(it)

        for n in valid_targets:
            it = results_map[n["uuid"]]
            if n not in speed_nodes:
                it["score"], it["tier"] = compute_score_and_tier(it)

        save_json(HISTORY_PATH, history)

        final_list = sorted(results_map.values(), key=lambda x: (x.get("score", 0), x.get("cur_mbs", 0)), reverse=True)
        # Pick 3 hero recommendations
        tested = [x for x in final_list if x.get("ok") and (x.get("hz_samples") or x.get("cf_samples"))]
        best_overall = tested[0] if tested else (final_list[0] if final_list else None)
        pure_pool = [x for x in tested if x.get("cur_mbs", 0) >= 0.4] or tested
        best_pure = min(
            pure_pool,
            key=lambda x: (
                x.get("scam") if x.get("scam") is not None else 50,
                0 if x.get("ipapi_hosting") is False else 1,
                x.get("pc_risk") if x.get("pc_risk") is not None else 50,
                -x.get("cur_mbs", 0),
            ),
            default=None,
        )
        fast_pool = [x for x in tested if x.get("cur_mbs", 0) >= 0.8] or tested
        best_latency = min(fast_pool, key=lambda x: x.get("warm_ms") or 9999, default=None)

        emit(
            "done",
            mode=mode,
            interface=iface,
            timestamp=now_ts,
            tested_count=len(speed_nodes),
            total_count=len(final_list),
            best_overall=best_overall,
            best_pure=best_pure,
            best_latency=best_latency,
            nodes=final_list,
        )
    finally:
        cleanup()


def backup_server_manager():
    ensure_dirs()
    ts = time.strftime("%Y%m%d_%H%M%S")
    dst = os.path.join(BACKUP_DIR, f"ServerManager_{ts}.bak")
    shutil.copy2(SR_PATH, dst)
    os.chmod(dst, 0o600)
    # Keep last 10 backups
    baks = sorted([f for f in os.listdir(BACKUP_DIR) if f.endswith(".bak")])
    for old in baks[:-10]:
        try:
            os.remove(os.path.join(BACKUP_DIR, old))
        except Exception:
            pass
    return dst


def restart_shadowrocket_gui():
    subprocess.run(["osascript", "-e", 'tell application "Shadowrocket" to quit'], capture_output=True)
    for _ in range(10):
        r = subprocess.run(["pgrep", "-x", "Shadowrocket"], capture_output=True)
        if r.returncode != 0:
            break
        time.sleep(0.3)
    subprocess.run(["open", "-a", "Shadowrocket"], capture_output=True)


def cmd_select(args):
    target_uuid = args.uuid.strip()
    nodes, _, _ = load_shadowrocket_nodes()
    match = next((n for n in nodes if n["uuid"] == target_uuid), None)
    if not match:
        emit("error", msg=tr("node_not_found"))
        sys.exit(1)
    bak = backup_server_manager()
    with open(SR_META_PATH, "wb") as f:
        f.write(b"\x02" + target_uuid.encode("utf-8"))
    with open(SR_NOTIFY_PATH, "w", encoding="utf-8") as f:
        f.write(target_uuid)
    restart_shadowrocket_gui()
    emit("selected", ok=True, uuid=target_uuid, title=match["title"], backup=bak,
         msg=tr("selected_ok", title=match["title"]))


def cmd_pin_top(args):
    items = json.loads(args.items_json)  # [{"uuid": "...", "label": "..."}, ...]
    if not items:
        emit("error", msg=tr("pin_empty"))
        sys.exit(1)
    bak = backup_server_manager()
    subprocess.run(["osascript", "-e", 'tell application "Shadowrocket" to quit'], capture_output=True)
    for _ in range(12):
        if subprocess.run(["pgrep", "-x", "Shadowrocket"], capture_output=True).returncode != 0:
            break
        time.sleep(0.3)
    if subprocess.run(["pgrep", "-x", "Shadowrocket"], capture_output=True).returncode == 0:
        subprocess.run(["killall", "Shadowrocket"], capture_output=True)
        time.sleep(0.8)

    with open(SR_PATH, "rb") as f:
        data = plistlib.loads(f.read())
    objs = data["$objects"]
    root = objs[data["$top"]["root"].data]
    arr = root["NS.objects"]

    def resolve(ref):
        return objs[ref.data] if isinstance(ref, plistlib.UID) else ref
    def add_obj(val):
        uid = plistlib.UID(len(objs))
        objs.append(val)
        return uid

    true_uid = next((plistlib.UID(i) for i, o in enumerate(objs) if o is True), None) or add_obj(True)
    empty_str_uid = next((plistlib.UID(i) for i, o in enumerate(objs) if o == ""), None) or add_obj("")

    # Build uuid -> object map (keep original subscriptions & non-pinned nodes folded)
    uuid_to_obj = {}
    sub_and_nodes = []
    nmutstr_cls_uid = None
    for ref in arr:
        o = resolve(ref)
        t = str(resolve(o.get("type")) or "")
        if t == "Subscribe":
            o["folded"] = true_uid
            sub_and_nodes.append(ref)
            continue
        u_obj = resolve(o.get("uuid"))
        u_str = u_obj.get("NS.string", "") if isinstance(u_obj, dict) else str(u_obj or "")
        if nmutstr_cls_uid is None and isinstance(u_obj, dict) and "$class" in u_obj:
            nmutstr_cls_uid = u_obj["$class"]
        if u_str:
            uuid_to_obj[u_str] = o
        sdata = resolve(o.get("data"))
        sdata_str = str(sdata) if sdata and sdata != "$null" else ""
        if sdata_str != "":
            sub_and_nodes.append(ref)

    if nmutstr_cls_uid is None:
        emit("error", msg=tr("pin_no_uuid_cls"))
        sys.exit(1)

    base_weight = int(time.time()) + 100000
    pinned_refs = []
    first_uuid = None
    for rank, spec in enumerate(items):
        src = uuid_to_obj.get(spec["uuid"])
        if not src:
            continue
        new_obj = dict(src)
        new_uuid = str(uuid_mod.uuid4()).upper()
        if first_uuid is None:
            first_uuid = new_uuid
        new_obj["uuid"] = add_obj({"$class": nmutstr_cls_uid, "NS.string": new_uuid})
        new_obj["title"] = add_obj(spec["label"])
        new_obj["data"] = empty_str_uid
        if spec.get("ping") is not None:
            new_obj["ping"] = add_obj(int(spec["ping"]))
        new_obj["weight"] = add_obj(base_weight - rank)
        new_obj["fails"] = add_obj(0)
        pinned_refs.append(add_obj(new_obj))

    if not pinned_refs:
        emit("error", msg=tr("pin_unmatched"))
        sys.exit(1)

    root["NS.objects"] = pinned_refs + sub_and_nodes
    tmp = SR_PATH + ".tmp"
    with open(tmp, "wb") as f:
        plistlib.dump(data, f, fmt=plistlib.FMT_BINARY)
    os.chmod(tmp, 0o644)
    os.replace(tmp, SR_PATH)

    if first_uuid:
        with open(SR_META_PATH, "wb") as f:
            f.write(b"\x02" + first_uuid.encode("utf-8"))
        with open(SR_NOTIFY_PATH, "w", encoding="utf-8") as f:
            f.write(first_uuid)

    subprocess.run(["open", "-a", "Shadowrocket"], capture_output=True)
    emit("pinned", ok=True, count=len(pinned_refs), first_uuid=first_uuid, backup=bak,
         msg=tr("pin_ok", count=len(pinned_refs)))


def main():
    global _LANG
    parser = argparse.ArgumentParser()
    parser.add_argument("--lang", choices=["zh", "en", "fr", "es", "ja"], default=None)
    sub = parser.add_subparsers(dest="cmd", required=True)

    sub.add_parser("list")
    sub.add_parser("check-active")

    ps = sub.add_parser("scan")
    ps.add_argument("--mode", choices=["pinned", "smart", "full"], default="pinned")
    ps.add_argument("--singbox", default=None)

    psel = sub.add_parser("select")
    psel.add_argument("--uuid", required=True)

    ppin = sub.add_parser("pin-top")
    ppin.add_argument("--items-json", required=True)

    args = parser.parse_args()
    if args.lang:
        _LANG = args.lang
    try:
        if args.cmd == "list":
            cmd_list(args)
        elif args.cmd == "check-active":
            cmd_check_active(args)
        elif args.cmd == "scan":
            cmd_scan(args)
        elif args.cmd == "select":
            cmd_select(args)
        elif args.cmd == "pin-top":
            cmd_pin_top(args)
    except Exception as e:
        cleanup()
        emit("error", msg=str(e))
        sys.exit(1)


if __name__ == "__main__":
    main()
