import android.hardware.input.InputManager;
import android.os.Process;
import android.os.SystemClock;
import android.view.InputDevice;
import android.view.InputEvent;
import android.view.MotionEvent;
import java.lang.reflect.Method;
import java.nio.ByteBuffer;
import java.nio.ByteOrder;

public final class MebInput {
    private static volatile ByteBuffer ring;
    private static Object manager;
    private static Method inject, setDisplay;
    private static boolean held;
    private static int display, lastX, lastY;
    private static long downTime, lastTime;
    private static boolean send(int action, int x, int y, int target) throws Exception {
        long now = SystemClock.uptimeMillis();
        if (action == MotionEvent.ACTION_DOWN) downTime = now;
        MotionEvent event = MotionEvent.obtain(downTime, now, action, x, y,
            action == MotionEvent.ACTION_UP ? 0.0f : 1.0f, 1.0f, 0, 1.0f, 1.0f, 0, 0);
        event.setSource(InputDevice.SOURCE_TOUCHSCREEN);
        setDisplay.invoke(event, target);
        boolean accepted;
        try { accepted = (Boolean) inject.invoke(manager, event, 0); }
        finally { event.recycle(); }
        if (accepted) {
            held = action != MotionEvent.ACTION_UP;
            display = target; lastX = x; lastY = y; lastTime = now;
        }
        return accepted;
    }
    public static void main(String[] args) throws Exception {
        if (Process.myUid() != 2000 || args.length != 1 || !args[0].matches("[0-9a-f]{32}")) throw new IllegalArgumentException("Bound shell identity required");
        Class<?> type = Class.forName("android.hardware.input.InputManager");
        manager = type.getMethod("getInstance").invoke(null);
        inject = type.getMethod("injectInputEvent", InputEvent.class, int.class);
        setDisplay = InputEvent.class.getMethod("setDisplayId", int.class);
        ByteBuffer buffer = ByteBuffer.allocateDirect(4096).order(ByteOrder.LITTLE_ENDIAN);
        buffer.putInt(8, 1); buffer.putInt(48, Process.myPid()); buffer.putInt(52, Process.myUid());
        buffer.putInt(56, 128); buffer.putInt(60, 4096);
        for (int i = 0; i < 16; ++i) buffer.put(32 + i, (byte) Integer.parseInt(args[0].substring(i * 2, i * 2 + 2), 16));
        buffer.putLong(0, 0x313044414942454dL);
        ring = buffer;
        System.out.println("MEB_INPUT_READY pid=" + Process.myPid());
        for (;;) {
            ByteBuffer b = ring;
            int consumer = b.getInt(16), producer = b.getInt(12);
            if (Integer.toUnsignedLong(producer - consumer) > 128) { b.putInt(24, 1); ring = b; break; }
            if (producer == consumer) {
                if (held && SystemClock.uptimeMillis() - lastTime > 2000) {
                    if (!send(MotionEvent.ACTION_UP, lastX, lastY, display)) { b.putInt(24, 5); ring = b; break; }
                    b.putInt(28, 0); ring = b;
                }
                Thread.sleep(1); continue;
            }
            int at = 64 + (consumer & 127) * 24;
            int sequence = b.getInt(at), action = b.getInt(at + 4), x = b.getInt(at + 8), y = b.getInt(at + 12), target = b.getInt(at + 16);
            int error = sequence != consumer + 1 ? 2 : action < 1 || action > 3 || x < 0 || x >= 1920 || y < 0 || y >= 1080 || target < 0 || target > 1 ? 3 :
                action == 1 ? held ? 4 : 0 : !held || display != target ? 4 : 0;
            try {
                if (error == 0 && !send(action == 1 ? MotionEvent.ACTION_DOWN : action == 2 ? MotionEvent.ACTION_MOVE : MotionEvent.ACTION_UP, x, y, target)) error = 5;
            } catch (Exception failure) { failure.printStackTrace(); error = 6; }
            if (error != 0) {
                if (held) try { send(MotionEvent.ACTION_UP, lastX, lastY, display); } catch (Exception ignored) { }
                b.putInt(24, error); b.putInt(28, held ? 1 : 0); ring = b; break;
            }
            b.putInt(28, held ? 1 : 0); b.putInt(20, sequence); b.putInt(16, sequence); ring = b;
        }
        throw new IllegalStateException("Input pipe stopped: " + buffer.getInt(24));
    }
}
