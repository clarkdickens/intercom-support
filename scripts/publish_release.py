"""Verify a staged Intercom release and publish its download catalog."""
import argparse
import datetime
import hashlib
import json
import os
import plistlib
import re
import subprocess
import tempfile
from pathlib import Path
from zipfile import ZipFile

REPO = 'clarkdickens/intercom-support'
CHANNELS = {'mac': ('osx-arm64', 'dmg'), 'windows': ('win-x64', 'exe')}
HASH = re.compile(r'[a-f0-9]{64}')


def require(condition, message):
    if not condition:
        raise SystemExit(message)


def gh(*args):
    return subprocess.check_output(['gh', *args], text=True, encoding='utf-8')


def version_parts(version):
    require(re.fullmatch(r'\d{2}\.\d{2}\.\d{2}\.[1-9]\d*', version), f'Invalid Intercom version: {version}')
    year, month, day, revision = map(int, version.split('.'))
    datetime.date(2000 + year, month, day)
    return year, month, day, revision


def release_files(tag):
    require(tag.startswith('v'), 'A release tag must begin with v.')
    year, month, day, revision = version_parts(tag[1:])
    version = f'{year}.{month:02}{day:02}.{revision}'
    files = {
        platform: (
            f'IntercomDesktop-{channel}-Setup.{suffix}',
            f'IntercomDesktop-{version}-{channel}-full.nupkg',
            f'releases.{channel}.json',
        )
        for platform, (channel, suffix) in CHANNELS.items()
    }
    return version, files


def candidate(tag, files):
    releases = json.loads(gh('api', '--paginate', '--slurp', f'repos/{REPO}/releases?per_page=100'))
    matches = [release for page in releases for release in page if release['tag_name'] == tag]
    require(len(matches) == 1, f'Expected exactly one release for {tag}.')
    release = matches[0]
    required = {'SHA256SUMS.txt', *(name for names in files.values() for name in names)}
    assets = {}
    for asset in release['assets']:
        name = asset['name']
        if name in required:
            digest = (asset['digest'] or '').removeprefix('sha256:')
            require(asset['state'] == 'uploaded' and asset['size'] > 0 and HASH.fullmatch(digest),
                    f'{name} has no verified GitHub SHA-256 digest.')
            assets[name] = {'id': asset['id'], 'size': asset['size'], 'sha256': digest}
    require(assets.keys() == required, f'Missing assets: {", ".join(sorted(required - assets.keys()))}')
    snapshot = json.dumps([release['id'], assets], sort_keys=True).encode()
    return release, assets, hashlib.sha256(snapshot).hexdigest()


def digest(path):
    with path.open('rb') as stream:
        result = hashlib.sha256()
        for chunk in iter(lambda: stream.read(1024 * 1024), b''):
            result.update(chunk)
        return result.hexdigest()


def download(tag, destination, names, assets):
    patterns = [part for name in names for part in ('--pattern', name)]
    subprocess.run(['gh', 'release', 'download', tag, '--repo', REPO,
                    '--dir', str(destination), *patterns], check=True)
    for name in names:
        path = destination / name
        require(path.stat().st_size == assets[name]['size'] and digest(path) == assets[name]['sha256'],
                f'Asset bytes changed: {name}')


def validate_feeds(directory, version, files, assets):
    checksums = {}
    for line in (directory / 'SHA256SUMS.txt').read_text(encoding='ascii').splitlines():
        if not line.strip():
            continue
        checksum, filename = line.split(maxsplit=1)
        require(filename not in checksums, f'Duplicate checksum for {filename}.')
        checksums[filename] = checksum.lower()

    for installer, package, feed in files.values():
        for name in (installer, package, feed):
            require(checksums.get(name) == assets[name]['sha256'], f'SHA256SUMS.txt mismatch: {name}')
        entries = json.loads((directory / feed).read_text())['Assets']
        require(len(entries) == 1, f'Expected one full package in {feed}.')
        entry = entries[0]
        require(
            (entry['PackageId'], entry['Version'], entry['Type'], entry['FileName'], entry['Size'], entry['SHA256'].lower())
            == ('IntercomDesktop', version, 'Full', package, assets[package]['size'], assets[package]['sha256']),
            f'{feed} does not describe the signed release package.',
        )


def verify_windows(directory, installer, package, version):
    with ZipFile(package) as archive:
        executable = directory / 'Intercom.exe'
        executable.write_bytes(archive.read('lib/app/Intercom.exe'))
    subprocess.run([
        'pwsh', '-NoProfile', '-File', str(Path(__file__).with_name('verify_windows_release.ps1')),
        str(installer), str(executable), version,
    ], check=True)


