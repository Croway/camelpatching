# Camel 4.18.6 branch-cut reference

This records the local branch-cut procedure and preserves the merge preflight
and package checks used for the release. Start a new automated cut from the
maintained patch series for its release line. [General workflow](https://github.com/Croway/camelpatching#cutting-downstream-camel-branches)

## Source inputs

| Repository | Baseline | Prepared downstream branch |
| --- | --- | --- |
| Camel | `camel-4.18.6` | `camel-4.18.6-branch` |
| Camel Spring Boot | `camel-spring-boot-4.18.6` | `camel-spring-boot-4.18.6-branch` |
| Kamelets | `camel-kamelets-4.18.5-branch` | `camel-kamelets-4.18.6-branch` |
| CXF | Existing `4.1.9-branch` | Same branch |

Kamelets had no matching upstream 4.18.6 tag. The cut retained the previous
downstream filter. Companion repositories started from their preceding
product branches and were aligned according to the PNC build configuration.

## Carry forward the product delta

1. Prepare separate Camel and Camel Spring Boot worktrees from the upstream
   tags. Set their reactor versions to `4.18.6-SNAPSHOT` and commit that
   baseline. Fetch the preceding upstream tags and the preceding downstream
   branches into `origin` tracking refs.
2. Run the merge preflight below. It normalizes the previous snapshot and
   product trees to the target versions in a temporary Git index, then
   proposes a three-way merge against the target snapshot. Review the tree
   and all conflicts before applying any result. The Camel conflict was in
   the Vert.x HTTP binding. The Spring Boot conflict was in the root POM.
3. Regenerate the product metadata with the Camel and Spring Boot product
   plugins. Apply the Spring Boot catalog version policy and confirm the
   downstream SAP and CICS starters remain in the reactor and managed
   BOM. [Catalog normalizer](https://github.com/Croway/camelpatching/blob/camel-4.18.5-branch/align-csb-catalog.py)
4. Update the Kamelets parent and catalog metadata, then build the full set
   in dependency order. Inspect the generated artifacts after the build.

The local release history records the reviewed merges and regeneration.
[Camel carry-forward commit](https://github.com/jboss-fuse/camel/commit/0595d202ce37d607ccc7352a39fb03f7153753b8) ·
[Spring Boot downstream branch](https://github.com/jboss-fuse/camel-spring-boot/tree/camel-spring-boot-4.18.6-branch) ·
[Kamelets downstream branch](https://github.com/jboss-fuse/camel-kamelets/tree/camel-kamelets-4.18.6-branch)

## Replay the checks

Use a Git version that supports `git merge-tree --write-tree --merge-base`.
`WORKTREE_ROOT` should contain the prepared `camel` and
`camel-spring-boot` checkouts and a `logs` directory. The preflight writes
its report there and leaves the branch tips and working files untouched.

```sh
mkdir -p "$WORKTREE_ROOT/logs"
python3 prepare-merge.py "$WORKTREE_ROOT" camel
python3 prepare-merge.py "$WORKTREE_ROOT" camel-spring-boot
```

After the local build, use the package check with the same worktree root
and Maven's default local repository. It checks the Spring Boot catalog
versions and aliases, the archetype README and SOAP fixture, all 121
Kamelets and their provider metadata, and the Red Hat BOM and starter JARs.

```sh
python3 verify-packaged.py "$WORKTREE_ROOT"
```

Apache staging supplied the community packaging plugin during the local build.
The first Camel PNC build failed while those artifacts were absent from
Central. Verify Indy can resolve the upstream tooling before triggering the
release build. Also verify each source ref in the SCM repository PNC uses.
For this release the Red Hat PNC mirror had the previous JKube ref at the
same commit as the intended ref, so ER1 used the mirrored ref.
