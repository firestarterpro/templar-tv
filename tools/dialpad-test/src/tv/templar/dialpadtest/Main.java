package tv.templar.dialpadtest;

import android.Manifest;
import android.app.Activity;
import android.bluetooth.*;
import android.bluetooth.le.*;
import android.content.*;
import android.content.pm.PackageManager;
import android.graphics.Color;
import android.hardware.input.InputManager;
import android.os.*;
import android.util.Log;
import android.view.*;
import android.widget.TextView;
import java.util.*;

/** Pairs an MX Dialpad with this TV and shows what its controls send. Only the Dialpad's own input is logged. */
public class Main extends Activity implements InputManager.InputDeviceListener {
    static final String TAG = "DIALPADTEST";
    static final int VENDOR = 0x046D, PRODUCT = 0xBC00;
    static final long SCAN_MS = 90_000;
    final Handler ui = new Handler(Looper.getMainLooper());
    final ArrayDeque<String> lines = new ArrayDeque<>();
    TextView text;
    String status = "";
    BluetoothAdapter adapter;
    boolean scanning;
    boolean registered;

    @Override public void onCreate(Bundle b) {
        super.onCreate(b);
        getWindow().addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON);
        text = new TextView(this);
        text.setTextSize(20);
        text.setTextColor(Color.WHITE);
        text.setBackgroundColor(Color.BLACK);
        text.setPadding(64, 48, 64, 48);
        text.setFocusable(true);
        setContentView(text);
        BluetoothManager m = getSystemService(BluetoothManager.class);
        adapter = m == null ? null : m.getAdapter();
        getSystemService(InputManager.class).registerInputDeviceListener(this, ui);
        String[] need = {Manifest.permission.BLUETOOTH_SCAN, Manifest.permission.BLUETOOTH_CONNECT};
        if (granted()) begin(); else { say("Please allow Bluetooth access."); requestPermissions(need, 1); }
    }

    boolean granted() {
        return checkSelfPermission(Manifest.permission.BLUETOOTH_SCAN) == PackageManager.PERMISSION_GRANTED
            && checkSelfPermission(Manifest.permission.BLUETOOTH_CONNECT) == PackageManager.PERMISSION_GRANTED;
    }

    @Override public void onRequestPermissionsResult(int c, String[] p, int[] r) {
        if (granted()) begin(); else say("Bluetooth access was not allowed. Press OK to try again.");
    }

    void begin() {
        if (adapter == null || !adapter.isEnabled()) { say("Bluetooth is off on this TV."); return; }
        if (!registered) {
            registerReceiver(bond, new IntentFilter(BluetoothDevice.ACTION_BOND_STATE_CHANGED), Context.RECEIVER_EXPORTED);
            registered = true;
        }
        if (dialpadInput() != null) { ready(); return; }
        for (BluetoothDevice d : adapter.getBondedDevices())
            if (isDialpad(d.getName())) { say("Paired already. Turn the dial to wake it. Waiting for it to connect..."); return; }
        if (scanning) return;
        BluetoothLeScanner s = adapter.getBluetoothLeScanner();
        if (s == null) { say("Bluetooth is not ready. Press OK to try again."); return; }
        scanning = true;
        say("Hold the button under the Dialpad until its light blinks fast.\nLooking for it...");
        s.startScan(null, new ScanSettings.Builder().setScanMode(ScanSettings.SCAN_MODE_LOW_LATENCY).build(), scan);
        ui.postDelayed(giveUp, SCAN_MS);
    }

    final Runnable giveUp = () -> { stopScan(); say("Did not find the Dialpad. Hold its button until it blinks fast, then press OK."); };

    void stopScan() {
        ui.removeCallbacks(giveUp);
        if (!scanning) return;
        scanning = false;
        BluetoothLeScanner s = adapter.getBluetoothLeScanner();
        if (s != null) s.stopScan(scan);
    }

    static boolean isDialpad(String n) { return n != null && n.toLowerCase(Locale.ROOT).contains("dialpad"); }

    final ScanCallback scan = new ScanCallback() {
        @Override public void onScanResult(int type, ScanResult r) {
            String n = r.getScanRecord() == null ? null : r.getScanRecord().getDeviceName();
            if (n == null) n = r.getDevice().getName();
            if (!scanning || !isDialpad(n)) return;
            stopScan();
            boolean ok = r.getDevice().getBondState() == BluetoothDevice.BOND_BONDED || r.getDevice().createBond();
            say(ok ? "Found " + n + ". Pairing... accept the request if the TV shows one." : "The TV refused to start pairing. Press OK to try again.");
        }
        @Override public void onScanFailed(int e) { stopScan(); say("Search failed (" + e + "). Press OK to try again."); }
    };

    final BroadcastReceiver bond = new BroadcastReceiver() {
        @Override public void onReceive(Context c, Intent i) {
            BluetoothDevice d = i.getParcelableExtra(BluetoothDevice.EXTRA_DEVICE, BluetoothDevice.class);
            if (d == null || !isDialpad(d.getName())) return;
            int s = i.getIntExtra(BluetoothDevice.EXTRA_BOND_STATE, -1);
            Log.i(TAG, "bond state " + s + " reason " + i.getIntExtra("android.bluetooth.device.extra.REASON", -1));
            if (s == BluetoothDevice.BOND_BONDED) { if (dialpadInput() == null) say("Paired. Waiting for the TV to use it as an input device..."); }
            else if (s == BluetoothDevice.BOND_NONE) say("Pairing failed. Make it blink fast again, then press OK.");
        }
    };

    InputDevice dialpadInput() {
        for (int id : InputDevice.getDeviceIds()) { InputDevice d = InputDevice.getDevice(id); if (isDialpad(d)) return d; }
        return null;
    }
    static boolean isDialpad(InputDevice d) {
        return d != null && ((d.getVendorId() == VENDOR && d.getProductId() == PRODUCT) || isDialpad(d.getName()));
    }

    void ready() {
        stopScan();
        for (int id : InputDevice.getDeviceIds()) {
            InputDevice d = InputDevice.getDevice(id);
            if (!isDialpad(d)) continue;
            StringBuilder sb = new StringBuilder("device " + d.getName() + " sources 0x" + Integer.toHexString(d.getSources()) + " axes");
            for (InputDevice.MotionRange r : d.getMotionRanges()) sb.append(' ').append(MotionEvent.axisToString(r.getAxis()));
            Log.i(TAG, sb.toString());
        }
        say("Connected! Do these slowly, one at a time:\n1. Big dial right, left, then a fast spin\n2. Roller one way, then the other\n3. Buttons: top left, top right, bottom left, bottom right");
    }

    @Override public void onInputDeviceAdded(int id) { if (isDialpad(InputDevice.getDevice(id))) ready(); }
    @Override public void onInputDeviceChanged(int id) {}
    @Override public void onInputDeviceRemoved(int id) {
        if (dialpadInput() == null && status.startsWith("Connected")) say("Dialpad disconnected or asleep. Turn the dial to wake it.");
    }

    @Override public boolean dispatchKeyEvent(KeyEvent e) {
        if (isDialpad(e.getDevice())) {
            if (e.getRepeatCount() == 0) event("KEY " + KeyEvent.keyCodeToString(e.getKeyCode()) + (e.getAction() == KeyEvent.ACTION_DOWN ? " down" : " up") + " scan " + e.getScanCode());
            return true;
        }
        if (e.getKeyCode() == KeyEvent.KEYCODE_DPAD_CENTER || e.getKeyCode() == KeyEvent.KEYCODE_ENTER) {
            if (e.getAction() == KeyEvent.ACTION_UP) { if (granted()) begin(); else requestPermissions(new String[]{Manifest.permission.BLUETOOTH_SCAN, Manifest.permission.BLUETOOTH_CONNECT}, 1); }
            return true;
        }
        return super.dispatchKeyEvent(e);
    }

    @Override public boolean dispatchGenericMotionEvent(MotionEvent e) { return isDialpad(e.getDevice()) ? motion(e) : super.dispatchGenericMotionEvent(e); }
    @Override public boolean dispatchTouchEvent(MotionEvent e) { return isDialpad(e.getDevice()) ? motion(e) : super.dispatchTouchEvent(e); }

    boolean motion(MotionEvent e) {
        int a = e.getActionMasked();
        if (a == MotionEvent.ACTION_HOVER_ENTER || a == MotionEvent.ACTION_HOVER_EXIT) return true;
        event(MotionEvent.actionToString(e.getAction()) + " wheel " + e.getAxisValue(MotionEvent.AXIS_VSCROLL) + " sideways " + e.getAxisValue(MotionEvent.AXIS_HSCROLL)
            + " button " + e.getActionButton() + " held " + e.getButtonState() + " x " + Math.round(e.getX()) + " y " + Math.round(e.getY()));
        return true;
    }

    void event(String s) {
        Log.i(TAG, SystemClock.uptimeMillis() + " " + s);
        lines.addFirst(s);
        while (lines.size() > 14) lines.removeLast();
        draw();
    }
    void say(String s) { status = s; Log.i(TAG, "status " + s.replace('\n', ' ')); draw(); }
    void draw() { text.setText("Dialpad Test\n\n" + status + "\n\n" + String.join("\n", lines)); }

    @Override protected void onDestroy() {
        if (adapter != null && granted()) stopScan();
        if (registered) unregisterReceiver(bond);
        getSystemService(InputManager.class).unregisterInputDeviceListener(this);
        super.onDestroy();
    }
}
