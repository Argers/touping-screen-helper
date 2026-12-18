package com.cast.ctrl;

import android.app.Service;
import android.content.Context;
import android.content.Intent;
import android.graphics.Color;
import android.graphics.PixelFormat;
import android.graphics.drawable.GradientDrawable;
import android.os.Build;
import android.os.IBinder;
import android.view.Gravity;
import android.view.MotionEvent;
import android.view.View;
import android.view.WindowManager;
import android.widget.LinearLayout;
import android.widget.PopupMenu;
import android.widget.TextView;
import android.widget.Toast;

/**
 * 置顶悬浮球：可拖动、可贴边隐藏（贴上/左/右边缘自动收起留一条边，点击边缘滑出）。
 * 单击球弹出菜单：黑屏 / 亮屏 / 切换 / 打开设置 / 关闭悬浮球。
 */
public class FloatService extends Service {
    private WindowManager wm;
    private WindowManager.LayoutParams lp;
    private View ball;
    private static boolean running = false;

    private static final int BALL = 132;      // 悬浮球直径 px
    private static final int PEEK = 8;        // 贴边露出宽度
    private static final int EDGE = 60;       // 吸附判定距离
    private String dock = null;               // top/left/right/null
    private boolean peeked = false;

    public static boolean isRunning() { return running; }
    public static void start(Context c) {
        if (running) return;
        Intent i = new Intent(c, FloatService.class);
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O) c.startForegroundService(i);
        else c.startService(i);
    }
    public static void stop(Context c) {
        if (!running) return;
        c.stopService(new Intent(c, FloatService.class));
    }

    @Override
    public void onCreate() {
        super.onCreate();
        running = true;
        wm = (WindowManager) getSystemService(WINDOW_SERVICE);
        buildBall();
        int w = wm.getDefaultDisplay().getWidth();
        int h = wm.getDefaultDisplay().getHeight();
        lp = new WindowManager.LayoutParams(
                BALL, BALL,
                Build.VERSION.SDK_INT >= Build.VERSION_CODES.O
                        ? WindowManager.LayoutParams.TYPE_APPLICATION_OVERLAY
                        : WindowManager.LayoutParams.TYPE_PHONE,
                WindowManager.LayoutParams.FLAG_NOT_FOCUSABLE | WindowManager.LayoutParams.FLAG_LAYOUT_NO_LIMITS,
                PixelFormat.TRANSLUCENT);
        lp.gravity = Gravity.TOP | Gravity.LEFT;
        lp.x = w - BALL - 40;
        lp.y = h / 3;
        try { wm.addView(ball, lp); } catch (Throwable t) {
            Toast.makeText(this, "悬浮球启动失败：" + t.getMessage(), Toast.LENGTH_LONG).show();
        }
    }

    private void buildBall() {
        ball = new LinearLayout(this);
        // 3D 圆角玻璃球：渐变主体 + 顶部高光 + 白色描边，颜色随主题
        int base = GlassUI.opaque(GlassUI.color(this, R.color.purple));
        GradientDrawable sh = new GradientDrawable();
        sh.setShape(GradientDrawable.OVAL);
        sh.setColor(GlassUI.isNight(this) ? 0x99000000 : 0x3D1B1B2E);
        GradientDrawable main = new GradientDrawable(
                GradientDrawable.Orientation.TOP_BOTTOM,
                new int[]{GlassUI.lighten(base), GlassUI.darken(base)});
        main.setShape(GradientDrawable.OVAL);
        main.setStroke(GlassUI.dp(this, 2),
                GlassUI.alpha(Color.WHITE, GlassUI.isNight(this) ? 0x66 : 0xE0));
        GradientDrawable gloss = new GradientDrawable(
                GradientDrawable.Orientation.TOP_BOTTOM,
                new int[]{GlassUI.alpha(Color.WHITE, GlassUI.isNight(this) ? 0x2E : 0x8C),
                        GlassUI.alpha(Color.WHITE, 0)});
        gloss.setShape(GradientDrawable.OVAL);
        android.graphics.drawable.LayerDrawable ld =
                new android.graphics.drawable.LayerDrawable(new android.graphics.drawable.Drawable[]{sh, main, gloss});
        ld.setLayerInset(0, 0, GlassUI.dp(this, 3), 0, -GlassUI.dp(this, 3));
        ld.setLayerInset(2, GlassUI.dp(this, 8), GlassUI.dp(this, 6), GlassUI.dp(this, 8), GlassUI.dp(this, 52));
        ball.setBackground(ld);
        TextView t = new TextView(this);
        t.setText("投");
        t.setTextColor(Color.WHITE);
        t.setTextSize(18);
        t.setTypeface(android.graphics.Typeface.DEFAULT_BOLD);
        t.setGravity(Gravity.CENTER);
        ((LinearLayout) ball).setGravity(Gravity.CENTER);
        ((LinearLayout) ball).addView(t, LinearLayout.LayoutParams.MATCH_PARENT, LinearLayout.LayoutParams.MATCH_PARENT);

        final int[] down = new int[2];
        final boolean[] moved = new boolean[1];
        ball.setOnTouchListener(new View.OnTouchListener() {
            @Override public boolean onTouch(View v, MotionEvent e) {
                switch (e.getAction()) {
                    case MotionEvent.ACTION_DOWN:
                        down[0] = (int) e.getRawX() - lp.x;
                        down[1] = (int) e.getRawY() - lp.y;
                        moved[0] = false;
                        // 贴边收起状态点击边缘 → 滑出
                        if (dock != null && !peeked) { peekOut(); return true; }
                        return true;
                    case MotionEvent.ACTION_MOVE:
                        int nx = (int) e.getRawX() - down[0];
                        int ny = (int) e.getRawY() - down[1];
                        if (Math.abs(nx - lp.x) > 8 || Math.abs(ny - lp.y) > 8) moved[0] = true;
                        lp.x = nx; lp.y = ny;
                        try { wm.updateViewLayout(ball, lp); } catch (Throwable ignored) {}
                        return true;
                    case MotionEvent.ACTION_UP:
                        if (!moved[0] && dock == null) showMenu(v);
                        else if (moved[0]) tryDock();
                        return true;
                }
                return false;
            }
        });
    }

    private void showMenu(View anchor) {
        PopupMenu pm = new PopupMenu(this, anchor);
        pm.getMenu().add(0, 1, 0, "手机黑屏 · 继续投屏");
        pm.getMenu().add(0, 2, 0, "恢复手机亮屏");
        pm.getMenu().add(0, 3, 0, "切换（黑/亮）");
        pm.getMenu().add(0, 4, 0, "打开设置");
        pm.getMenu().add(0, 5, 0, "关闭悬浮球");
        pm.setOnMenuItemClickListener(new PopupMenu.OnMenuItemClickListener() {
            @Override public boolean onMenuItemClick(android.view.MenuItem item) {
                switch (item.getItemId()) {
                    case 1: Actions.run(FloatService.this, Actions.ACTION_BLACK, false); break;
                    case 2: Actions.run(FloatService.this, Actions.ACTION_WAKE, false); break;
                    case 3: Actions.run(FloatService.this, Actions.ACTION_TOGGLE, false); break;
                    case 4: startActivity(new Intent(FloatService.this, MainActivity.class)
                            .addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)); break;
                    case 5: FloatService.stop(FloatService.this); break;
                }
                return true;
            }
        });
        pm.show();
    }

    private void tryDock() {
        int w = wm.getDefaultDisplay().getWidth();
        if (lp.y <= EDGE) { dock = "top"; peeked = false; dockHide(); }
        else if (lp.x <= EDGE) { dock = "left"; peeked = false; dockHide(); }
        else if (lp.x + BALL >= w - EDGE) { dock = "right"; peeked = false; dockHide(); }
        else { dock = null; }
    }

    private void dockHide() {
        int w = wm.getDefaultDisplay().getWidth();
        if ("top".equals(dock)) lp.y = -BALL + PEEK;
        else if ("left".equals(dock)) lp.x = -BALL + PEEK;
        else if ("right".equals(dock)) lp.x = w - PEEK;
        try { wm.updateViewLayout(ball, lp); } catch (Throwable ignored) {}
    }

    private void peekOut() {
        int w = wm.getDefaultDisplay().getWidth();
        if ("top".equals(dock)) lp.y = 0;
        else if ("left".equals(dock)) lp.x = 0;
        else if ("right".equals(dock)) lp.x = w - BALL;
        peeked = true;
        try { wm.updateViewLayout(ball, lp); } catch (Throwable ignored) {}
        // 3 秒后自动缩回
        ball.postDelayed(new Runnable() {
            @Override public void run() {
                if (dock != null && peeked) { peeked = false; dockHide(); }
            }
        }, 3000);
    }

    @Override
    public int onStartCommand(Intent intent, int flags, int startId) { return START_STICKY; }

    @Override
    public void onDestroy() {
        running = false;
        if (ball != null && wm != null) {
            try { wm.removeView(ball); } catch (Throwable ignored) {}
        }
        super.onDestroy();
    }

    @Override
    public IBinder onBind(Intent intent) { return null; }
}
