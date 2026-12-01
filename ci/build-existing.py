#!/usr/bin/env python3
"""Build the existing Picasso port and compare its reference with latest Nova."""
import argparse
import gzip
import hashlib
import io
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import tarfile
import urllib.request

ROOT = Path(__file__).resolve().parents[1]
PROJECT = '0a61b07448051d4cad2f871ca7441504263a5c81'
KERNEL = 'edfcb8d2432ae4df6001bdd486a893a1a4c82e5e'
NOVA = '5a3ec4145059ed2c4f22c70a16a28a616e104c33'
NOVA_SHA = '6d69d7743ce5e8ea99458d19884ec27b8b7d5edfd60634ff996b698cc374031c'
VENDORED_SHA = 'cab317bb5c3ede5c7ff655c02b654964bfa25337448e00755e8c8ce00e8cd080'
SUSFS_SHA = 'cd01e9aa'
CLANG_URL = 'https://github.com/ZyCromerZ/Clang/releases/download/23.0.0git-20260130-release/Clang-23.0.0git-20260130.tar.gz'
CLANG_SHA = 'd20ebb61a337a2d22dd5a27a6aba945e826021cfe103d048362b21140cd8c9f8'
STOCK_BOOT_SHA = 'ed87af402de4b51eca5f20a58bda899ac3316bb6b647dd46ef8e6feed36e9e0c'


def sha(path):
    h = hashlib.sha256()
    with Path(path).open('rb') as f:
        for b in iter(lambda: f.read(4 * 1024 * 1024), b''):
            h.update(b)
    return h.hexdigest()


def run(args, **kwargs):
    print('+', ' '.join(map(str, args)), flush=True)
    return subprocess.run(list(map(str, args)), check=True, **kwargs)


def get(url, target, expected=None):
    target.parent.mkdir(parents=True, exist_ok=True)
    partial = target.with_suffix(target.suffix + '.partial')
    run(['curl', '--fail', '--location', '--retry', '3', '--connect-timeout', '25', '--max-time', '1800', '--output', partial, url])
    digest = sha(partial)
    if expected and digest != expected:
        raise RuntimeError('Download SHA-256 mismatch for ' + target.name)
    partial.replace(target)
    return digest


def unpack(path, target, strip=0):
    target.mkdir(parents=True, exist_ok=True)
    with tarfile.open(path, 'r:*') as archive:
        for member in archive.getmembers():
            parts = Path(member.name).parts
            if '..' in parts or Path(member.name).is_absolute():
                raise RuntimeError('Unsafe archive entry')
            parts = parts[strip:]
            if not parts:
                continue
            member.name = str(Path(*parts))
            archive.extract(member, target, filter='data')


def nova_kernel_tar(source, dest):
    # The existing project strips one leading component when installing this archive.
    with tarfile.open(source, 'r:gz') as src, dest.open('wb') as output:
        with gzip.GzipFile(filename='', mode='wb', fileobj=output, mtime=0) as gz:
            with tarfile.open(fileobj=gz, mode='w') as dst:
                for item in src.getmembers():
                    parts = item.name.split('/', 2)
                    if len(parts) < 3 or parts[1] != 'kernel' or not item.isfile():
                        continue
                    data = src.extractfile(item).read()
                    info = tarfile.TarInfo('nova/kernel/' + parts[2])
                    info.size = len(data)
                    info.mode = item.mode
                    info.mtime = 0
                    dst.addfile(info, io.BytesIO(data))


def parse_config(path):
    result = {}
    for line in path.read_text().splitlines():
        match = re.fullmatch(r'(CONFIG_\w+)=(.*)', line)
        if match:
            result[match[1]] = match[2]
        else:
            match = re.fullmatch(r'# (CONFIG_\w+) is not set', line)
            if match:
                result[match[1]] = 'n'
    return result


