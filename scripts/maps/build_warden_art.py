"""Write the Wardens' in-world effects to data/hd and their names to the Maps plugin.

    python scripts/maps/build_warden_art.py [key ...] [--check]

Changing a list's length, names, frames or vel also needs generate_maps.py, which writes
the table rows.
"""
import argparse
import os
from pathlib import Path

import warden_art

NAMES = (warden_art.REPO / 'outputs/warden_art.gen.h',
         warden_art.REPO.parent / 'd2rl-plugins/plugins/maps/src/warden_art.gen.h')


def write(path, data, checking):
    if path.is_file() and path.read_bytes().replace(b'\r\n', b'\n') == data.replace(b'\r\n', b'\n'):
        return 0
    if checking:
        raise SystemExit(f'Stale: {path}')
    path.parent.mkdir(parents=True, exist_ok=True)
    # Several Wardens may be built at once. Never leave half a file for a compiler.
    scratch = path.with_name(f'{path.name}.{os.getpid()}.tmp')
    scratch.write_bytes(data)
    os.replace(scratch, path)
    return 1


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('keys', nargs='*', help='Wardens to build. Default: all')
    parser.add_argument('--check', action='store_true')
    args = parser.parse_args()
    models = warden_art._registered_models()
    changed = total = 0
    for key in args.keys or warden_art.KEYS:
        output = warden_art.build(key, models)
        for path, data in output.items():
            changed += write(warden_art.DATA / path, data, args.check)
        for path in set(warden_art.owned(key)) - output.keys():
            if args.check:
                raise SystemExit(f'Left over: {path}')
            (warden_art.DATA / path).unlink()
        total += len(output)
    names = warden_art.names_header().encode()
    for path in NAMES:
        if path.parent.is_dir():
            changed += write(path, names, args.check)
    print(f'Warden effects: {total} files, {changed} changed')


if __name__ == '__main__':
    main()
