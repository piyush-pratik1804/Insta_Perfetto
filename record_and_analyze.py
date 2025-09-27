import os, re, time, subprocess

# ---------- Config ----------
PACKAGE = "com.instagram.android"
ACTIVITY = "com.instagram.mainactivity.LauncherActivity"   # IG main launcher activity
CONFIG_LOCAL = "trace_config.pbtx"

TRACE_DATA = "/data/misc/perfetto-traces/instagram_trace.perfetto-trace"
TRACE_SD   = "/sdcard/instagram_trace.perfetto-trace"
TRACE_LOCAL = "instagram_trace.perfetto-trace"

# ---------- Helpers ----------
def run(cmd, shell=False):
    return subprocess.run(cmd, text=True, capture_output=True, shell=shell)

def adb(*args):
    return run(["adb", *map(str,args)])

def adb_no_capture(*args):
    subprocess.run(["adb", *map(str,args)], check=True)

# ---------- Main ----------
def main():
    print("🔌 Checking device...")
    state = adb("get-state")
    if "device" not in state.stdout.strip():
        print("❌ Device not detected. Run `adb devices` and approve USB debugging.")
        return

    # 1. Start Perfetto trace
    print("⏺️ Starting Perfetto trace (12s)...")
    trace_cmd = f"adb shell perfetto -c - --txt -o {TRACE_DATA} < {CONFIG_LOCAL}"
    trace_proc = subprocess.Popen(trace_cmd, shell=True)

    time.sleep(2)  # let tracing start

    # 2. Launch Instagram
    print("🚀 Launching Instagram...")
    adb_no_capture("shell","am","force-stop",PACKAGE)
    adb_no_capture("shell","am","start","-n",f"{PACKAGE}/{ACTIVITY}")
    time.sleep(3)

    # 3. Scroll feed
    print("👆 Scrolling feed...")
    adb_no_capture("shell","input","swipe","500","1600","500","500")
    time.sleep(1)
    adb_no_capture("shell","input","swipe","500","1600","500","500")
    time.sleep(2)

    # 4. Open upload UI
    print("📸 Opening upload interface...")
    # Swipe-right gesture
    adb_no_capture("shell","input","swipe","100","1000","900","1000")
    time.sleep(2)
    # Fallback: tap near top-left (camera button)
    adb_no_capture("shell","input","tap","100","200")
    time.sleep(2)

    # 5. Exit app
    print("🏠 Exiting Instagram...")
    adb_no_capture("shell","input","keyevent","KEYCODE_HOME")

    # 6. Wait for trace to complete
    trace_proc.wait()   # waits until Perfetto stops (duration_ms in config)
    print("📂 Copying trace to /sdcard/...")
    adb_no_capture("shell","cp",TRACE_DATA,TRACE_SD)

    print("📥 Pulling trace to PC...")
    adb_no_capture("pull",TRACE_SD,TRACE_LOCAL)

    if not os.path.exists(TRACE_LOCAL):
        print("❌ Trace not pulled.")
        return
    print(f"✅ Trace saved as {TRACE_LOCAL}")

    # 7. Analyze trace
    try:
        from perfetto.trace_processor import TraceProcessor
        tp = TraceProcessor(trace=TRACE_LOCAL)
        def q(sql): return list(tp.query(sql))

        print("\n🔥 CPU (top threads):")
        for r in q(f"""
        SELECT thread.name AS thread_name, SUM(sched_slice.dur)/1e6 AS cpu_ms
        FROM sched_slice
        JOIN thread ON sched_slice.utid = thread.utid
        JOIN process ON process.upid = thread.upid
        WHERE process.name = '{PACKAGE}'
        GROUP BY thread.utid
        ORDER BY cpu_ms DESC
        LIMIT 10;"""):
            print(f"  {r.thread_name or '(unnamed)'}: {r.cpu_ms:.2f} ms")

        print("\n🎨 Frame durations:")
        rows = q(f"""
        SELECT ts, dur/1e6 AS frame_ms
        FROM actual_frame_timeline_slice
        JOIN process USING (upid)
        WHERE process.name = '{PACKAGE}'
        ORDER BY ts LIMIT 10;""")
        if rows:
            for r in rows: print(f"  frame: {r.frame_ms:.2f} ms")
        else:
            print("  No FrameTimeline found, falling back to Choreographer...")
            for r in q("""
            SELECT ts, dur/1e6 AS frame_ms
            FROM slice
            WHERE name LIKE 'Choreographer#doFrame'
            ORDER BY ts LIMIT 10;"""):
                print(f"  frame: {r.frame_ms:.2f} ms")

        print("\n🧠 Memory counters (first 5 rows):")
        mem = q(f"""
        SELECT t.name, c.value
        FROM counter c
        JOIN process_counter_track t ON c.track_id = t.id
        JOIN process p ON p.upid = t.upid
        WHERE p.name = '{PACKAGE}' AND t.name LIKE 'mem.%'
        LIMIT 5;""")
        for r in mem: print(f"  {r.name}: {r.value:.0f}")

        print("\n🔋 Battery counters (first 5 rows):")
        batt = q("""
        SELECT t.name, c.value
        FROM counter c
        JOIN counter_track t ON c.track_id = t.id
        WHERE t.name LIKE 'batt.%'
        LIMIT 5;""")
        for r in batt: print(f"  {r.name}: {r.value}")

        print("\n✅ Analysis done. Also open trace in ui.perfetto.dev for visuals.")
    except Exception:
        print("⚠️ Perfetto Python API not installed. Use trace_processor_shell.exe for analysis instead.")

if __name__ == "__main__":
    main()
