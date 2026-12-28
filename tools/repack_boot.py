import struct, zlib, sys, os

def align(x, a): return (x + a - 1) // a * a

def parse_cpio(raw):
    entries = []
    pos = 0
    while True:
        pos = raw.find(b'070701', pos)
        if pos < 0: break
        hdr = raw[pos:pos + 110]
        fields = [hdr[6 + i * 8: 6 + (i + 1) * 8].decode('ascii') for i in range(13)]
        ino, mode, uid, gid, nlink, mtime, filesize, devmaj, devmin, rdevmaj, rdevmin, namesize, check = fields
        fs = int(filesize, 16); ns = int(namesize, 16)
        name = raw[pos + 110: pos + 110 + ns - 1].decode('latin1')
        ds = align(pos + 110 + ns, 4)
        data = raw[ds:ds + fs]
        entries.append({'fields': fields, 'name': name, 'data': data})
        pos = ds + align(fs, 4)
        if name == 'TRAILER!!!': break
    return entries

def build_cpio(entries):
    out = bytearray()
    for e in entries:
        f = list(e['fields'])
        name = e['name'].encode('latin1') + b'\x00'
        data = e['data']
        f[6] = f'{len(data):08x}'
        f[11] = f'{len(name):08x}'
        hdr = b'070701' + ''.join(f).encode('ascii')
        out += hdr + name
        while len(out) % 4: out += b'\x00'
        out += data
        while len(out) % 4: out += b'\x00'
    return bytes(out)

def main(orig_boot, new_kernel_path, out_boot):
    d = open(orig_boot, 'rb').read()
    if d[:8] != b'ANDROID!':
        raise SystemExit('not android boot image')
    ks, ka, rs, ra, ss, sa, tags, pg, hv, ov = struct.unpack_from('<10I', d, 8)
    print('orig: ks', ks, 'rs', rs, 'pg', pg, 'hv', hv, 'size', len(d))
    assert hv == 0 and pg in (2048, 4096, 8192, 16384)
    hdr = bytearray(d[:pg])
    roff = pg + align(ks, pg)
    ramdisk = d[roff:roff + rs]
    rraw = zlib.decompressobj(16 + zlib.MAX_WBITS).decompress(ramdisk)
    entries = parse_cpio(rraw)
    print('ramdisk entries:', [e['name'] for e in entries])
    # modify ramdisk build.prop
    extra_props = (b'\n# whyred headless defaults (ramdisk)\n'
                   b'ro.adb.secure=0\n'
                   b'ro.debuggable=1\n'
                   b'persist.sys.usb.config=ncm,adb\n'
                   b'persist.sys.usb.configfs=1\n')
    found = False
    for e in entries:
        if e['name'] == 'system/etc/ramdisk/build.prop':
            if b'whyred headless defaults' not in e['data']:
                e['data'] = e['data'] + extra_props
            found = True
    if not found:
        print('WARN: system/etc/ramdisk/build.prop not found in ramdisk')
    new_raw = build_cpio(entries)
    co = zlib.compressobj(9, zlib.DEFLATED, 16 + zlib.MAX_WBITS)
    new_rd = co.compress(new_raw) + co.flush()
    new_k = open(new_kernel_path, 'rb').read()
    if new_k[:2] != b'\x1f\x8b':
        raise SystemExit('new kernel is not gzip Image.gz/Image.gz-dtb')
    struct.pack_into('<I', hdr, 8, len(new_k))
    struct.pack_into('<I', hdr, 16, len(new_rd))
    img = bytearray()
    img += hdr
    img += new_k
    img += b'\x00' * (align(len(new_k), pg) - len(new_k))
    img += new_rd
    img += b'\x00' * (align(len(new_rd), pg) - len(new_rd))
    open(out_boot, 'wb').write(img)
    print('new boot:', out_boot, 'size', len(img), 'kernel', len(new_k), 'ramdisk', len(new_rd))

if __name__ == '__main__':
    main(sys.argv[1], sys.argv[2], sys.argv[3])
