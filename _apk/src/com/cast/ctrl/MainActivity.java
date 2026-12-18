package com.cast.ctrl;

import android.Manifest;
import android.app.Activity;
import android.app.NotificationManager;
import android.content.Context;
import android.content.Intent;
import android.content.pm.PackageManager;
import android.content.res.Configuration;
import android.graphics.Color;
import android.graphics.Typeface;
import android.net.Uri;
import android.os.Build;
import android.os.Bundle;
import android.os.Handler;
import android.os.Looper;
import android.provider.Settings;
import android.text.InputType;
import android.text.TextUtils;
import android.view.Gravity;
import android.view.View;
import android.view.ViewGroup;
import android.widget.Button;
import android.widget.EditText;
import android.widget.FrameLayout;
import android.widget.LinearLayout;
import android.widget.ScrollView;
import android.widget.TextView;
import android.widget.Toast;

import rikka.shizuku.Shizuku;

/** 正式版主界面：液态玻璃 + 3D 圆角按钮，深浅色自适应，分两页可滚动 */
public class MainActivity extends Activity {
    private static final int REQ_SHIZUKU = 1001;
    private static final int REQ_NOTIFY = 1002;

    private TextView tvStatus;
    private TextView tvLog;
    private EditText etHold;
    private LinearLayout rootView;
    private View pageMain;
    private View pageMore;
    private TextView tabMain;
    private TextView tabMore;
    private int currentPage = 0;
    private int basePad;
    private int lastUiMode = -1;
    private LongPress keyDetector;
    private boolean pendingNotifyStart = false;
    private final Handler ui = new Handler(Looper.getMainLooper());

    private final Shizuku.OnRequestPermissionResultListener permListener =
            new Shizuku.OnRequestPermissionResultListener() {
                @Override public void onRequestPermissionResult(int code, int grant) {
                    if (code == REQ_SHIZUKU) {
                        toast(grant == PackageManager.PERMISSION_GRANTED ? "授权成功" : "授权被拒绝");
                        refreshStatus();
                    }
                }
            };
    private final Shizuku.OnBinderReceivedListener binderListener =
            new Shizuku.OnBinderReceivedListener() {
                @Override public void onBinderReceived() {
                    ui.post(new Runnable() { @Override public void run() { refreshStatus(); } });
                }
            };

