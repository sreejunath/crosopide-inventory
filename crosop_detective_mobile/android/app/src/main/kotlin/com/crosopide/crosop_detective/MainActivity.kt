package com.crosopide.crosop_detective

import android.content.Intent
import android.net.Uri
import android.os.Build
import android.provider.Settings
import androidx.core.content.FileProvider
import io.flutter.embedding.android.FlutterActivity
import io.flutter.embedding.engine.FlutterEngine
import io.flutter.plugin.common.MethodChannel
import java.io.File
import java.io.FileOutputStream
import java.net.HttpURLConnection
import java.net.URL
import kotlin.concurrent.thread

class MainActivity : FlutterActivity() {
    private val channelName = "com.crosopide.crosop_detective/updater"

    override fun configureFlutterEngine(flutterEngine: FlutterEngine) {
        super.configureFlutterEngine(flutterEngine)
        val channel = MethodChannel(flutterEngine.dartExecutor.binaryMessenger, channelName)

        channel.setMethodCallHandler { call, result ->
            when (call.method) {
                "getAppVersionInfo" -> {
                    try {
                        val pInfo = packageManager.getPackageInfo(packageName, 0)
                        val vCode = if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.P) {
                            pInfo.longVersionCode.toInt()
                        } else {
                            @Suppress("DEPRECATION")
                            pInfo.versionCode
                        }
                        result.success(
                            mapOf(
                                "versionName" to (pInfo.versionName ?: "2.6.0"),
                                "versionCode" to vCode
                            )
                        )
                    } catch (e: Exception) {
                        result.success(mapOf("versionName" to "2.6.0", "versionCode" to 260))
                    }
                }

                "downloadAndInstallApk" -> {
                    val urlStr = call.argument<String>("url")
                    if (urlStr.isNullOrBlank()) {
                        result.error("INVALID_URL", "Download URL is empty", null)
                        return@setMethodCallHandler
                    }

                    if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O && !packageManager.canRequestPackageInstalls()) {
                        try {
                            val permIntent = Intent(
                                Settings.ACTION_MANAGE_UNKNOWN_APP_SOURCES,
                                Uri.parse("package:$packageName")
                            ).apply {
                                addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)
                            }
                            startActivity(permIntent)
                            result.error("PERMISSION_REQUIRED", "Please allow 'Install unknown apps' for Crosop Detective and tap Update again.", null)
                            return@setMethodCallHandler
                        } catch (_: Exception) {
                        }
                    }

                    thread {
                        try {
                            val url = URL(urlStr)
                            val conn = url.openConnection() as HttpURLConnection
                            conn.connectTimeout = 10000
                            conn.readTimeout = 30000
                            conn.connect()

                            if (conn.responseCode != HttpURLConnection.HTTP_OK) {
                                runOnUiThread {
                                    result.error("HTTP_ERROR", "Server returned HTTP ${conn.responseCode}", null)
                                }
                                return@thread
                            }

                            val totalBytes = conn.contentLength.toLong()
                            val apkFile = File(cacheDir, "crosop-detective-update.apk")
                            if (apkFile.exists()) apkFile.delete()

                            conn.inputStream.use { input ->
                                FileOutputStream(apkFile).use { output ->
                                    val buf = ByteArray(16384)
                                    var downloaded = 0L
                                    var lastPct = -1
                                    var len: Int
                                    while (input.read(buf).also { len = it } != -1) {
                                        output.write(buf, 0, len)
                                        downloaded += len
                                        if (totalBytes > 0) {
                                            val pct = ((downloaded * 100) / totalBytes).toInt()
                                            if (pct != lastPct) {
                                                lastPct = pct
                                                runOnUiThread {
                                                    channel.invokeMethod("updateProgress", pct)
                                                }
                                            }
                                        }
                                    }
                                    output.flush()
                                }
                            }

                            val apkUri = FileProvider.getUriForFile(
                                this@MainActivity,
                                "$packageName.fileprovider",
                                apkFile
                            )
                            val installIntent = Intent(Intent.ACTION_VIEW).apply {
                                setDataAndType(apkUri, "application/vnd.android.package-archive")
                                addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION)
                                addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)
                            }
                            runOnUiThread {
                                startActivity(installIntent)
                                result.success(true)
                            }
                        } catch (e: Exception) {
                            runOnUiThread {
                                result.error("DOWNLOAD_FAILED", e.message ?: "Download failed", null)
                            }
                        }
                    }
                }

                else -> result.notImplemented()
            }
        }
    }
}
