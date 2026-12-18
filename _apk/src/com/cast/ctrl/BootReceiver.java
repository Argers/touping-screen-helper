package com.cast.ctrl;

import android.content.BroadcastReceiver;
import android.content.Context;
import android.content.Intent;
import android.os.Build;

/**
 * 开机 / 应用更新后恢复后台服务：
 * 恢复常驻通知（前台服务保活锚点）与用户已开启的翻转控制，
 * 减少黑屏久后置后台被系统回收导致无法唤醒的问题。
 */
public class BootReceiver extends BroadcastReceiver {
    @Override public void onReceive(Context c, Intent intent) {
        String a = intent == null ? null : intent.getAction();
        if (a == null) return;
        if (!Intent.ACTION_BOOT_COMPLETED.equals(a)
                && !"android.intent.action.QUICKBOOT_POWERON".equals(a)
                && !"android.intent.action.LOCKED_BOOT_COMPLETED".equals(a)
                && !Intent.ACTION_MY_PACKAGE_REPLACED.equals(a)) return;

        try {
            // 常驻通知：前台服务保活锚点，始终恢复
            Intent n = new Intent(c, NotifyService.class);
            if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O) c.startForegroundService(n);
            else c.startService(n);
        } catch (Throwable ignored) {
        }
        try {
            if (Prefs.flipEnabled(c)) {
                Intent f = new Intent(c, FlipService.class);
                if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O) c.startForegroundService(f);
                else c.startService(f);
            }
        } catch (Throwable ignored) {
        }
    }
}
