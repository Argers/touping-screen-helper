package com.cast.ctrl;

import android.accessibilityservice.AccessibilityService;
import android.view.KeyEvent;
import android.view.accessibility.AccessibilityEvent;
import android.widget.Toast;

/**
 * 无障碍服务：后台拦截物理音量键，长按触发黑屏/亮屏（短按仍调音量）。
 * 与 MainActivity 的前台拦截共用 LongPress，共用同一套阈值与行为。
 * 注意：部分 ROM（如 MagicOS）会把音量键优先交给 MediaSession，
 * 此时以前台 Activity 拦截为准；本服务作为后台补充说明。
 */
public class KeyService extends AccessibilityService {
    private LongPress detector;

    @Override
    public void onCreate() {
        super.onCreate();
        detector = LongPress.get(this);
    }

    @Override
    protected void onServiceConnected() {
        super.onServiceConnected();
        Toast.makeText(this, "投屏黑屏助手：音量键已就绪（长按上=亮屏/长按下=黑屏）", Toast.LENGTH_LONG).show();
    }

    @Override
    public boolean onKeyEvent(KeyEvent event) {
        return detector != null && detector.onKey(event);
    }

    @Override
    public void onAccessibilityEvent(AccessibilityEvent event) { }

    @Override
    public void onInterrupt() { }

    @Override
    public void onDestroy() {
        if (detector != null) detector.destroy();
        super.onDestroy();
    }
}
