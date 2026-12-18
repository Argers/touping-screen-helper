package com.cast.ctrl;

import android.content.BroadcastReceiver;
import android.content.Context;
import android.content.Intent;
import android.os.Handler;
import android.os.Looper;
import android.widget.Toast;

/**
 * 统一动作入口：所有触发方式（音量键/悬浮球/通知栏/小组件/快捷方式）
 * 最终都通过广播 ACTION_BLACK / ACTION_WAKE / ACTION_TOGGLE 到这里，
 * 再调用同一个 ScreenPower。这样保证行为完全一致。
 */
public final class Actions {
    public static final String ACTION_BLACK = "com.cast.ctrl.action.BLACK";
    public static final String ACTION_WAKE  = "com.cast.ctrl.action.WAKE";
    public static final String ACTION_TOGGLE = "com.cast.ctrl.action.TOGGLE";
    public static final String EXTRA_SILENT = "silent"; // 不弹 toast（快捷方式/AI键用）

    private Actions() {}

    private static boolean isScreenOn(Context c) {
        // 用 Display Power 判断逻辑屏是否 ON；面板被关但逻辑屏仍 ON 时视为"已黑屏"
        // 因此这里用一个本地持久化标志来判断当前是否处于"黑屏模式"
        return !c.getSharedPreferences("cast", Context.MODE_PRIVATE)
                .getBoolean("blacked", false);
    }

    private static void setBlacked(Context c, boolean blacked) {
        c.getSharedPreferences("cast", Context.MODE_PRIVATE).edit()
                .putBoolean("blacked", blacked).apply();
    }

    /** 统一执行入口 */
    public static void run(Context c, String action, boolean silent) {
        if (!ScreenPower.isAvailable()) {
            if (!silent) toast(c, "尚未获得授权，请打开 App 完成授权");
            return;
        }
        final boolean black;
        if (ACTION_BLACK.equals(action)) black = true;
        else if (ACTION_WAKE.equals(action)) black = false;
        else if (ACTION_TOGGLE.equals(action)) black = isScreenOn(c);
        else return;

        if (black) {
            if (!silent) toast(c, "正在黑屏（投屏继续）…");
            KeepAlive.acquire(c); // 黑屏期间持唤醒锁，防止系统休眠杀进程
            android.util.Log.d("CastCtrl", "BLACK fired, wakelock=" + KeepAlive.isHeld());
            ScreenPower.fireAndForgetBlack(c);
            setBlacked(c, true);
        } else {
            if (!silent) toast(c, "正在恢复亮屏…");
            ScreenPower.fireAndForgetWake(c);
            KeepAlive.release(); // 亮屏释放唤醒锁
            setBlacked(c, false);
        }
    }

    private static void toast(final Context c, final String s) {
        new Handler(Looper.getMainLooper()).post(new Runnable() {
            @Override public void run() { Toast.makeText(c, s, Toast.LENGTH_SHORT).show(); }
        });
    }

    /** 接收广播的 Receiver（Manifest 静态注册，供小组件/通知栏 PendingIntent 触发） */
    public static final class Receiver extends BroadcastReceiver {
        @Override public void onReceive(Context c, Intent i) {
            String a = i.getAction();
            boolean silent = i.getBooleanExtra(EXTRA_SILENT, false);
            if (ACTION_BLACK.equals(a) || ACTION_WAKE.equals(a) || ACTION_TOGGLE.equals(a)) {
                run(c, a, silent);
            }
        }
    }
}
