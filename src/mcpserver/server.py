"""Minimal MCP server exposing local note tools over stdio JSON-RPC."""

from __future__ import annotations

import json
import os
import re
import sys
from pathlib import Path
from typing import Any, TextIO

SERVER_NAME = "mcp-server-starter"
SERVER_VERSION = "0.1.0"
PROTOCOL_VERSION = "2025-06-18"
NOTES_DIR_ENV = "MCP_SERVER_STARTER_NOTES_DIR"
DEFAULT_NOTES_DIR = Path(__file__).resolve().parents[2] / "data" / "notes"
WORD_RE = re.compile(r"\b[\w']+\b", flags=re.UNICODE)

_MISSING = object()


def get_notes_dir() -> Path:
    """Return the active markdown notes directory."""
    configured = os.environ.get(NOTES_DIR_ENV)
    if configured:
        return Path(configured).expanduser().resolve()
    return DEFAULT_NOTES_DIR


def _iter_note_files(notes_dir: Path | None = None) -> list[Path]:
    directory = notes_dir or get_notes_dir()
    if not directory.exists():
        return []
    return sorted(directory.glob("*.md"), key=lambda path: path.name.lower())


def _slugify(title: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", title.lower()).strip("-")
    return slug or "note"


def _next_note_path(notes_dir: Path, title: str) -> Path:
    slug = _slugify(title)
    candidate = notes_dir / f"{slug}.md"
    counter = 2
    while candidate.exists():
        candidate = notes_dir / f"{slug}-{counter}.md"
        counter += 1
    return candidate


def _first_heading(path: Path) -> str:
    for line in path.read_text(encoding="utf-8").splitlines():
        stripped = line.strip()
        if stripped.startswith("# "):
            return stripped[2:].strip()
    return path.stem.replace("-", " ").title()


def _snippet(text: str, match_start: int, match_length: int, radius: int = 48) -> str:
    start = max(0, match_start - radius)
    end = min(len(text), match_start + match_length + radius)
    snippet = re.sub(r"\s+", " ", text[start:end]).strip()
    if start > 0:
        snippet = f"...{snippet}"
    if end < len(text):
        snippet = f"{snippet}..."
    return snippet


def search_notes(query: str) -> dict[str, object]:
    """Search markdown notes by case-insensitive substring match."""
    cleaned_query = query.strip()
    if not cleaned_query:
        return {"query": query, "matches": []}

    matches: list[dict[str, str]] = []
    needle = cleaned_query.lower()
    for path in _iter_note_files():
        text = path.read_text(encoding="utf-8")
        match_start = text.lower().find(needle)
        if match_start >= 0:
            matches.append(
                {
                    "file": path.name,
                    "snippet": _snippet(text, match_start, len(cleaned_query)),
                }
            )

    return {"query": cleaned_query, "matches": matches}


def word_count(text: str) -> dict[str, int]:
    """Count words, characters, and lines for a block of text."""
    return {
        "word_count": len(WORD_RE.findall(text)),
        "character_count": len(text),
        "non_whitespace_character_count": sum(1 for char in text if not char.isspace()),
        "line_count": 0 if text == "" else text.count("\n") + 1,
    }


def add_note(title: str, content: str) -> dict[str, object]:
    """Create a new markdown note file in the notes directory."""
    clean_title = " ".join(title.split())
    if not clean_title:
        raise ValueError("title must not be empty")

    notes_dir = get_notes_dir()
    notes_dir.mkdir(parents=True, exist_ok=True)
    note_path = _next_note_path(notes_dir, clean_title)
    body = content.strip("\n")
    note_text = f"# {clean_title}\n\n{body}\n"
    note_path.write_text(note_text, encoding="utf-8")

    return {
        "file": note_path.name,
        "title": clean_title,
        "bytes": len(note_text.encode("utf-8")),
    }


def list_notes_resource() -> str:
    """Return a markdown listing of available notes."""
    lines = ["# Notes", ""]
    note_files = _iter_note_files()
    if not note_files:
        lines.append("No notes found.")
    else:
        for path in note_files:
            lines.append(f"- {path.name}: {_first_heading(path)}")
    return "\n".join(lines) + "\n"


def _string_schema(description: str) -> dict[str, str]:
    return {"type": "string", "description": description}


TOOLS: list[dict[str, Any]] = [
    {
        "name": "search_notes",
        "description": "Search local markdown notes and return matching filenames with snippets.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "query": _string_schema("Case-insensitive text to find in markdown notes."),
            },
            "required": ["query"],
            "additionalProperties": False,
        },
    },
    {
        "name": "word_count",
        "description": "Return word, character, and line statistics for provided text.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "text": _string_schema("Text to count."),
            },
            "required": ["text"],
            "additionalProperties": False,
        },
    },
    {
        "name": "add_note",
        "description": "Create a new markdown note file in the local notes directory.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "title": _string_schema("Note title."),
                "content": _string_schema("Markdown body for the new note."),
            },
            "required": ["title", "content"],
            "additionalProperties": False,
        },
    },
]

