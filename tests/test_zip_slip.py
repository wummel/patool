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
"""Test path traversal protection of the Python zip handler"""

import unittest
import os
import zipfile
import tempfile
from patoolib import fileutil
from patoolib.util import PatoolError
from patoolib.programs import py_zipfile


class ZipSlipTest(unittest.TestCase):
    """Test that the zipfile handler refuses unsafe member names"""

    def setUp(self):
        """Create temporary archive and output directory."""
        self.tmpdir = tempfile.mkdtemp()
        self.archive = os.path.join(self.tmpdir, "evil.zip")
        self.outdir = os.path.join(self.tmpdir, "out")
        os.makedirs(self.outdir)

    def tearDown(self):
        """Remove temporary files."""
        fileutil.rmtree(self.tmpdir)

    def extract(self):
        """Extract the test archive with the Python zip handler."""
        py_zipfile.extract_zip(self.archive, None, "py_zipfile", 0, True, self.outdir)

    def test_absolute_path_rejected(self):
        """A member with an absolute path is rejected."""
        with zipfile.ZipFile(self.archive, "w") as zfile:
            zfile.writestr("/etc/evil", "x")
        self.assertRaises(PatoolError, self.extract)

    def test_traversal_rejected(self):
        """A member escaping the output directory is rejected."""
        with zipfile.ZipFile(self.archive, "w") as zfile:
            zfile.writestr("../../evil.txt", "x")
        self.assertRaises(PatoolError, self.extract)

    def test_regular_members_extracted(self):
        """Regular member names are extracted normally."""
        with zipfile.ZipFile(self.archive, "w") as zfile:
            zfile.writestr("dir/a.txt", "hello42")
        self.extract()
        self.assertTrue(os.path.isfile(os.path.join(self.outdir, "dir", "a.txt")))
