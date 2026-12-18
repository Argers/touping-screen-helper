package com.cast.ctrl;

import android.content.Context;
import android.content.res.Configuration;
import android.graphics.Color;
import android.graphics.drawable.Drawable;
import android.graphics.drawable.GradientDrawable;
import android.graphics.drawable.LayerDrawable;
import android.graphics.drawable.StateListDrawable;

/**
 * 液态玻璃 / 3D 圆角 视觉工具。
 * 所有颜色都来自 values / values-night，随系统深色模式自动切换。
 */
public final class GlassUI {
    private GlassUI() {}

    /** 当前是否深色模式 */
    public static boolean isNight(Context c) {
        int m = c.getResources().getConfiguration().uiMode & Configuration.UI_MODE_NIGHT_MASK;
        return m == Configuration.UI_MODE_NIGHT_YES;
    }

    public static int color(Context c, int id) {
        return c.getResources().getColor(id, c.getTheme());
    }

    /** 去掉 alpha 通道，只保留 RGB */
    public static int opaque(int c) {
        return 0xFF000000 | (c & 0x00FFFFFF);
    }

    public static int dp(Context c, float v) {
        return Math.round(v * c.getResources().getDisplayMetrics().density);
    }

    /** 颜色混合：ratio=0 取 a，ratio=1 取 b */
    public static int blend(int a, int b, float ratio) {
        a = opaque(a); b = opaque(b);
        int r = Math.round(((a >> 16) & 0xFF) * (1 - ratio) + ((b >> 16) & 0xFF) * ratio);
        int g = Math.round(((a >> 8) & 0xFF) * (1 - ratio) + ((b >> 8) & 0xFF) * ratio);
        int bl = Math.round((a & 0xFF) * (1 - ratio) + (b & 0xFF) * ratio);
        return 0xFF000000 | (r << 16) | (g << 8) | bl;
    }

    public static int lighten(int c) { return blend(c, Color.WHITE, 0.26f); }
    public static int darken(int c) { return blend(c, Color.BLACK, 0.24f); }
    public static int alpha(int c, int a) { return (a << 24) | (c & 0x00FFFFFF); }

    private static GradientDrawable grad(int top, int bottom, float radius) {
        GradientDrawable g = new GradientDrawable(
                GradientDrawable.Orientation.TOP_BOTTOM, new int[]{top, bottom});
        g.setShape(GradientDrawable.RECTANGLE);
        g.setCornerRadius(radius);
        return g;
    }

    /**
     * 3D 圆角按钮背景：底部阴影 + 主体上下渐变 + 顶部高光。
     * 按下时整体下移、颜色变深，形成真实的按压立体感。
     */
    public static Drawable btn3D(Context c, int colorRes) {
        int base = opaque(color(c, colorRes));
        StateListDrawable sld = new StateListDrawable();
        sld.addState(new int[]{android.R.attr.state_pressed}, body3D(c, base, true));
        sld.addState(new int[]{}, body3D(c, base, false));
        return sld;
    }

    /** 每个状态构造独立的一套图层，避免 pressed 修改到 normal 的实例 */
    private static Drawable body3D(Context c, int base, boolean pressed) {
        boolean night = isNight(c);
        float r = dp(c, 17);
        int top = pressed ? darken(lighten(base)) : lighten(base);
        int bottom = pressed ? darken(darken(base)) : darken(base);
        int stroke = alpha(Color.WHITE, night ? 0x45 : 0xB0);
        int glossTop = alpha(Color.WHITE, pressed ? 0x18 : (night ? 0x2A : 0x7A));

        GradientDrawable sh = new GradientDrawable();
        sh.setShape(GradientDrawable.RECTANGLE);
        sh.setCornerRadius(r);
        sh.setColor(night ? 0xA6000000 : 0x401B1B2E);

        GradientDrawable main = grad(top, bottom, r);
        main.setStroke(dp(c, 1), stroke);

        GradientDrawable gloss = grad(glossTop, alpha(Color.WHITE, 0), r / 2);

        LayerDrawable ld = new LayerDrawable(new Drawable[]{sh, main, gloss});
        int lift = pressed ? dp(c, 1) : dp(c, 4);
        ld.setLayerInset(0, 0, lift, 0, -lift);
        ld.setLayerInset(1, 0, 0, 0, pressed ? dp(c, 2) : 0);
        ld.setLayerInset(2, dp(c, 7), dp(c, 6), dp(c, 7), dp(c, 30));
        return ld;
    }

    /** 3D 圆角图标徽章（按钮左侧小方块） */
    public static Drawable badge3D(Context c, int colorRes) {
        int base = opaque(color(c, colorRes));
        boolean night = isNight(c);
        float r = dp(c, 13);

        GradientDrawable sh = new GradientDrawable();
        sh.setShape(GradientDrawable.RECTANGLE);
        sh.setCornerRadius(r);
        sh.setColor(night ? 0x99000000 : 0x3D1B1B2E);

        GradientDrawable main = grad(lighten(base), darken(base), r);
        main.setStroke(dp(c, 1), alpha(Color.WHITE, night ? 0x55 : 0xD0));

        GradientDrawable gloss = grad(alpha(Color.WHITE, night ? 0x30 : 0x99),
                alpha(Color.WHITE, 0), r / 2);

        LayerDrawable ld = new LayerDrawable(new Drawable[]{sh, main, gloss});
        ld.setLayerInset(0, 0, dp(c, 2), 0, -dp(c, 2));
        ld.setLayerInset(2, dp(c, 3), dp(c, 3), dp(c, 3), dp(c, 16));
        return ld;
    }

    /** 半透明玻璃卡片背景 */
    public static Drawable glassCard(Context c, float radiusDp) {
        GradientDrawable g = new GradientDrawable();
        g.setShape(GradientDrawable.RECTANGLE);
        g.setCornerRadius(dp(c, radiusDp));
        g.setColor(color(c, R.color.glass_fill));
        g.setStroke(dp(c, 1), color(c, R.color.glass_stroke));
        return g;
    }

    /** 整页背景：底色 + 三处柔和彩色光斑，模拟玻璃背后的折射 */
    public static Drawable glassBackground(Context c) {
        GradientDrawable base = new GradientDrawable();
        base.setShape(GradientDrawable.RECTANGLE);
        base.setColor(opaque(color(c, R.color.bg)));

        GradientDrawable b1 = glow(color(c, R.color.glow1), 0.12f, 0.02f, dp(c, 620));
        GradientDrawable b2 = glow(color(c, R.color.glow2), 0.88f, 0.30f, dp(c, 560));
        GradientDrawable b3 = glow(color(c, R.color.glow3), 0.42f, 0.92f, dp(c, 520));

        return new LayerDrawable(new Drawable[]{base, b1, b2, b3});
    }

    private static GradientDrawable glow(int c, float cx, float cy, int radius) {
        GradientDrawable g = new GradientDrawable();
        g.setShape(GradientDrawable.OVAL);
        g.setGradientType(GradientDrawable.RADIAL_GRADIENT);
        g.setColors(new int[]{c, c & 0x00FFFFFF});
        g.setGradientRadius(radius);
        g.setGradientCenter(cx, cy);
        g.setUseLevel(false);
        return g;
    }
}
