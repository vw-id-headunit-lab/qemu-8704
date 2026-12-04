package meb.standalone;

import android.app.Activity;
import android.app.AlertDialog;
import android.app.PendingIntent;
import android.content.Context;
import android.content.ContextWrapper;
import android.content.DialogInterface;
import android.os.Handler;
import android.os.Looper;
import android.util.Log;
import java.lang.reflect.Field;
import java.util.HashMap;
import java.util.Map;

public final class PopupBridge {
    private static final Map<String, AlertDialog> dialogs = new HashMap<>();
    private static Object value(Object popup, String name) {
        try { return popup.getClass().getMethod(name).invoke(popup); }
        catch (ReflectiveOperationException error) { throw new IllegalStateException(error); }
    }
    private static void send(Object action) {
        if (action == null) return;
        try { ((PendingIntent) action).send(); }
        catch (PendingIntent.CanceledException error) { Log.e("MEBPopupBridge", "Original popup action was canceled", error); }
    }
    private static Context activity(Context context) {
        Context candidate = context;
        while (candidate instanceof ContextWrapper) {
            if (candidate instanceof Activity) return candidate;
            Context next = ((ContextWrapper) candidate).getBaseContext();
            if (next == candidate) break;
            candidate = next;
        }
        try {
            Class<?> type = Class.forName("android.app.ActivityThread");
            Object thread = type.getMethod("currentActivityThread").invoke(null);
            Field activities = type.getDeclaredField("mActivities");
            activities.setAccessible(true);
            for (Object record : ((Map<?, ?>) activities.get(thread)).values()) {
                Field field = record.getClass().getDeclaredField("activity");
                field.setAccessible(true);
                Activity owner = (Activity) field.get(record);
                if (owner != null && !owner.isFinishing() && owner.getPackageName().equals(context.getPackageName())) return owner;
            }
        } catch (ReflectiveOperationException error) { throw new IllegalStateException(error); }
        throw new IllegalStateException("Original popup has no live application activity");
    }
    public static void add(final Context context, final int id, final Object popup) {
        new Handler(Looper.getMainLooper()).post(new Runnable() {
            @Override public void run() {
                final String key = context.getPackageName() + ":" + id;
                AlertDialog previous = dialogs.remove(key);
                if (previous != null) previous.dismiss();
                final Object cancel = value(popup, "getActionCancel");
                final Object confirm = value(popup, "getActionOne");
                String cancelText = (String) value(popup, "getActionCancelText");
                String confirmText = (String) value(popup, "getActionOneText");
                AlertDialog.Builder builder = new AlertDialog.Builder(activity(context), android.R.style.Theme_Material_Dialog_Alert)
                    .setTitle((String) value(popup, "getTitle"))
                    .setMessage((String) value(popup, "getContent"))
                    .setNegativeButton(cancelText == null || cancelText.isEmpty() ? "关闭" : cancelText, new DialogInterface.OnClickListener() {
                        @Override public void onClick(DialogInterface dialog, int which) { send(cancel); }
                    });
                if (confirmText != null && !confirmText.isEmpty()) builder.setPositiveButton(confirmText, new DialogInterface.OnClickListener() {
                    @Override public void onClick(DialogInterface dialog, int which) { send(confirm); }
                });
                final AlertDialog dialog = builder.create();
                dialog.setOnCancelListener(new DialogInterface.OnCancelListener() {
                    @Override public void onCancel(DialogInterface unused) { send(cancel); }
                });
                dialog.setOnDismissListener(new DialogInterface.OnDismissListener() {
                    @Override public void onDismiss(DialogInterface unused) { if (dialogs.get(key) == dialog) dialogs.remove(key); }
                });
                dialogs.put(key, dialog);
                dialog.show();
                Log.i("MEBPopupBridge", "Displayed original error popup id=" + id);
            }
        });
    }
}
