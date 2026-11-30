package com.firestarterpro.templartv.search

import android.content.Context
import android.net.wifi.WifiManager
import java.io.BufferedReader
import java.io.InputStreamReader
import java.net.Inet4Address
import java.net.InetAddress
import java.net.NetworkInterface
import java.net.ServerSocket
import java.net.Socket
import java.net.URLDecoder
import java.security.SecureRandom
import java.util.concurrent.atomic.AtomicBoolean
import kotlin.concurrent.thread

/**
 * Tiny LAN-only web page on port 8782 for pasting the TMDB API Read Access Token from a phone or PC.
 * Runs only while the TMDB setup panel is open on screen.
 */
class TmdbSetupServer(
    private val context: Context,
    private val onSaved: (String) -> Unit,
) {
    val port: Int = 8782
    val code: String = "%06d".format(SecureRandom().nextInt(1_000_000))

    private val running = AtomicBoolean(false)
    private var serverSocket: ServerSocket? = null
    private var failedAttempts = 0
    private var lockedUntilMs = 0L

    fun start() {
        if (!running.compareAndSet(false, true)) return
        thread(isDaemon = true, name = "TmdbSetupServer") {
            runCatching {
                val ss = ServerSocket(port)
                serverSocket = ss
                while (running.get()) {
                    val sock = ss.accept()
                    handleClient(sock)
                }
            }
        }
    }

    fun stop() {
        running.set(false)
        runCatching { serverSocket?.close() }
        serverSocket = null
    }

    fun localUrl(): String {
        val ip = findLanIp() ?: "<tv-ip>"
        return "http://$ip:$port"
    }

    private fun handleClient(sock: Socket) {
        sock.use { s ->
            val addr = s.inetAddress
            if (!addr.isSiteLocalAddress && !addr.isLoopbackAddress) {
                writeResponse(s, "403 Forbidden", "LAN access only.")
                return
            }
            val reader = BufferedReader(InputStreamReader(s.getInputStream(), Charsets.UTF_8))
            val requestLine = reader.readLine() ?: return
            var contentLength = 0
            while (true) {
                val line = reader.readLine() ?: break
                if (line.isEmpty()) break
                if (line.startsWith("Content-Length:", ignoreCase = true)) {
                    contentLength = line.substringAfter(":").trim().toIntOrNull() ?: 0
                }
            }
            if (requestLine.startsWith("GET")) {
                writeResponse(s, "200 OK", FORM_HTML)
                return
            }
            if (requestLine.startsWith("POST")) {
                val now = System.currentTimeMillis()
                if (now < lockedUntilMs) {
                    writeResponse(s, "429 Too Many Requests", "Locked for 60s after too many wrong codes.")
                    return
                }
                val buf = CharArray(contentLength.coerceIn(0, 16_384))
                var read = 0
                while (read < buf.size) {
                    val n = reader.read(buf, read, buf.size - read)
                    if (n <= 0) break
                    read += n
                }
                val params = parseForm(String(buf, 0, read))
                if (params["code"] != code) {
                    failedAttempts++
                    if (failedAttempts >= 5) {
                        lockedUntilMs = now + 60_000L
                        failedAttempts = 0
                    }
                    writeResponse(s, "403 Forbidden", "Wrong code. Check the TV screen.")
                    return
                }
                val token = params["token"].orEmpty().trim()
                if (token.isEmpty()) {
                    writeResponse(s, "400 Bad Request", "Token cannot be empty.")
                    return
                }
                TmdbConfig(context).token = token
                onSaved(token)
                writeResponse(s, "200 OK", "Saved! You can close this page.")
            }
        }
    }

    private fun parseForm(body: String): Map<String, String> =
        body.split('&').mapNotNull { part ->
            val idx = part.indexOf('=')
            if (idx <= 0) null
            else URLDecoder.decode(part.substring(0, idx), "UTF-8") to URLDecoder.decode(part.substring(idx + 1), "UTF-8")
        }.toMap()

    private fun writeResponse(sock: Socket, status: String, body: String) {
        val bytes = body.toByteArray(Charsets.UTF_8)
        val header = "HTTP/1.1 $status\r\nContent-Type: text/html; charset=utf-8\r\nContent-Length: ${bytes.size}\r\nConnection: close\r\n\r\n"
        sock.getOutputStream().apply {
            write(header.toByteArray(Charsets.UTF_8))
            write(bytes)
            flush()
        }
    }

    private fun findLanIp(): String? {
        runCatching {
            val ifaces = NetworkInterface.getNetworkInterfaces() ?: return@runCatching null
            for (iface in ifaces) {
                if (iface.isLoopback || !iface.isUp) continue
                for (addr in iface.inetAddresses) {
                    if (addr is Inet4Address && addr.isSiteLocalAddress) return addr.hostAddress
                }
            }
        }
        return runCatching {
            val wm = context.applicationContext.getSystemService(Context.WIFI_SERVICE) as? WifiManager
            val ip = wm?.connectionInfo?.ipAddress ?: 0
            if (ip == 0) null else InetAddress.getByAddress(
                byteArrayOf((ip and 0xff).toByte(), (ip shr 8 and 0xff).toByte(), (ip shr 16 and 0xff).toByte(), (ip shr 24 and 0xff).toByte()),
            ).hostAddress
        }.getOrNull()
    }

    private companion object {
        const val FORM_HTML = """<!doctype html><html><body style="font-family:sans-serif;max-width:420px;margin:40px auto">
<h2>Templar TV — TMDB Token</h2>
<form method="post">
<p>Code on TV:<br><input name="code" required style="width:100%;padding:8px"></p>
<p>TMDB Read Access Token:<br><textarea name="token" rows="4" required style="width:100%;padding:8px"></textarea></p>
<button type="submit" style="padding:10px 18px">Save</button>
</form></body></html>"""
    }
}
