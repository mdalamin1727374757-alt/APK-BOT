"""Java source of the APK shell (kept at the top level: folders get lost in phone uploads)."""
SOURCE = r'''package com.appbuilder.shell;

import android.app.Activity;
import android.content.Intent;
import android.net.Uri;
import android.os.Bundle;
import android.util.Base64;
import android.webkit.*;
import java.io.*;

public class MainActivity extends Activity {
    private static final int PICK = 1, SAVE = 2;
    private WebView web;
    private ValueCallback<Uri[]> files;
    private OutputStream temp;

    @Override protected void onCreate(Bundle b) {
        super.onCreate(b);
        web = new WebView(this);
        WebSettings s = web.getSettings();
        s.setJavaScriptEnabled(true);
        s.setDomStorageEnabled(true);
        s.setMediaPlaybackRequiresUserGesture(false);
        web.addJavascriptInterface(new Bridge(), "AppBridge");
        web.setWebViewClient(new WebViewClient() {
            @Override public boolean shouldOverrideUrlLoading(WebView v, String url) {
                if (url.startsWith("file:///android_asset/")) return false;
                try { startActivity(new Intent(Intent.ACTION_VIEW, Uri.parse(url))); } catch (Exception e) { }
                return true;
            }
        });
        web.setWebChromeClient(new WebChromeClient() {
            @Override public boolean onShowFileChooser(WebView v, ValueCallback<Uri[]> cb, FileChooserParams p) {
                if (files != null) files.onReceiveValue(null);
                files = cb;
                try { startActivityForResult(p.createIntent(), PICK); }
                catch (Exception e) { files = null; return false; }
                return true;
            }
        });
        web.loadUrl("file:///android_asset/index.html");
        setContentView(web);
    }

    private File tempFile() { return new File(getCacheDir(), "export.tmp"); }

    private void done(boolean ok) {
        web.evaluateJavascript("window.onSaved&&window.onSaved(" + ok + ")", null);
    }

    /* The page sends a file in pieces, then Android asks the user where to keep it. */
    class Bridge {
        @JavascriptInterface public void begin() {
            try { temp = new FileOutputStream(tempFile()); } catch (Exception e) { temp = null; }
        }
        @JavascriptInterface public void chunk(String data) {
            try { if (temp != null) temp.write(Base64.decode(data, Base64.DEFAULT)); }
            catch (Exception e) { temp = null; }
        }
        @JavascriptInterface public void end(final String name, final String mime) {
            final boolean ok = temp != null;
            try { if (ok) temp.close(); } catch (Exception e) { }
            temp = null;
            runOnUiThread(new Runnable() {
                public void run() {
                    if (!ok) { done(false); return; }
                    Intent i = new Intent(Intent.ACTION_CREATE_DOCUMENT);
                    i.addCategory(Intent.CATEGORY_OPENABLE);
                    i.setType(mime == null || mime.length() == 0 ? "application/octet-stream" : mime.split(";")[0]);
                    i.putExtra(Intent.EXTRA_TITLE, name);
                    try { startActivityForResult(i, SAVE); } catch (Exception e) { done(false); }
                }
            });
        }
    }

    @Override protected void onActivityResult(int code, int result, Intent data) {
        if (code == PICK && files != null) {
            files.onReceiveValue(WebChromeClient.FileChooserParams.parseResult(result, data));
            files = null;
        } else if (code == SAVE) {
            boolean ok = false;
            if (result == RESULT_OK && data != null && data.getData() != null) {
                try {
                    InputStream in = new FileInputStream(tempFile());
                    OutputStream out = getContentResolver().openOutputStream(data.getData());
                    byte[] buf = new byte[65536];
                    int n;
                    while ((n = in.read(buf)) > 0) out.write(buf, 0, n);
                    in.close();
                    out.close();
                    ok = true;
                } catch (Exception e) { }
            }
            tempFile().delete();
            done(ok);
        }
    }

    @Override public void onBackPressed() {
        if (web.canGoBack()) web.goBack(); else super.onBackPressed();
    }
}
'''
