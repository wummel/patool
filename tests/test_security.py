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
"""Test security hardening of archive commands against shell injection."""

import os
import struct
import unittest
import zlib
from patoolib import extract_archive, fileutil, util
from patoolib.programs import gzip
from . import needs_program, needs_os


def make_gzip_with_name(filename, content, outfile):
    """Create a gzip file with the given original filename in its header."""
    header = b"\x1f\x8b\x08\x08\x00\x00\x00\x00\x00\x03" + filename + b"\x00"
    compressor = zlib.compressobj(9, zlib.DEFLATED, -15)
    data = compressor.compress(content) + compressor.flush()
    tail = struct.pack("<II", zlib.crc32(content) & 0xFFFFFFFF, len(content))
    with open(outfile, "wb") as f:
        f.write(header + data + tail)


class SecurityTest(unittest.TestCase):
    """Test that untrusted filenames cannot inject shell commands."""

    def setUp(self):
        """Create temporary directories."""
        self.tmpdir = fileutil.tmpdir()
        self.outdir = os.path.join(self.tmpdir, "out")
        os.makedirs(self.outdir)

    def tearDown(self):
        """Remove temporary directories."""
        fileutil.rmtree(self.tmpdir)

    def test_gzip_original_filename_shell_injection(self):
        """A gzip FNAME with shell metacharacters is not run through a shell."""
        archive = os.path.join(self.tmpdir, "evil.gz")
        marker = os.path.join(self.tmpdir, "PWNED")
        os.makedirs(self.outdir, exist_ok=True)
        # os.path.basename treats backslash as a normal character on POSIX
        # and as a path separator on Windows, use a name without separators
        make_gzip_with_name(b"x;touch PWNED;y", b"data\n", archive)
        cmdlist, kwargs = gzip.extract_gzip(
            archive, None, "gzip", 0, False, self.outdir
        )
        # no shell is used; output is written to a file via stdout_file
        self.assertNotIn("shell", kwargs)
        self.assertIn("stdout_file", kwargs)
        # the output filename stays within the extraction directory
        self.assertTrue(
            fileutil.is_within_directory(self.outdir, kwargs["stdout_file"])
        )
        # no shell redirection operator is part of the command
        self.assertNotIn(">", cmdlist)
        self.assertFalse(os.path.exists(marker))

    @needs_program('gzip')
    def test_gzip_original_filename_shell_injection_end_to_end(self):
        """Extracting a malicious gzip archive does not run a shell command."""
        archive = os.path.join(self.tmpdir, "evil.gz")
        marker = os.path.join(self.tmpdir, "PWNED")
        make_gzip_with_name(b"x;touch PWNED;y", b"data\n", archive)
        oldcwd = os.getcwd()
        os.chdir(self.tmpdir)
        try:
            extract_archive(
                archive,
                verbosity=-2,
                interactive=False,
                outdir=self.outdir,
                program="gzip",
            )
        except util.PatoolError:
            pass
        finally:
            os.chdir(oldcwd)
        self.assertFalse(os.path.exists(marker))
        self.assertTrue(os.path.exists(os.path.join(self.outdir, "PWNED;y")))

    def test_gzip_original_filename_path_escape(self):
        """A gzip FNAME escaping the output directory is ignored."""
        archive = os.path.join(self.tmpdir, "evil.gz")
        make_gzip_with_name(b"..\\..\\escape", b"data\n", archive)
        outfile = gzip.get_original_filename("gzip", self.outdir, archive)
        self.assertTrue(fileutil.is_within_directory(self.outdir, outfile))

    def test_gzip_output_does_not_follow_symlink(self):
        """A pre-existing symlink in the output directory is not followed."""
        victim = os.path.join(self.tmpdir, "victim.txt")
        with open(victim, "w") as f:
            f.write("original")
        archive = os.path.join(self.tmpdir, "evil.gz")
        make_gzip_with_name(b"evil", b"PWNED\n", archive)
        os.symlink(victim, os.path.join(self.outdir, "evil"))
        _cmdlist, kwargs = gzip.extract_gzip(
            archive, None, "gzip", 0, False, self.outdir
        )
        # the symlink is not used as output target
        self.assertNotEqual(
            os.path.realpath(kwargs["stdout_file"]), os.path.realpath(victim)
        )
        self.assertFalse(os.path.islink(kwargs["stdout_file"]))
        self.assertTrue(
            fileutil.is_within_directory(self.outdir, kwargs["stdout_file"])
        )

    def test_gzip_output_does_not_follow_dangling_symlink(self):
        """A dangling symlink in the output directory is not followed."""
        victim = os.path.join(self.tmpdir, "victim.txt")
        archive = os.path.join(self.tmpdir, "evil.gz")
        make_gzip_with_name(b"evil", b"PWNED\n", archive)
        os.symlink(victim, os.path.join(self.outdir, "evil"))
        _cmdlist, kwargs = gzip.extract_gzip(
            archive, None, "gzip", 0, False, self.outdir
        )
        self.assertNotEqual(
            os.path.abspath(kwargs["stdout_file"]), os.path.join(self.outdir, "evil")
        )
        self.assertTrue(
            fileutil.is_within_directory(self.outdir, kwargs["stdout_file"])
        )
        self.assertFalse(os.path.islink(kwargs["stdout_file"]))

    def test_gzip_output_symlink_named_after_archive(self):
        """A symlink matching the default output name is not followed."""
        victim = os.path.join(self.tmpdir, "victim.txt")
        with open(victim, "w") as f:
            f.write("original")
        archive = os.path.join(self.tmpdir, "data.gz")
        make_gzip_with_name(b"ignored", b"PWNED\n", archive)
        os.symlink(victim, os.path.join(self.outdir, "data"))
        _cmdlist, kwargs = gzip.extract_gzip(
            archive, None, "gzip", 0, False, self.outdir
        )
        self.assertNotEqual(
            os.path.realpath(kwargs["stdout_file"]), os.path.realpath(victim)
        )
        self.assertTrue(
            fileutil.is_within_directory(self.outdir, kwargs["stdout_file"])
        )

    @needs_os('posix')
    def test_check_safe_output_file_rejects_symlink(self):
        """check_safe_output_file rejects symlinks and special files."""
        victim = os.path.join(self.tmpdir, "victim.txt")
        link = os.path.join(self.outdir, "link")
        os.symlink(victim, link)
        with self.assertRaises(util.PatoolError):
            fileutil.check_safe_output_file(link)
        fifo = os.path.join(self.outdir, "fifo")
        os.mkfifo(fifo)  # ty: ignore[missing-attribute]  (POSIX only, ty checks win32)
        with self.assertRaises(util.PatoolError):
            fileutil.check_safe_output_file(fifo)
        regular = os.path.join(self.outdir, "regular")
        with open(regular, "w") as f:
            f.write("ok")
        fileutil.check_safe_output_file(regular)

    @needs_program('gzip')
    def test_gzip_output_symlink_end_to_end(self):
        """Extracting over a pre-existing symlink leaves the target intact."""
        victim = os.path.join(self.tmpdir, "victim.txt")
        with open(victim, "w") as f:
            f.write("original")
        archive = os.path.join(self.tmpdir, "evil.gz")
        make_gzip_with_name(b"evil", b"PWNED\n", archive)
        os.symlink(victim, os.path.join(self.outdir, "evil"))
        oldcwd = os.getcwd()
        os.chdir(self.tmpdir)
        try:
            extract_archive(
                archive,
                verbosity=-2,
                interactive=False,
                outdir=self.outdir,
                program="gzip",
            )
        except util.PatoolError:
            pass
        finally:
            os.chdir(oldcwd)
        with open(victim) as f:
            self.assertEqual(f.read(), "original")
        self.assertTrue(os.path.exists(os.path.join(self.outdir, "evil1")))
