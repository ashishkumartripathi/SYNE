package com.signary.mobile;

import android.os.Bundle;
import com.getcapacitor.BridgeActivity;

public class MainActivity extends BridgeActivity {
    @Override
    public void onCreate(Bundle savedInstanceState) {
        registerPlugin(SignaryNativePlugin.class);
        super.onCreate(savedInstanceState);
    }
}
