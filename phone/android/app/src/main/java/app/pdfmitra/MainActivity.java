package app.pdfmitra;

import android.Manifest;
import android.app.Activity;
import android.content.*;
import android.content.pm.PackageManager;
import android.database.Cursor;
import android.graphics.*;
import android.net.Uri;
import android.os.*;
import android.provider.*;
import android.util.Base64;
import android.view.View;
import android.webkit.*;
import androidx.core.content.FileProvider;
import androidx.webkit.WebViewAssetLoader;
import java.io.*;
import java.nio.ByteBuffer;
import java.util.*;
import org.json.*;

/** Shows the app's own pages and gives them files, the camera, Downloads and sharing. */
public class MainActivity extends Activity {
    static final String HOME = "https://appassets.androidplatform.net/assets/index.html";
    WebView web;
    ValueCallback<Uri[]> waiting;
    Uri photo;
    final List<Uri> incoming = Collections.synchronizedList(new ArrayList<>());
    final Map<Integer, Uri> served = Collections.synchronizedMap(new HashMap<>());
    int serial = 0;

    @Override protected void onCreate(Bundle state) {
        super.onCreate(state);
        web = new WebView(this);
        web.setBackgroundColor(0xFFEEF2FC);
        android.widget.FrameLayout frame = new android.widget.FrameLayout(this);
        frame.setBackgroundColor(0xFF2340B8);
        frame.addView(web);
        setContentView(frame);
        // From Android 15 apps draw under the system bars, so keep clear of them and of the keyboard.
        if (Build.VERSION.SDK_INT >= 30) frame.setOnApplyWindowInsetsListener((v, in) -> {
            Insets i = in.getInsets(android.view.WindowInsets.Type.systemBars() | android.view.WindowInsets.Type.displayCutout() | android.view.WindowInsets.Type.ime());
            v.setPadding(i.left, i.top, i.right, i.bottom);
            return android.view.WindowInsets.CONSUMED;
        });
        WebSettings s = web.getSettings();
        s.setJavaScriptEnabled(true);
        s.setDomStorageEnabled(true);
        s.setAllowFileAccess(false);
        s.setTextZoom(100);
        WebViewAssetLoader.AssetsPathHandler own = new WebViewAssetLoader.AssetsPathHandler(this);
        WebViewAssetLoader assets = new WebViewAssetLoader.Builder()
            .addPathHandler("/assets/", path -> {
                WebResourceResponse r = own.handle(path);
                if (r != null && path.endsWith(".js")) r.setMimeType("text/javascript");
                if (r != null && path.endsWith(".wasm")) r.setMimeType("application/wasm");
                return r;
            })
            .addPathHandler("/in/", path -> {
                Uri u = served.get(Integer.parseInt(path));
                try { return u == null ? null : new WebResourceResponse("application/octet-stream", null, getContentResolver().openInputStream(u)); }
                catch (Exception e) { return null; }
            }).build();
        web.setWebViewClient(new WebViewClient() {
            @Override public WebResourceResponse shouldInterceptRequest(WebView v, WebResourceRequest r) { return assets.shouldInterceptRequest(r.getUrl()); }
            @Override public boolean shouldOverrideUrlLoading(WebView v, WebResourceRequest r) { return !r.getUrl().toString().startsWith("https://appassets.androidplatform.net/"); }
            @Override public boolean onRenderProcessGone(WebView v, RenderProcessGoneDetail d) { recreate(); return true; }   // ran out of memory: start again instead of closing
        });
        web.setWebChromeClient(new WebChromeClient() {
            @Override public boolean onShowFileChooser(WebView v, ValueCallback<Uri[]> cb, FileChooserParams p) { return choose(cb, p); }
        });
        web.addJavascriptInterface(new Bridge(), "Native");
        if (state == null) take(getIntent());
        if (Build.VERSION.SDK_INT < 29 && checkSelfPermission(Manifest.permission.WRITE_EXTERNAL_STORAGE) != PackageManager.PERMISSION_GRANTED)
            requestPermissions(new String[]{Manifest.permission.WRITE_EXTERNAL_STORAGE}, 3);
        boolean trying = (getApplicationInfo().flags & android.content.pm.ApplicationInfo.FLAG_DEBUGGABLE) != 0;   // only in test builds
        WebView.setWebContentsDebuggingEnabled(trying);
        String other = trying ? getIntent().getStringExtra("page") : null;
        if (other != null) web.loadData(other, "text/html", null); else web.loadUrl(HOME);
    }

