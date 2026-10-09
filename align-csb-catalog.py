#!/usr/bin/env python3
"""Align CSB catalog coordinates, including descriptors whose starters are excluded."""
import argparse
import json
import re
from pathlib import Path

def align(root, version):
    required = root / 'product/src/main/resources/required-productized-camel-artifacts.txt'
    supported = {line.strip().split(':')[-1] for line in required.read_text().splitlines()
                 if line.strip() and not line.lstrip().startswith('#')}
    catalog = root / 'catalog/camel-catalog-provider-springboot/src/main/resources/org/apache/camel/springboot/catalog'
    changed = []
    for path in sorted(catalog.rglob('*.json')):
        text = path.read_text()
        data = json.loads(text)
        for metadata in data.values():
            if not isinstance(metadata, dict) or metadata.get('groupId') != 'org.apache.camel.springboot':
                continue
            artifact = metadata.get('artifactId')
            if not artifact or not artifact.endswith('-starter') or 'version' not in metadata:
                continue
            target = version + '-SNAPSHOT' if artifact in supported else version
            if metadata['version'] != target:
                text, count = re.subn(r'("version"\s*:\s*")[^"]+(")',
                                      lambda m: m[1] + target + m[2], text, count=1)
                if count != 1:
                    raise ValueError(f'Could not align catalog version: {path}')
                path.write_text(text)
                changed.append(str(path.relative_to(root)))
    return changed

if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('root', type=Path)
    parser.add_argument('version')
    args = parser.parse_args()
    changes = align(args.root, args.version)
    print(f'Aligned {len(changes)} catalog descriptors')