    @Override protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);
        setTitle("投屏黑屏助手");
        setupStatusBar();
        // 前台按键拦截：App 在前台（黑屏后仍停留）时，音量键走这里，比无障碍可靠
        keyDetector = LongPress.get(this);
        lastUiMode = getResources().getConfiguration().uiMode & Configuration.UI_MODE_NIGHT_MASK;
        currentPage = getIntent().getIntExtra("page", 0);

        int pad = dp(14);
        // 整页液态玻璃背景
        LinearLayout root = new LinearLayout(this);
        root.setOrientation(LinearLayout.VERTICAL);
        root.setBackground(GlassUI.glassBackground(this));
        root.setPadding(pad, pad + getStatusBarHeight(), pad, pad);
        rootView = root;
        basePad = pad;

        // ===== 顶部固定：状态卡 =====
        LinearLayout head = newCard();
        tvStatus = new TextView(this);
        tvStatus.setTextSize(13);
        tvStatus.setTypeface(null, Typeface.BOLD);
        tvStatus.setBackground(GlassUI.glassCard(this, 14));
        tvStatus.setPadding(dp(12), dp(9), dp(12), dp(9));
        head.addView(tvStatus, new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT));
        LinearLayout.LayoutParams headLp = new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT);
        root.addView(head, headLp);

        // ===== 页签 =====
        LinearLayout tabs = new LinearLayout(this);
        tabs.setOrientation(LinearLayout.HORIZONTAL);
        tabs.setBackground(GlassUI.glassCard(this, 16));
        tabs.setPadding(dp(4), dp(4), dp(4), dp(4));
        LinearLayout.LayoutParams tabsLp = new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT);
        tabsLp.topMargin = dp(10);
        root.addView(tabs, tabsLp);

        tabMain = newTab("⚡ 控制", new Runnable() {
            @Override public void run() { switchPage(0); }
        });
        tabMore = newTab("⚙ 设置 / 保活", new Runnable() {
            @Override public void run() { switchPage(1); }
        });
        tabs.addView(tabMain, new LinearLayout.LayoutParams(0,
                ViewGroup.LayoutParams.WRAP_CONTENT, 1));
        tabs.addView(tabMore, new LinearLayout.LayoutParams(0,
                ViewGroup.LayoutParams.WRAP_CONTENT, 1));

        // ===== 内容区：两个独立可滚动页 =====
        FrameLayout holder = new FrameLayout(this);
        holder.setLayoutParams(new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, 0, 1));

        pageMain = newPage();
        LinearLayout cardMain = (LinearLayout) ((ScrollView) pageMain).getChildAt(0);

        // 主操作：3D 圆角大按钮
        cardMain.addView(btn("⬤", "手机黑屏 · 继续投屏", R.color.red, new Runnable() {
            @Override public void run() { Actions.run(MainActivity.this, Actions.ACTION_BLACK, false); }
        }, true));
        cardMain.addView(btn("◯", "恢复手机亮屏", R.color.teal, new Runnable() {
            @Override public void run() { Actions.run(MainActivity.this, Actions.ACTION_WAKE, false); }
        }, true));

        cardMain.addView(section("触发方式（任选，可多选）"));

        // ① 音量键 + 长按时间输入
        cardMain.addView(mkButton("①", "音量键（长按）：" + (isAccEnabled() ? "已开启 ✓" : "去开启"), new Runnable() {
            @Override public void run() { openAccessibilitySettings(); }
        }));
        cardMain.addView(holdTimeRow());

        // ② 悬浮球
        cardMain.addView(mkButton("②", "悬浮球：" + (FloatService.isRunning() ? "关闭" : "开启"), new Runnable() {
            @Override public void run() {
                if (FloatService.isRunning()) { FloatService.stop(MainActivity.this); }
                else if (canDrawOverlay()) { FloatService.start(MainActivity.this); }
                else { requestOverlay(); }
                recreateButtons();
            }
        }));

        // ③ 常驻通知
        cardMain.addView(mkButton("③", "常驻通知：" + (notifyOn() ? "关闭" : "开启"), new Runnable() {
            @Override public void run() { toggleNotify(); }
        }));

        // ④ 翻转手机
        final boolean flipOn = FlipService.isRunning != null;
        cardMain.addView(mkButton("④", "翻转手机控制：" + (flipOn ? "关闭" : "开启"), new Runnable() {
            @Override public void run() {
                if (FlipService.isRunning != null) { FlipService.stop(MainActivity.this); }
                else { FlipService.start(MainActivity.this); }
                recreateButtons();
            }
        }));

        // ⑤ 桌面小组件
        cardMain.addView(mkButton("⑤", "桌面小组件：长按桌面添加", new Runnable() {
            @Override public void run() { toast("回桌面长按空白处→小组件→找「投屏黑屏助手」拖到桌面"); }
        }));

        // ⑥ AI键/快捷方式
        cardMain.addView(mkButton("⑥", "AI键/快捷方式：绑定说明", new Runnable() {
            @Override public void run() { showAiKeyTip(); }
        }));

        holder.addView(pageMain, new FrameLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.MATCH_PARENT));

        pageMore = newPage();
        LinearLayout cardMore = (LinearLayout) ((ScrollView) pageMore).getChildAt(0);

        // ===== 后台保活设置 =====
        cardMore.addView(section("后台保活（黑屏久置不被杀）"));

        // 最近任务内隐藏
        cardMore.addView(mkButton("▤", "最近任务内隐藏：" + (Prefs.hideRecents(this) ? "已开启 ✓" : "关闭"), new Runnable() {
            @Override public void run() {
                boolean on = !Prefs.hideRecents(MainActivity.this);
                Prefs.setHideRecents(MainActivity.this, on);
                if (on) {
                    KeepAlive.hideFromRecents(MainActivity.this);
                    toast("已隐藏：从最近任务划不掉了；在设置页可关闭恢复");
                } else {
                    // 必须显式恢复，否则旧 task 仍带 excludeFromRecents 标记
                    KeepAlive.showInRecents(MainActivity.this);
                    toast("已恢复：稍后可在最近任务中看到本程序");
                }
                recreateButtons();
            }
        }));

        // 自启动与后台运行
        cardMore.addView(mkButton("⟳", "自启动与后台运行：点此设置", new Runnable() {
            @Override public void run() {
                Prefs.setAutostartEnabled(MainActivity.this, true);
                toast("在设置里开启「允许自启动 / 关联启动 / 后台活动」三项");
                KeepAlive.openAutostart(MainActivity.this);
            }
        }));

        // 忽略电池优化
        final boolean battIgnored = KeepAlive.isIgnoringBattery(this);
        cardMore.addView(mkButton("⚡", "忽略电池优化：" + (battIgnored ? "已生效 ✓" : "点此开启"), new Runnable() {
            @Override public void run() {
                if (KeepAlive.isIgnoringBattery(MainActivity.this)) {
                    toast("已忽略电池优化，无需再设置");
                    KeepAlive.openAppDetails(MainActivity.this);
                } else {
                    Prefs.setBatteryOptEnabled(MainActivity.this, true);
                    KeepAlive.requestIgnoreBattery(MainActivity.this);
                }
            }
        }));

        // 通知权限：单独入口，常驻通知看不见时优先点这里
        cardMore.addView(mkButton("🔔", "通知权限：" + (notifyEnabled() ? "已允许 ✓" : "被拦截 · 点此修复"), new Runnable() {
            @Override public void run() { requestNotifyPermission(); }
        }));

        cardMore.addView(section("其他"));

        cardMore.addView(mkButton("⚙", "授权 / 刷新状态", new Runnable() {
            @Override public void run() { requestAuth(); }
        }));
        cardMore.addView(mkButton("ⓘ", "诊断信息", new Runnable() {
            @Override public void run() { runBg(new Task("diag") {
                @Override String work() { return ScreenPower.diag(); }
            }); }
        }));

        // 日志区：玻璃卡片，固定高度，不抢占按钮空间
        cardMore.addView(section("运行日志"));
        tvLog = new TextView(this);
        tvLog.setTextSize(11);
        tvLog.setTextColor(GlassUI.color(this, R.color.txt_sub));
        tvLog.setTypeface(Typeface.MONOSPACE);
        tvLog.setBackground(GlassUI.glassCard(this, 12));
        tvLog.setPadding(dp(10), dp(10), dp(10), dp(10));
        ScrollView logSv = new ScrollView(this);
        logSv.addView(tvLog, new ScrollView.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT));
        LinearLayout.LayoutParams logLp = new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, dp(190));
        logLp.topMargin = dp(6);
        logSv.setLayoutParams(logLp);
        cardMore.addView(logSv);

        holder.addView(pageMore, new FrameLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.MATCH_PARENT));

        root.addView(holder);
        setContentView(root);
        switchPage(currentPage);

        rootView.getViewTreeObserver().addOnGlobalLayoutListener(
                new android.view.ViewTreeObserver.OnGlobalLayoutListener() {
                    @Override public void onGlobalLayout() { applyInsetPadding(); }
                });
        Shizuku.addBinderReceivedListenerSticky(binderListener);
        Shizuku.addRequestPermissionResultListener(permListener);
        try { rikka.shizuku.ShizukuProvider.requestBinderForNonProviderProcess(this); } catch (Throwable ignored) {}
        // 每次进入都按当前开关重设 task 标记：开→隐藏，关→恢复显示
        // 重建/后台回前台会新建 task，必须重新应用，否则关闭后仍看不到
        final boolean hideRec = Prefs.hideRecents(this);
        ui.post(new Runnable() {
            @Override public void run() {
                if (hideRec) KeepAlive.hideFromRecents(MainActivity.this);
                else KeepAlive.showInRecents(MainActivity.this);
            }
        });
        refreshStatus();
        appendLog("提示：首次需点「设置」页的「授权 / 刷新状态」允许一次；之后各触发入口即可用。");
        appendLog("翻转控制：屏幕朝下=黑屏，翻回来=亮屏；音量键长按时间可在控制页自定义。");

        // 常驻通知已开但权限被系统拦截：进入主界面即补申请权限
        if (notifyOn() && !notifyEnabled()) {
            appendLog("检测到常驻通知被系统拦截，正在申请通知权限…");
            pendingNotifyStart = false;
            requestNotifyPermission();
        }
    }

    /** 系统切换深/浅色时，configChanges 会拦截重建，这里主动重建 UI */
    @Override public void onConfigurationChanged(Configuration newConfig) {
        super.onConfigurationChanged(newConfig);
        int uiMode = newConfig.uiMode & Configuration.UI_MODE_NIGHT_MASK;
        if (uiMode != lastUiMode) { lastUiMode = uiMode; recreate(); }
        else {
            // 方向变化不重建界面，重新按新方向计算挖孔/状态栏安全区
            ui.post(new Runnable() {
                @Override public void run() { applyInsetPadding(); }
            });
        }
    }

    /** 新的一页：外层 ScrollView，内层玻璃卡片，内容自然堆叠不压缩 */
    private ScrollView newPage() {
        ScrollView sv = new ScrollView(this);
        sv.setFillViewport(true);
        LinearLayout card = newCard();
        sv.addView(card, new ScrollView.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT));
        return sv;
    }

    private LinearLayout newCard() {
        LinearLayout card = new LinearLayout(this);
        card.setOrientation(LinearLayout.VERTICAL);
        card.setBackground(GlassUI.glassCard(this, 22));
        int cp = dp(15);
        card.setPadding(cp, cp, cp, cp);
        return card;
    }

    private TextView newTab(String text, Runnable click) {
        TextView t = new TextView(this);
        t.setText(text);
        t.setTextSize(14);
        t.setTypeface(null, Typeface.BOLD);
        t.setGravity(Gravity.CENTER);
        t.setPadding(dp(8), dp(10), dp(8), dp(10));
        t.setOnClickListener(new View.OnClickListener() {
            @Override public void onClick(View v) { click.run(); }
        });
        return t;
    }

    private void switchPage(int p) {
        currentPage = p;
        pageMain.setVisibility(p == 0 ? View.VISIBLE : View.GONE);
        pageMore.setVisibility(p == 1 ? View.VISIBLE : View.GONE);
        tabMain.setBackground(p == 0
                ? GlassUI.btn3D(this, R.color.purple) : GlassUI.glassCard(this, 12));
        tabMore.setBackground(p == 1
                ? GlassUI.btn3D(this, R.color.teal) : GlassUI.glassCard(this, 12));
        tabMain.setTextColor(p == 0 ? Color.WHITE : GlassUI.color(this, R.color.txt_sub));
        tabMore.setTextColor(p == 1 ? Color.WHITE : GlassUI.color(this, R.color.txt_sub));
    }

    private LinearLayout.LayoutParams wrap() {
        LinearLayout.LayoutParams lp = new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT);
        lp.topMargin = dp(7);
        return lp;
    }

    /** 长按时间自定义输入行 */
    private LinearLayout holdTimeRow() {
        LinearLayout row = new LinearLayout(this);
        row.setOrientation(LinearLayout.HORIZONTAL);
        row.setGravity(Gravity.CENTER_VERTICAL);
        row.setLayoutParams(wrap());

        TextView label = new TextView(this);
        label.setText("长按毫秒:");
        label.setTextSize(13);
        label.setTextColor(GlassUI.color(this, R.color.txt_sub));
        label.setLayoutParams(new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.WRAP_CONTENT, ViewGroup.LayoutParams.WRAP_CONTENT));

        etHold = new EditText(this);
        etHold.setInputType(InputType.TYPE_CLASS_NUMBER);
        etHold.setText(String.valueOf(Prefs.getLongPressMs(this)));
        etHold.setTextSize(14);
        etHold.setTextColor(GlassUI.color(this, R.color.txt));
        etHold.setBackground(GlassUI.glassCard(this, 10));
        etHold.setPadding(dp(10), dp(6), dp(10), dp(6));
        etHold.setGravity(Gravity.CENTER);
        LinearLayout.LayoutParams ep = new LinearLayout.LayoutParams(dp(90),
                ViewGroup.LayoutParams.WRAP_CONTENT);
        ep.setMargins(dp(6), 0, dp(6), 0);
        ep.weight = 1;
        etHold.setLayoutParams(ep);
        row.addView(label);
        row.addView(etHold);

        Button save = new Button(this);
        save.setText("保存");
        save.setTextSize(13);
        save.setAllCaps(false);
        save.setTextColor(Color.WHITE);
        save.setBackground(GlassUI.btn3D(this, R.color.purple));
        save.setLayoutParams(new LinearLayout.LayoutParams(dp(72),
                ViewGroup.LayoutParams.WRAP_CONTENT));
        save.setOnClickListener(new View.OnClickListener() {
            @Override public void onClick(View v) { saveHoldTime(); }
        });
        row.addView(save);
        return row;
    }

    private void saveHoldTime() {
        String s = etHold.getText() == null ? "" : etHold.getText().toString().trim();
        long ms;
        try { ms = Long.parseLong(s); }
        catch (NumberFormatException e) { toast("请输入数字，例如 800"); return; }
        if (ms < Prefs.MIN_MS || ms > Prefs.MAX_MS) {
            toast("请输入 " + Prefs.MIN_MS + " ~ " + Prefs.MAX_MS + " 之间的毫秒数");
            return;
        }
        Prefs.setLongPressMs(this, ms);
        toast("长按时间已设为 " + ms + " 毫秒");
        appendLog("音量键长按时间：" + ms + " ms（下次按键立即生效）");
    }

    private void recreateButtons() {
        finish();
        Intent i = new Intent(this, MainActivity.class);
        i.putExtra("page", currentPage);
        startActivity(i);
    }

    private boolean isAccEnabled() {
        String s = Settings.Secure.getString(getContentResolver(), Settings.Secure.ENABLED_ACCESSIBILITY_SERVICES);
        return !TextUtils.isEmpty(s) && s.contains(getPackageName() + "/.KeyService");
    }

    private void openAccessibilitySettings() {
        toast("在列表里找到「投屏黑屏助手」→ 开启，并允许拦截按键");
        startActivity(new Intent(Settings.ACTION_ACCESSIBILITY_SETTINGS));
    }

    private boolean canDrawOverlay() {
        return Build.VERSION.SDK_INT < Build.VERSION_CODES.M || Settings.canDrawOverlays(this);
    }

    private void requestOverlay() {
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.M) {
            startActivity(new Intent(Settings.ACTION_MANAGE_OVERLAY_PERMISSION,
                    Uri.parse("package:" + getPackageName())));
        }
    }

    private boolean notifyOn() {
        return NotifyService.isRunning != null;
    }

    /** 通知权限是否被系统拦截（Android 13+ 运行时权限 / 总开关 / 渠道开关） */
    private boolean notifyEnabled() {
        NotificationManager nm = (NotificationManager) getSystemService(NOTIFICATION_SERVICE);
        if (nm == null) return false;
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.N && !nm.areNotificationsEnabled()) return false;
        if (NotifyService.channelBlocked(this)) return false;
        if (Build.VERSION.SDK_INT >= 33
                && checkSelfPermission(Manifest.permission.POST_NOTIFICATIONS)
                != PackageManager.PERMISSION_GRANTED) return false;
        return true;
    }

    /** 优先弹运行时权限框；已授予但被系统设置关掉时，直达通知设置页 */
    private void requestNotifyPermission() {
        if (Build.VERSION.SDK_INT >= 33
                && checkSelfPermission(Manifest.permission.POST_NOTIFICATIONS)
                != PackageManager.PERMISSION_GRANTED) {
            requestPermissions(new String[]{Manifest.permission.POST_NOTIFICATIONS}, REQ_NOTIFY);
            return;
        }
        openNotifySettings();
    }

    private void openNotifySettings() {
        try {
            Intent i = new Intent(Settings.ACTION_APP_NOTIFICATION_SETTINGS);
            i.putExtra(Settings.EXTRA_APP_PACKAGE, getPackageName());
            startActivity(i);
        } catch (Throwable t) {
            startActivity(new Intent(Settings.ACTION_APPLICATION_DETAILS_SETTINGS,
                    Uri.parse("package:" + getPackageName())));
        }
    }

    private void toggleNotify() {
        if (notifyOn()) {
            NotifyService.stop(this);
            recreateButtons();
            return;
        }
        if (!notifyEnabled()) {
            pendingNotifyStart = true;
            requestNotifyPermission();
        } else {
            NotifyService.start(this);
            recreateButtons();
        }
    }

    @Override public void onRequestPermissionsResult(int req, String[] permissions, int[] grants) {
        super.onRequestPermissionsResult(req, permissions, grants);
        if (req != REQ_NOTIFY) return;
        boolean ok = grants != null && grants.length > 0
                && grants[0] == PackageManager.PERMISSION_GRANTED;
        if (ok) {
            toast("通知权限已开启");
            if (pendingNotifyStart) NotifyService.start(this);
            pendingNotifyStart = false;
            recreateButtons();
        } else {
            toast("未获得通知权限，正在打开通知设置页");
            openNotifySettings();
        }
    }

    private void showAiKeyTip() {
        appendLog("AI键绑定：设置→荣耀AI & YOYO→AI键→短按/长按/双击→快捷服务→"
                + "选「黑屏投屏」或「恢复亮屏」。\n桌面长按图标也可直接拖这两个快捷方式。");
        toast("请在系统 AI 键设置里绑定黑屏/亮屏快捷方式");
    }

    private void refreshStatus() {
        if (tvStatus == null) return;
        boolean binderOk;
        try { binderOk = Shizuku.pingBinder(); } catch (Throwable t) { binderOk = false; }
        boolean auth = ScreenPower.isAvailable();
        tvStatus.setText("Shizuku: " + (binderOk ? "已运行 ✓" : "未运行 ✗")
                + "   授权: " + (auth ? "已授权 ✓" : "未授权 ✗"));
        tvStatus.setTextColor(GlassUI.color(this, auth ? R.color.teal : R.color.red));
    }

    private void requestAuth() {
        try {
            if (Shizuku.pingBinder() && Shizuku.checkSelfPermission() == PackageManager.PERMISSION_GRANTED) {
                toast("已经授权过了"); refreshStatus(); return;
            }
            Shizuku.requestPermission(REQ_SHIZUKU);
            appendLog("已弹出授权请求，请点允许");
        } catch (Throwable t) {
            appendLog("授权异常: " + t);
        }
    }

    private abstract class Task {
        String name;
        Task() { this("task"); }
        Task(String name) { this.name = name; }
        abstract String work();
    }
    private void runBg(final Task task) {
        appendLog("▶ 执行…");
        new Thread(new Runnable() {
            @Override public void run() {
                final String r = task.work();
                ui.post(new Runnable() { @Override public void run() { appendLog(r); } });
            }
        }).start();
    }

    private void appendLog(String s) { if (tvLog != null) tvLog.append(s + "\n"); }
    private void toast(String s) { Toast.makeText(this, s, Toast.LENGTH_LONG).show(); }

    private TextView section(String text) {
        TextView t = new TextView(this);
        t.setText(text);
        t.setTextSize(13);
        t.setTypeface(null, Typeface.BOLD);
        t.setTextColor(GlassUI.color(this, R.color.txt_sub));
        LinearLayout.LayoutParams lp = wrap();
        lp.topMargin = dp(12); lp.bottomMargin = dp(2);
        t.setLayoutParams(lp);
        return t;
    }

    /** 3D 圆角按钮：左侧立体图标徽章 + 文字（文字可换行，不再挤成竖条） */
    private LinearLayout btn(String icon, String text, int colorRes, final Runnable click, boolean big) {
        LinearLayout b = new LinearLayout(this);
        b.setOrientation(LinearLayout.HORIZONTAL);
        b.setGravity(Gravity.CENTER_VERTICAL);
        b.setBackground(GlassUI.btn3D(this, colorRes));
        int vp = big ? dp(13) : dp(10);
        b.setPadding(dp(12), vp, dp(12), vp + dp(3));
        b.setMinimumHeight(dp(big ? 62 : 50));
        b.setLayoutParams(wrap());

        TextView ic = new TextView(this);
        ic.setText(icon);
        ic.setTextSize(big ? 20 : 16);
        ic.setTextColor(Color.WHITE);
        ic.setGravity(Gravity.CENTER);
        ic.setBackground(GlassUI.badge3D(this, colorRes));
        int sz = big ? dp(40) : dp(32);
        ic.setLayoutParams(new LinearLayout.LayoutParams(sz, sz));
        b.addView(ic);

        TextView label = new TextView(this);
        label.setText(text);
        label.setTextSize(big ? 16 : 14);
        label.setTypeface(null, big ? Typeface.BOLD : Typeface.NORMAL);
        label.setTextColor(Color.WHITE);
        label.setSingleLine(false);
        label.setMaxLines(4);
        label.setPadding(dp(12), 0, 0, 0);
        label.setLayoutParams(new LinearLayout.LayoutParams(
                0, ViewGroup.LayoutParams.WRAP_CONTENT, 1));
        b.addView(label);

        b.setOnClickListener(new View.OnClickListener() {
            @Override public void onClick(View v) { click.run(); }
        });
        return b;
    }

    private LinearLayout mkButton(String icon, String text, Runnable click) {
        return btn(icon, text, R.color.purple, click, false);
    }

    private int dp(int v) { return (int) (v * getResources().getDisplayMetrics().density); }

    /** 状态栏随主题：浅色模式深色图标，深色模式浅色图标 */
    private void setupStatusBar() {
        boolean night = GlassUI.isNight(this);
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.LOLLIPOP) {
            getWindow().setStatusBarColor(GlassUI.color(this, R.color.bg));
        }
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.M) {
            View decor = getWindow().getDecorView();
            int flags = decor.getSystemUiVisibility();
            if (night) flags &= ~View.SYSTEM_UI_FLAG_LIGHT_STATUS_BAR;
            else flags |= View.SYSTEM_UI_FLAG_LIGHT_STATUS_BAR;
            decor.setSystemUiVisibility(flags);
        }
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.P) {
            android.view.WindowManager.LayoutParams lp = getWindow().getAttributes();
            lp.layoutInDisplayCutoutMode =
                    android.view.WindowManager.LayoutParams.LAYOUT_IN_DISPLAY_CUTOUT_MODE_NEVER;
            getWindow().setAttributes(lp);
        }
    }

    /** 获取状态栏高度（含挖孔屏安全区），用于顶部避让 */
    private int getStatusBarHeight() {
        int h = 0;
        int id = getResources().getIdentifier("status_bar_height", "dimen", "android");
        if (id > 0) h = getResources().getDimensionPixelSize(id);
        try {
            android.view.WindowInsets insets = getWindow().getDecorView().getRootWindowInsets();
            if (insets != null) {
                int cutout = 0;
                if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.P) {
                    android.view.DisplayCutout dc = insets.getDisplayCutout();
                    if (dc != null) cutout = dc.getSafeInsetTop();
                }
                h = Math.max(Math.max(h, insets.getSystemWindowInsetTop()), cutout);
            }
        } catch (Throwable ignored) {}
        return h + dp(4);
    }

    /** 挖孔屏安全区：用真实 WindowInsets 覆盖顶部 padding */
    private void applyInsetPadding() {
        if (rootView == null) return;
        android.graphics.Rect frame = new android.graphics.Rect();
        getWindow().getDecorView().getWindowVisibleDisplayFrame(frame);
        int top = frame.top;
        if (top <= 0) top = getStatusBarHeight();
        rootView.setPadding(basePad, basePad + top + dp(4), basePad, basePad);
    }

    /** 前台拦截音量键：与无障碍互补，确保投屏黑屏后（本 App 停留前台）盲按可用 */
    @Override public boolean dispatchKeyEvent(android.view.KeyEvent event) {
        if (keyDetector != null) {
            boolean consumed = keyDetector.onKey(event);
            if (consumed) return true;
        }
        return super.dispatchKeyEvent(event);
    }

    @Override protected void onDestroy() {
        if (keyDetector != null) keyDetector.destroy();
        Shizuku.removeBinderReceivedListener(binderListener);
        Shizuku.removeRequestPermissionResultListener(permListener);
        super.onDestroy();
    }
}
