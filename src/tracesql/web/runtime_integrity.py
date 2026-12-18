"""Verify the administrator-provisioned Linux parser image before any execution."""

import hashlib
import os
from pathlib import Path
import stat


def trusted_entry(path, *, directory):
    info = path.lstat()
    check_mode(info.st_mode, info.st_uid, directory)
    if os.access(path, os.W_OK, effective_ids=True):
        raise RuntimeError(f"Writable runtime path at {path}")
    attributes = os.listxattr(path, follow_symlinks=False)
    if any(key.startswith("system.posix_acl") or key == "security.capability" for key in attributes):
        raise RuntimeError(f"Unexpected runtime ACL or capability at {path}")


def check_mode(mode, owner, directory):
    correct_type = stat.S_ISDIR if directory else stat.S_ISREG
    if not correct_type(mode) or owner != 0 or mode & 0o6022:
        raise RuntimeError("Unsafe runtime ownership, mode or file type.")


def image_digest(root):
    """Hash relative names, types, permission bits and regular-file contents."""
    digest = hashlib.sha256()
    def visit(path):
        info = path.lstat()
        directory = stat.S_ISDIR(info.st_mode)
        trusted_entry(path, directory=directory)
        digest.update(os.fsencode(path.relative_to(root)) + b"\0")
        digest.update(info.st_mode.to_bytes(4, "big"))
        if directory:
            for child in sorted(path.iterdir()):
                visit(child)
        else:
            if info.st_nlink != 1:
                raise RuntimeError(f"Unexpected hard link at {path}")
            with path.open("rb") as source:
                digest.update(hashlib.file_digest(source, "sha256").digest())
    visit(root)
    return digest.hexdigest()


def verify_runtime(root, expected):
    for path in root.parents:
        trusted_entry(path, directory=True)
    for launcher in map(Path, ("/usr/bin/bwrap", "/usr/bin/prlimit")):
        for ancestor in launcher.parents:
            trusted_entry(ancestor, directory=True)
        trusted_entry(launcher, directory=False)
    # A dedicated read-only mount prevents service-side mutation after preflight.
    mounts = [line.split() for line in Path("/proc/self/mountinfo").read_text().splitlines()]
    check_mount(root, mounts)
    if not expected or image_digest(root) != expected:
        raise RuntimeError("Worker image differs from its trusted SHA-256 digest.")


def check_mount(root, mounts):
    matching = [entry for entry in mounts if entry[4] == str(root)]
    if (len(matching) != 1 or "ro" not in matching[0][5].split(",")
            or matching[0][matching[0].index("-") + 1] not in {"squashfs", "erofs"}
            or any(entry[4].startswith(str(root) + "/") for entry in mounts)):
        raise RuntimeError("Require one read-only worker mount without submounts.")


if __name__ == "__main__":
    print(image_digest(Path("/opt/tracesql-worker")))
