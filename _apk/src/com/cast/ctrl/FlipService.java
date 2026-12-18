package com.cast.ctrl;

import android.app.Notification;
import android.app.NotificationChannel;
import android.app.NotificationManager;
import android.app.PendingIntent;
import android.app.Service;
import android.content.Context;
import android.content.Intent;
import android.hardware.Sensor;
import android.hardware.SensorEvent;
import android.hardware.SensorEventListener;
import android.hardware.SensorManager;
import android.content.pm.ServiceInfo;
import android.os.Build;
import android.os.IBinder;
import android.os.PowerManager;
import android.widget.Toast;

/**
 * 翻转手机控制黑屏/亮屏：
 * - 屏幕朝下（扣在桌上 / 翻转过去）→ 黑屏继续投屏
 * - 屏幕朝上（翻回来）→ 恢复亮屏
 * 用加速度传感器 Z 轴判断朝向，带稳定性确认与冷却时间，避免误触发。
 */
public class FlipService extends Service implements SensorEventListener {
    public static final String CHANNEL = "cast_ctrl_flip";
    private static final int NOTIFY_ID = 1002;
    public static Boolean isRunning = null;

    private SensorManager sm;
    private Sensor accel;
    private PowerManager.WakeLock wakeLock;

    // 朝向判断：|Z| 足够大且 X/Y 较小才算“平放”
    private static final float FLAT_G = 7.5f;      // 约 9.8 的 76%，判定平放
    private static final long STABLE_MS = 700;     // 保持朝向多久才触发
    private static final long COOLDOWN_MS = 1500;  // 两次触发最小间隔

    private int stableFace = 0;   // 1=朝上  -1=朝下  0=未确定
    private long stableSince = 0;
    private long lastFire = 0;
    private int lastFiredFace = 0; // 上次已触发的朝向，避免同一朝向持续时反复触发
    private boolean firedForFace = false; // 当前稳定朝向是否已经触发过

    public static boolean isOn(Context c) { return isRunning != null && smAvailable(c); }
    private static boolean smAvailable(Context c) {
        SensorManager m = (SensorManager) c.getSystemService(Context.SENSOR_SERVICE);
        return m != null && m.getDefaultSensor(Sensor.TYPE_ACCELEROMETER) != null;
    }

    public static void start(Context c) {
        if (!smAvailable(c)) {
            Toast.makeText(c, "本机没有加速度传感器，无法使用翻转控制", Toast.LENGTH_LONG).show();
            return;
        }
        Prefs.setFlipEnabled(c, true);
        Intent i = new Intent(c, FlipService.class);
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O) c.startForegroundService(i);
        else c.startService(i);
    }

    public static void stop(Context c) {
        Prefs.setFlipEnabled(c, false);
        c.stopService(new Intent(c, FlipService.class));
    }

    @Override
    public void onCreate() {
        super.onCreate();
        isRunning = Boolean.TRUE;
        createChannel();
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.UPSIDE_DOWN_CAKE) {
            startForeground(NOTIFY_ID, buildNotification(), ServiceInfo.FOREGROUND_SERVICE_TYPE_DATA_SYNC);
        } else {
            startForeground(NOTIFY_ID, buildNotification());
        }

        sm = (SensorManager) getSystemService(Context.SENSOR_SERVICE);
        accel = sm != null ? sm.getDefaultSensor(Sensor.TYPE_ACCELEROMETER) : null;
        if (accel != null) sm.registerListener(this, accel, SensorManager.SENSOR_DELAY_NORMAL);

        PowerManager pm = (PowerManager) getSystemService(Context.POWER_SERVICE);
        if (pm != null) {
            wakeLock = pm.newWakeLock(PowerManager.PARTIAL_WAKE_LOCK, "castctrl:flip");
            try { wakeLock.acquire(); } catch (Throwable ignored) {}
        }
        Toast.makeText(this, "翻转控制已开启：屏幕朝下=黑屏，朝上=亮屏", Toast.LENGTH_LONG).show();
    }

    @Override
    public int onStartCommand(Intent intent, int flags, int startId) { return START_STICKY; }

    @Override
    public void onSensorChanged(SensorEvent e) {
        if (e.sensor.getType() != Sensor.TYPE_ACCELEROMETER) return;
        float x = e.values[0], y = e.values[1], z = e.values[2];

        // 平放判定：Z 主导，X/Y 较小
        int face;
        if (Math.abs(z) >= FLAT_G && Math.abs(x) < 5 && Math.abs(y) < 5) {
            face = z > 0 ? 1 : -1;  // 平放屏幕朝上 Z≈+9.8，朝下 Z≈-9.8
        } else {
            face = 0;               // 竖握 / 倾斜，不算翻转
        }

        long now = System.currentTimeMillis();
        if (face == 0) {
            // 竖握/倾斜：不算翻转，重置稳定判定，但保留"已触发"标记
            stableFace = 0;
            stableSince = 0;
            return;
        }

        if (face != stableFace) {
            // 朝向发生变化：重新开始稳定计时，并允许对新朝向触发一次
            stableFace = face;
            stableSince = now;
            firedForFace = false;
            return;
        }
        if (stableSince == 0 || now - stableSince < STABLE_MS) return;

        // 关键修复：同一朝向只触发一次，避免 toast 持续刷新/堆积
        if (firedForFace && face == lastFiredFace) return;

        // 冷却中只更新朝向，不重复触发
        if (now - lastFire < COOLDOWN_MS) return;

        lastFire = now;
        firedForFace = true;
        lastFiredFace = face;
        if (face < 0) {
            Actions.run(this, Actions.ACTION_BLACK, true);  // silent：翻转是静默操作，不弹 toast
        } else {
            Actions.run(this, Actions.ACTION_WAKE, true);
        }
    }

    @Override public void onAccuracyChanged(Sensor sensor, int accuracy) { }

    private void toast(String s) { Toast.makeText(this, s, Toast.LENGTH_SHORT).show(); }

    private void createChannel() {
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O) {
            NotificationChannel ch = new NotificationChannel(CHANNEL, "翻转控制",
                    NotificationManager.IMPORTANCE_LOW);
            ch.setDescription("翻转手机控制黑屏 / 亮屏");
            NotificationManager nm = getSystemService(NotificationManager.class);
            if (nm != null) nm.createNotificationChannel(ch);
        }
    }

    private Notification buildNotification() {
        Notification.Builder b;
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O) b = new Notification.Builder(this, CHANNEL);
        else b = new Notification.Builder(this);
        Intent open = new Intent(this, MainActivity.class);
        int f = PendingIntent.FLAG_UPDATE_CURRENT;
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.M) f |= PendingIntent.FLAG_IMMUTABLE;
        b.setSmallIcon(android.R.drawable.ic_media_play)
                .setContentTitle("投屏黑屏助手")
                .setContentText("翻转控制中：朝下黑屏 / 朝上亮屏")
                .setOngoing(true)
                .setContentIntent(PendingIntent.getActivity(this, 10, open, f));
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O) b.setChannelId(CHANNEL);
        return b.build();
    }

    @Override
    public void onDestroy() {
        isRunning = null;
        if (sm != null && this != null) {
            try { sm.unregisterListener(this); } catch (Throwable ignored) {}
        }
        if (wakeLock != null && wakeLock.isHeld()) {
            try { wakeLock.release(); } catch (Throwable ignored) {}
        }
        super.onDestroy();
    }

    @Override public IBinder onBind(Intent intent) { return null; }
}