def verify_mac(directory, installer, package, version):
    mount = directory / 'mount'
    mount.mkdir()
    subprocess.run(['xcrun', 'stapler', 'validate', str(installer)], check=True)
    subprocess.run(['codesign', '--verify', '--strict', str(installer)], check=True)
    subprocess.run(['hdiutil', 'attach', '-quiet', '-readonly', '-nobrowse', '-mountpoint', str(mount), str(installer)], check=True)
    try:
        app = mount / 'Install Intercom.app'
        payload = app / 'Contents/Helpers/Intercom.app'
        for bundle in (app, payload):
            subprocess.run(['codesign', '--verify', '--deep', '--strict', str(bundle)], check=True)
            signature = subprocess.run(['codesign', '-dv', '--verbose=4', str(bundle)],
                                       check=True, text=True, stderr=subprocess.PIPE).stderr
            require('TeamIdentifier=7TZRX8342L' in signature.splitlines(), f'Unexpected signing team for {bundle.name}.')
        subprocess.run(['xcrun', 'stapler', 'validate', str(payload)], check=True)
        year, month, day, revision = version_parts(version)
        build = f'{year:02}{month:02}.{day}.{revision}'
        with ZipFile(package) as archive:
            require(plistlib.loads(archive.read('lib/app/Contents/Info.plist'))['CFBundleVersion'] == build,
                    'The Mac update package has the wrong build version.')
            require(plistlib.loads((payload / 'Contents/Info.plist').read_bytes())['CFBundleVersion'] == build,
                    'The Mac installer embeds the wrong build version.')
            for binary in ('Contents/MacOS/Intercom', 'Contents/Resources/Managed/Intercom.dll'):
                require(archive.read(f'lib/app/{binary}') == (payload / binary).read_bytes(),
                        f'The Mac update and signed installer disagree on {binary}.')
    finally:
        subprocess.run(['hdiutil', 'detach', '-quiet', str(mount)], check=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('operation', choices=('prepare', 'mac', 'windows', 'publish'))
    parser.add_argument('tag')
    parser.add_argument('--snapshot')
    args = parser.parse_args()
    version, files = release_files(args.tag)
    release, assets, snapshot = candidate(args.tag, files)
    if args.operation != 'prepare':
        require(snapshot == args.snapshot, 'Release assets changed after validation. Run the workflow again.')
    if args.operation in CHANNELS:
        with tempfile.TemporaryDirectory(prefix='intercom-release-') as temp:
            directory = Path(temp)
            installer, package, _ = files[args.operation]
            download(args.tag, directory, (installer, package), assets)
            # Native verifiers need only the files whose digests we checked.
            os.environ.pop('GH_TOKEN', None)
            verifier = verify_mac if args.operation == 'mac' else verify_windows
            verifier(directory, directory / installer, directory / package, args.tag[1:])
        return

    with tempfile.TemporaryDirectory(prefix='intercom-release-') as temp:
        directory = Path(temp)
        download(args.tag, directory, ('SHA256SUMS.txt', *(names[2] for names in files.values())), assets)
        validate_feeds(directory, version, files, assets)
    if args.operation == 'prepare':
        if output := os.environ.get('GITHUB_OUTPUT'):
            with Path(output).open('a') as stream:
                stream.write(f'snapshot={snapshot}\n')
        print(f'Validated both update feeds and release checksums for {args.tag}.')
        return

    catalog = Path('downloads.json')
    current = json.loads(catalog.read_text())
    require(version_parts(current['version']) <= version_parts(args.tag[1:]),
            f'The catalog already points to a newer release ({current["version"]}).')
    if release['draft']:
        gh('api', '--method', 'PATCH', f'repos/{REPO}/releases/{release["id"]}', '-F', 'draft=false')
    public = json.loads(gh('api', f'repos/{REPO}/releases/tags/{args.tag}'))
    require(not public['draft'] and public['published_at'] and public['id'] == release['id'],
            f'{args.tag} is not published.')
    _, _, published_snapshot = candidate(args.tag, files)
    require(published_snapshot == snapshot, 'Public assets changed while publishing.')
    values = {'version': args.tag[1:]}
    for platform, (installer, _, _) in files.items():
        values[platform] = {key: assets[installer][key] for key in ('size', 'sha256')}
    catalog.write_text(json.dumps(values, indent=2) + '\n')


if __name__ == '__main__':
    main()
