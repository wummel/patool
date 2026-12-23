# Copyright (C) 2026 Bastian Kleineidam
#
# This program is free software: you can redistribute it and/or modify
# it under the terms of the GNU General Public License as published by
# the Free Software Foundation, either version 3 of the License, or
# (at your option) any later version.
#
# This program is distributed in the hope that it will be useful,
# but WITHOUT ANY WARRANTY; without even the implied warranty of
# MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
# GNU General Public License for more details.
#
# You should have received a copy of the GNU General Public License
# along with this program.  If not, see <http://www.gnu.org/licenses/>.
"""Build command line prefixes for the bubblewrap (bwrap) sandbox."""

import os
from collections.abc import Sequence

from .util import PatoolError, find_program


def get_bwrap() -> str:
    """Return the path to the bubblewrap (bwrap) executable.

    @return: path to the bwrap executable
    @raises: PatoolError if the bwrap executable is not found
    """
    bwrap = find_program("bwrap")
    if not bwrap:
        raise PatoolError(
            "the --sandbox option requires the bubblewrap (bwrap) program, "
            "which was not found; please install it"
        )
    return bwrap


# The legacy top level directories and the symlink targets they point to on
# merged-usr systems. On such systems these directories are symlinks into
# /usr, so the sandbox creates equivalent symlinks. On systems where they are
# real directories they are bind mounted read-only instead.
_LegacyDirectories: tuple[tuple[str, str], ...] = (
    ("/bin", "usr/bin"),
    ("/lib", "usr/lib"),
    ("/lib32", "usr/lib32"),
    ("/lib64", "usr/lib64"),
    ("/sbin", "usr/sbin"),
)


def sandbox_command(
    mounts_rw: Sequence[str] = (),
    mounts_ro: Sequence[str] = (),
) -> list[str]:
    """Build a bubblewrap command line prefix.

    The returned list contains the bwrap executable, the fixed sandbox
    options and bind mounts for the given paths. It does not contain the
    wrapped program, so it can be used as a prefix for any command.

    @param mounts_rw: paths to bind mount read-write inside the sandbox
    @param mounts_ro: paths to bind mount read-only inside the sandbox
    @return: bwrap command line prefix
    """
    cmd = [get_bwrap()]
    # Options that are always used.
    cmd += [
        "--unshare-all",
        "--die-with-parent",
        "--new-session",
        "--dev",
        "/dev",
        "--proc",
        "/proc",
    ]
    # Read-only bind mount of /usr.
    cmd += ["--ro-bind", "/usr", "/usr"]
    # Handle the legacy top level directories. On merged-usr systems these
    # are symlinks into /usr, so create the equivalent symlink inside the
    # sandbox. Otherwise bind mount the directory read-only.
    for directory, target in _LegacyDirectories:
        if os.path.islink(directory):
            cmd += ["--symlink", target, directory]
        elif os.path.isdir(directory):
            cmd += ["--ro-bind", directory, directory]
    # Bind mount the requested paths.
    for mount in mounts_rw:
        mount_path = os.path.abspath(mount)
        cmd += ["--bind", mount_path, mount_path]
    for mount in mounts_ro:
        mount_path = os.path.abspath(mount)
        cmd += ["--ro-bind", mount_path, mount_path]
    return cmd
