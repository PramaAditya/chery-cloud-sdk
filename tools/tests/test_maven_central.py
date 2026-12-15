import hashlib
import importlib.util
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import zipfile

spec = importlib.util.spec_from_file_location('prepare_central', Path(__file__).resolve().parents[1] / 'prepare_maven_central.py')
central = importlib.util.module_from_spec(spec)
spec.loader.exec_module(central)

POM = '''<project xmlns="http://maven.apache.org/POM/4.0.0">
<modelVersion>4.0.0</modelVersion><groupId>io.github.q10283245</groupId>
<artifactId>chery-vehicle-sdk-java</artifactId><version>0.17.3</version>
<name>Synthetic SDK</name><description>Synthetic publication</description>
<url>https://github.com/q10283245/chery-cloud-sdk</url>
<licenses><license><name>MIT</name><url>https://opensource.org/licenses/MIT</url></license></licenses>
<developers><developer><id>q10283245</id><name>q10283245</name></developer></developers>
<scm><connection>scm:git:https://github.com/q10283245/chery-cloud-sdk.git</connection>
<developerConnection>scm:git:ssh://git@github.com/q10283245/chery-cloud-sdk.git</developerConnection>
<url>https://github.com/q10283245/chery-cloud-sdk</url></scm></project>'''


class CentralBundleTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory(); self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        self.pom = self.root / 'java/build/publications/mavenJava/pom-default.xml'
        self.pom.parent.mkdir(parents=True)
        self.pom.write_text(POM)
        (self.root / 'java/VERSION').write_text('0.17.3\n')
        libs = self.root / 'java/build/libs'; libs.mkdir()
        for classifier in ('', '-sources', '-javadoc'):
            with zipfile.ZipFile(libs / ('chery-vehicle-sdk-java-0.17.3' + classifier + '.jar'), 'w') as jar:
                jar.writestr('README.md', 'synthetic artifact')
        swap = patch.object(central, 'ROOT', self.root); swap.start(); self.addCleanup(swap.stop)

    def test_layout_and_checksums_have_only_release_artifacts(self):
        coordinate, path = central.prepare(self.root / 'check.zip', unsigned=True)
        self.assertEqual(coordinate, 'io.github.q10283245:chery-vehicle-sdk-java:0.17.3')
        with zipfile.ZipFile(path) as bundle:
            self.assertEqual(len(bundle.namelist()), 20)
            self.assertTrue(all(n.startswith('io/github/q10283245/chery-vehicle-sdk-java/0.17.3/') for n in bundle.namelist()))
            for name in bundle.namelist():
                if name.endswith(('.jar', '.pom')):
                    for algorithm in ('md5', 'sha1', 'sha256', 'sha512'):
                        self.assertEqual(bundle.read(name+'.'+algorithm).decode(), hashlib.new(algorithm,bundle.read(name)).hexdigest())
            self.assertFalse(any('standalone' in n or n.endswith('.asc') for n in bundle.namelist()))

    def test_missing_developer_metadata_is_rejected(self):
        self.pom.write_text(POM.replace('<id>q10283245</id>', ''))
        with self.assertRaisesRegex(ValueError, 'metadata missing'):
            central.prepare(self.root / 'invalid.zip', unsigned=True)
        self.assertFalse((self.root / 'invalid.zip').exists())

    def test_unsigned_is_explicit_and_output_is_not_overwritten(self):
        with self.assertRaisesRegex(ValueError, 'signing-key fingerprint'):
            central.prepare(self.root / 'invalid.zip')
        output = self.root / 'existing.zip'; output.write_bytes(b'keep')
        with self.assertRaisesRegex(ValueError, 'already exists'):
            central.prepare(output, unsigned=True)
        self.assertEqual(output.read_bytes(), b'keep')

    def test_wrong_namespace_and_snapshot_are_rejected(self):
        for value in (POM.replace('io.github.q10283245', 'com.example'), POM.replace('0.17.3', '0.17.3-SNAPSHOT')):
            with self.subTest(value=value[:30]):
                self.pom.write_text(value)
                with self.assertRaises(ValueError): central.inspect_pom(self.pom)


if __name__ == '__main__': unittest.main()
