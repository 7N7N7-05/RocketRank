package com.rocketrank.app

import android.content.ClipData
import android.content.ClipboardManager
import android.content.Context
import android.graphics.Color
import android.graphics.Typeface
import android.net.Uri
import android.os.Bundle
import android.util.Base64
import android.view.Gravity
import android.widget.*
import androidx.appcompat.app.AppCompatActivity
import org.json.JSONArray
import org.json.JSONObject
import java.io.BufferedReader
import java.io.InputStreamReader
import java.net.HttpURLConnection
import java.net.InetAddress
import java.net.InetSocketAddress
import java.net.Socket
import java.net.URL
import java.net.URLDecoder
import java.util.concurrent.Executors
import kotlin.math.roundToInt

data class ProxyNode(
    val type: String,
    val title: String,
    val host: String,
    val port: Int,
    val uri: String,
    var resolvedIp: String = "",
    var tcpMs: Int = -1,
    var country: String = "",
    var isp: String = "",
    var hosting: Boolean? = null,
    var tier: String = "待测"
)

class MainActivity : AppCompatActivity() {

    private lateinit var inputSub: EditText
    private lateinit var btnScan: Button
    private lateinit var btnCopyTop: Button
    private lateinit var progressBar: ProgressBar
    private lateinit var txtStatus: TextView
    private lateinit var listContainer: LinearLayout

    private val executor = Executors.newFixedThreadPool(8)
    private var rankedNodes: List<ProxyNode> = emptyList()

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        setContentView(R.layout.activity_main)

        inputSub = findViewById(R.id.inputSub)
        btnScan = findViewById(R.id.btnScan)
        btnCopyTop = findViewById(R.id.btnCopyTop)
        progressBar = findViewById(R.id.progressBar)
        txtStatus = findViewById(R.id.txtStatus)
        listContainer = findViewById(R.id.listContainer)

