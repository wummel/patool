# Copyright (C) 2010-2026 Bastian Kleineidam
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
"""Test the bubblewrap sandbox support."""

import os
import unittest
from unittest import mock

from patoolib import cli, sandbox
from patoolib.util import PatoolError


class SandboxTest(unittest.TestCase):
    """Test class for the --sandbox option."""

    def test_sandbox_command(self):
        """Test building the bwrap command line prefix."""
        islink = lambda p: p in ("/bin", "/lib")  # noqa: E731
        isdir = lambda p: p in ("/lib64", "/sbin")  # noqa: E731
        with (
            mock.patch.object(sandbox, "find_program", return_value="/usr/bin/bwrap"),
            mock.patch.object(sandbox.os.path, "islink", side_effect=islink),
            mock.patch.object(sandbox.os.path, "isdir", side_effect=isdir),
        ):
            cmd = sandbox.sandbox_command(
                mounts_rw=["/tmp/out"], mounts_ro=["/tmp/a.zip"]
            )
        expected = [
            "/usr/bin/bwrap",
            "--unshare-all",
            "--die-with-parent",
            "--new-session",
            "--dev",
            "/dev",
            "--proc",
            "/proc",
            "--ro-bind",
            "/usr",
            "/usr",
            "--symlink",
            "usr/bin",
            "/bin",
            "--symlink",
            "usr/lib",
            "/lib",
            "--ro-bind",
            "/lib64",
            "/lib64",
            "--ro-bind",
            "/sbin",
            "/sbin",
            "--bind",
            os.path.abspath("/tmp/out"),
            os.path.abspath("/tmp/out"),
            "--ro-bind",
            os.path.abspath("/tmp/a.zip"),
            os.path.abspath("/tmp/a.zip"),
        ]
        self.assertEqual(cmd, expected)

    def test_missing_bwrap(self):
        """Test that a missing bwrap executable raises a PatoolError."""
        with (
            mock.patch.object(sandbox, "find_program", return_value=None),
            self.assertRaises(PatoolError),
        ):
            sandbox.sandbox_command()

    def test_cli_sandbox_option(self):
        """Test that every subcommand accepts the --sandbox option."""
        parser = cli.create_argparser()
        extra_args = {
            "extract": ["a.zip"],
            "list": ["a.zip"],
            "create": ["a.zip", "file1"],
            "test": ["a.zip"],
            "repack": ["a.zip", "b.zip"],
            "diff": ["a.zip", "b.zip"],
            "search": ["pattern", "a.zip"],
            "formats": [],
            "version": [],
        }
        for command, args in extra_args.items():
            pargs = parser.parse_args(args=[command, "--sandbox", *args])
            self.assertTrue(pargs.sandbox, command)