def main():
    p = argparse.ArgumentParser()
    p.add_argument('--lane', choices=['reference', 'latest'], required=True)
    args = p.parse_args()
    work = Path(os.environ['RUNNER_TEMP']) / ('picasso-existing-' + args.lane)
    work.mkdir(exist_ok=False)
    out = ROOT / 'output' / args.lane
    out.mkdir(parents=True, exist_ok=True)
    project = work / 'project'
    manifest = {'lane': args.lane, 'device': 'picasso / picasso_48m',
        'project_repository': 'acgmnc/BakaSU-Redmi-K30-5G-Driftwood',
        'project_commit': PROJECT, 'kernel_repository': 'Akitlove/android_kernel_xiaomi_sm7250',
        'kernel_commit': KERNEL, 'nova_upstream_repository': 'SukiSU-Nova/SukiSU-Nova',
        'nova_upstream_ref': 'builtin-new', 'nova_upstream_commit': NOVA if args.lane == 'latest' else None,
        'reference_nova_archive_sha256': VENDORED_SHA, 'susfs_version': 'v2.3.0',
        'susfs_2_4_stubs_are_not_implemented_features': True,
        'toolchain_llvm_commit': 'b52591b329ba3a3085041b2452edcd3c27556ca8',
        'stock_boot_sha256': STOCK_BOOT_SHA, 'runtime_boot_tested': False,
        'rom_evidence': 'Upstream author reports HyperOS Android 14/17; MIUI Android 12 unverified',
        'changes_to_existing_route': [], 'input_hashes': {}}
    src = work / 'project.tar.gz'
    manifest['input_hashes']['project_archive'] = get('https://codeload.github.com/acgmnc/BakaSU-Redmi-K30-5G-Driftwood/tar.gz/' + PROJECT, src)
    unpack(src, project, 1)
    if sha(project / 'prebuilt/sukisu-nova-kernel-src.tar.gz') != VENDORED_SHA:
        raise RuntimeError('Existing project Nova archive drifted')
    manifest['input_hashes']['susfs_archive'] = sha(project / 'susfs-2.3.0-files.tar.gz')
    manifest['input_hashes']['device_config'] = sha(project / 'driftwood-v4.2.0-sukisu.config')
    kernel_src = work / 'kernel.tar.gz'
    manifest['input_hashes']['kernel_archive'] = get('https://codeload.github.com/Akitlove/android_kernel_xiaomi_sm7250/tar.gz/' + KERNEL, kernel_src)
    kernel = work / 'kernel'
    unpack(kernel_src, kernel, 1)
    base_makefile = (kernel / 'Makefile').read_text()
    if not re.search(r'^VERSION\s*=\s*4$', base_makefile, re.M) or not re.search(r'^PATCHLEVEL\s*=\s*19$', base_makefile, re.M):
        raise RuntimeError('Expected device-specific Linux 4.19 tree')
    clang = work / 'clang'
    archive = work / 'clang.tar.gz'
    get(CLANG_URL, archive, CLANG_SHA)
    unpack(archive, clang)
    if not (clang / 'bin/clang').is_file():
        raise RuntimeError('Unexpected Clang archive layout')
    with (out / 'toolchain.txt').open('w') as f:
        run([clang / 'bin/clang', '--version'], stdout=f, stderr=subprocess.STDOUT)
    if 'b52591b329ba3a3085041b2452edcd3c27556ca8' not in (out / 'toolchain.txt').read_text():
        raise RuntimeError('Compiler revision does not match author configuration')
    script = project / 'scripts/build-sukisu-nova.sh'
    if args.lane == 'latest':
        nova = work / 'nova-latest.tar.gz'
        get('https://codeload.github.com/SukiSU-Nova/SukiSU-Nova/tar.gz/' + NOVA, nova, NOVA_SHA)
        nova_kernel_tar(nova, project / 'prebuilt/sukisu-nova-kernel-src.tar.gz')
        # Preserve the 4.19 capability guard from latest Nova instead of force-enabling a 5.10 API.
        lines = script.read_text().splitlines(True)
        start = [i for i, line in enumerate(lines) if line.strip() == 'msg "force KPM on 4.19"']
        if len(start) != 1:
            raise RuntimeError('Existing KPM block changed')
        i = start[0]
        if 'sed -i' not in lines[i + 1] or 'kernel_compat.h' not in lines[i + 2]:
            raise RuntimeError('Unexpected KPM block context')
        script.write_text(''.join(lines[:i] + ['msg "retain Nova upstream 4.19 capability guard"\n'] + lines[i+3:]))
        manifest['changes_to_existing_route'] = ['Use locked current official builtin-new source', 'Retain official Nova KPM capability guard on 4.19; no KernelPatch injection']
    (out / 'build-manifest.json').write_text(json.dumps(manifest, indent=2) + '\n')
    shutil.copyfile(script, out / 'build-script.sh')
    shutil.copyfile(project / 'driftwood-v4.2.0-sukisu.config', out / 'requested.config')
    run(['bash', '-n', script])
    env = dict(os.environ, TC=str(clang / 'bin'), KSRC=str(kernel), WORK=str(work), OUT=str(out), JOBS='4')
    try:
        with (out / 'build.log').open('w') as log:
            run(['bash', script], cwd=project, env=env, stdout=log, stderr=subprocess.STDOUT)
    finally:
        if (kernel / '.config').is_file():
            shutil.copyfile(kernel / '.config', out / 'built.config')
        (out / 'build-manifest.json').write_text(json.dumps(manifest, indent=2) + '\n')
    built = parse_config(out / 'built.config')
    requested = parse_config(out / 'requested.config')
    for key in ['CONFIG_MODVERSIONS', 'CONFIG_LOCALVERSION', 'CONFIG_LOCALVERSION_AUTO']:
        if built.get(key) != requested.get(key):
            raise RuntimeError('Existing device configuration drifted: ' + key)
    for key in ['CONFIG_KSU', 'CONFIG_KSU_SUSFS']:
        if built.get(key) != 'y':
            raise RuntimeError('Required feature missing: ' + key)
    header = (kernel / 'include/linux/susfs.h').read_text()
    if not re.search(r'#define\s+SUSFS_VERSION\s+"v2\.3\.0"', header):
        raise RuntimeError('Unexpected SUSFS version')
    manifest['final_config'] = {k: built.get(k, 'absent') for k in ['CONFIG_KSU','CONFIG_KSU_SUSFS','CONFIG_KPM','CONFIG_MODVERSIONS','CONFIG_LOCALVERSION','CONFIG_LOCALVERSION_AUTO','CONFIG_KSU_LSM_SECURITY_HOOKS','CONFIG_KSU_SUSFS_INLINE_HOOK']}
    image = out / 'Image-sukisu-nova'
    if image.read_bytes()[56:60] != b'ARMd':
        raise RuntimeError('Not an ARM64 Image')
    pack = ROOT / 'ci/packaging'
    with (out / 'packaging.log').open('w') as log:
        run(['python3', pack / 'repack_custom.py', '--kernel', image, '--output', out / 'boot.img', '--reference-dir', pack, '--tools-dir', work / 'packaging-tools', '--download-tools'], stdout=log, stderr=subprocess.STDOUT)
    manifest['kernel_release'] = (kernel / 'include/config/kernel.release').read_text().strip()
    manifest['outputs'] = {name: {'size': (out / name).stat().st_size, 'sha256': sha(out / name)} for name in ['boot.img', 'Image-sukisu-nova']}
    if (out / 'boot.img').stat().st_size != 134217728:
        raise RuntimeError('Unexpected boot partition image size')
    (out / 'build-manifest.json').write_text(json.dumps(manifest, indent=2, sort_keys=True) + '\n')
    with (out / 'SHA256SUMS').open('w') as f:
        for item in sorted(out.iterdir()):
            if item.is_file() and item.name != 'SHA256SUMS':
                f.write(sha(item) + '  ' + item.name + '\n')
    print('BUILD_AND_REPACK_PASS', args.lane, manifest['outputs']['boot.img'], flush=True)


if __name__ == '__main__':
    main()
