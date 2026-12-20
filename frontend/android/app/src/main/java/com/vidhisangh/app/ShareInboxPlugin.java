package com.vidhisangh.app;

import android.content.ContentResolver;
import android.content.Intent;
import android.net.Uri;
import android.os.Build;
import android.util.Base64;
import android.util.Log;
import com.getcapacitor.JSArray;
import com.getcapacitor.JSObject;
import com.getcapacitor.Plugin;
import com.getcapacitor.PluginCall;
import com.getcapacitor.PluginMethod;
import com.getcapacitor.annotation.CapacitorPlugin;
import java.io.ByteArrayOutputStream;
import java.io.InputStream;
import java.util.ArrayList;
import java.util.List;

/**
 * "Share to VidhiSangh" from any other app (owner, 20 Dec 2026): Android's share sheet lists the app for
 * text, links and photos (intent filters in AndroidManifest.xml). The shared item is held here until the
 * web app asks for it with take(); core/platform/share-inbox.ts then opens a new post with it.
 *
 * Photos are read through the sender's content URI (the grant lasts while this activity holds the intent)
 * and handed over as base64: at most MAX_FILES photos of at most MAX_BYTES each. Video is not accepted —
 * posts carry photos only.
 */
@CapacitorPlugin(name = "ShareInbox")
public class ShareInboxPlugin extends Plugin {
    private static final int MAX_FILES = 4;
    private static final int MAX_BYTES = 12 * 1024 * 1024;

    private JSObject pending;

    @Override
    public void load() {
        capture(getActivity().getIntent());
    }

    @Override
    protected void handleOnNewIntent(Intent intent) {
        super.handleOnNewIntent(intent);
        if (capture(intent)) notifyListeners("shareReceived", new JSObject(), true);
    }

    /** The waiting shared item (text and photos), once: a second call returns nothing. */
    @PluginMethod
    public void take(PluginCall call) {
        JSObject out = pending != null ? pending : new JSObject();
        pending = null;
        call.resolve(out);
    }

    private boolean capture(Intent intent) {
        if (intent == null) return false;
        String action = intent.getAction();
        if (!Intent.ACTION_SEND.equals(action) && !Intent.ACTION_SEND_MULTIPLE.equals(action)) return false;

        JSObject item = new JSObject();
        String subject = intent.getStringExtra(Intent.EXTRA_SUBJECT);
        CharSequence text = intent.getCharSequenceExtra(Intent.EXTRA_TEXT);
        if (subject != null) item.put("subject", subject);
        if (text != null) item.put("text", text.toString());

        JSArray files = new JSArray();
        for (Uri uri : streams(intent, action)) {
            if (files.length() >= MAX_FILES) break;
            JSObject file = read(uri, intent.getType());
            if (file != null) files.put(file);
        }
        item.put("files", files);

        // Do not handle the same share again when the activity is recreated (rotation, theme change).
        intent.setAction(Intent.ACTION_MAIN);
        if (text == null && subject == null && files.length() == 0) return false;
        pending = item;
        return true;
    }

    @SuppressWarnings("deprecation")
    private static List<Uri> streams(Intent intent, String action) {
        List<Uri> out = new ArrayList<>();
        if (Intent.ACTION_SEND.equals(action)) {
            Uri one = Build.VERSION.SDK_INT >= 33
                ? intent.getParcelableExtra(Intent.EXTRA_STREAM, Uri.class)
                : (Uri) intent.getParcelableExtra(Intent.EXTRA_STREAM);
            if (one != null) out.add(one);
        } else {
            ArrayList<Uri> many = Build.VERSION.SDK_INT >= 33
                ? intent.getParcelableArrayListExtra(Intent.EXTRA_STREAM, Uri.class)
                : intent.getParcelableArrayListExtra(Intent.EXTRA_STREAM);
            if (many != null) out.addAll(many);
        }
        return out;
    }

    private JSObject read(Uri uri, String declared) {
        ContentResolver resolver = getContext().getContentResolver();
        String mime = resolver.getType(uri);
        // Some senders' providers report no type: trust the share's own image type then ("image/*" → JPEG;
        // the web side re-encodes every photo to JPEG before upload anyway).
        if (mime == null && declared != null && declared.startsWith("image/")) {
            mime = declared.equals("image/*") ? "image/jpeg" : declared;
        }
        if (mime == null || !mime.startsWith("image/")) {
            Log.w("ShareInbox", "skipped a shared item that is not a photo: " + mime);
            return null;
        }
        try (InputStream in = resolver.openInputStream(uri)) {
            if (in == null) return null;
            ByteArrayOutputStream buf = new ByteArrayOutputStream();
            byte[] chunk = new byte[64 * 1024];
            int n;
            while ((n = in.read(chunk)) != -1) {
                buf.write(chunk, 0, n);
                if (buf.size() > MAX_BYTES) {
                    Log.w("ShareInbox", "skipped a shared photo over " + (MAX_BYTES >> 20) + " MB");
                    return null;
                }
            }
            JSObject file = new JSObject();
            file.put("mime", mime);
            file.put("data", Base64.encodeToString(buf.toByteArray(), Base64.NO_WRAP));
            return file;
        } catch (Exception e) {
            Log.w("ShareInbox", "could not read a shared photo", e);
            return null;
        }
    }
}
