package fr.lapec.trailpoche

import android.annotation.SuppressLint
import android.content.Intent
import android.net.Uri
import android.os.Bundle
import android.webkit.JavascriptInterface
import android.webkit.ValueCallback
import android.webkit.WebChromeClient
import android.webkit.WebResourceRequest
import android.webkit.WebResourceResponse
import android.webkit.WebView
import android.webkit.WebViewClient
import androidx.activity.ComponentActivity
import androidx.activity.result.contract.ActivityResultContracts
import org.json.JSONArray
import java.io.File
import java.io.FileInputStream

/**
 * Analyse d'une sortie sur le téléphone : la même page (assets/analyse.html) que le
 * logiciel PC, servie depuis une adresse locale. Les fichiers de la sortie sont lus
 * directement dans le dossier de l'appli ; rien ne part sur Internet (seul le fond de
 * carte OpenStreetMap est téléchargé si le téléphone est connecté).
 */
class AnalyseActivity : ComponentActivity() {

    private lateinit var web: WebView
    private var rappelFichier: ValueCallback<Array<Uri>>? = null
    private val choixFichier = registerForActivityResult(ActivityResultContracts.GetContent()) { uri ->
        rappelFichier?.onReceiveValue(if (uri != null) arrayOf(uri) else emptyArray())
        rappelFichier = null
    }

    @SuppressLint("SetJavaScriptEnabled")
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        val id = intent.getStringExtra(EXTRA_ID) ?: run { finish(); return }
        web = WebView(this)
        setContentView(web)
        web.settings.javaScriptEnabled = true
        web.settings.domStorageEnabled = true
        web.settings.allowFileAccess = false
        web.settings.allowContentAccess = true
        web.addJavascriptInterface(Pont(), "TrailPocheAndroid")
        web.webViewClient = object : WebViewClient() {
            override fun shouldInterceptRequest(view: WebView, req: WebResourceRequest): WebResourceResponse? {
                val url = req.url
                if (url.host != HOTE) return null
                val chemin = url.path ?: return null
                return try {
                    when {
                        chemin.startsWith("/assets/") -> {
                            val nom = chemin.removePrefix("/assets/")
                            val type = if (nom.endsWith(".html")) "text/html" else "application/octet-stream"
                            WebResourceResponse(type, "utf-8", assets.open(nom))
                        }
                        chemin.startsWith("/session/") -> {
                            val parts = chemin.removePrefix("/session/").split("/")
                            if (parts.size != 2) return null
                            val dossier = Sorties.dossier(this@AnalyseActivity, parts[0])
                            val f = File(dossier, parts[1])
                            if (!f.canonicalPath.startsWith(dossier.canonicalPath + File.separator) || !f.isFile) return null
                            WebResourceResponse("application/octet-stream", null, FileInputStream(f))
                        }
                        else -> null
                    }
                } catch (_: Exception) { null }
            }

            override fun shouldOverrideUrlLoading(view: WebView, req: WebResourceRequest): Boolean {
                if (req.url.host == HOTE) return false
                try { startActivity(Intent(Intent.ACTION_VIEW, req.url)) } catch (_: Exception) {}
                return true
            }
        }
        web.webChromeClient = object : WebChromeClient() {
            override fun onShowFileChooser(view: WebView, cb: ValueCallback<Array<Uri>>, params: WebChromeClient.FileChooserParams): Boolean {
                rappelFichier?.onReceiveValue(emptyArray())
                rappelFichier = cb
                return try { choixFichier.launch("*/*"); true } catch (_: Exception) { rappelFichier = null; false }
            }
        }
        if (savedInstanceState != null) web.restoreState(savedInstanceState)
        else web.loadUrl("https://$HOTE/assets/analyse.html?session=" + Uri.encode(id))
    }

    override fun onSaveInstanceState(outState: Bundle) {
        super.onSaveInstanceState(outState)
        if (::web.isInitialized) web.saveState(outState)
    }

    override fun onDestroy() {
        if (::web.isInitialized) web.destroy()
        super.onDestroy()
    }

    /** Fonctions appelées par la page (window.TrailPocheAndroid). */
    inner class Pont {
        @JavascriptInterface
        fun listeFichiers(id: String): String =
            JSONArray().apply { Sorties.fichiers(this@AnalyseActivity, id).forEach { put(it) } }.toString()

        @JavascriptInterface
        fun partager(nom: String, type: String, texte: String) {
            val propre = nom.replace(Regex("[^A-Za-z0-9._-]"), "_")
            val dir = File(cacheDir, "exports").apply { mkdirs() }
            val f = File(dir, propre)
            f.writeText(texte)
            runOnUiThread { Sorties.partager(this@AnalyseActivity, f, type, "Exporter") }
        }
    }

    companion object {
        const val EXTRA_ID = "id"
        const val HOTE = "appassets.androidplatform.net"
    }
}
