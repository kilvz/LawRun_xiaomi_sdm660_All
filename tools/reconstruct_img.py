import os, sys, time, brotli

BLK = 4096

def brotli_decompress_file(src, dst):
    with open(src, 'rb') as fi, open(dst, 'wb') as fo:
        d = brotli.Decompressor()
        while True:
            buf = fi.read(4 * 1024 * 1024)
            if not buf: break
            fo.write(d.process(buf))

def apply_transfer(base, prefix, out_img, part_blocks):
    tl = os.path.join(base, prefix + '.transfer.list')
    dat = os.path.join(base, prefix + '.new.dat')
    lines = open(tl, 'r').read().splitlines()
    cmds = [l.strip() for l in lines if l.strip() and l.strip()[0].isalpha()]
    t0 = time.time()
    with open(dat, 'rb') as fdat, open(out_img, 'wb') as fo:
        fo.truncate(part_blocks * BLK)
        consumed = 0
        for line in cmds:
            sp = line.split(None, 1)
            cmd = sp[0]
            vals = [int(x) for x in sp[1].replace(' ', ',').split(',') if x != '']
            count = vals[0]
            ends = vals[1:1 + count]
            extra = vals[1 + count:]
            ranges = [(ends[i], ends[i + 1]) for i in range(0, len(ends), 2)]
            if cmd == 'new':
                for s, e in ranges:
                    n = (e - s) * BLK
                    fo.seek(s * BLK)
                    left = n
                    while left > 0:
                        buf = fdat.read(min(left, 8 * 1024 * 1024))
                        if not buf: raise SystemExit('dat EOF')
                        fo.write(buf); left -= len(buf); consumed += len(buf)
            elif cmd == 'zero':
                for s, e in ranges:
                    n = (e - s) * BLK
                    fo.seek(s * BLK)
                    zero = b'\x00' * (1024 * 1024)
                    left = n
                    while left > 0:
                        fo.write(zero[:min(left, len(zero))]); left -= min(left, len(zero))
            elif cmd == 'erase':
                pass
            elif cmd == 'fill':
                fb = extra[0] if extra else 0
                pat = bytes([fb]) * (1024 * 1024)
                for s, e in ranges:
                    n = (e - s) * BLK
                    fo.seek(s * BLK)
                    left = n
                    while left > 0:
                        fo.write(pat[:min(left, len(pat))]); left -= min(left, len(pat))
            else:
                print('WARN unsupported cmd', cmd, line[:80])
        dat_size = os.path.getsize(dat)
    print(f'{prefix}: cmds={len(cmds)} dat={dat_size} consumed={consumed} match={consumed==dat_size} out={os.path.getsize(out_img)} ({time.time()-t0:.0f}s)')

if __name__ == '__main__':
    base = sys.argv[1]
    outdir = sys.argv[2]
    sysblocks = int(sys.argv[3]) if len(sys.argv) > 3 else 786432
    venblocks = int(sys.argv[4]) if len(sys.argv) > 4 else 524288
    os.makedirs(outdir, exist_ok=True)
    for prefix, blocks in [('system', sysblocks), ('vendor', venblocks)]:
        br = os.path.join(base, prefix + '.new.dat.br')
        dat = os.path.join(base, prefix + '.new.dat')
        if not os.path.exists(dat) or os.path.getsize(dat) == 0:
            print('brotli', prefix)
            brotli_decompress_file(br, dat)
        apply_transfer(base, prefix, os.path.join(outdir, prefix + '.img'), blocks)
