#!/usr/bin/env python3
"""Prepare the 4.18.5 Kamelets z-stream without restoring unsupported Kamelets."""
import argparse
import os
from pathlib import Path
import re
import subprocess

VERSION = "4.18.5"
PREVIOUS_BRANCH = "camel-kamelets-4.18.4-branch"
PATCH_ROOT = Path(__file__).resolve().parent / "kameletpatches"


def run(command, cwd=None, **kwargs):
    print("Running:", " ".join(map(str, command)), flush=True)
    return subprocess.run(command, cwd=cwd, check=True, **kwargs)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("endpoint", nargs="?", default="")
    parser.add_argument("--debug", action="store_true")
    parser.add_argument("--use-reject", action="store_true")
    args = parser.parse_args()
    if args.use_reject:
        parser.error("Partial patch application is disabled")
    destination = Path.cwd() / f"camel-kamelets-{VERSION}-branch"
    if destination.exists():
        parser.error(f"Refusing to remove existing checkout: {destination}")
    # There is no v4.18.5 Kamelets tag. Keep the audited preceding product set.
    source_ref = os.environ.get("KAMELET_UPSTREAM_REF", PREVIOUS_BRANCH)
    run(["git", "clone", "--branch", source_ref,
         "git@github.com:jboss-fuse/camel-kamelets.git", str(destination)])
    run(["git", "switch", "--detach"], cwd=destination)
    for pom in destination.rglob("pom.xml"):
        text = pom.read_text().replace("4.18.4-SNAPSHOT", f"{VERSION}-SNAPSHOT")
        text = re.sub(r"(<version>\s*)4\.18\.4(\s*</version>)",
                      rf"\g<1>{VERSION}-SNAPSHOT\2", text)
        text = text.replace("<camel.version>4.18.4</camel.version>",
                            f"<camel.version>{VERSION}-SNAPSHOT</camel.version>")
        text = text.replace("<tag>v4.18.4</tag>", "<tag>HEAD</tag>")
        pom.write_text(text)
    run(["git", "add", "-u"], cwd=destination)
    run(["git", "commit", "-m", f"Align Kamelets with Camel {VERSION}"], cwd=destination)
    if args.endpoint == "endbeforepre":
        return
    for patch in sorted(PATCH_ROOT.glob("post-*.patch")):
        if args.debug:
            input(f"Apply {patch.name}? Press Enter to continue: ")
        run(["git", "apply", "--check", str(patch)], cwd=destination)
        with patch.open("rb") as data:
            run(["git", "am", "--keep-cr", "--signoff"], cwd=destination, stdin=data)
    definitions = list((destination / "kamelets").glob("*.kamelet.yaml"))
    for definition in definitions:
        definition.write_text(definition.read_text().replace(
            'camel.apache.org/provider: "Apache Software Foundation"',
            'camel.apache.org/provider: "Red Hat"'))
    if not definitions or not all('camel.apache.org/provider: "Red Hat"' in p.read_text()
                                 for p in definitions):
        raise SystemExit("Provider metadata validation failed")
    print(f"Verified {len(definitions)} retained Red Hat Kamelets", flush=True)
    run(["git", "add", "kamelets"], cwd=destination)
    run(["git", "commit", "-m", "Set Red Hat provider metadata"], cwd=destination)
    if args.endpoint in ("endbeforepost", "endafterpost"):
        return
    env = os.environ.copy()
    truststore = env.get("PNC_TRUSTSTORE", str(Path.home() / ".pnc-bacon/truststore.jks"))
    env["MAVEN_OPTS"] = env.get("MAVEN_OPTS", "") + (
        f" -Djavax.net.ssl.trustStore={truststore} -Djavax.net.ssl.trustStorePassword=changeit")
    command = ["mvn", "-B", "-ntp", "-Ddevelocity.cache.local.enabled=false", "-Ddevelocity.cache.remote.enabled=false"]
    if env.get("MAVEN_SETTINGS"):
        command += ["-s", env["MAVEN_SETTINGS"]]
    run(command + ["clean", "install"], cwd=destination, env=env)
    run(["git", "add", "-u"], cwd=destination)
    if subprocess.run(["git", "diff", "--quiet", "HEAD"], cwd=destination).returncode:
        run(["git", "commit", "-m", f"Refresh Kamelets metadata for {VERSION}"], cwd=destination)
    run(["git", "switch", "-c", f"camel-kamelets-{VERSION}-branch"], cwd=destination)


if __name__ == "__main__":
    main()