    @Override protected void onNewIntent(Intent i) { super.onNewIntent(i); take(i); web.evaluateJavascript("window.takeIncoming&&takeIncoming()", null); }
    @Override public void onBackPressed() { web.evaluateJavascript("window.goBack?goBack():false", r -> { if (!"true".equals(r)) finish(); }); }
    @Override protected void onDestroy() { web.destroy(); super.onDestroy(); }

    void take(Intent i) {
        if (i == null || i.getAction() == null || (i.getFlags() & Intent.FLAG_ACTIVITY_LAUNCHED_FROM_HISTORY) != 0) return;
        List<Uri> got = new ArrayList<>();
        if (Intent.ACTION_VIEW.equals(i.getAction())) got.add(i.getData());
        else if (Intent.ACTION_SEND.equals(i.getAction())) got.add(i.getParcelableExtra(Intent.EXTRA_STREAM));
        else if (Intent.ACTION_SEND_MULTIPLE.equals(i.getAction())) { List<Uri> l = i.getParcelableArrayListExtra(Intent.EXTRA_STREAM); if (l != null) got.addAll(l); }
        for (Uri u : got) if (u != null && "content".equals(u.getScheme()) && !(getPackageName() + ".files").equals(u.getAuthority())) incoming.add(u);
    }

    boolean choose(ValueCallback<Uri[]> cb, WebChromeClient.FileChooserParams p) {
        if (waiting != null) waiting.onReceiveValue(null);
        waiting = cb; photo = null;
        try {
            if (p.isCaptureEnabled()) {
                File dir = new File(getCacheDir(), "camera"); dir.mkdirs();
                File[] old = dir.listFiles(); if (old != null) for (File f : old) if (System.currentTimeMillis() - f.lastModified() > 3600000) f.delete();
                photo = FileProvider.getUriForFile(this, getPackageName() + ".files", new File(dir, System.currentTimeMillis() + ".jpg"));
                Intent c = new Intent(MediaStore.ACTION_IMAGE_CAPTURE).putExtra(MediaStore.EXTRA_OUTPUT, photo).addFlags(Intent.FLAG_GRANT_WRITE_URI_PERMISSION | Intent.FLAG_GRANT_READ_URI_PERMISSION);
                c.setClipData(ClipData.newRawUri("", photo));
                startActivityForResult(c, 1);
                return true;
            }
            Set<String> types = new LinkedHashSet<>();
            for (String a : p.getAcceptTypes()) for (String t : a.split(",")) { t = t.trim(); if (t.contains("/")) types.add(t); }
            Intent i = new Intent(Intent.ACTION_OPEN_DOCUMENT).addCategory(Intent.CATEGORY_OPENABLE).setType(types.size() == 1 ? types.iterator().next() : "*/*");
            if (types.size() > 1) i.putExtra(Intent.EXTRA_MIME_TYPES, types.toArray(new String[0]));
            i.putExtra(Intent.EXTRA_ALLOW_MULTIPLE, p.getMode() == WebChromeClient.FileChooserParams.MODE_OPEN_MULTIPLE);
            startActivityForResult(i, 2);
        } catch (ActivityNotFoundException e) { waiting = null; cb.onReceiveValue(null); toast("This phone has no app for that."); }
        return true;
    }
    void toast(String t) { android.widget.Toast.makeText(this, t, android.widget.Toast.LENGTH_LONG).show(); }

    @Override protected void onActivityResult(int code, int result, Intent data) {
        if (waiting == null) return;
        List<Uri> out = new ArrayList<>();
        if (result == RESULT_OK) {
            if (code == 1 && photo != null) out.add(photo);
            else if (data != null && data.getClipData() != null) for (int i = 0; i < data.getClipData().getItemCount(); i++) out.add(data.getClipData().getItemAt(i).getUri());
            else if (data != null && data.getData() != null) out.add(data.getData());
        }
        waiting.onReceiveValue(out.isEmpty() ? null : out.toArray(new Uri[0])); waiting = null;
    }

    class Bridge {
        OutputStream stream; Uri target; File plain;

