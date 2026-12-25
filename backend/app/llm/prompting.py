"""Prompt-safety helpers. Untrusted content is wrapped in explicit delimiters and any attempt to
forge a delimiter is neutralised, so the model (and any reader) treats it as data."""

from __future__ import annotations


def untrusted_block(text: str, source: str) -> str:
    safe = text.replace("<<", "(<)").replace(">>", "(>)")
    return f"<<UNTRUSTED source={source}>>\n{safe}\n<<END UNTRUSTED>>"


def is_wrapped(block: str) -> bool:
    return block.startswith("<<UNTRUSTED source=") and block.rstrip().endswith("<<END UNTRUSTED>>")
