import argparse
import json
import re
import xml.etree.ElementTree as ET
from pathlib import Path
from zipfile import ZipFile

parser = argparse.ArgumentParser(description="Verify the locally built Camel 4.18.6 packages.")
parser.add_argument("worktree_root", type=Path, help="Directory containing the release worktrees")
root = parser.parse_args().worktree_root.resolve()
csb = root/'camel-spring-boot'
kamelets = root/'camel-kamelets'
ver = '4.18.6'
snapshot = ver + '-SNAPSHOT'
required_file = csb/'product/src/main/resources/required-productized-camel-artifacts.txt'
supported = {line.strip().split(':')[-1] for line in required_file.read_text().splitlines()
             if line.strip() and not line.lstrip().startswith('#')}

def verify_catalog(resources):
    counts = {'product': 0, 'community': 0}
    aliases = set()
    errors = []
    for path, contents in resources:
        for value in json.loads(contents).values():
            if not isinstance(value, dict) or value.get('groupId') != 'org.apache.camel.springboot':
                continue
            artifact = value.get('artifactId', '')
            if not artifact.endswith('-starter') or 'version' not in value:
                continue
            product = artifact in supported
            counts['product' if product else 'community'] += 1
            expected = snapshot if product else ver
            if value['version'] != expected:
                errors.append((str(path), value['version'], expected))
            if Path(path).stem in ('github2', 'keycloak', 'etcd3', 'solr'):
                aliases.add(Path(path).stem)
    assert not errors, (len(errors), errors[:5])
    assert all(counts.values()), counts
    assert aliases == {'github2', 'keycloak', 'etcd3', 'solr'}, aliases
    return counts

def path_to_jar(folder, artifact):
    return folder/'target'/f'{artifact}-{snapshot}.jar'

catalog = csb/'catalog/camel-catalog-provider-springboot'
catalog_src = catalog/'src/main/resources/org/apache/camel/springboot/catalog'
source_counts = verify_catalog((p, p.read_bytes()) for p in catalog_src.rglob('*.json'))
with ZipFile(path_to_jar(catalog, 'camel-catalog-provider-springboot')) as packaged:
    package_counts = verify_catalog((n, packaged.read(n)) for n in packaged.namelist()
                                    if '/springboot/catalog/' in n and n.endswith('.json'))
assert source_counts == package_counts, (source_counts, package_counts)
print('CSB catalog source/package:', source_counts)

archetype = csb/'archetypes/camel-archetype-spring-boot'
with ZipFile(path_to_jar(archetype, 'camel-archetype-spring-boot')) as packaged:
    assert 'archetype-resources/README.adoc' in packaged.namelist()
jaas = csb/'components-starter/camel-cxf-soap-starter/target/test-classes/simple-jaas.conf'
assert jaas.is_file()
print('CSB archetype README and CXF SOAP test resource verified')

with ZipFile(path_to_jar(kamelets/'library/camel-kamelets', 'camel-kamelets')) as packaged:
    entries = [n for n in packaged.namelist() if n.endswith('.kamelet.yaml')]
    source_names = {p.name for p in (kamelets/'kamelets').glob('*.kamelet.yaml')}
    assert len(entries) == len(source_names) == 121
    assert {Path(n).name for n in entries} == source_names
    for name in entries:
        document = packaged.read(name)
        assert b'provider: "Red Hat"' in document, name
        assert f'catalog.version: "{snapshot}"'.encode() in document, name
print('Kamelets package: 121 expected templates, provider and version verified')

bom = csb/'tooling/redhat-camel-spring-boot-bom-generator/target/redhat-camel-spring-boot-bom/pom.xml'
missing = sorted(set(re.findall(r'\$\{[^}]+\}', bom.read_text())))
assert not missing, missing
ns = {'m': 'http://maven.apache.org/POM/4.0.0'}
def coordinates(xml):
    return {(el.findtext('m:groupId', namespaces=ns),
             el.findtext('m:artifactId', namespaces=ns),
             el.findtext('m:version', namespaces=ns))
            for el in xml.findall('m:dependencyManagement/m:dependencies/m:dependency', ns)}

platform_deps = coordinates(ET.parse(bom))
assert ('org.apache.camel.springboot', 'camel-spring-boot-bom', snapshot) in platform_deps
assert ('io.vertx', 'vertx-core', '4.5.35') in platform_deps
assert ('com.github.luben', 'zstd-jni', '1.5.7-16') in platform_deps
starter_bom = csb/'tooling/camel-spring-boot-bom/pom.xml'
starter_deps = coordinates(ET.parse(starter_bom))
local_repo = Path.home()/'.m2/repository'
for artifact in ('camel-sap-starter', 'camel-cics-starter'):
    assert ('org.fusesource', artifact, '${project.version}') in starter_deps
    assert (local_repo/'org/fusesource'/artifact/snapshot/f'{artifact}-{snapshot}.jar').is_file()
print('Red Hat BOM: resolved properties, Vert.x/zstd pins, and SAP/CICS starters via the imported starter BOM')
