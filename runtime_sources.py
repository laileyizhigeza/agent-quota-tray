"""Detect live local AI clients without relying on old configuration files."""

from __future__ import annotations

import psutil


def _command_line(process):
    try:
        return process.cmdline() or []
    except (psutil.Error, OSError):
        return []


def _executable(process):
    try:
        return (process.exe() or "").replace("\\", "/").casefold()
    except (psutil.Error, OSError):
        return ""


def _is_electron_helper(args):
    return any(str(arg).casefold().startswith("--type=") for arg in args)


def _is_claude_desktop(exe, args):
    desktop_paths = (
        "/anthropicclaude/", "/claude-desktop/", "/claude desktop/",
        "/program files/claude/", "/program files (x86)/claude/",
        "/appdata/local/claude/app-",
    )
    return (any(part in exe for part in desktop_paths)
            or ("/windowsapps/" in exe and "claude" in exe)
            or _is_electron_helper(args))


def running_source_ids() -> frozenset[str] | None:
    """Return running built-in client IDs, or None if enumeration fails.

    Claude Code can run as a native executable or as its npm CLI under Node.
    A status-line helper, a Claude Desktop process, and an unrelated Node process
    do not count. Only the main Antigravity process counts, not orphaned helpers.
    No command lines or executable paths are logged or persisted.
    """
    active = set()
    try:
        for process in psutil.process_iter(["name"]):
            try:
                name = (process.info.get("name") or "").casefold()
                if name in ("antigravity.exe", "antigravity", "antigravity-insiders.exe",
                            "antigravity - insiders.exe"):
                    if not _is_electron_helper(_command_line(process)):
                        active.add("gemini")
                elif name in ("claude.exe", "claude", "claude-code.exe", "claude-code"):
                    if not _is_claude_desktop(_executable(process), _command_line(process)):
                        active.add("claude")
                elif name in ("node.exe", "node", "bun.exe", "bun"):
                    if any(str(arg).replace("\\", "/").casefold().endswith("/claude-code/cli.js")
                           for arg in _command_line(process)[1:]):
                        active.add("claude")
                if active == {"gemini", "claude"}:
                    break
            except (psutil.Error, OSError, AttributeError, TypeError):
                # The process might have exited between enumeration and inspection.
                continue
    except (psutil.Error, OSError, RuntimeError):
        return None
    return frozenset(active)
