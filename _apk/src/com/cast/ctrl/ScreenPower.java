package com.cast.ctrl;

import android.content.Context;
import android.os.Build;
import android.os.IBinder;
import android.util.Log;

import java.io.BufferedReader;
import java.io.InputStreamReader;

import moe.shizuku.server.IRemoteProcess;
import moe.shizuku.server.IShizukuService;
import rikka.shizuku.Shizuku;

/**
 * 屏幕电源控制核心：通过 Shizuku 以 shell 身份执行 app_process 调用 screenctl.jar。
 * 只关物理面板、不改 Wakefulness，任何投屏软件捕获源都不受影响。
 */
public final class ScreenPower {
    private static final String TAG = "CastCtrl";
    public static final String REMOTE_JAR = "/data/local/tmp/cast_screenctl.jar";

    private ScreenPower() {}

    /** Shizuku 是否已拿到 binder 且已授权 */
    public static boolean isAvailable() {
        try {
            if (!Shizuku.pingBinder()) return false;
            return Shizuku.checkSelfPermission() == android.content.pm.PackageManager.PERMISSION_GRANTED;
        } catch (Throwable t) {
            return false;
        }
    }

    /**
     * 执行一次 shell 命令，返回 stdout+stderr 合并文本。
     */
    public static String exec(String... cmd) {
        StringBuilder sb = new StringBuilder();
        try {
            IBinder binder = Shizuku.getBinder();
            if (binder == null) return "ERR: Shizuku binder 未就绪";
            IShizukuService svc = IShizukuService.Stub.asInterface(binder);
            IRemoteProcess proc = svc.newProcess(cmd, null, null);
            if (proc == null) return "ERR: newProcess 返回 null";
            java.io.FileInputStream fis = new java.io.FileInputStream(proc.getInputStream().getFileDescriptor());
            BufferedReader reader = new BufferedReader(new InputStreamReader(fis, "UTF-8"));
            String line;
            while ((line = reader.readLine()) != null) {
                sb.append(line).append('\n');
            }
            reader.close();
            int code = proc.waitFor();
            sb.append("[exit=").append(code).append(']');
        } catch (Throwable t) {
            sb.append("ERR: ").append(t.toString());
            Log.e(TAG, "exec failed", t);
        }
        return sb.toString();
    }

    /** 把 jar 内容写入手机（通过 shell 的 cat > 重定向，内容为 base64 避免二进制流问题） */
    public static String installJar(String base64) {
        // 用 printf 写 base64，再 base64 -d 解码，避免 shell 转义问题
        String sh = "printf '%s' '" + base64 + "' | base64 -d > " + REMOTE_JAR + " && chmod 644 " + REMOTE_JAR + " && echo JAR_OK";
        return exec("sh", "-c", sh);
    }

    /** 黑屏：先唤醒系统到 Awake，再关物理面板 */
    public static String blackout() {
        StringBuilder r = new StringBuilder();
        r.append("wake: ").append(exec("input", "keyevent", "224")).append('\n');
        try { Thread.sleep(300); } catch (InterruptedException ignored) {}
        r.append("panel: ").append(exec("app_process",
                "-Djava.class.path=" + REMOTE_JAR,
                "/data/local/tmp", "com.cast.ScreenCtl", "off"));
        return r.toString();
    }

    /** 亮屏：开物理面板 + 唤醒系统 */
    public static String wakeup() {
        StringBuilder r = new StringBuilder();
        r.append("panel: ").append(exec("app_process",
                "-Djava.class.path=" + REMOTE_JAR,
                "/data/local/tmp", "com.cast.ScreenCtl", "on")).append('\n');
        r.append("wake: ").append(exec("input", "keyevent", "224"));
        return r.toString();
    }

    /** 异步执行黑屏（供广播/快捷方式/无障碍调用，不阻塞主线程） */
    public static void fireAndForgetBlack(final android.content.Context ctx) {
        new Thread(new Runnable() {
            @Override public void run() {
                ensureJar(ctx);
                blackout();
            }
        }, "cast-black").start();
    }

    /** 异步执行亮屏 */
    public static void fireAndForgetWake(final android.content.Context ctx) {
        new Thread(new Runnable() {
            @Override public void run() {
                ensureJar(ctx);
                wakeup();
            }
        }, "cast-wake").start();
    }

    /** 确保关屏模块已装到手机（jar 随 APK 在 assets 里） */
    private static void ensureJar(android.content.Context ctx) {
        try {
            java.io.File f = new java.io.File(REMOTE_JAR);
            // 通过 shell 检查文件存在且非空
            String r = exec("sh", "-c", "test -s " + REMOTE_JAR + " && echo YES || echo NO");
            if (r != null && r.contains("YES")) return;
            java.io.InputStream in = ctx.getAssets().open("screenctl.jar");
            java.io.ByteArrayOutputStream bos = new java.io.ByteArrayOutputStream();
            byte[] buf = new byte[4096];
            int n;
            while ((n = in.read(buf)) > 0) bos.write(buf, 0, n);
            in.close();
            String b64 = android.util.Base64.encodeToString(bos.toByteArray(), android.util.Base64.NO_WRAP);
            installJar(b64);
        } catch (Throwable t) {
            Log.e(TAG, "ensureJar failed", t);
        }
    }

    /** 诊断信息 */
    public static String diag() {
        StringBuilder r = new StringBuilder();
        r.append("model=").append(Build.MODEL).append("\n");
        r.append("sdk=").append(Build.VERSION.SDK_INT).append("\n");
        try { r.append("shizukuBinder=").append(Shizuku.pingBinder()).append("\n"); } catch (Throwable e) { r.append("pingBinder ERR=").append(e).append("\n"); }
        try { r.append("shizukuUid=").append(Shizuku.getUid()).append("\n"); } catch (Throwable e) { r.append("getUid ERR=").append(e).append("\n"); }
        try { r.append("shizukuVer=").append(Shizuku.getVersion()).append("\n"); } catch (Throwable e) { r.append("getVersion ERR=").append(e).append("\n"); }
        try { r.append("selfPerm=").append(Shizuku.checkSelfPermission()).append("\n"); } catch (Throwable e) { r.append("checkPerm ERR=").append(e).append("\n"); }
        r.append("--- id ---\n").append(exec("id"));
        return r.toString();
    }
}
