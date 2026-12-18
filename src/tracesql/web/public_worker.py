"""One parser-only job inside the dedicated Linux root. Input arrives after lockdown."""

import ctypes
import errno
import json
import sys

from ..static import analyze


def restrict_syscalls():
    # Default-deny, including socket creation, process creation, exec, ptrace and mounts.
    lib = ctypes.CDLL("libseccomp.so.2")
    lib.seccomp_init.argtypes = [ctypes.c_uint32]
    lib.seccomp_init.restype = ctypes.c_void_p
    lib.seccomp_rule_add.argtypes = [ctypes.c_void_p, ctypes.c_uint32, ctypes.c_int, ctypes.c_uint]
    lib.seccomp_syscall_resolve_name.argtypes = [ctypes.c_char_p]
    lib.seccomp_load.argtypes = lib.seccomp_release.argtypes = [ctypes.c_void_p]
    ctx = lib.seccomp_init(0x00050000 | errno.EPERM)  # SCMP_ACT_ERRNO
    if not ctx:
        raise RuntimeError("seccomp initialization failed")
    try:
        for name in (
            "read write close fstat newfstatat statx openat lseek getdents64 readlink readlinkat "
            "mmap mremap mprotect munmap brk madvise futex clock_gettime gettimeofday getrandom "
            "getpid gettid rt_sigaction rt_sigprocmask rt_sigreturn sigaltstack fcntl "
            "getcwd access faccessat faccessat2 exit exit_group"
        ).split():
            number = lib.seccomp_syscall_resolve_name(name.encode())
            if number >= 0 and lib.seccomp_rule_add(ctx, 0x7fff0000, number, 0) != 0:
                raise RuntimeError("seccomp rule failed")
        if lib.seccomp_load(ctx) != 0:
            raise RuntimeError("seccomp load failed")
    finally:
        lib.seccomp_release(ctx)


def main():
    restrict_syscalls()
    job = json.load(sys.stdin.buffer)
    report = analyze(job["sql"], expected_grain=job.get("expected_grain"))
    sys.stdout.buffer.write(report.to_json().encode("utf-8"))


if __name__ == "__main__":
    main()
