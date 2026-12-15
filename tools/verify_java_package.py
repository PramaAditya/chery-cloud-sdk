#!/usr/bin/env python3
"""Verify the built Java library using an isolated standalone-JAR consumer."""
from pathlib import Path
import json
import os
import shutil
import subprocess
import zipfile

ROOT = Path(__file__).resolve().parents[1]
version = (ROOT / 'java/VERSION').read_text().strip()
jar = ROOT / 'java/build/libs' / ('chery-vehicle-sdk-java-' + version + '-standalone.jar')
archive = ROOT / 'java/build/distributions' / ('chery-vehicle-sdk-java-' + version + '.zip')
if not jar.exists() or not archive.exists():
    raise SystemExit('Build the Java distribution first')
with zipfile.ZipFile(jar) as package:
    names = package.namelist()
    if any(name.startswith(('android/', 'androidx/')) for name in names):
        raise SystemExit('Unexpected Android dependency in JVM library')
    classes = [name for name in names if name.startswith('io/github/cheryvehiclesdk/') and name.endswith('.class')]
    if not classes or any(int.from_bytes(package.read(name)[6:8], 'big') > 61 for name in classes):
        raise SystemExit('Library bytecode exceeds the Java 17 target')
    inventory = json.loads(package.read('META-INF/chery-sdk/source-inventory.json'))
    if len(inventory) != 21:
        raise SystemExit('Review the shared JVM source inventory')
    for name in ('LICENSE', 'THIRD_PARTY_NOTICES.md', 'licenses/APACHE-2.0.txt', 'licenses/JSON-JAVA.txt'):
        package.getinfo('META-INF/chery-sdk/' + name)
with zipfile.ZipFile(archive) as distribution:
    distribution.getinfo('README.md')
    distribution.getinfo('examples/OfflineSmokeTest.java')
java = str(Path(os.environ['JAVA_HOME']) / 'bin/java') if os.environ.get('JAVA_HOME') else shutil.which('java')
if not java:
    raise SystemExit('Set JAVA_HOME to a JDK 17+ installation')
subprocess.run([java, '--source', '17', '-cp', str(jar), str(ROOT / 'java/examples/OfflineSmokeTest.java')], check=True)
print('PASS: Java distribution, bundled dependencies, license files and class-file target')