        btnScan.setOnClickListener { startScan() }
        btnCopyTop.setOnClickListener { copyTop6() }
    }

    private fun startScan() {
        val rawInput = inputSub.text.toString().trim()
        if (rawInput.isEmpty()) {
            txtStatus.text = "请先粘贴订阅链接或分享链接"
            return
        }
        btnScan.isEnabled = false
        btnCopyTop.isEnabled = false
        progressBar.progress = 0
        listContainer.removeAllViews()
        txtStatus.text = "正在解析订阅..."

        Thread {
            try {
                val subText = if (rawInput.startsWith("http://") || rawInput.startsWith("https://")) {
                    fetchUrl(rawInput.lines().first().trim())
                } else {
                    rawInput
                }
                val nodes = parseSubscription(subText)
                if (nodes.isEmpty()) {
                    runOnUiThread {
                        txtStatus.text = "未解析到有效节点（支持 vless/anytls/trojan/ss 与 Base64）"
                        btnScan.isEnabled = true
                    }
                    return@Thread
                }

                runOnUiThread {
                    progressBar.max = nodes.size
                    txtStatus.text = "已解析 ${nodes.size} 个节点，正在测 TCP 延迟..."
                }

                // Parallel TCP handshake latency test
                val latch = java.util.concurrent.CountDownLatch(nodes.size)
                val doneCount = java.util.concurrent.atomic.AtomicInteger(0)
                for (n in nodes) {
                    executor.execute {
                        try {
                            val ip = InetAddress.getByName(n.host).hostAddress ?: ""
                            n.resolvedIp = ip
                            val t0 = System.nanoTime()
                            Socket().use { s ->
                                s.connect(InetSocketAddress(ip, n.port), 3500)
                            }
                            n.tcpMs = ((System.nanoTime() - t0) / 1_000_000.0).roundToInt()
                        } catch (_: Exception) {
                            n.tcpMs = -1
                        } finally {
                            val d = doneCount.incrementAndGet()
                            runOnUiThread {
                                progressBar.progress = d
                                txtStatus.text = "测速进度 $d/${nodes.size}"
                            }
                            latch.countDown()
                        }
                    }
                }
                latch.await()

                // Batch IP purity lookup via ip-api.com (up to 100 unique IPs)
                val uniqueIps = nodes.map { it.resolvedIp }.filter { it.isNotEmpty() }.distinct().take(100)
                if (uniqueIps.isNotEmpty()) {
                    runOnUiThread { txtStatus.text = "正在核验 ${uniqueIps.size} 个节点入口 IP 属性..." }
                    val ipMap = fetchIpInfoBatch(uniqueIps)
                    for (n in nodes) {
                        val info = ipMap[n.resolvedIp]
                        if (info != null) {
                            n.country = info.optString("countryCode", "")
                            n.isp = info.optString("isp", "")
                            n.hosting = if (info.has("hosting")) info.optBoolean("hosting") else null
                        }
                    }
                }

                // Tier & sort (live nodes first by TCP latency, dead nodes last)
                for (n in nodes) {
                    n.tier = when {
                        n.tcpMs < 0 -> "断"
                        n.tcpMs < 90 -> "T0"
                        n.tcpMs < 180 -> "T1"
                        n.tcpMs < 350 -> "T2"
                        else -> "慢"
                    }
                }
                val sorted = nodes.sortedWith(compareBy({ it.tcpMs < 0 }, { if (it.tcpMs < 0) 99999 else it.tcpMs }))
                rankedNodes = sorted

                runOnUiThread {
                    renderResults(sorted)
                    val okCnt = sorted.count { it.tcpMs >= 0 }
                    txtStatus.text = "完成 · $okCnt/${sorted.size} 可达（点任意行复制分享链接）"
                    btnScan.isEnabled = true
                    btnCopyTop.isEnabled = okCnt > 0
                }
            } catch (e: Exception) {
                runOnUiThread {
                    txtStatus.text = "出错：${e.message}"
                    btnScan.isEnabled = true
                }
            }
        }.start()
    }

    private fun renderResults(nodes: List<ProxyNode>) {
        listContainer.removeAllViews()
        for (n in nodes) {
            val row = LinearLayout(this).apply {
                orientation = LinearLayout.HORIZONTAL
                gravity = Gravity.CENTER_VERTICAL
                setPadding(20, 18, 20, 18)
                setBackgroundColor(Color.parseColor("#111668F5"))
                setOnClickListener { copyText(n.uri, "已复制「${n.title}」") }
            }
            val lp = LinearLayout.LayoutParams(
                LinearLayout.LayoutParams.MATCH_PARENT,
                LinearLayout.LayoutParams.WRAP_CONTENT
            ).apply { bottomMargin = 10 }

            val badgeColor = when (n.tier) {
                "T0" -> "#16A34A"
                "T1" -> "#1668F5"
                "T2" -> "#64748B"
                "慢" -> "#EA580C"
                else -> "#DC2626"
            }
            val tvTier = TextView(this).apply {
                text = n.tier
                setTextColor(Color.parseColor(badgeColor))
                setTypeface(null, Typeface.BOLD)
                textSize = 13f
                width = 90
            }
            val middle = LinearLayout(this).apply {
                orientation = LinearLayout.VERTICAL
                layoutParams = LinearLayout.LayoutParams(0, LinearLayout.LayoutParams.WRAP_CONTENT, 1f)
            }
            val tvTitle = TextView(this).apply {
                text = n.title
                textSize = 14f
                setTypeface(null, Typeface.BOLD)
                maxLines = 1
            }
            val hostTag = when (n.hosting) {
                false -> "非机房"
                true -> "机房"
                null -> ""
            }
            val meta = listOf(n.type, n.country, hostTag, n.isp.take(18)).filter { it.isNotEmpty() }.joinToString(" · ")
            val tvMeta = TextView(this).apply {
                text = meta
                textSize = 11f
                setTextColor(Color.parseColor("#666666"))
                maxLines = 1
            }
            middle.addView(tvTitle)
            middle.addView(tvMeta)

            val tvPing = TextView(this).apply {
                text = if (n.tcpMs >= 0) "${n.tcpMs} ms" else "超时"
                textSize = 13f
                setTypeface(null, Typeface.BOLD)
                setTextColor(Color.parseColor(badgeColor))
            }

            row.addView(tvTier)
            row.addView(middle)
            row.addView(tvPing)
            listContainer.addView(row, lp)
        }
    }

    private fun copyTop6() {
        val top = rankedNodes.filter { it.tcpMs >= 0 }.take(6)
        if (top.isEmpty()) return
        copyText(top.joinToString("\n") { it.uri }, "已复制延迟最优 Top ${top.size} 节点")
    }

    private fun copyText(text: String, toastMsg: String) {
        val cm = getSystemService(Context.CLIPBOARD_SERVICE) as ClipboardManager
        cm.setPrimaryClip(ClipData.newPlainText("RocketRank", text))
        Toast.makeText(this, toastMsg, Toast.LENGTH_SHORT).show()
    }

    private fun fetchUrl(urlStr: String): String {
        val conn = (URL(urlStr).openConnection() as HttpURLConnection).apply {
            connectTimeout = 15000
            readTimeout = 15000
            setRequestProperty("User-Agent", "Shadowrocket/2.2")
        }
        return conn.inputStream.bufferedReader().use { it.readText() }
    }

    private fun fetchIpInfoBatch(ips: List<String>): Map<String, JSONObject> {
        return try {
            val conn = (URL("http://ip-api.com/batch?fields=status,countryCode,isp,hosting,query").openConnection() as HttpURLConnection).apply {
                requestMethod = "POST"
                doOutput = true
                connectTimeout = 10000
                readTimeout = 10000
                setRequestProperty("Content-Type", "application/json")
            }
            val body = JSONArray(ips).toString().toByteArray(Charsets.UTF_8)
            conn.outputStream.use { it.write(body) }
            val respText = BufferedReader(InputStreamReader(conn.inputStream)).use { it.readText() }
            val arr = JSONArray(respText)
            val map = HashMap<String, JSONObject>()
            for (i in 0 until arr.length()) {
                val obj = arr.getJSONObject(i)
                val q = obj.optString("query", "")
                if (q.isNotEmpty()) map[q] = obj
            }
            map
        } catch (_: Exception) {
            emptyMap()
        }
    }

    private fun parseSubscription(raw: String): List<ProxyNode> {
        var text = raw.trim()
        if (!text.contains("://")) {
            text = try {
                val cleaned = text.replace("\\s".toRegex(), "").replace('-', '+').replace('_', '/')
                val padded = cleaned + "=".repeat((4 - cleaned.length % 4) % 4)
                String(Base64.decode(padded, Base64.DEFAULT), Charsets.UTF_8)
            } catch (_: Exception) {
                text
            }
        }
        val out = mutableListOf<ProxyNode>()
        for (line in text.lines()) {
            val l = line.trim()
            if (l.isEmpty() || l.startsWith("#")) continue
            val scheme = l.substringBefore("://", "").lowercase()
            if (scheme !in listOf("vless", "anytls", "trojan", "ss")) continue
            try {
                if (scheme == "ss") {
                    val frag = if (l.contains("#")) URLDecoder.decode(l.substringAfter("#"), "UTF-8") else "SS"
                    val noFrag = l.removePrefix("ss://").substringBefore("#")
                    val hostPort = if (noFrag.contains("@")) noFrag.substringAfterLast("@") else continue
                    val hpClean = hostPort.substringBefore("/").substringBefore("?")
                    val host = hpClean.substringBeforeLast(":").trim('[', ']')
                    val port = hpClean.substringAfterLast(":").toInt()
                    out.add(ProxyNode("Shadowsocks", frag, host, port, l))
                } else {
                    val uri = Uri.parse(l)
                    val host = uri.host ?: continue
                    val port = uri.port
                    if (port <= 0) continue
                    val title = uri.fragment?.let { URLDecoder.decode(it, "UTF-8") }?.takeIf { it.isNotBlank() } ?: "$host:$port"
                    out.add(ProxyNode(scheme.uppercase(), title, host, port, l))
                }
            } catch (_: Exception) {
                // Skip malformed entry
            }
        }
        return out
    }

    override fun onDestroy() {
        super.onDestroy()
        executor.shutdownNow()
    }
}
