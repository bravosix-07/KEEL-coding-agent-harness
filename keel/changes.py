"""Bounded workspace text snapshots for actual task-relative diffs."""
import difflib, hashlib, os
from pathlib import Path

EXCLUDED = {".git", ".venv", "node_modules", "__pycache__", ".agents", ".pytest_cache"}

def snapshot(root=None):
    root = Path(root or Path.cwd()).resolve()
    result = {}
    for directory, dirs, files in os.walk(root):
        dirs[:] = sorted(d for d in dirs if d not in EXCLUDED and not (Path(directory)/d).is_symlink())
        for name in sorted(files):
            p = Path(directory)/name
            if p.is_symlink() or name.startswith(".env") or not p.is_file(): continue
            if len(result) >= 1000: return result
            try:
                if p.stat().st_size <= 128000:
                    data = p.read_bytes()
                    if b"\x00" not in data: result[str(p.relative_to(root))] = data.decode("utf-8")
            except (OSError, UnicodeError): pass
    return result

def diff_snapshots(before, after):
    output = []
    for path in sorted(before.keys() | after.keys()):
        if before.get(path) == after.get(path): continue
        lines = list(difflib.unified_diff(before.get(path, "").splitlines(), after.get(path, "").splitlines(), fromfile="a/"+path if path in before else "/dev/null", tofile="b/"+path if path in after else "/dev/null", lineterm=""))
        output.append(dict(path=path, added=sum(x.startswith("+") and not x.startswith("+++") for x in lines), removed=sum(x.startswith("-") and not x.startswith("---") for x in lines), diff="\n".join(lines)[:20000]))
    return output

def fingerprint(root=None, snap=None):
    """Stable digest of the snapshotted workspace; None if it cannot be computed.

    Binds a verification result to the exact source state it was produced
    against. Limited to what snapshot() covers (bounded UTF-8 text files), so
    a change outside that set is invisible - a stated limitation.
    """
    try:
        snap = snapshot(root) if snap is None else snap
        h = hashlib.sha256()
        for path in sorted(snap):
            h.update(path.encode() + b"\0" + snap[path].encode() + b"\0")
        return h.hexdigest()
    except Exception:  # noqa: BLE001 - freshness is best-effort, never fatal
        return None
