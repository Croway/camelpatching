# Cutting downstream Camel branches

This fork keeps the branch-cut tooling and patch series for Red Hat Camel,
Camel Spring Boot, and Kamelets. Start from the most recent applicable
patching branch for your release line.

- [4.18.5 patch series and release evidence](https://github.com/Croway/camelpatching/tree/camel-4.18.5-branch)
- [4.18.6 branch-cut reference and verification helpers](https://github.com/Croway/camelpatching/tree/camel-4.18.6-reference/releases/4.18.6)
- [4.22.1 patch series](https://github.com/Croway/camelpatching/tree/camel-4.22.1-branch)

## Plan the release

1. Use the product's PNC build configuration to identify the required
   repositories, exact downstream refs, and build order.
2. Verify the upstream tags and the previous downstream refs. For a
   downstream-only repository, use its preceding product branch. For a
   Kamelets update without a matching upstream tag, check for new upstream
   source changes and preserve the preceding supported catalog where it
   still applies.
3. Confirm that Maven can resolve the community packaging plugin and other
   build inputs. Apache staging can support a local rehearsal during the
   release vote. Before triggering PNC, verify the published artifacts
   resolve through Indy and the source refs are visible to PNC.

## Review the downstream delta

Compare the preceding product branch with its corresponding upstream tag.
Review the patch and final tree for each candidate, including fixes carried
only in a merge, then check the new baseline for equivalent behavior.

- Keep product-specific code, configuration, packaging, and backports that
  still apply. Include scripts, templates, and test resources in the audit.
- Check version upgrades against the effective dependency graph. Verify the
  productized coordinates and downstream consumers before changing pins.
- Carry over product artifact inputs and downstream modules. Preserve the
  Spring Boot SAP and CICS starters and Red Hat BOM tooling when applicable.
  Regenerate BOMs, excludes, and catalogs from those inputs.
- Drop patches reproduced by the new upstream baseline or the generator.
  Split mixed patches so the series retains the applicable hand edits.

## Update and rehearse `camelpatching`

1. Use the Python scripts on the relevant release branch. Review their
   workspace paths, upstream and previous product refs, version pins, and
   Maven setup. Update the Camel community pin in the product-plugin
   pre-patch and the Spring Boot pins in `csb-rewrite.yml`.
2. Refresh the patch series in apply order. Put generator prerequisites
   in pre-patches, remaining hand edits in post-patches, and the Kamelets
   filter in `kameletpatches/files.delete`. Check pre-patches against the
   initial snapshot tree and post-patches against the generated tree.
3. Use isolated worktrees and start with the upstream release refs. Review
   each script's prerequisites before running `camel.py`, `csb.py`, or
   `kamelet.py`. Follow the PNC dependency order for the complete set of
   repositories, including the companion repos handled outside this tool.
   Stop and inspect the tree on any failed or partial patch application.
4. Build locally in dependency order using the JDK and Maven truststore
   required by the release. Check the generated Red Hat BOM for unresolved
   properties, verify applicable starter coordinates, and inspect the
   packaged catalogs. Run focused tests for carried fixes.
5. Record the verified refs and build checks. Fold reusable manual fixes
   back into the scripts, recipes, or patches and verify them on a clean
   rerun. Publish the reviewed release branches and the refreshed
   `camelpatching` series together.
