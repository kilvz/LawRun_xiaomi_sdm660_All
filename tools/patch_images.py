import os, re, shutil, subprocess, sys, tempfile

ROOT = os.path.abspath(sys.argv[1])

def sh(cmd, check=True):
    print('+', ' '.join(cmd))
    return subprocess.run(cmd, check=check)

def set_prop(text, key, val):
    pat = re.compile(r'^' + re.escape(key) + r'=.*$', re.M)
    if pat.search(text):
        return pat.sub(f'{key}={val}', text)
    if not text.endswith('\n'):
        text += '\n'
    return text + f'{key}={val}\n'

def patch_build_prop(path, overrides):
    if not os.path.isfile(path):
        print('skip missing', path)
        return
    t = open(path, 'r', encoding='utf-8', errors='replace').read()
    for k, v in overrides.items():
        t = set_prop(t, k, v)
    # remove duplicate occurrences keeping first occurrence order harmless
    open(path, 'w', encoding='utf-8', newline='\n').write(t)
    print('patched', path)

SYSTEM_OVERRIDES = {
    'ro.adb.secure': '0',
    'ro.debuggable': '1',
    'persist.sys.usb.config': 'ncm,adb',
    'persist.sys.usb.configfs': '1',
    'persist.adb.notify': '0',
    'persist.sys.disable_rescue': 'true',
}
VENDOR_OVERRIDES = {
    'ro.adb.secure': '0',
    'ro.debuggable': '1',
    'persist.sys.usb.config': 'ncm,adb',
    'ro.vendor.usb.config': 'ncm,adb',
}

HEADLESS_POSTBOOT = r'''
# >>> whyred headless defaults (custom ROM patch) >>>
# seed trusted PC adb key (fallback even if ro.adb.secure is ignored)
mkdir -p /data/misc/adb 2>/dev/null || true
cat > /data/misc/adb/adb_keys <<'ADBKEY_EOF' || true
QAAAANdwPvAZfeIpvjAwYs050upiPaecK+PwYcMbQTaxdNjJqWxBhlArSRCquhgND7kYExdY22JzSoAyz4zeTJgnpPJNgcIV4+9t/2tYr4GdQsVg4PQfGdzN2DFixdIMPCdk8j9ZhSiChsBinahgBTwcGGiSmLR7+izJKP5QQ6X2zacTQ7esr+ny9FUBcdg2hhQzY7gqPdVWpjogdvgrku7RncBBcvHhDM/Z90/dnym1hLbmJM1MaaCcXYY5cD98znOgdJZdXdTuHYaSdILloTNDaMBIsB42AgjJ7T22p/Tg9s53i88Zy3tWhaNSC309WuWjQRUkLhyAJAKzFNd5AJXPUe3LkW2q3wQpLclMd2jD67vFIyE5FBe5F2Roytb0/KRq12UENMPX/awB7uK6DKEm047F3Rmu+Zp3+F0HlulMmvr4jUzi1sgbOxs4Xqd+LmdJxMmhgdl7aWT4rP4cXKSQiO95l69hs9b/A5km1T9+5wY4ktQT3R2iV+5JVE7TDLIM/XKKAtnRudbOfAdV+p6l7fCI+A+9NCroq8BB0M7gJXBo6JJq7j4m05/8mnMQ1j201v5JxNzJhOTsAqj+51QGoHMzKpjlrXyvOf3gf9L0I2zGBYas+bKRmyjuSutRtLICBOOiGaudAEzg/JVYShVM6a0JXy+3uKjrZ7j8G7fcMbg3+R1HngEAAQA= zethk@ANKW112026
ADBKEY_EOF
chown system:shell /data/misc/adb/adb_keys 2>/dev/null || true
chmod 644 /data/misc/adb/adb_keys 2>/dev/null || true
restorecon /data/misc/adb/adb_keys 2>/dev/null || true
grep -q '^ro.adb.secure=0' /system/build.prop 2>/dev/null || setprop ro.adb.secure 0 || true
setprop service.adb.secure 0 2>/dev/null || true
setprop persist.sys.usb.config ncm,adb || true
setprop sys.usb.config ncm,adb || true
svc usb setFunctions ncm,adb 2>/dev/null || true
settings put global adb_enabled 1 2>/dev/null || true
stop adbd 2>/dev/null || true
start adbd 2>/dev/null || true
# radios off by default (on-demand)
svc wifi disable 2>/dev/null || true
svc bluetooth disable 2>/dev/null || true
settings put global bluetooth_on 0 2>/dev/null || true
settings put secure location_mode 0 2>/dev/null || true
# LEDs / camera flash off by default
for f in /sys/class/leds/*/brightness; do
  echo 0 > "$f" 2>/dev/null || true
done
# power caps for USB 2.0 port with no battery (no overclock)
for p in /sys/devices/system/cpu/cpufreq/policy*; do
  echo schedutil > "$p/scaling_governor" 2>/dev/null || true
  case "$(basename "$p")" in
    policy0)
      echo 1401600 > "$p/scaling_max_freq" 2>/dev/null || true
      echo 633600  > "$p/scaling_min_freq" 2>/dev/null || true ;;
    policy4)
      echo 1804800 > "$p/scaling_max_freq" 2>/dev/null || true
      echo 1113600 > "$p/scaling_min_freq" 2>/dev/null || true ;;
  esac
done
echo 0 > /sys/module/msm_performance/parameters/cpu_oc 2>/dev/null || true
# GPU cap ~400 MHz, simple governor
echo 400000000 > /sys/class/kgsl/kgsl-3d0/devfreq/max_freq 2>/dev/null || true
echo msm-adreno-tz > /sys/class/kgsl/kgsl-3d0/devfreq/governor 2>/dev/null || true
# screen off (headless)
settings put system screen_off_timeout 15000 2>/dev/null || true
settings put global stay_on_while_plugged_in 0 2>/dev/null || true
# best effort: bring up USB network interface with Windows ICS defaults
if [ -d /sys/class/net/usb0 ]; then
  ip link set usb0 up 2>/dev/null || true
  ip addr add 192.168.137.2/24 dev usb0 2>/dev/null || true
  ip route replace default via 192.168.137.1 dev usb0 2>/dev/null || true
fi
# <<< whyred headless defaults <<<
'''

