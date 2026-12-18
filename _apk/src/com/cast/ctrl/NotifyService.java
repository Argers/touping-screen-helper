package com.cast.ctrl;

import android.app.Notification;
import android.app.NotificationChannel;
import android.app.NotificationManager;
import android.app.PendingIntent;
import android.app.Service;
import android.content.Context;
import android.content.Intent;
import android.content.pm.ServiceInfo;
import android.os.Build;
import android.os.IBinder;

/**
 * 前台常驻通知：下拉即可点「黑屏」「亮屏」「设置」。
 * 黑屏后屏幕点不到，但通知栏可以下拉，是黑屏状态下的重要入口。
 * 纯 framework 实现，不依赖 AndroidX。
 */
public class NotifyService extends Service {
    public static final String CHANNEL = "cast_ctrl_notify";
    private static final int NOTIFY_ID = 1001;
    public static Boolean isRunning = null;

    public static void start(Context c) {
        Intent i = new Intent(c, NotifyService.class);
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O) c.startForegroundService(i);
        else c.startService(i);
    }

    public static void stop(Context c) {
        c.stopService(new Intent(c, NotifyService.class));
    }

    @Override
    public void onCreate() {
        super.onCreate();
        isRunning = Boolean.TRUE;
        createChannel();
        Notification n = buildNotification();
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.UPSIDE_DOWN_CAKE) {
            startForeground(NOTIFY_ID, n, ServiceInfo.FOREGROUND_SERVICE_TYPE_DATA_SYNC);
        } else {
            startForeground(NOTIFY_ID, n);
        }
        // 部分 ROM（荣耀/MagicOS）前台服务通知不会立刻绘制，主动 notify 一次强制显示
        try {
            NotificationManager nm = (NotificationManager) getSystemService(NOTIFICATION_SERVICE);
            if (nm != null) nm.notify(NOTIFY_ID, buildNotification());
        } catch (Throwable ignored) {}
    }

    @Override
    public void onDestroy() {
        isRunning = null;
        super.onDestroy();
    }

    private void createChannel() {
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O) {
            NotificationChannel ch = new NotificationChannel(CHANNEL, "投屏黑屏助手 · 常驻控制",
                    NotificationManager.IMPORTANCE_DEFAULT);
            ch.setDescription("下拉即可黑屏 / 亮屏，黑屏后仍可操作");
            ch.enableVibration(false);
            ch.setSound(null, null);
            ch.setLockscreenVisibility(Notification.VISIBILITY_PUBLIC);
            NotificationManager nm = getSystemService(NotificationManager.class);
            if (nm != null) nm.createNotificationChannel(ch);
        }
    }

    /** 供主界面检测渠道是否被用户手动关掉 */
    public static boolean channelBlocked(Context c) {
        if (Build.VERSION.SDK_INT < Build.VERSION_CODES.O) return false;
        NotificationManager nm = (NotificationManager) c.getSystemService(NOTIFICATION_SERVICE);
        if (nm == null) return false;
        NotificationChannel ch = nm.getNotificationChannel(CHANNEL);
        return ch != null && ch.getImportance() == NotificationManager.IMPORTANCE_NONE;
    }

    private Notification buildNotification() {
        Notification.Builder b;
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O) {
            b = new Notification.Builder(this, CHANNEL);
        } else {
            b = new Notification.Builder(this);
        }
        b.setSmallIcon(android.R.drawable.ic_media_play)
                .setContentTitle("投屏黑屏助手")
                .setContentText("下拉使用黑屏 / 亮屏")
                .setOngoing(true)
                .setCategory(Notification.CATEGORY_SERVICE)
                .setVisibility(Notification.VISIBILITY_PUBLIC)
                .setPriority(Notification.PRIORITY_DEFAULT);

        // 黑屏 / 亮屏两个按钮（用 addAction，API 16+）
        b.addAction(android.R.drawable.ic_lock_power_off, "黑屏", pi(Actions.ACTION_BLACK));
        b.addAction(android.R.drawable.ic_media_play, "亮屏", pi(Actions.ACTION_WAKE));

        Intent open = new Intent(this, MainActivity.class);
        PendingIntent piOpen = PendingIntent.getActivity(this, 9, open, piFlags());
        b.setContentIntent(piOpen);
        return b.build();
    }

    private int piFlags() {
        int f = PendingIntent.FLAG_UPDATE_CURRENT;
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.M) f |= PendingIntent.FLAG_IMMUTABLE;
        return f;
    }

    private PendingIntent pi(String action) {
        Intent i = new Intent(action).setPackage(getPackageName());
        return PendingIntent.getBroadcast(this, action.hashCode(), i, piFlags());
    }

    @Override
    public int onStartCommand(Intent intent, int flags, int startId) {
        return START_STICKY;
    }

    @Override
    public IBinder onBind(Intent intent) { return null; }
}
