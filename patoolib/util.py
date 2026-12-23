# Copyright (C) 2010-2023 Bastian Kleineidam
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
"""Utility functions."""

import contextlib
import functools
import os
import re
import platform
import sys
import shutil
import subprocess
from collections.abc import Sequence
from .log import log_info


class PatoolError(Exception):
    """Raised when errors occur."""


def backtick(cmd: Sequence[str], encoding: str = 'utf-8', check: bool = True) -> str:
    """Return decoded output from command."""
    return subprocess.run(
        cmd, stdout=subprocess.PIPE, check=check, encoding=encoding, errors="replace"
    ).stdout


def run_under_pythonw() -> bool:
    """Return True iff this script is run with pythonw.exe on Windows."""
    return (
        os.name == 'nt'
        and sys.executable is not None
        and sys.executable.lower().endswith('pythonw.exe')
    )


# Option prefixes whose following value is a secret (archive passwords).
# Matched case-insensitively against each argv token.
SecretOptionPrefixes: tuple[str, ...] = (
    '-p',
    '-pwd',
    '-password',
    '-g',  # see arj
)


def redact_secrets(cmd: Sequence[str]) -> list[str]:
    """Return a copy of cmd with password option values masked.

    This prevents passwords (for example "-pmypass", "-P mypass" or
    "-pwd mypass") from being written to logs that may be shared or stored.
    """
    redacted = []
    hide_next = False
    for arg in cmd:
        if hide_next:
            redacted.append('***')
            hide_next = False
            continue
        lowered = arg.lower()
        if lowered in ('-p', '-pwd', '-password'):
            # password is passed as the following separate argument
            redacted.append(arg)
            hide_next = True
            continue
        prefix = next(
            (
                p
                for p in SecretOptionPrefixes
                if lowered.startswith(p) and len(arg) > len(p)
            ),
            None,
        )
        if prefix is not None and not arg.startswith('--'):
            redacted.append(arg[: len(prefix)] + '***')
            continue
        redacted.append(arg)
    return redacted


def run(
    cmd: Sequence[str],
    verbosity: int = 0,
    interactive: bool = True,
    sandbox: Sequence[str] | None = None,
    **kwargs,
) -> int:
    """Run command without error checking.

    The kwargs may contain the special redirection keys ``stdin_file`` and
    ``stdout_file`` which redirect standard input/output to the given file
    paths. This avoids using a shell for input/output redirection, so
    untrusted filenames are never interpreted by a shell.
    @return: command return code
    """
    if sandbox:
        cmd = [*sandbox, *cmd]
    if verbosity >= 0:
        info = " ".join(map(repr, redact_secrets(cmd)))
        log_info(f"running {info}")
    if run_under_pythonw():
        # prevent opening of additional consoles when running with pythonw.exe
        kwargs["creationflags"] = (
            subprocess.CREATE_NO_WINDOW  # pytype: disable=module-attr
        )
    stdin_file = kwargs.pop("stdin_file", None)
    stdout_file = kwargs.pop("stdout_file", None)
    if not interactive and stdin_file is None:
        # try to prevent hangs for programs requiring input
        kwargs["input"] = ""
    if verbosity < 1 and stdout_file is None:
        # hide command output on stdout
        kwargs['stdout'] = subprocess.DEVNULL
    if verbosity < -1:
        # hide command output on stderr
        kwargs['stderr'] = subprocess.DEVNULL
    if kwargs and verbosity > 0:
        info = ", ".join(f"{k}={v!r}" for k, v in kwargs.items())
        log_info(f"    with {info}")
    with contextlib.ExitStack() as stack:
        if stdin_file is not None:
            kwargs['stdin'] = stack.enter_context(open(stdin_file, "rb"))
        if stdout_file is not None:
            kwargs['stdout'] = stack.enter_context(open(stdout_file, "wb"))
        res = subprocess.run(cmd, check=False, **kwargs)
    return res.returncode


