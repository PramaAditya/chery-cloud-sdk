#!/usr/bin/env python3
"""Prepare and verify a Central Portal bundle. Never uploads or reads account tokens."""
import argparse
import hashlib
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
import xml.etree.ElementTree as ET
import zipfile

ROOT = Path(__file__).resolve().parents[1]
NS = {'m': 'http://maven.apache.org/POM/4.0.0'}


def inspect_pom(path):
    root = ET.parse(path).getroot()
    required = ['groupId', 'artifactId', 'version', 'name', 'description', 'url',
                'licenses/license/name', 'licenses/license/url', 'developers/developer/id',
                'developers/developer/name', 'scm/connection', 'scm/developerConnection', 'scm/url']
    result = {}
    for key in required:
        value = root.find('/'.join('m:' + part for part in key.split('/')), NS)
        if value is None or not value.text or not value.text.strip():
            raise ValueError('POM metadata missing: ' + key)
        result[key] = value.text.strip()
    for key in ('groupId', 'artifactId', 'version'):
        if not re.fullmatch(r'[A-Za-z0-9_.-]+', result[key]) or '..' in result[key]:
            raise ValueError('Invalid Maven coordinate')
    if result['version'].endswith('-SNAPSHOT'):
        raise ValueError('Central release bundle cannot use a snapshot version')
    if result['groupId'] != 'io.github.q10283245' or result['artifactId'] != 'chery-vehicle-sdk-java':
        raise ValueError('Unexpected Maven coordinate')
    return result


def prepare(output, *, signing_key=None, gpg_home=None, passphrase=None, unsigned=False):
    pom = ROOT / 'java/build/publications/mavenJava/pom-default.xml'
    metadata = inspect_pom(pom)
    group, artifact, version = (metadata[k] for k in ('groupId', 'artifactId', 'version'))
    if version != (ROOT / 'java/VERSION').read_text().strip():
        raise ValueError('Build the publication for the current Java version first')
    if not unsigned and (not signing_key or not re.fullmatch(r'[A-Fa-f0-9]{40,64}', signing_key)):
        raise ValueError('Supply a full public signing-key fingerprint, or use --unsigned for local checks')
    gpg = shutil.which('gpg')
    if not unsigned and not gpg:
        raise ValueError('Install GnuPG before signing the Central bundle')
    name = artifact + '-' + version
    inputs = {name + '.pom': pom}
    for classifier in ('', '-sources', '-javadoc'):
        path = ROOT / 'java/build/libs' / (name + classifier + '.jar')
        if not path.is_file():
            raise ValueError('Build the Java distribution first: ' + path.name)
        with zipfile.ZipFile(path) as jar:
            if jar.testzip() is not None or not jar.namelist():
                raise ValueError('Invalid JAR: ' + path.name)
        inputs[path.name] = path
    with tempfile.TemporaryDirectory(prefix='chery-central-') as directory:
        staging = Path(directory)
        repository = Path(*group.split('.')) / artifact / version
        target = staging / repository
        target.mkdir(parents=True)
        for filename, path in inputs.items():
            destination = target / filename
            shutil.copyfile(path, destination)
            data = destination.read_bytes()
            for algorithm in ('md5', 'sha1', 'sha256', 'sha512'):
                destination.with_name(filename + '.' + algorithm).write_text(hashlib.new(algorithm, data).hexdigest())
            if not unsigned:
                command = [gpg]
                if gpg_home:
                    command += ['--homedir', str(Path(gpg_home).expanduser())]
                command += ['--batch', '--yes', '--no-tty', '--armor', '--local-user', signing_key + '!']
                if passphrase is not None:
                    command += ['--pinentry-mode', 'loopback', '--passphrase-fd', '0']
                signature = destination.with_name(filename + '.asc')
                command += ['--output', str(signature), '--detach-sign', str(destination)]
                result = subprocess.run(command, input=(passphrase + '\n').encode() if passphrase is not None else None,
                                        stdout=subprocess.PIPE, stderr=subprocess.PIPE)
                if result.returncode:
                    raise ValueError('GPG signing failed; check the local key, agent and passphrase')
                verify = [gpg] + (['--homedir', str(Path(gpg_home).expanduser())] if gpg_home else [])
                result = subprocess.run(verify + ['--batch', '--verify', str(signature), str(destination)],
                                        stdout=subprocess.PIPE, stderr=subprocess.PIPE)
                if result.returncode:
                    raise ValueError('GPG signature verification failed')
        output = Path(output).expanduser().resolve()
        output.parent.mkdir(parents=True, exist_ok=True)
        if output.exists():
            raise ValueError('Output already exists; choose a fresh output filename')
        with zipfile.ZipFile(output, 'w', zipfile.ZIP_DEFLATED) as bundle:
            for path in sorted(target.iterdir()):
                bundle.write(path, str(repository / path.name))
        with zipfile.ZipFile(output) as bundle:
            expected = len(inputs) * (5 if unsigned else 6)
            if len(bundle.namelist()) != expected or bundle.testzip() is not None:
                raise ValueError('Central bundle verification failed')
            for filename in inputs:
                entry = str(repository / filename)
                data = bundle.read(entry)
                for algorithm in ('md5', 'sha1', 'sha256', 'sha512'):
                    if bundle.read(entry + '.' + algorithm).decode() != hashlib.new(algorithm, data).hexdigest():
                        raise ValueError('Central bundle checksum verification failed')
                if not unsigned and not bundle.read(entry + '.asc').startswith(b'-----BEGIN PGP SIGNATURE-----'):
                    raise ValueError('Central bundle signature missing')
    return group + ':' + artifact + ':' + version, output


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', required=True)
    parser.add_argument('--signing-key', help='Full public signing-key fingerprint')
    parser.add_argument('--gpg-home', help='Optional local GnuPG directory, never packaged')
    parser.add_argument('--passphrase-env', help='Name of a local environment variable, not the passphrase')
    parser.add_argument('--unsigned', action='store_true', help='Local metadata/checksum check only; not uploadable')
    args = parser.parse_args()
    phrase = os.environ.get(args.passphrase_env) if args.passphrase_env else None
    if args.passphrase_env and phrase is None:
        parser.error('The signing passphrase environment variable is not available')
    try:
        coordinate, path = prepare(args.output, signing_key=args.signing_key, gpg_home=args.gpg_home,
                                   passphrase=phrase, unsigned=args.unsigned)
    except (OSError, ValueError, ET.ParseError, zipfile.BadZipFile) as error:
        parser.exit(1, str(error) + '\n')
    print(('UNSIGNED CHECK ONLY: ' if args.unsigned else 'SIGNED BUNDLE VERIFIED: ') + coordinate)
    print(path)


if __name__ == '__main__':
    main()
