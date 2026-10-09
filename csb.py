#!/usr/bin/env python3

import os
import sys
import subprocess
import time
import argparse
from pathlib import Path
from rich.console import Console
from rich.panel import Panel
from rich.progress import Progress, SpinnerColumn, TextColumn
from rich import print as rprint

console = Console()

# Track failed patches
failed_patches = []
partial_patches = []

def print_header(text):
    """Print a styled header"""
    console.print(Panel(f"[bold cyan]{text}[/bold cyan]", expand=False))

def print_step(step_num, total_steps, description):
    """Print a step indicator"""
    console.print(f"\n[bold green]Step {step_num}/{total_steps}:[/bold green] {description}")

def print_success(text):
    """Print a success message"""
    console.print(f"[bold green]✓[/bold green] {text}")

def print_info(text):
    """Print an info message"""
    console.print(f"[bold blue]ℹ[/bold blue] {text}")

def print_warning(text):
    """Print a warning message"""
    console.print(f"[bold yellow]⚠[/bold yellow] {text}")

def print_error(text):
    """Print an error message"""
    console.print(f"[bold red]✗[/bold red] {text}")

def run_command(cmd, description=None, env=None):
    """Run a command with optional description"""
    if cmd[0] == "mvn":
        cmd = cmd[:1] + ["-Ddevelocity.cache.local.enabled=false", "-Ddevelocity.cache.remote.enabled=false"] + cmd[1:]
    if cmd[0] == "mvn" and os.environ.get("MAVEN_SETTINGS"):
        cmd = cmd[:1] + ["-s", os.environ["MAVEN_SETTINGS"]] + cmd[1:]
    if description:
        console.print(f"  [dim]→ {description}[/dim]")
    if cmd[:2] == ["git", "commit"]:
        if subprocess.run(["git", "diff", "--quiet", "HEAD"]).returncode == 0:
            print_info("No tracked changes to commit")
            return subprocess.CompletedProcess(cmd, 0)
    result = subprocess.run(cmd, env=env if env else os.environ, check=True)
    if result.returncode == 0 and description:
        console.print(f"  [green]✓[/green] Done")
    return result

def apply_patch(patch_file, debug=False, use_reject_mode=False):
    """Apply a complete patch or stop with the failing tree preserved."""
    if use_reject_mode:
        raise SystemExit("Reject mode is disabled: partial patches must not be committed")
    if debug:
        input(f"Apply {patch_file.name}? Press Enter to continue: ")
    run_command(["git", "apply", "--check", str(patch_file)], "Checking patch")
    with patch_file.open("rb") as patch_input:
        subprocess.run(["git", "am", "--keep-cr", "--signoff"],
                       stdin=patch_input, check=True)
    print_success(f"Applied {patch_file.name}")

# Set JAVA_HOME
if not os.environ.get("JAVA_HOME"):
    raise SystemExit("Set JAVA_HOME to the installed JDK 21 before running this script")

# Parse command-line arguments
parser = argparse.ArgumentParser(description='Camel Spring Boot patching automation script')
parser.add_argument('endpoint', nargs='?', default='',
                    help='Endpoint to stop at (endbeforepre, endbeforepost)')
parser.add_argument('--debug', action='store_true',
                    help='Apply patches one by one with user prompts')
parser.add_argument('--use-reject', action='store_true',
                    help='Use git apply --reject instead of 3-way merge for conflicts (creates .rej files)')
args = parser.parse_args()

endpoint = args.endpoint
debug_mode = args.debug
use_reject = args.use_reject

# Configuration
vers = "4.18.5"
dir_name = f"camel-spring-boot-{vers}-branch"
patchdir = "csbpatches"

upstreambranch = f"camel-spring-boot-{vers}"
currentprodbranch = "camel-spring-boot-4.18.4-branch"
prodlocation = "csbprodlocation"