RESOURCES: list[dict[str, str]] = [
    {
        "uri": "notes://",
        "name": "notes",
        "description": "Markdown list of available local notes.",
        "mimeType": "text/markdown",
    }
]


def _success_response(request_id: object, result: dict[str, Any]) -> dict[str, Any]:
    return {"jsonrpc": "2.0", "id": request_id, "result": result}


def _error_response(
    request_id: object,
    code: int,
    message: str,
    data: object | None = None,
) -> dict[str, Any]:
    error: dict[str, Any] = {"code": code, "message": message}
    if data is not None:
        error["data"] = data
    return {"jsonrpc": "2.0", "id": request_id, "error": error}


def _require_string(params: dict[str, Any], name: str) -> str:
    value = params.get(name)
    if not isinstance(value, str):
        raise ValueError(f"{name} must be a string")
    return value


def _tool_result(payload: dict[str, object]) -> dict[str, Any]:
    return {
        "content": [
            {
                "type": "text",
                "text": json.dumps(payload, ensure_ascii=False, sort_keys=True),
            }
        ]
    }


def _call_tool(params: dict[str, Any]) -> dict[str, Any]:
    name = params.get("name")
    arguments = params.get("arguments", {})
    if not isinstance(name, str):
        raise ValueError("name must be a string")
    if not isinstance(arguments, dict):
        raise ValueError("arguments must be an object")

    if name == "search_notes":
        return _tool_result(search_notes(_require_string(arguments, "query")))
    if name == "word_count":
        return _tool_result(word_count(_require_string(arguments, "text")))
    if name == "add_note":
        return _tool_result(
            add_note(
                _require_string(arguments, "title"),
                _require_string(arguments, "content"),
            )
        )

    raise LookupError(f"unknown tool: {name}")


def _read_resource(params: dict[str, Any]) -> dict[str, Any]:
    uri = params.get("uri")
    if uri != "notes://":
        raise LookupError(f"unknown resource: {uri}")
    return {
        "contents": [
            {
                "uri": "notes://",
                "mimeType": "text/markdown",
                "text": list_notes_resource(),
            }
        ]
    }


def dispatch(method: str, params: dict[str, Any]) -> dict[str, Any] | None:
    """Dispatch a supported MCP JSON-RPC method."""
    if method == "initialize":
        return {
            "protocolVersion": PROTOCOL_VERSION,
            "capabilities": {
                "tools": {},
                "resources": {},
            },
            "serverInfo": {
                "name": SERVER_NAME,
                "version": SERVER_VERSION,
            },
        }
    if method == "notifications/initialized":
        return None
    if method == "ping":
        return {}
    if method == "tools/list":
        return {"tools": TOOLS}
    if method == "tools/call":
        return _call_tool(params)
    if method == "resources/list":
        return {"resources": RESOURCES}
    if method == "resources/read":
        return _read_resource(params)

    raise LookupError(f"method not found: {method}")


def handle_message(message: dict[str, Any]) -> dict[str, Any] | None:
    """Handle one JSON-RPC message and return a response for requests."""
    request_id = message.get("id", _MISSING)
    method = message.get("method")
    params = message.get("params", {})

    if not isinstance(method, str):
        if request_id is _MISSING:
            return None
        return _error_response(request_id, -32600, "Invalid Request")
    if not isinstance(params, dict):
        if request_id is _MISSING:
            return None
        return _error_response(request_id, -32602, "Invalid params", "params must be an object")

    try:
        result = dispatch(method, params)
    except LookupError as exc:
        if request_id is _MISSING:
            return None
        return _error_response(request_id, -32601, "Method not found", str(exc))
    except ValueError as exc:
        if request_id is _MISSING:
            return None
        return _error_response(request_id, -32602, "Invalid params", str(exc))
    except Exception as exc:
        if request_id is _MISSING:
            return None
        return _error_response(request_id, -32603, "Internal error", str(exc))

    if request_id is _MISSING:
        return None
    return _success_response(request_id, result or {})


def serve_stdio(input_stream: TextIO | None = None, output_stream: TextIO | None = None) -> None:
    """Serve newline-delimited JSON-RPC messages from stdin to stdout."""
    input_stream = input_stream or sys.stdin
    output_stream = output_stream or sys.stdout

    for raw_line in input_stream:
        line = raw_line.strip()
        if not line:
            continue

        try:
            message = json.loads(line)
        except json.JSONDecodeError as exc:
            response = _error_response(None, -32700, "Parse error", str(exc))
        else:
            if not isinstance(message, dict):
                response = _error_response(None, -32600, "Invalid Request")
            else:
                response = handle_message(message)

        if response is not None:
            output_stream.write(json.dumps(response, ensure_ascii=False, sort_keys=True))
            output_stream.write("\n")
            output_stream.flush()


def main() -> None:
    """Run the MCP server using stdio transport."""
    serve_stdio()
