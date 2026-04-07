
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
    # Already a Linux path (e.g. /mnt/c/... or /home/...) -> keep as-is.
    if win_path.startswith("/"):
        return win_path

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


def _bash_quote(value: str) -> str:
    """Wrap a value in single quotes for safe bash usage."""
    return "'" + value.replace("'", "'\"'\"'") + "'"


def copy_file_to_wsl(win_path: str, distro: str, wsl_dir: str = "/tmp", suffix: str = "") -> str:
    """
    Stream-copy a local Windows file into the selected WSL distro.
    Returns the destination WSL file path.
    """
    template = f"{wsl_dir.rstrip('/')}/upload_XXXXXX{suffix}"
    mktemp_cmd = ["wsl.exe", "-d", distro, "--", "bash", "-lc", f"mktemp {_bash_quote(template)}"]
    mktemp_proc = subprocess.run(
        mktemp_cmd,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    if mktemp_proc.returncode != 0:
        raise RuntimeError(f"Could not create WSL temp file. Output:\n{mktemp_proc.stdout.strip()}")

    wsl_target = mktemp_proc.stdout.strip()
    if not wsl_target:
        raise RuntimeError("Could not create WSL temp file: empty path returned by mktemp.")

    copy_cmd = ["wsl.exe", "-d", distro, "--", "bash", "-lc", f"cat > {_bash_quote(wsl_target)}"]
    with open(win_path, "rb") as src:
        copy_proc = subprocess.run(copy_cmd, stdin=src, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)

    if copy_proc.returncode != 0:
        out = copy_proc.stdout.decode("utf-8", errors="replace").strip() if copy_proc.stdout else ""
        raise RuntimeError(f"Failed to copy file into WSL temp path {wsl_target}. Output:\n{out}")

    return wsl_target


def remove_wsl_path(wsl_path: str, distro: str):
    """
    Best-effort cleanup for a file inside WSL.
    """
    cmd = ["wsl.exe", "-d", distro, "--", "bash", "-lc", f"rm -f {_bash_quote(wsl_path)}"]
    subprocess.run(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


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