def run_checked(
    cmd: Sequence[str],
    ret_ok: Sequence[int] = (0,),
    interactive: bool = True,
    sandbox: Sequence[str] | None = None,
    **kwargs,
) -> int:
    """Run command and raise PatoolError on error."""
    retcode = run(cmd, interactive=interactive, sandbox=sandbox, **kwargs)
    if retcode not in ret_ok:
        msg = f"Command `{redact_secrets(cmd)}' returned non-zero exit status {retcode}"
        raise PatoolError(msg)
    return retcode


def run_pipeline(
    stages: Sequence[tuple[Sequence[str], dict]],
    verbosity: int = 0,
    interactive: bool = True,
    sandbox: Sequence[str] | None = None,
) -> int:
    """Run a pipeline of commands without a shell.

    Each stage is a (argv, kwargs) tuple. The standard output of each stage
    is connected to the standard input of the following stage. The last
    stage may redirect its output to a file with the ``stdout_file`` kwarg,
    and the first stage may read its input from a file with ``stdin_file``.
    @return: exit code of the last stage
    """
    processes: list[subprocess.Popen] = []
    last_idx = len(stages) - 1
    with contextlib.ExitStack() as stack:
        prev_stdout = None
        for idx, (argv, stage_opts) in enumerate(stages):
            stage_argv = [*sandbox, *argv] if sandbox else argv
            if verbosity >= 0:
                info = " ".join(map(repr, redact_secrets(stage_argv)))
                log_info(f"running {info}")
            stage_kwargs = dict(stage_opts)
            if run_under_pythonw():
                stage_kwargs["creationflags"] = (
                    subprocess.CREATE_NO_WINDOW  # pytype: disable=module-attr
                )
            stdin_file = stage_kwargs.pop("stdin_file", None)
            stdout_file = stage_kwargs.pop("stdout_file", None)
            if idx > 0:
                # read from the previous stage
                stage_kwargs["stdin"] = prev_stdout
            elif stdin_file is not None:
                stage_kwargs["stdin"] = stack.enter_context(open(stdin_file, "rb"))
            elif not interactive:
                stage_kwargs["stdin"] = subprocess.DEVNULL
            if idx < last_idx:
                # pipe the output to the next stage
                stage_kwargs["stdout"] = subprocess.PIPE
            elif stdout_file is not None:
                stage_kwargs["stdout"] = stack.enter_context(open(stdout_file, "wb"))
            elif verbosity < 1:
                stage_kwargs["stdout"] = subprocess.DEVNULL
            if verbosity < -1:
                stage_kwargs["stderr"] = subprocess.DEVNULL
            proc = subprocess.Popen(stage_argv, **stage_kwargs)
            processes.append(proc)
            if prev_stdout is not None:
                # close the parent's copy of the previous stage's stdout
                prev_stdout.close()
            prev_stdout = proc.stdout if idx < last_idx else None
        # wait for all stages to finish and return the last stage's exit code
        for proc in processes[:-1]:
            proc.wait()
        return processes[-1].wait()


def run_checked_pipeline(
    stages: Sequence[tuple[Sequence[str], dict]],
    ret_ok: Sequence[int] = (0,),
    interactive: bool = True,
    sandbox: Sequence[str] | None = None,
    **kwargs,
) -> int:
    """Run a pipeline and raise PatoolError on error."""
    retcode = run_pipeline(stages, interactive=interactive, sandbox=sandbox, **kwargs)
    if retcode not in ret_ok:
        msg = "Command `"
        msg += " | ".join(
            " ".join(map(repr, redact_secrets(argv))) for argv, _ in stages
        )
        msg += f"' returned non-zero exit status {retcode}"
        raise PatoolError(msg)
    return retcode


def p7zip_supports_rar(program: str) -> bool:
    """Determine if the RAR codec is installed for 7z program.
    If installed, `7z i` will print something like
    ...
    Codecs:
    1   D    40301 Rar1
    1   D    40302 Rar2
    1   D    40303 Rar3
    1   D    40305 Rar5
    ...
    """
    _7z = find_program(program)
    if _7z:
        formats = backtick([_7z, "i"])
        return bool(re.search(r" Rar\d$", formats, re.MULTILINE))
    return False


