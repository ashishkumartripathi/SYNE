package com.signary.mobile;

import android.Manifest;
import android.os.Bundle;
import android.speech.tts.TextToSpeech;

import com.getcapacitor.JSObject;
import com.getcapacitor.PermissionState;
import com.getcapacitor.Plugin;
import com.getcapacitor.PluginCall;
import com.getcapacitor.PluginMethod;
import com.getcapacitor.annotation.CapacitorPlugin;
import com.getcapacitor.annotation.Permission;
import com.getcapacitor.annotation.PermissionCallback;

import java.util.Locale;
import java.util.UUID;

@CapacitorPlugin(
    name = "SignaryNative",
    permissions = {
        @Permission(strings = { Manifest.permission.CAMERA }, alias = "camera")
    }
)
public class SignaryNativePlugin extends Plugin {
    private TextToSpeech tts;
    private volatile boolean ttsReady = false;

    @Override
    public void load() {
        super.load();
        tts = new TextToSpeech(getContext(), status -> {
            if (status == TextToSpeech.SUCCESS) {
                int langRes = tts.setLanguage(Locale.US);
                ttsReady = langRes != TextToSpeech.LANG_MISSING_DATA && langRes != TextToSpeech.LANG_NOT_SUPPORTED;
                if (!ttsReady) {
                    ttsReady = true; // Fallback to device locale if US English data absent
                }
            } else {
                ttsReady = false;
            }
        });
    }

    @Override
    protected void handleOnDestroy() {
        if (tts != null) {
            tts.stop();
            tts.shutdown();
            tts = null;
        }
        ttsReady = false;
        super.handleOnDestroy();
    }

    @PluginMethod
    public void checkCameraPermission(PluginCall call) {
        PermissionState state = getPermissionState("camera");
        JSObject ret = new JSObject();
        ret.put("granted", state == PermissionState.GRANTED);
        ret.put("status", state.toString().toLowerCase(Locale.ROOT));
        call.resolve(ret);
    }

    @PluginMethod
    public void ensureCameraPermission(PluginCall call) {
        if (getPermissionState("camera") == PermissionState.GRANTED) {
            JSObject ret = new JSObject();
            ret.put("granted", true);
            ret.put("status", "granted");
            call.resolve(ret);
            return;
        }
        requestPermissionForAlias("camera", call, "cameraPermissionCallback");
    }

    @PermissionCallback
    private void cameraPermissionCallback(PluginCall call) {
        PermissionState state = getPermissionState("camera");
        JSObject ret = new JSObject();
        ret.put("granted", state == PermissionState.GRANTED);
        ret.put("status", state == PermissionState.GRANTED ? "granted" : "denied");
        call.resolve(ret);
    }

    @PluginMethod
    public void isSpeechAvailable(PluginCall call) {
        JSObject ret = new JSObject();
        ret.put("available", tts != null && ttsReady);
        call.resolve(ret);
    }

    @PluginMethod
    public void speak(PluginCall call) {
        String text = call.getString("text", "").trim();
        float rate = call.getFloat("rate", 0.96f);
        float pitch = call.getFloat("pitch", 1.0f);

        JSObject ret = new JSObject();
        if (text.isEmpty() || tts == null || !ttsReady) {
            ret.put("started", false);
            call.resolve(ret);
            return;
        }

        tts.setSpeechRate(Math.max(0.5f, Math.min(2.0f, rate)));
        tts.setPitch(Math.max(0.5f, Math.min(2.0f, pitch)));
        int res = tts.speak(text, TextToSpeech.QUEUE_FLUSH, new Bundle(), UUID.randomUUID().toString());
        ret.put("started", res == TextToSpeech.SUCCESS);
        call.resolve(ret);
    }

    @PluginMethod
    public void stopSpeech(PluginCall call) {
        if (tts != null) {
            tts.stop();
        }
        call.resolve();
    }
}