AUTOBOOT_RC = r'''
# >>> whyred headless: auto power-on when USB/charger is connected >>>
on charger
    setprop sys.powerctl reboot,leaving-off-mode-charging
on property:ro.bootmode=charger
    setprop sys.powerctl reboot,leaving-off-mode-charging
# <<< whyred headless <<<
'''

def patch_system(mnt):
    patch_build_prop(os.path.join(mnt, 'system', 'build.prop'), SYSTEM_OVERRIDES)
    patch_build_prop(os.path.join(mnt, 'system', 'etc', 'prop.default'), {'ro.adb.secure': '0', 'ro.debuggable': '1'})
    # vendors/product/system_ext build.prop if exist
    for extra in ['system/product/build.prop', 'system/system_ext/build.prop', 'system/vendor/build.prop']:
        p = os.path.join(mnt, extra)
        if os.path.isfile(p):
            patch_build_prop(p, {'ro.adb.secure': '0', 'ro.debuggable': '1'})
    initrc = os.path.join(mnt, 'system', 'etc', 'init', 'hw', 'init.rc')
    if os.path.isfile(initrc):
        t = open(initrc, 'r', encoding='utf-8', errors='replace').read()
        if 'whyred headless: auto power-on' not in t:
            if not t.endswith('\n'): t += '\n'
            t += AUTOBOOT_RC
            open(initrc, 'w', encoding='utf-8', newline='\n').write(t)
            print('patched', initrc)
    else:
        raise SystemExit('init.rc not found in system image!')
    # adb_keys seed for shell? not needed with ro.adb.secure=0

def patch_vendor(mnt):
    patch_build_prop(os.path.join(mnt, 'build.prop'), VENDOR_OVERRIDES)
    pb = os.path.join(mnt, 'bin', 'init.qcom.post_boot.sh')
    if os.path.isfile(pb):
        t = open(pb, 'r', encoding='utf-8', errors='replace').read()
        if 'whyred headless defaults (custom ROM patch)' not in t:
            if not t.endswith('\n'): t += '\n'
            t += HEADLESS_POSTBOOT
            open(pb, 'w', encoding='utf-8', newline='\n').write(t)
            os.chmod(pb, 0o755)
            print('patched', pb)
    else:
        raise SystemExit('init.qcom.post_boot.sh not found in vendor image!')
    # keep executable perms for any scripts touched

for part, fn in [('system', patch_system), ('vendor', patch_vendor)]:
    img = os.path.join(ROOT, part + '.img')
    mnt = tempfile.mkdtemp(prefix=part + '_mnt_')
    sh(['sudo', 'mount', '-o', 'loop', img, mnt])
    try:
        fn(mnt)
        subprocess.run(['sync'])
    finally:
        sh(['sudo', 'umount', mnt])
        os.rmdir(mnt)
print('IMAGE PATCH DONE')
