import re, sys, subprocess

PKG = sys.argv[1] if len(sys.argv) > 1 else "com.instagram.android"

def adb(*args, capture=True):
    return subprocess.run(["adb", *map(str, args)], text=True, check=True,
                          capture_output=capture).stdout

def resolve_default_activity(pkg):
    out = adb("shell", "cmd", "package", "resolve-activity",
              "-a", "android.intent.action.MAIN",
              "-c", "android.intent.category.LAUNCHER", pkg)
    m = re.search(r"ComponentInfo\{([^}]+)\}", out)
    if m: return m.group(1)
    m = re.search(r"Activity:\s*([^\s/]+/[^\s]+)", out)
    return m.group(1) if m else None

def main():
    comp = resolve_default_activity(PKG)
    if not comp:
        print("Could not resolve launcher component.")
        sys.exit(2)
    out = adb("shell", "am", "start", "-W", "-n", comp)
    print(out)
    m = re.search(r"WaitTime:\s*(\d+)", out)
    if m:
        print(f"✅ Wall duration: {m.group(1)} ms")
    else:
        print("⚠️ WaitTime not found.")

if __name__ == "__main__":
    main()
