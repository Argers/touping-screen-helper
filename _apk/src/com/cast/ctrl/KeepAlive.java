package com.cast.ctrl;

import android.app.Activity;
import android.app.ActivityManager;
import android.content.ComponentName;
import android.content.Context;
import android.content.Intent;
import android.net.Uri;
import android.os.Build;
import android.os.PowerManager;
import android.provider.Settings;
import android.widget.Toast;

/**
 * 保活与系统权限辅助：
 * - 黑屏期间持有 PARTIAL_WAKE_LOCK，防止系统深度休眠回收进程
 * - 忽略电池优化（Doze 白名单）状态检测与申请
 * - 自启动 / 后台运行设置跳转
 * - 最近任务内隐藏
 */
public final class KeepAlive {
    private KeepAlive() {}

    private static PowerManager.WakeLock wl;
    private static final String TAG = "castctrl:screenblack";
    // 最长持有 12 小时，防止异常情况下永久持锁耗电
    private static final long MAX_HOLD_MS = 12L * 60 * 60 * 1000;

    /** 黑屏开始：持有唤醒锁（CPU 不休眠，进程不易被杀） */
    public static synchronized void acquire(Context c) {
        release();
        try {
            PowerManager pm = (PowerManager) c.getApplicationContext()
                    .getSystemService(Context.POWER_SERVICE);
            if (pm == null) return;
            wl = pm.newWakeLock(PowerManager.PARTIAL_WAKE_LOCK, TAG);
            wl.acquire(MAX_HOLD_MS);
            android.util.Log.d("CastCtrl", "wakelock acquired=" + wl.isHeld());
        } catch (Throwable t) {
            android.util.Log.e("CastCtrl", "wakelock acquire failed: " + t);
            wl = null;
        }
    }

    /** 亮屏：释放唤醒锁 */
    public static synchronized void release() {
        try {
            if (wl != null && wl.isHeld()) wl.release();
        } catch (Throwable ignored) {
        }
        wl = null;
    }

    public static synchronized boolean isHeld() {
        return wl != null && wl.isHeld();
    }

    /** 是否已忽略电池优化（Doze 白名单） */
    public static boolean isIgnoringBattery(Context c) {
        try {
            PowerManager pm = (PowerManager) c.getSystemService(Context.POWER_SERVICE);
            return pm != null && pm.isIgnoringBatteryOptimizations(c.getPackageName());
        } catch (Throwable t) {
            return false;
        }
    }

    /** 请求忽略电池优化：优先弹系统授权框，失败则退回设置页 */
    public static void requestIgnoreBattery(Context c) {
        try {
            Intent i = new Intent(Settings.ACTION_REQUEST_IGNORE_BATTERY_OPTIMIZATIONS);
            i.setData(Uri.parse("package:" + c.getPackageName()));
            i.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK);
            c.startActivity(i);
            return;
        } catch (Throwable ignored) {
        }
        try {
            Intent i = new Intent(Settings.ACTION_IGNORE_BATTERY_OPTIMIZATION_SETTINGS);
            i.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK);
            c.startActivity(i);
        } catch (Throwable t) {
            Toast.makeText(c, "无法打开设置页，请手动搜索「电池优化」", Toast.LENGTH_LONG).show();
            openAppDetails(c);
        }
    }

    /** 打开自启动管理：优先机型专用页面，否则退回应用详情页 */
    public static void openAutostart(Context c) {
        // 常见国产 ROM 的自启动管理 Activity（荣耀 MagicOS / 华为 EMUI / 小米 / vivo / oppo）
        String[][] candidates = {
                {"com.huawei.systemmanager", "com.huawei.systemmanager.startupmgr.ui.StartupNormalActivity"},
                {"com.huawei.systemmanager", "com.huawei.systemmanager.comm.manager.appmanager.HwAppManagerActivity"},
                {"com.miui.securitycenter", "com.miui.permcenter.autostart.AutoStartManagementActivity"},
                {"com.vivo.permissionmanager", "com.vivo.permissionmanager.activity.BgStartUpManagerActivity"},
                {"com.coloros.safecenter", "com.coloros.safecenter.permission.startup.StartupAppListActivity"},
                {"com.android.settings", "com.android.settings.applications.ManageApplications"},
        };
        for (String[] cand : candidates) {
            Intent i = new Intent();
            i.setComponent(new ComponentName(cand[0], cand[1]));
            i.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK);
            try {
                if (c.getPackageManager().resolveActivity(i, 0) != null) {
                    c.startActivity(i);
                    return;
                }
            } catch (Throwable ignored) {
            }
        }
        openAppDetails(c);
    }

    /** 应用详情页（用户可手动开自启动 / 后台运行 / 电池） */
    public static void openAppDetails(Context c) {
        try {
            Intent i = new Intent(Settings.ACTION_APPLICATION_DETAILS_SETTINGS);
            i.setData(Uri.parse("package:" + c.getPackageName()));
            i.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK);
            c.startActivity(i);
        } catch (Throwable t) {
            Toast.makeText(c, "无法打开应用设置页", Toast.LENGTH_LONG).show();
        }
    }

    /** 从最近任务列表隐藏当前任务（API 21+） */
    public static void hideFromRecents(Activity a) {
        setExcludeFromRecents(a, true);
    }

    /** 恢复在最近任务列表显示（关闭隐藏时必须显式调用，否则旧 task 仍被排除） */
    public static void showInRecents(Activity a) {
        setExcludeFromRecents(a, false);
    }

    private static void setExcludeFromRecents(Activity a, boolean exclude) {
        if (Build.VERSION.SDK_INT < Build.VERSION_CODES.LOLLIPOP) return;
        try {
            ActivityManager am = (ActivityManager) a.getSystemService(Context.ACTIVITY_SERVICE);
            if (am == null) return;
            for (ActivityManager.AppTask task : am.getAppTasks()) {
                task.setExcludeFromRecents(exclude);
            }
        } catch (Throwable ignored) {
        }
    }
}
