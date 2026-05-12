"""
file_detector_ui.py - UI-side helper to replace fenced code blocks
with [[FILE_ARTIFACT:filename]] placeholders so Gradio renders file cards.

This mirrors the backend's file_detector.py but runs in the Gradio process.
"""

import re

FENCE_RE = re.compile(r"```(\w+)\n(.*?)```", re.DOTALL)

FILENAME_RE = re.compile(
    r"^(?:#|//|<!--|/\*)\s*filename\s*:\s*([\w.\-]+)",
    re.IGNORECASE
)

SUPPORTED = {"python", "py", "javascript", "js", "html", "java"}

DEFAULT_NAMES = {
    "python": "script.py", "py": "script.py",
    "javascript": "script.js", "js": "script.js",
    "html": "index.html",
    "java": "Main.java",
}


def replace_with_placeholders(text: str, file_events: list) -> str:
    """
    Replace fenced code blocks in `text` with [[FILE_ARTIFACT:filename]] placeholders.
    Uses file_events (from backend SSE) to match filenames to blocks in order.
    """
    file_iter = iter(file_events)

    def replacer(match):
        lang = match.group(1).lower()
        if lang not in SUPPORTED:
            return match.group(0)  # leave unsupported blocks as-is
        try:
            f = next(file_iter)
            return f"[[FILE_ARTIFACT:{f['filename']}]]"
        except StopIteration:
            return match.group(0)

    return FENCE_RE.sub(replacer, text)
