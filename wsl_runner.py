
import subprocess
import re


def _fallback_win_to_wsl(win_path: str) -> str:
    """
    Fallback conversion for a Windows drive path into /mnt/<drive>/...
    Example: drive-letter paths become /mnt/c/Users/... (no backslashes required here).
    """
    p = win_path.strip().replace("/", "\\")
    m = re.match(r"^([A-Za-z]):\\(.*)$", p)
    if not m:
        return win_path
    drive = m.group(1).lower()
    rest = m.group(2).replace("\\", "/")
    return f"/mnt/{drive}/{rest}"


def win_to_wsl_path(win_path: str, distro: str) -> str:
    """
    Convert a Windows path to a WSL path using wslpath inside the selected distro.
    Falls back to /mnt/<drive>/... conversion if wslpath fails.
    """
    cmd = ["wsl.exe", "-d", distro, "--", "wslpath", "-a", win_path]
    try:
        out = subprocess.check_output(cmd, text=True, stderr=subprocess.STDOUT, encoding="utf-8", errors="replace").strip()
        if out:
            return out
    except subprocess.CalledProcessError:
        return _fallback_win_to_wsl(win_path)
    except FileNotFoundError:
        return _fallback_win_to_wsl(win_path)
    return _fallback_win_to_wsl(win_path)


def run_in_wsl_stream(bash_command: str, distro: str, on_line, timeout: int = 8 * 3600):
    """
    Run a bash command in WSL and stream combined stdout/stderr line-by-line.
    Calls on_line(line) for each output line.
    """
    cmd = ["wsl.exe", "-d", distro, "--", "bash", "-lc", bash_command]

    proc = subprocess.Popen(
        cmd,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        encoding="utf-8",     # ✅ critical: decode WSL output as UTF-8
        errors="replace",     # ✅ do not crash on unexpected bytes
        bufsize=1
    )

    rc = None
    try:
        for line in proc.stdout:
            on_line(line.rstrip("\n"))
        rc = proc.wait(timeout=timeout)
    except subprocess.TimeoutExpired:
        proc.kill()
        raise RuntimeError("WSL command timed out.")
    finally:
        if proc.stdout:
            proc.stdout.close()

    if rc != 0:
        raise RuntimeError(f"WSL command failed with exit code {rc}.")
