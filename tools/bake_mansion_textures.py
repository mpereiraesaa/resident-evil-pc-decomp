#!/usr/bin/env python3
"""Precompute deduplicated, lossless room texture caches bound to a frozen snapshot."""
import argparse
from concurrent.futures import ThreadPoolExecutor, as_completed
import json
from pathlib import Path
import subprocess
from verify_mansion_lighting import verify, sha


def bake(snapshot, output, baker, profiles, jobs):
    verified = verify(snapshot, profiles)
    sources = {name: digest for name, digest in verified['files'].items() if name.lower().endswith('.png')}
    unique = {}
    for name, digest in sources.items():
        unique.setdefault(digest, snapshot / name)
    output.mkdir(parents=True, exist_ok=True)
    rows = {}
    def one(pair):
        digest, path = pair
        result = subprocess.run([str(baker), str(path), str(output)], check=True, capture_output=True, text=True)
        row = json.loads(result.stdout)
        row.update(source_sha256=digest, sha256=sha(output / row['cache']))
        # Inputs must not change during the bake.
        if sha(path) != digest:
            raise ValueError(f'Source changed during bake: {path}')
        return digest, row
    with ThreadPoolExecutor(max_workers=max(1, min(8, jobs))) as pool:
        pending = [pool.submit(one, pair) for pair in unique.items()]
        for i, future in enumerate(as_completed(pending), 1):
            digest, row = future.result(); rows[digest] = row
            if i % 20 == 0 or i == len(pending):
                print(f'Verified {i}/{len(pending)} lossless texture caches', flush=True)
    manifest = dict(schema=1, snapshot_sha256=verified['snapshot_sha256'], sources=sources,
                    textures=[rows[key] for key in sorted(rows)])
    (output / 'texture-manifest.json').write_text(json.dumps(manifest, indent=2) + '\n')
    print(f'{len(sources)} references, {len(rows)} unique caches, '
          f'{sum((output / row["cache"]).stat().st_size for row in rows.values()) / 2**20:.1f} MiB', flush=True)
    return manifest


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--snapshot', type=Path, required=True)
    p.add_argument('--out', type=Path, required=True)
    p.add_argument('--baker', type=Path, required=True)
    p.add_argument('--profiles', type=Path, default=Path(__file__).resolve().parents[1] / 'room3d/lighting')
    p.add_argument('--jobs', type=int, default=4)
    a = p.parse_args()
    bake(a.snapshot.resolve(), a.out.resolve(), a.baker.resolve(), a.profiles, a.jobs)