def p7zip_supports_compress(program: str) -> bool:
    """Determine if COMPRESS (.Z) archives are supported for 7z program.
    If installed, `7z i` will print something like
    ...
    Formats:
    0  ......................  Z        z taz (.tar)  1F 9D
    ...
    """
    _7z = find_program(program)
    if _7z:
        formats = backtick([_7z, "i"])
        return bool(re.search(r"Z\s+z\s+taz", formats, re.MULTILINE))
    return False


def system_search_path() -> str:
    """Get the list of directories to search for executable programs."""
    path = os.environ.get("PATH", os.defpath)
    if os.name == 'nt':
        # Add some well-known archiver programs to the search path
        path = append_to_path(path, get_nt_7z_dir())
        path = append_to_path(path, get_nt_mac_dir())
        path = append_to_path(path, get_nt_winrar_dir())
    # Add peazip add-ons
    peazip_dir = get_peazip_addon_dir()
    if os.path.isdir(peazip_dir):
        for subdir in os.listdir(peazip_dir):
            path = append_to_path(path, os.path.join(peazip_dir, subdir))
    return path


def append_to_path(path: str, directory: str) -> str:
    """Add a directory to the PATH environment variable, if it is a valid
    directory.
    """
    if not os.path.isdir(directory) or directory in path:
        return path
    if not path.endswith(os.pathsep):
        path += os.pathsep
    return path + directory


@functools.cache
def find_program(program: str) -> str | None:
    """Look for given program."""
    return shutil.which(program, path=system_search_path())


def get_nt_7z_dir() -> str:
    """Return 7-Zip directory from registry, or an empty string."""
    import winreg  # noqa: PLC0415
    import platform  # noqa: PLC0415

    python_bits = platform.architecture()[0]
    keyname = r"SOFTWARE\7-Zip"
    try:
        if python_bits == '32bit' and platform.machine().endswith('64'):
            # get 64-bit registry key from 32-bit Python
            key = winreg.OpenKey(
                winreg.HKEY_LOCAL_MACHINE,
                keyname,
                0,
                winreg.KEY_READ | winreg.KEY_WOW64_64KEY,
            )
        else:
            key = winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, keyname)
        try:
            return winreg.QueryValueEx(key, "Path")[0]
        finally:
            winreg.CloseKey(key)
    except OSError:
        return ""


def get_nt_program_dir() -> str:
    """Return the Windows program files directory."""
    progvar = "%ProgramFiles%"
    return os.path.expandvars(progvar)


def get_nt_mac_dir() -> str:
    """Return Monkey Audio Compressor (MAC) directory."""
    return os.path.join(get_nt_program_dir(), "Monkey's Audio")


def get_nt_winrar_dir() -> str:
    """Return WinRAR directory."""
    return os.path.join(get_nt_program_dir(), "WinRAR")


def get_peazip_addon_dir() -> str:
    """Get platform-dependen directory for PeaZip add-ons."""
    if platform.system() == 'Windows':
        return 'C:\\Program Files\\PeaZip\\res\\bin\\'
    if platform.system() == 'Linux':
        return '/usr/lib/peazip/res/bin/'
    if platform.system() == 'Darwin':
        return '/Applications/peazip.app/Content/MacOS/bin/'
    return ''


def get_arc_format(arc_exe: str) -> str:
    """If running arc_exe without options prints "FreeArc" in its output assume
    the given arc_exe supports the freearc format. Else assume arc format support.
    """
    helptext = backtick([arc_exe], check=False)
    return "freearc" if "FreeArc" in helptext else "arc"


def strlist_with_or(alist: Sequence[str] | None) -> str:
    """Return comma separated string, and last entry appended with ' or '."""
    if not alist:
        return ""
    if len(alist) > 1:
        head = ", ".join(alist[:-1])
        tail = alist[-1]
        return f"{head} or {tail}"
    return ", ".join(alist)
