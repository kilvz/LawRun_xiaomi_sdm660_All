import sys, re

def parse(config_path, fragment_path):
    lines = open(config_path, 'r', encoding='utf-8', errors='replace').read().splitlines()
    frag = open(fragment_path, 'r', encoding='utf-8', errors='replace').read().splitlines()
    sets = {}
    for l in frag:
        s = l.strip()
        if not s or s.startswith('#'):
            # support "# CONFIG_X is not set"
            m = re.match(r'^#\s*(CONFIG_[A-Za-z0-9_]+) is not set\s*$', s)
            if m:
                sets[m.group(1)] = 'n'
            continue
        if '=' in s:
            k, v = s.split('=', 1)
            if k.startswith('CONFIG_'):
                sets[k.strip()] = v.strip()
    out = []
    done = set()
    for l in lines:
        s = l.strip()
        m = re.match(r'^CONFIG_([A-Za-z0-9_]+)=', s)
        if m:
            key = 'CONFIG_' + m.group(1)
            if key in sets:
                if key not in done:
                    v = sets[key]
                    out.append(f'# {key} is not set' if v == 'n' else f'{key}={v}')
                    done.add(key)
                continue
            out.append(l)
            continue
        m = re.match(r'^#\s*(CONFIG_[A-Za-z0-9_]+) is not set\s*$', s)
        if m:
            key = m.group(1)
            if key in sets:
                if key not in done:
                    v = sets[key]
                    out.append(f'# {key} is not set' if v == 'n' else f'{key}={v}')
                    done.add(key)
                continue
            out.append(l)
            continue
        out.append(l)
    added = 0
    for k, v in sets.items():
        if k not in done:
            out.append(f'# {k} is not set' if v == 'n' else f'{k}={v}')
            added += 1
    open(config_path, 'w', encoding='utf-8', newline='\n').write('\n'.join(out) + '\n')
    print(f'fragment applied: {len(sets)} options ({len(done)} replaced, {added} appended)')

if __name__ == '__main__':
    parse(sys.argv[1], sys.argv[2])
