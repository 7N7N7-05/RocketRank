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
NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)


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
        self.root.title("RocketRank · 代理节点实测与纯净度排行")
        self.root.geometry("980x660")
        self.root.minsize(820, 520)

        self.nodes = []
        self.results = []
        self.q = queue.Queue()
        self.stop_flag = False
        self.sb_proc = None
        self.tmp_dir = None

        os.makedirs(APP_DATA_DIR, exist_ok=True)
        self.history = self._load_json(HISTORY_PATH, {})
        self.purity_cache = self._load_json(PURITY_PATH, {})

        self._build_ui()
        self.root.after(150, self._poll_queue)
        self.root.protocol("WM_DELETE_WINDOW", self._on_close)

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
        ttk.Label(top, text="  ·  双 CDN 实测 MB/s + IP 纯净度 + 历史达标率", foreground="#666").pack(side="left")

        self.btn_export = ttk.Button(top, text="复制 Top 6 链接", command=self._copy_top6, state="disabled")
        self.btn_export.pack(side="right", padx=4)
        self.btn_scan = ttk.Button(top, text="开始扫描", command=self._toggle_scan)
        self.btn_scan.pack(side="right", padx=4)

        imp = ttk.LabelFrame(self.root, text="导入订阅链接或节点分享链接（支持 vless:// anytls:// trojan:// ss:// 或 Base64 订阅）", padding=10)
        imp.pack(fill="x", padx=12, pady=(0, 8))

        self.sub_var = tk.StringVar()
        ttk.Entry(imp, textvariable=self.sub_var).pack(side="left", fill="x", expand=True, padx=(0, 6))
        ttk.Button(imp, text="拉取订阅", command=self._load_sub_url).pack(side="left", padx=2)
        ttk.Button(imp, text="导入文件", command=self._load_file).pack(side="left", padx=2)

        self.status_var = tk.StringVar(value="就绪 · 请先拉取订阅或导入节点文件")
        self.prog = ttk.Progressbar(self.root, mode="determinate")
        self.prog.pack(fill="x", padx=12, pady=(0, 4))
        ttk.Label(self.root, textvariable=self.status_var, foreground="#555").pack(anchor="w", padx=14, pady=(0, 6))

        cols = ("tier", "title", "type", "speed", "hz_cf", "rtt", "purity", "ip", "hist")
        self.tree = ttk.Treeview(self.root, columns=cols, show="headings", height=18)
        headers = [
            ("tier", "档位", 54),
            ("title", "节点名", 210),
            ("type", "协议", 76),
            ("speed", "均速 (MB/s)", 96),
            ("hz_cf", "HZ / CF", 104),
            ("rtt", "延迟", 68),
            ("purity", "IP 属性 / ISP", 150),
            ("ip", "出口 IP", 118),
            ("hist", "历史≥1.5M", 92),
        ]
        for key, label, w in headers:
            self.tree.heading(key, text=label)
            self.tree.column(key, width=w, anchor="w" if key in ("title", "purity") else "center")
        self.tree.pack(fill="both", expand=True, padx=12, pady=(0, 10))

        self.tree.bind("<Double-1>", self._copy_selected_uri)

        sb_status = "已找到 sing-box" if find_singbox() else "未检测到 sing-box.exe（请与 exe 放同目录）"
        ttk.Label(self.root, text=f"{sb_status} · 双击任意行复制节点链接", foreground="#777").pack(anchor="w", padx=14, pady=(0, 8))

    def _load_sub_url(self):
        url = self.sub_var.get().strip()
        if not url:
            return
        if "://" in url and not url.startswith(("http://", "https://")):
            nodes = parse_subscription_text(url)
            self.nodes = nodes
            self.status_var.set(f"已解析 {len(nodes)} 个节点链接")
            self._render_initial()
            return
        self.status_var.set("正在拉取订阅...")
        def worker():
            try:
                text = fetch_subscription(url)
                nodes = parse_subscription_text(text)
                self.q.put(("loaded", nodes))
            except Exception as e:
                self.q.put(("error", f"拉取失败: {e}"))
        threading.Thread(target=worker, daemon=True).start()

    def _load_file(self):
        path = filedialog.askopenfilename(title="选择节点文本/订阅文件", filetypes=[("Text/All", "*.*")])
        if not path:
            return
        with open(path, "r", encoding="utf-8", errors="ignore") as f:
            nodes = parse_subscription_text(f.read())
        self.nodes = nodes
        self.status_var.set(f"已导入 {len(nodes)} 个节点")
        self._render_initial()

    def _render_initial(self):
        self.tree.delete(*self.tree.get_children())
        for i, n in enumerate(self.nodes):
            self.tree.insert("", "end", iid=str(i), values=("待测", n["title"], n["type"], "—", "—", "—", "—", "—", "—"))

    def _toggle_scan(self):
        if self.sb_proc is not None:
            self.stop_flag = True
            self._cleanup_sb()
            self.btn_scan.config(text="开始扫描")
            self.status_var.set("已停止扫描")
            return
        if not self.nodes:
            messagebox.showinfo("提示", "请先拉取订阅链接或导入节点文件")
            return
        sb = find_singbox()
        if not sb:
            messagebox.showerror("缺少内核", "未找到 sing-box.exe，请下载 Releases 中的完整打包版或将其放在本程序同目录。")
            return
        self.stop_flag = False
        self.btn_scan.config(text="停止")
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

            self.q.put(("status", (0, len(port_map), f"第 1 阶段：并发探测 {len(port_map)} 个节点连通性与延迟...")))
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
                    self.q.put(("status", (done, len(port_map), f"连通性 {done}/{len(port_map)}")))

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
                pur_s = ("非机房 · " if hosting is False else ("机房 · " if hosting else "")) + (pur.get("isp") or "")[:18]
                tier = "T0" if (avg >= 1.5 and pct >= 45) else ("T1" if avg >= 1.0 else ("慢" if avg < 0.3 else "T2"))
                rows.append({
                    "tier": tier, "title": n["title"], "type": n["type"],
                    "avg": avg, "hz": hz, "cf": cf, "rtt": pr.get("rtt"),
                    "purity": pur_s.strip(" ·"), "ip": pr.get("exit_ip", ""),
                    "hist": f"{p15}/{len(h['samples'])} ({pct}%)", "uri": n["uri"],
                })
                self.q.put(("status", (step, len(spd_idxs), f"测速 {step}/{len(spd_idxs)} · {n['title']} → {avg:.2f} MB/s")))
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
                    self.status_var.set(f"已加载 {len(payload)} 个节点，点击「开始扫描」即可测速")
                    self._render_initial()
                elif kind == "status":
                    cur, tot, msg = payload
                    self.prog["maximum"] = max(tot, 1)
                    self.prog["value"] = cur
                    self.status_var.set(msg)
                elif kind == "done":
                    self.results = payload
                    self.tree.delete(*self.tree.get_children())
                    for i, r in enumerate(payload):
                        self.tree.insert("", "end", iid=str(i), values=(
                            r["tier"], r["title"], r["type"], f"{r['avg']:.2f}",
                            f"{r['hz']:.1f} / {r['cf']:.1f}", f"{r['rtt']}ms" if r["rtt"] else "—",
                            r["purity"], r["ip"], r["hist"]
                        ))
                    self.btn_scan.config(text="开始扫描")
                    self.btn_export.config(state="normal" if payload else "disabled")
                    self.status_var.set(f"完成 · 实测 Top {len(payload)} 节点（双击复制链接）")
                elif kind == "error":
                    self.btn_scan.config(text="开始扫描")
                    self.status_var.set(f"出错：{payload}")
        except queue.Empty:
            pass
        self.root.after(150, self._poll_queue)

    def _copy_top6(self):
        top = [r["uri"] for r in self.results[:6]]
        if not top:
            return
        self.root.clipboard_clear()
        self.root.clipboard_append("\n".join(top))
        self.status_var.set(f"已复制最强 Top {len(top)} 节点链接到剪贴板")

    def _copy_selected_uri(self, event):
        sel = self.tree.selection()
        if not sel:
            return
        idx = int(sel[0])
        if 0 <= idx < len(self.results):
            self.root.clipboard_clear()
            self.root.clipboard_append(self.results[idx]["uri"])
            self.status_var.set(f"已复制「{self.results[idx]['title']}」分享链接")

    def _on_close(self):
        self.stop_flag = True
        self._cleanup_sb()
        self.root.destroy()


if __name__ == "__main__":
    root = tk.Tk()
    RocketRankWinApp(root)
    root.mainloop()