# Print welcome banner
print_header("Camel Spring Boot Patching Script")
console.print(f"[bold]Version:[/bold] {vers}")
console.print(f"[bold]Endpoint:[/bold] {endpoint if endpoint else 'Full build'}")
console.print(f"[bold]Debug mode:[/bold] {'Enabled' if debug_mode else 'Disabled'}")
console.print(f"[bold]Conflict handling:[/bold] {'Reject mode (.rej files)' if use_reject else 'Stop on conflicts'}\n")

# Clean up directories
print_step(1, 9, "Cleaning up directories")
if Path(dir_name).exists():
    raise SystemExit(f"Refusing to remove existing checkout: {dir_name}")
if Path(prodlocation).exists():
    raise SystemExit(f"Refusing to remove existing checkout: {prodlocation}")

# Clone
print_step(2, 9, "Cloning repositories")
run_command(["git", "clone", "git@github.com:jboss-fuse/camel-spring-boot.git", dir_name],
            f"Cloning jboss-fuse/camel-spring-boot into {dir_name}")
run_command(["git", "clone", "-b", currentprodbranch, "git@github.com:jboss-fuse/camel-spring-boot.git", prodlocation],
            f"Cloning {currentprodbranch} into {prodlocation}")

# system("cp -r ~/prod/camel-spring-boot $prodlocation");

print_step(3, 9, "Setting up git remotes and fetching")
os.chdir(dir_name)
run_command(["git", "remote", "add", "upstream", "git@github.com:apache/camel-spring-boot.git"],
            "Adding upstream remote")
run_command(["git", "fetch", "upstream"], "Fetching upstream")
run_command(["git", "fetch", "upstream", "--tags"], "Fetching upstream tags")

time.sleep(10)

run_command(["git", "checkout", "--detach", upstreambranch],
            "Preparing detached release checkout")

time.sleep(3)

# Change the version
print_step(4, 9, "Updating Maven version")
run_command([
    "mvn",
    f"-DnewVersion={vers}-SNAPSHOT",
    "-DgenerateBackupPoms=false",
    "versions:set"
], f"Setting version to {vers}-SNAPSHOT", env=os.environ)

run_command(["git", "commit", "-a", "-m", f"Change versions to {vers}-SNAPSHOT"],
            "Committing version changes")

# Apply the audited exact release infrastructure instead of stale rewrite defaults.
if "endbeforepre" in endpoint:
    sys.exit(0)
for patch_file in sorted(Path(f"../{patchdir}").glob("pre-*.patch")):
    apply_patch(patch_file, debug=debug_mode, use_reject_mode=use_reject)

# Copy product directories
print_step(5, 9, "Copying product directories")
console.print("\n  [dim]→ Copying product directory[/dim]")
subprocess.run(["cp", "-r", f"../{prodlocation}/product", "."], check=True)
subprocess.run(["git", "add", "product"], check=True)
print_success("Product directory copied")

time.sleep(3)

console.print("  [dim]→ Copying sap directory[/dim]")
subprocess.run(["cp", "-r", f"../{prodlocation}/sap", "."], check=True)
subprocess.run(["git", "add", "sap"], check=True)
print_success("SAP directory copied")

console.print("  [dim]→ Copying cics directory[/dim]")
subprocess.run(["cp", "-r", f"../{prodlocation}/cics", "."], check=True)
subprocess.run(["git", "add", "cics"], check=True)
print_success("CICS directory copied")

# Restore downstream tooling before its modules enter the reactor.
for module in ["redhat-camel-spring-boot-bom-generator", "redhat-patch-maven-plugin"]:
    run_command(["cp", "-r", f"../{prodlocation}/tooling/{module}", "./tooling"])
# Align copied starters and tooling; never copy the previous tooling aggregator.
for directory in ["sap", "cics", "tooling/redhat-camel-spring-boot-bom-generator", "tooling/redhat-patch-maven-plugin"]:
    for pom in Path(directory).rglob("pom.xml"):
        pom.write_text(pom.read_text().replace("4.18.4", vers))
run_command(["git", "add", "sap", "cics", "tooling"])

# Run prod-maven-plugin
print_step(6, 9, "Running prod-maven-plugin")
run_command([
    "mvn",
    "org.l2x6.cq:cq-camel-spring-boot-prod-maven-plugin:camel-spring-boot-prod-excludes",
    "-N"
], "Executing camel-spring-boot-prod-excludes", env=os.environ)

