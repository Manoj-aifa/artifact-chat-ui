"""
file_detector.py - Extracts fenced code blocks from LLM responses.

Supported file types: Python, JavaScript, HTML, Java
(easily extendable by adding to LANGUAGE_MAP)

The LLM is instructed (via system prompt) to always include a filename comment
on the first line of every code block, e.g.:
    ```python
    # filename: solution.py
    ...code...
    ```

If no filename comment is found, a sensible default is generated.
"""

import re
from typing import List, Tuple
from dataclasses import dataclass


# Maps fenced block language hint → (file extension, default filename)
LANGUAGE_MAP = {
    "python":     ("py",   "script.py"),
    "py":         ("py",   "script.py"),
    "javascript": ("js",   "script.js"),
    "js":         ("js",   "script.js"),
    "html":       ("html", "index.html"),
    "java":       ("java", "Main.java"),
}

# Regex: captures language hint and code body from fenced blocks
FENCE_RE = re.compile(
    r"```(\w+)\n(.*?)```",
    re.DOTALL
)

# Regex: captures filename from first-line comment
# Handles: # filename: foo.py  |  // filename: foo.js  |  <!-- filename: foo.html -->
FILENAME_RE = re.compile(
    r"^(?:#|//|<!--|/\*)\s*filename\s*:\s*([\w.\-]+)",
    re.IGNORECASE
)


@dataclass
class ExtractedFile:
    language: str       # normalised language key, e.g. "python"
    filename: str       # e.g. "solution.py"
    content: str        # the code body (without the filename comment line)
    raw_block: str      # the original fenced block, for replacement in text


def extract_files(text: str) -> Tuple[str, List[ExtractedFile]]:
    """
    Parse all supported fenced code blocks from `text`.

    Returns:
        clean_text  - original text with code blocks replaced by a placeholder
                      marker so Gradio can render a file card instead
        files       - list of ExtractedFile objects ready to be saved to the DB
    """
    files: List[ExtractedFile] = []
    clean_text = text

    for match in FENCE_RE.finditer(text):
        lang_hint = match.group(1).lower()
        code_body = match.group(2)
        raw_block = match.group(0)

        if lang_hint not in LANGUAGE_MAP:
            continue  # skip unsupported languages (e.g. bash, sql)

        ext, default_filename = LANGUAGE_MAP[lang_hint]

        # Try to read filename from first line comment
        first_line = code_body.split("\n", 1)[0].strip()
        fn_match = FILENAME_RE.match(first_line)
        if fn_match:
            filename = fn_match.group(1)
            # Strip the filename comment line from the stored content
            content = code_body.split("\n", 1)[1] if "\n" in code_body else code_body
        else:
            filename = default_filename
            content = code_body

        files.append(ExtractedFile(
            language=lang_hint,
            filename=filename,
            content=content.strip(),
            raw_block=raw_block,
        ))

        # Replace the raw fenced block with a placeholder the UI can detect
        clean_text = clean_text.replace(
            raw_block,
            f"[[FILE_ARTIFACT:{filename}]]"
        )

    return clean_text, files
