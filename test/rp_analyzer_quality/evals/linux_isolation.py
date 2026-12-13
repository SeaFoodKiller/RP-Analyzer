"""Linux launcher for public offline checks. Run with -I -S before any site imports.

The evaluator supplies a clean venv and pipes. Only its trusted Python distribution,
system libraries and that venv may contain runtime files. Requires libseccomp2 and
Landlock ABI 3 (including truncate denial). Missing controls block the run.
"""

import ctypes as c
import errno
import os
from pathlib import Path
import site
import struct
import sys
import sysconfig

LIBC = c.CDLL(None, use_errno=True)


def deny_network() -> None:
    """No sockets, alternate async socket interface or access to a peer's descriptors."""
    if LIBC.prctl(38, 1, 0, 0, 0):  # PR_SET_NO_NEW_PRIVS
        raise OSError
    filters = c.CDLL("libseccomp.so.2")
    filters.seccomp_init.restype = c.c_void_p
    policy = c.c_void_p(filters.seccomp_init(0x7fff0000))  # SCMP_ACT_ALLOW
    if not policy:
        raise OSError
    try:
        for name in (b"socket", b"io_uring_setup", b"pidfd_getfd", b"ptrace",
                     b"process_vm_readv", b"process_vm_writev"):
            number = filters.seccomp_syscall_resolve_name(name)
            deny = 0x00050000 | errno.EPERM  # SCMP_ACT_ERRNO
            if number < 0 or filters.seccomp_rule_add(policy, deny, number, 0):
                raise OSError
        if filters.seccomp_load(policy):
            raise OSError
    finally:
        filters.seccomp_release(policy)


def allow_runtime_reads(runtime: Path) -> None:
    """Handle every filesystem right through ABI 3, granting only file and directory reads."""
    if os.uname().machine not in ("aarch64", "x86_64"):
        raise OSError
    create, add, restrict = 444, 445, 446  # Linux syscall numbers on both targets
    if LIBC.syscall(create, None, 0, 1) < 3:
        raise OSError
    rules = LIBC.syscall(create, struct.pack("=Q", (1 << 15) - 1), 8, 0)
    if rules < 0:
        raise OSError

    def allow(path: Path, rights: int) -> None:
        fd = os.open(path, os.O_PATH | os.O_NOFOLLOW)
        try:
            entry = struct.pack("=Qi", rights, fd)
            if LIBC.syscall(add, rules, 1, entry, 0):  # LANDLOCK_RULE_PATH_BENEATH
                raise OSError
        finally:
            os.close(fd)

    try:
        files, listing = 1 << 2, 1 << 3
        allow(runtime, files | listing)
        allow(Path("/usr/lib") / sysconfig.get_config_var("MULTIARCH"), files | listing)
        # A prefix allowance would expose evaluator packages installed beside the stdlib.
        stdlib = Path(sysconfig.get_path("stdlib"))
        allow(stdlib, listing)
        for path in stdlib.iterdir():
            if path.stem in sys.stdlib_module_names or path.name in ("lib-dynload", "__pycache__"):
                allow(path, files | listing if path.is_dir() else files)
        if LIBC.syscall(restrict, rules, 0):
            raise OSError
    finally:
        os.close(rules)


if __name__ == "__main__":
    try:
        deny_network()
    except (OSError, AttributeError):
        raise SystemExit(20)
    if sys.argv[1] == "build":
        os.execv(sys.argv[2], sys.argv[2:])
    if sys.argv[1] != "worker":
        raise SystemExit(21)
    try:
        allow_runtime_reads(Path(sys.executable).parent.parent)
    except (OSError, AttributeError):
        raise SystemExit(21)
    # Python 3.12 activates the venv through site. Do this only after both controls.
    site.main()
    exec(sys.argv[2], {"__name__": "__main__"})
