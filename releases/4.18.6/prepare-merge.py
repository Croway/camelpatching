import os
import subprocess
import sys
import tempfile
from pathlib import Path

workspace = Path(sys.argv[1])
repo = sys.argv[2]
checkout = workspace / repo
prior_tag = repo + '-4.18.5'
prior_branch = 'origin/' + prior_tag + '-branch'

def git(*args, data=None, env=None, optional=False):
    process = subprocess.run(['git', *args], cwd=checkout, input=data, env=env, stdout=subprocess.PIPE, check=False)
    if not optional:
        process.check_returncode()
    return process.stdout

def normalize(ref, production):
    old = b'4.18.5-SNAPSHOT'
    new = b'4.18.6-SNAPSHOT'
    listing = git('ls-tree', '-rz', ref)
    entries = {}
    for line in listing.split(b'\0'):
        if line:
            header, name = line.split(b'\t', 1)
            mode, kind, oid = header.split()
            if kind == b'blob' and mode.startswith(b'100'):
                entries[name] = mode, oid
    matches = git('grep', '-z', '-IlF', '4.18.5', ref, '--', '.', ':(exclude)maintenance', optional=True)
    filenames = [line.split(b':', 1)[1] for line in matches.split(b'\0') if line and line.split(b':', 1)[1] in entries]
    with tempfile.TemporaryDirectory(dir=workspace) as tmp:
        scratch = Path(tmp)
        env = dict(os.environ, GIT_INDEX_FILE=str(scratch / 'index'))
        git('read-tree', ref, env=env)
        files = []
        blobs = git('cat-file', '--batch', data=b''.join(entries[n][1] + b'\n' for n in filenames))
        offset = 0
        for name in filenames:
            boundary = blobs.index(b'\n', offset)
            size = int(blobs[offset:boundary].split()[2])
            content = blobs[boundary+1:boundary+1+size]
            offset = boundary+2+size
            changed = content.replace(old, new)
            if repo == 'camel-spring-boot' and name == b'pom.xml':
                # Keep the baseline's Camel dependency at the corresponding upstream release.
                changed = changed.replace(b'<camel-version>4.18.5</camel-version>', b'<camel-version>4.18.6</camel-version>')
            if production:
                for prop in (b'camel-community-version', b'camel-spring-boot-community.version'):
                    changed = changed.replace(b'<' + prop + b'>4.18.5</', b'<' + prop + b'>4.18.6</')
                if name == b'pom.xml' and repo == 'camel-spring-boot':
                    changed = changed.replace(b'<tag>camel-spring-boot-4.18.5-branch</tag>', b'<tag>camel-spring-boot-4.18.6-branch</tag>')
            if changed != content:
                target = scratch / str(len(files))
                target.write_bytes(changed)
                files.append((name, target))
        oids = git('hash-object', '-w', '--stdin-paths', data=b''.join(os.fsencode(p) + b'\n' for _,p in files)).splitlines()
        git('update-index', '-z', '--index-info', data=b''.join(entries[n][0] + b' ' + oid + b'\t' + n + b'\0' for (n,_),oid in zip(files,oids,strict=True)), env=env)
        return git('write-tree', env=env).decode().strip()

snapshot_base = git('rev-list', '--reverse', '--first-parent', prior_tag + '..' + prior_branch).splitlines()[0].decode()
assert b'Change versions to 4.18.5-SNAPSHOT' in git('log', '-1', '--format=%s', snapshot_base)
base = normalize(snapshot_base, False)
prod = normalize(prior_branch, True)
result = subprocess.run(['git','merge-tree','--write-tree','--name-only','--merge-base='+base,'HEAD',prod], cwd=checkout, stdout=subprocess.PIPE, check=False)
if result.returncode not in (0, 1):
    result.check_returncode()
(workspace/'logs'/f'{repo}-merge-preflight.log').write_bytes(result.stdout)
summary = result.stdout.split(b'\n\n',1)[0].splitlines()
print(repo, 'merged tree', summary[0].decode(), 'conflicts', len(summary)-1)
for name in summary[1:]:
    print(name.decode())
