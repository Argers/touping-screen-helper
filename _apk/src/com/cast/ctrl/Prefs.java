package com.cast.ctrl;

import android.content.Context;
import android.content.SharedPreferences;

/** 统一保存用户可调参数 */
public final class Prefs {
    private Prefs() {}

    private static final String NAME = "cast_ctrl_prefs";
    public static final String KEY_LONG_PRESS_MS = "long_press_ms";
    public static final String KEY_FLIP = "flip_enabled";
    public static final String KEY_HIDE_RECENTS = "hide_recents";
    public static final String KEY_AUTOSTART = "autostart_enabled";
    public static final String KEY_BATTERY = "battery_opt_enabled";
    public static final long DEFAULT_LONG_PRESS_MS = 600;
    public static final long MIN_MS = 150;
    public static final long MAX_MS = 5000;

    private static SharedPreferences sp(Context c) {
        return c.getSharedPreferences(NAME, Context.MODE_PRIVATE);
    }

    public static long getLongPressMs(Context c) {
        long v = sp(c).getLong(KEY_LONG_PRESS_MS, DEFAULT_LONG_PRESS_MS);
        if (v < MIN_MS) v = MIN_MS;
        if (v > MAX_MS) v = MAX_MS;
        return v;
    }

    public static void setLongPressMs(Context c, long ms) {
        if (ms < MIN_MS) ms = MIN_MS;
        if (ms > MAX_MS) ms = MAX_MS;
        sp(c).edit().putLong(KEY_LONG_PRESS_MS, ms).apply();
    }

    public static boolean flipEnabled(Context c) {
        return sp(c).getBoolean(KEY_FLIP, false);
    }

    public static void setFlipEnabled(Context c, boolean on) {
        sp(c).edit().putBoolean(KEY_FLIP, on).apply();
    }

    /** 最近任务内隐藏（锁屏/清理后台时不易被划掉） */
    public static boolean hideRecents(Context c) {
        return sp(c).getBoolean(KEY_HIDE_RECENTS, false);
    }

    public static void setHideRecents(Context c, boolean on) {
        sp(c).edit().putBoolean(KEY_HIDE_RECENTS, on).apply();
    }

    /** 自启动与后台运行（引导用户到系统设置开启，这里记录用户是否已点开引导） */
    public static boolean autostartEnabled(Context c) {
        return sp(c).getBoolean(KEY_AUTOSTART, false);
    }

    public static void setAutostartEnabled(Context c, boolean on) {
        sp(c).edit().putBoolean(KEY_AUTOSTART, on).apply();
    }

    /** 忽略电池优化（真实状态由 PowerManager 决定，这里仅记录用户意图用于展示） */
    public static boolean batteryOptEnabled(Context c) {
        return sp(c).getBoolean(KEY_BATTERY, false);
    }

    public static void setBatteryOptEnabled(Context c, boolean on) {
        sp(c).edit().putBoolean(KEY_BATTERY, on).apply();
    }
}
