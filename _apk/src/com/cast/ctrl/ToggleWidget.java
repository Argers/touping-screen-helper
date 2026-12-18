package com.cast.ctrl;

import android.app.PendingIntent;
import android.appwidget.AppWidgetManager;
import android.appwidget.AppWidgetProvider;
import android.content.Context;
import android.content.Intent;
import android.widget.RemoteViews;

/** 桌面 1x1 小组件：点击切换黑屏/亮屏 */
public class ToggleWidget extends AppWidgetProvider {
    @Override
    public void onUpdate(Context c, AppWidgetManager awm, int[] appWidgetIds) {
        for (int id : appWidgetIds) {
            Intent i = new Intent(Actions.ACTION_TOGGLE).setPackage(c.getPackageName());
            int f = PendingIntent.FLAG_UPDATE_CURRENT;
            if (android.os.Build.VERSION.SDK_INT >= android.os.Build.VERSION_CODES.M) f |= PendingIntent.FLAG_IMMUTABLE;
            PendingIntent pi = PendingIntent.getBroadcast(c, 1000 + id, i, f);
            RemoteViews rv = new RemoteViews(c.getPackageName(), R.layout.widget_layout);
            rv.setOnClickPendingIntent(R.id.widget_btn, pi);
            awm.updateAppWidget(id, rv);
        }
    }
}