        @JavascriptInterface public boolean begin(String name, String mime, String folder) {
            try {
                close(); target = null; plain = null;
                name = name.replaceAll("[\\\\/:*?\"<>|\\x00-\\x1f]", "_"); folder = folder.replaceAll("[\\\\/:*?\"<>|\\x00-\\x1f]", "_");
                String path = Environment.DIRECTORY_DOWNLOADS + "/PDFMitra" + (folder.isEmpty() ? "" : "/" + folder);
                if (Build.VERSION.SDK_INT >= 29) {
                    ContentValues v = new ContentValues();
                    v.put(MediaStore.Downloads.DISPLAY_NAME, name); v.put(MediaStore.Downloads.MIME_TYPE, mime); v.put(MediaStore.Downloads.RELATIVE_PATH, path); v.put(MediaStore.Downloads.IS_PENDING, 1);
                    target = getContentResolver().insert(MediaStore.Downloads.EXTERNAL_CONTENT_URI, v);
                    stream = getContentResolver().openOutputStream(target);
                } else {
                    File dir = new File(Environment.getExternalStorageDirectory(), path); dir.mkdirs();
                    int dot = name.lastIndexOf('.'), n = 1; plain = new File(dir, name);
                    while (plain.exists()) plain = new File(dir, name.substring(0, dot) + " (" + n++ + ")" + name.substring(dot));
                    stream = new FileOutputStream(plain); target = FileProvider.getUriForFile(MainActivity.this, getPackageName() + ".files", plain);
                }
                return stream != null;
            } catch (Exception e) { drop(); return false; }
        }
        @JavascriptInterface public boolean chunk(String b64) { try { stream.write(Base64.decode(b64, Base64.DEFAULT)); return true; } catch (Exception e) { drop(); return false; } }
        @JavascriptInterface public String end() {
            try {
                stream.close(); stream = null;
                if (plain == null) { ContentValues v = new ContentValues(); v.put(MediaStore.Downloads.IS_PENDING, 0); getContentResolver().update(target, v, null, null); }
                else android.media.MediaScannerConnection.scanFile(MainActivity.this, new String[]{plain.getPath()}, null, null);
                return target.toString();
            } catch (Exception e) { drop(); return ""; }
        }
        void close() { try { if (stream != null) stream.close(); } catch (IOException ignored) {} stream = null; }
        /** Removes a half-written file. */
        void drop() { close(); try { if (plain != null) plain.delete(); else if (target != null) getContentResolver().delete(target, null, null); } catch (Exception ignored) {} target = null; }

        @JavascriptInterface public boolean open(String uri, String mime) {
            try { startActivity(Intent.createChooser(new Intent(Intent.ACTION_VIEW).setDataAndType(Uri.parse(uri), mime).addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION), null).putExtra(Intent.EXTRA_EXCLUDE_COMPONENTS, new ComponentName[]{getComponentName()})); return true; }
            catch (Exception e) { return false; }
        }
        @JavascriptInterface public void share(String uris, String mime) {
            ArrayList<Uri> l = new ArrayList<>(); for (String u : uris.split("\n")) l.add(Uri.parse(u));
            Intent i = new Intent(l.size() == 1 ? Intent.ACTION_SEND : Intent.ACTION_SEND_MULTIPLE).setType(mime).addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION);
            if (l.size() == 1) i.putExtra(Intent.EXTRA_STREAM, l.get(0)); else i.putParcelableArrayListExtra(Intent.EXTRA_STREAM, l);
            ClipData c = ClipData.newRawUri("", l.get(0)); for (int k = 1; k < l.size(); k++) c.addItem(new ClipData.Item(l.get(k))); i.setClipData(c);
            startActivity(Intent.createChooser(i, null));
        }
        /** Photos the web page can't open, such as HEIC from an iPhone. */
        @JavascriptInterface public String decode(String b64) {
            try {
                byte[] d = Base64.decode(b64, Base64.DEFAULT); Bitmap b;
                if (Build.VERSION.SDK_INT >= 28) b = ImageDecoder.decodeBitmap(ImageDecoder.createSource(ByteBuffer.wrap(d)), (dec, info, src) -> { dec.setAllocator(ImageDecoder.ALLOCATOR_SOFTWARE); int m = Math.max(info.getSize().getWidth(), info.getSize().getHeight()); if (m > 3000) dec.setTargetSampleSize((m + 2999) / 3000); });
                else b = BitmapFactory.decodeByteArray(d, 0, d.length);
                ByteArrayOutputStream o = new ByteArrayOutputStream(); b.compress(Bitmap.CompressFormat.JPEG, 92, o); return Base64.encodeToString(o.toByteArray(), Base64.NO_WRAP);
            } catch (Exception | OutOfMemoryError e) { return ""; }
        }
        @JavascriptInterface public String incoming() {
            JSONArray a = new JSONArray();
            synchronized (incoming) {
                for (Uri u : incoming) try {
                    String name = u.getLastPathSegment();
                    try (Cursor c = getContentResolver().query(u, new String[]{OpenableColumns.DISPLAY_NAME}, null, null, null)) { if (c != null && c.moveToFirst() && c.getString(0) != null) name = c.getString(0); }
                    int id = ++serial; served.put(id, u); a.put(new JSONObject().put("name", name).put("type", String.valueOf(getContentResolver().getType(u))).put("path", "/in/" + id));
                } catch (Exception ignored) {}
                incoming.clear();
            }
            return a.toString();
        }
    }
}