time.sleep(3)

run_command(["git", "add", ".mvn/excludes.txt"], "Adding excludes.txt")
run_command(["git", "commit", "-a", "-m", "Run prod-maven-plugin for the first time"],
            "Committing plugin results")

# Apply post-prod-maven-plugin patches, with check
print_step(7, 9, "Applying post-prod-maven-plugin patches")
patch_files = sorted(Path(f"../{patchdir}").glob("post-*.patch"))
if patch_files:
    for patch_file in patch_files:
        apply_patch(patch_file, debug=debug_mode, use_reject_mode=use_reject)
else:
    console.print("  [yellow]No post-patches found[/yellow]")

time.sleep(3)

if "endafterpost" in endpoint:
    print_success("Stopping after post-patches (endafterpost)")
    sys.exit(0)


run_command([sys.executable, "../align-csb-catalog.py", ".", vers], "Align catalog community and product versions")

print_info("Building with Maven (this may take a while...)")
run_command([
    "mvn",
    "-DskipTests",
    "clean",
    "install"
], "Running mvn clean install", env=os.environ)

time.sleep(3)

run_command(["git", "commit", "-a", "-m", "Compile with results of prod-maven-plugin"],
            "Committing compilation results")

if "endbeforepost" in endpoint:
    print_success("Stopping before post-patches (endbeforepost)")
    sys.exit(0)

# Build for final time - there should be no changes
print_step(9, 9, "Final build")
print_info("Running final Maven build (this may take a while...)")
run_command([
    "mvn",
    "-DskipTests",
    "clean",
    "install"
], "Running mvn clean install", env=os.environ)

run_command(["git", "commit", "-a", "-m", "Build and refresh tooling"],
            "Committing final build results")

# The reactor installs these POMs before the generator later rewrites them.
run_command([
    "mvn", "-DskipTests", "-pl",
    "tooling/camel-spring-boot-bom,tooling/camel-spring-boot-dependencies,tooling/redhat-camel-spring-boot-bom-generator",
    "-am", "install"
], "Install final generated BOMs before dependent projects", env=os.environ)

console.print("\n")

# Print summary
if failed_patches or partial_patches:
    print_header("⚠ Camel Spring Boot Patching Complete with Issues")
    console.print(f"[bold yellow]Built Camel Spring Boot {vers} but some patches need attention[/bold yellow]\n")

    if partial_patches:
        console.print("[bold yellow]Partially Applied Patches:[/bold yellow]")
        console.print("[dim]These patches were applied but had conflicts. Check .rej files for rejected hunks.[/dim]")
        for patch_info in partial_patches:
            console.print(f"  [yellow]•[/yellow] {patch_info}")
        console.print()

    if failed_patches:
        console.print("[bold red]Failed Patches:[/bold red]")
        console.print("[dim]These patches could not be applied at all.[/dim]")
        for patch_name, reason in failed_patches:
            console.print(f"  [red]✗[/red] {patch_name} - {reason}")
        console.print()

    console.print("[bold cyan]Next Steps:[/bold cyan]")
    console.print("  1. Open the project in VS Code: [dim]code .[/dim]")
    console.print("  2. Look for files with conflict markers ([yellow]<<<<<<<[/yellow], [yellow]=======[/yellow], [yellow]>>>>>>>[/yellow])")
    console.print("  3. Use VS Code's merge editor to resolve conflicts")
    console.print("  4. Review .rej files for any rejected patch hunks")
    console.print("  5. Stage and commit the manual fixes: [dim]git add . && git commit[/dim]")
    console.print("  6. Run the final build to verify everything works\n")
else:
    print_header("✓ Camel Spring Boot Patching Complete!")
    console.print(f"[bold green]Successfully built Camel Spring Boot {vers}[/bold green]")
    console.print(f"[bold green]All patches applied cleanly![/bold green]\n")

run_command(["git", "switch", "-c", f"camel-spring-boot-{vers}-branch"], "Create verified local release branch")
