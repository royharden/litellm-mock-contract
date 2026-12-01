"""Linux-only, inherited kernel network denial and a clean execution environment."""
import ctypes
import errno
import os
from pathlib import Path
import subprocess
import sys
import tempfile


def deny_network():
    if sys.platform != "linux":
        raise RuntimeError("Linux containment required")
    lib = ctypes.CDLL("libseccomp.so.2", use_errno=True)
    lib.seccomp_init.argtypes = [ctypes.c_uint32]
    lib.seccomp_init.restype = ctypes.c_void_p
    lib.seccomp_syscall_resolve_name.argtypes = [ctypes.c_char_p]
    lib.seccomp_syscall_resolve_name.restype = ctypes.c_int
    lib.seccomp_rule_add.argtypes = [ctypes.c_void_p, ctypes.c_uint32, ctypes.c_int, ctypes.c_uint]
    lib.seccomp_load.argtypes = [ctypes.c_void_p]
    lib.seccomp_release.argtypes = [ctypes.c_void_p]
    ctx = lib.seccomp_init(0x7FFF0000)
    if not ctx:
        raise RuntimeError("containment unavailable")
    try:
        for name in (b"connect", b"bind", b"listen", b"sendto", b"sendmsg", b"sendmmsg", b"io_uring_setup"):
            number = lib.seccomp_syscall_resolve_name(name)
            if number < 0 or lib.seccomp_rule_add(ctx, 0x50000 | errno.EPERM, number, 0) != 0:
                raise RuntimeError("containment rule failed")
        if lib.seccomp_load(ctx) != 0:
            raise RuntimeError("containment load failed")
    finally:
        lib.seccomp_release(ctx)


def main():
    root = Path(__file__).resolve().parent
    with tempfile.TemporaryDirectory(prefix="isolated-", dir=root) as home:
        os.environ.clear()
        os.environ.update({
            "HOME": home, "USERPROFILE": home, "XDG_CACHE_HOME": home,
            "XDG_CONFIG_HOME": home, "XDG_DATA_HOME": home, "TMPDIR": home,
            "PATH": "/usr/bin:/bin", "LANG": "C.UTF-8", "PYTHONHASHSEED": "0",
            "LITELLM_MODE": "PRODUCTION", "LITELLM_LOCAL_MODEL_COST_MAP": "True",
            "DO_NOT_TRACK": "1", "OTEL_SDK_DISABLED": "true",
            "OTEL_TRACES_EXPORTER": "none", "OTEL_METRICS_EXPORTER": "none",
            "OTEL_LOGS_EXPORTER": "none", "HF_HUB_OFFLINE": "1",
            "TOKENIZERS_PARALLELISM": "false",
        })
        os.chdir(home)
        deny_network()
        for operation in ("connect", "bind"):
            probe = (
                "import socket,errno; s=socket.socket();\n"
                "try: s." + operation + "(('192.0.2.1',9))\n"
                "except OSError as e: assert e.errno==errno.EPERM\n"
                "else: raise AssertionError('network operation allowed')\n"
            )
            subprocess.run([sys.executable, "-I", "-c", probe], check=True, capture_output=True)
        if sys.argv[1:] == ["probe"]:
            print("kernel connect and bind denial passed in separate subprocesses")
            return 0
        target = "test_contract.py" if sys.argv[1:] == ["test"] else "contract.py"
        if sys.argv[1:] not in ([], ["test"]):
            raise ValueError("invalid mode")
        interpreter = (root / ".linux-runtime").resolve() / "bin/python"
        result = subprocess.run([str(interpreter), "-I", str(root / target)], capture_output=True)
        if result.returncode:
            sys.stderr.write("isolated execution failed\n")
        else:
            sys.stdout.buffer.write(result.stdout)
        return result.returncode


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception:
        sys.stderr.write("containment or execution gate failed\n")
        raise SystemExit(2)
