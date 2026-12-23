
# Security policy

patool is essentially a convenience wrapper script and calls other archive
programs to handle archive files.

Due to the design of those archive programs, consider the following points:

1. patool might extract files outside the current or given
   extraction directory. It does its best to avoid this, eg. by
   using `tar --force-local` or similar options. But there are
   several archive programs that do not have such options and might
   write outside the extraction directory.
   Consider using sandboxing (see below) for untrusted archives.

2. Archive programs that are called from patool might have
   vulnerabilities. These are outside the scope of patool.

3. Patool uses the file(1) program to determine the archive file type.
   In order to detect compressed archives (ie. `.tar.bz2`), file(1)
   must uncompress the archive files which only works when disabling
   the file(1) sandboxing with `--no-sandbox`.

If you think patool's behaviour in these areas can be hardened
or improved, please file an issue for a new feature.

## Sandboxing untrusted archives

When handling archives from untrusted sources, run patool with the
`--sandbox` option. This runs every external archive program inside a
bubblewrap (`bwrap`) sandbox that only exposes a read-only view of the
system plus the archive file and the extraction or creation directory.
Note that `--sandbox` requires the `bwrap` executable (from the bubblewrap
package) to be installed.

## Reporting a vulnerability

Please do not report security vulnerabilities as public GitHub issues.

To report a vulnerability, use one of the GitHub Private Vulnerability Reporting
for this repository at [https://github.com/wummel/patool/security/advisories/new].
