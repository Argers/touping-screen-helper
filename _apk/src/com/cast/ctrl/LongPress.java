package com.cast.ctrl;

import android.content.Context;
import android.media.AudioManager;
import android.os.Handler;
import android.util.Log;
import android.view.KeyEvent;

/**
 * 音量键长按检测器（Activity 前台拦截 与 无障碍后台服务 共用同一单例，避免重复触发）。
 *
 * 策略（完全接管）：
 * - App 吞掉所有音量键事件，系统 MediaSession 永远拿不到 → 不会连调音量、不会到顶震动。
 * - 短按：由 App 自己用 AudioManager 调一格音量（保留原生手感与音量条）。
 * - 长按：吞掉所有 repeat，按住达到自定义阈值触发黑屏/亮屏。
 */
public final class LongPress {
    private static LongPress INSTANCE;
    public static synchronized LongPress get(Context c) {
        if (INSTANCE == null) INSTANCE = new LongPress(c.getApplicationContext());
        return INSTANCE;
    }

    private final Context ctx;
    private final Handler h = new Handler();
    private Runnable pending;
    private boolean fired;
    private int watchedCode = 0;

    private LongPress(Context ctx) { this.ctx = ctx; }

    /** 返回 true=吞掉事件；false=交给系统（本类对音量键一律吞掉） */
    public boolean onKey(KeyEvent e) {
        int code = e.getKeyCode();
        if (code != KeyEvent.KEYCODE_VOLUME_UP && code != KeyEvent.KEYCODE_VOLUME_DOWN) return false;
        boolean isUp = code == KeyEvent.KEYCODE_VOLUME_UP;
        final String tag = isUp ? "LP-UP" : "LP-DOWN";

        if (e.getAction() == KeyEvent.ACTION_DOWN) {
            if (e.getRepeatCount() == 0) {
                cancel();
                watchedCode = code;
                fired = false;
                // 按下时不调音量：长按全程零音量调节→不会推到顶→无震动。
                // 短按的音量在抬键且未触发长按时补偿（见 ACTION_UP 分支）。
                final long holdMs = Prefs.getLongPressMs(ctx);
                Log.d("CastKey", tag + " start(swallowed), hold=" + holdMs);
                pending = new Runnable() {
                    @Override public void run() {
                        fired = true;
                        pending = null;
                        Log.d("CastKey", tag + " FIRED avail=" + ScreenPower.isAvailable());
                        Actions.run(ctx, isUp ? Actions.ACTION_WAKE : Actions.ACTION_BLACK, true);
                    }
                };
                h.postDelayed(pending, holdMs);
                return true; // 完全吞掉，系统无法连调音量
            } else {
                return true; // 吞掉 repeat
            }
        } else if (e.getAction() == KeyEvent.ACTION_UP) {
            Log.d("CastKey", tag + " up fired=" + fired);
            cancel();
            boolean wasFired = fired;
            // 短按（未触发长按）：抬键时补偿一格音量，保留原生短按调音量手感
            if (!wasFired) adjustVolume(isUp);
            fired = false;
            watchedCode = 0;
            return true; // 整个序列都吞掉
        }
        return true;
    }

    /** 模拟系统音量键的一格调节（带音量条 UI） */
    private void adjustVolume(boolean up) {
        try {
            AudioManager am = (AudioManager) ctx.getSystemService(Context.AUDIO_SERVICE);
            am.adjustStreamVolume(AudioManager.STREAM_MUSIC,
                    up ? AudioManager.ADJUST_RAISE : AudioManager.ADJUST_LOWER,
                    AudioManager.FLAG_SHOW_UI);
        } catch (Throwable t) {
            Log.w("CastKey", "adjustVolume failed: " + t);
        }
    }

    private void cancel() {
        if (pending != null) { h.removeCallbacks(pending); pending = null; }
    }

    public void destroy() { cancel(); }
}
