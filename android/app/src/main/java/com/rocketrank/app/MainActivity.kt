package com.rocketrank.app

import android.content.ClipData
import android.content.ClipboardManager
import android.content.Context
import android.content.res.Configuration
import android.graphics.Color
import android.graphics.Typeface
import android.net.Uri
import android.os.Bundle
import android.util.Base64
import android.view.Gravity
import android.view.View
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
import java.util.Locale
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
    private lateinit var spinnerLang: Spinner

    private val executor = Executors.newFixedThreadPool(8)
    private var rankedNodes: List<ProxyNode> = emptyList()

    private val langCodes = listOf("zh", "en", "fr", "es", "ja")
    private val langLabels = listOf("中文", "English", "Français", "Español", "日本語")

    override fun attachBaseContext(newBase: Context) {
        val prefs = newBase.getSharedPreferences("rocketrank_prefs", Context.MODE_PRIVATE)
        val saved = prefs.getString("lang", null)
        val code = if (saved != null && saved in listOf("zh", "en", "fr", "es", "ja")) {
            saved
        } else {
            val sys = newBase.resources.configuration.locales[0].language.lowercase()
            when {
                sys.startsWith("zh") -> "zh"
                sys.startsWith("ja") -> "ja"
                sys.startsWith("fr") -> "fr"
                sys.startsWith("es") -> "es"
                else -> "en"
            }
        }
        val locale = if (code == "zh") Locale.SIMPLIFIED_CHINESE else Locale(code)
        Locale.setDefault(locale)
        val config = Configuration(newBase.resources.configuration)
        config.setLocale(locale)
        super.attachBaseContext(newBase.createConfigurationContext(config))
    }

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        setContentView(R.layout.activity_main)

        inputSub = findViewById(R.id.inputSub)
        btnScan = findViewById(R.id.btnScan)
        btnCopyTop = findViewById(R.id.btnCopyTop)
        progressBar = findViewById(R.id.progressBar)
        txtStatus = findViewById(R.id.txtStatus)
        listContainer = findViewById(R.id.listContainer)
        spinnerLang = findViewById(R.id.spinnerLang)

        val prefs = getSharedPreferences("rocketrank_prefs", Context.MODE_PRIVATE)
        val currentCode = prefs.getString("lang", null) ?: run {
            val sys = resources.configuration.locales[0].language.lowercase()
            when {
                sys.startsWith("zh") -> "zh"
                sys.startsWith("ja") -> "ja"
                sys.startsWith("fr") -> "fr"
                sys.startsWith("es") -> "es"
                else -> "en"
            }
        }
        val currentIdx = langCodes.indexOf(currentCode).coerceAtLeast(1)
        spinnerLang.adapter = ArrayAdapter(this, android.R.layout.simple_spinner_dropdown_item, langLabels)
        spinnerLang.setSelection(currentIdx, false)
        spinnerLang.onItemSelectedListener = object : AdapterView.OnItemSelectedListener {
            override fun onItemSelected(parent: AdapterView<*>?, view: View?, position: Int, id: Long) {
                val chosen = langCodes[position]
                if (chosen != currentCode) {
                    prefs.edit().putString("lang", chosen).apply()
                    recreate()
                }
            }
            override fun onNothingSelected(parent: AdapterView<*>?) {}
        }

        btnScan.setOnClickListener { startScan() }
        btnCopyTop.setOnClickListener { copyTop6() }
    }

    private fun tierLabel(code: String): String = when (code) {
        "断" -> getString(R.string.tier_down)
        "慢" -> getString(R.string.tier_slow)
        "待测" -> getString(R.string.tier_pending)
        else -> code
    }

    private fun startScan() {
        val rawInput = inputSub.text.toString().trim()
        if (rawInput.isEmpty()) {
            txtStatus.text = getString(R.string.status_empty_input)
            return
        }
        btnScan.isEnabled = false
        btnCopyTop.isEnabled = false
        progressBar.progress = 0
        listContainer.removeAllViews()
        txtStatus.text = getString(R.string.status_parsing)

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
                        txtStatus.text = getString(R.string.status_no_nodes)
                        btnScan.isEnabled = true
                    }
                    return@Thread
                }

                runOnUiThread {
                    progressBar.max = nodes.size
                    txtStatus.text = getString(R.string.status_probing_start, nodes.size)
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
                                txtStatus.text = getString(R.string.status_probing, d, nodes.size)
                            }
                            latch.countDown()
                        }
                    }
                }
                latch.await()

                // Batch IP purity lookup via ip-api.com (up to 100 unique IPs)
                val uniqueIps = nodes.map { it.resolvedIp }.filter { it.isNotEmpty() }.distinct().take(100)
                if (uniqueIps.isNotEmpty()) {
                    runOnUiThread { txtStatus.text = getString(R.string.status_checking_ip, uniqueIps.size) }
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
                    txtStatus.text = getString(R.string.status_done, okCnt, sorted.size)
                    btnScan.isEnabled = true
                    btnCopyTop.isEnabled = okCnt > 0
                }
            } catch (e: Exception) {
                runOnUiThread {
                    txtStatus.text = getString(R.string.status_error, e.message ?: "")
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
                setOnClickListener { copyText(n.uri, getString(R.string.toast_copied_one, n.title)) }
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
                text = tierLabel(n.tier)
                setTextColor(Color.parseColor(badgeColor))
                setTypeface(null, Typeface.BOLD)
                textSize = 13f
                width = 112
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
                false -> getString(R.string.tag_non_dc)
                true -> getString(R.string.tag_dc)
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
                text = if (n.tcpMs >= 0) "${n.tcpMs} ms" else getString(R.string.tag_timeout)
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
        copyText(top.joinToString("\n") { it.uri }, getString(R.string.toast_copied_top, top.size))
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
