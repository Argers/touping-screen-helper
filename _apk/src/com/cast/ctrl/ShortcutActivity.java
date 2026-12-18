package com.cast.ctrl;

import android.app.Activity;
import android.content.Intent;
import android.os.Bundle;

/**
 * 无界面入口：供桌面快捷方式 / 荣耀 AI 键绑定。
 * 收到后执行动作并立即 finish，用户看不到界面。
 * extra "op" = black / wake / toggle
 */
public class ShortcutActivity extends Activity {
    public static final String EXTRA_OP = "op";

    @Override
    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);
        Intent i = getIntent();
        String op = i != null && i.getStringExtra(EXTRA_OP) != null
                ? i.getStringExtra(EXTRA_OP) : "toggle";
        String action;
        if ("black".equals(op)) action = Actions.ACTION_BLACK;
        else if ("wake".equals(op)) action = Actions.ACTION_WAKE;
        else action = Actions.ACTION_TOGGLE;
        Actions.run(this, action, true); // silent：AI键/快捷方式不弹 toast
        finish();
    }
}
