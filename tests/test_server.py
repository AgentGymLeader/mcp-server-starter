from __future__ import annotations

import io
import json
from pathlib import Path
from typing import Any

from mcpserver.server import serve_stdio


def _write_note(notes_dir: Path, name: str, text: str) -> None:
    notes_dir.mkdir(parents=True, exist_ok=True)
    (notes_dir / name).write_text(text, encoding="utf-8")


def _run_stdio(messages: list[dict[str, Any]]) -> list[dict[str, Any]]:
    input_text = "".join(f"{json.dumps(message)}\n" for message in messages)
    input_stream = io.StringIO(input_text)
    output_stream = io.StringIO()

    serve_stdio(input_stream, output_stream)

    return [json.loads(line) for line in output_stream.getvalue().splitlines()]


def _json_content(response: dict[str, Any]) -> dict[str, Any]:
    content = response["result"]["content"]
    assert len(content) == 1
    assert content[0]["type"] == "text"
    return json.loads(content[0]["text"])


def test_initialize_handshake_response_shape(tmp_path, monkeypatch):
    monkeypatch.setenv("MCP_SERVER_STARTER_NOTES_DIR", str(tmp_path))

    responses = _run_stdio(
        [
            {
                "jsonrpc": "2.0",
                "id": 1,
                "method": "initialize",
                "params": {
                    "protocolVersion": "2025-06-18",
                    "capabilities": {},
                    "clientInfo": {"name": "pytest", "version": "0.1.0"},
                },
            }
        ]
    )

    assert len(responses) == 1
    result = responses[0]["result"]
    assert result["protocolVersion"] == "2025-06-18"
    assert result["serverInfo"] == {
        "name": "mcp-server-starter",
        "version": "0.1.0",
    }
    assert result["capabilities"]["tools"] == {}
    assert result["capabilities"]["resources"] == {}


def test_tools_list_returns_exactly_three_tools(tmp_path, monkeypatch):
    monkeypatch.setenv("MCP_SERVER_STARTER_NOTES_DIR", str(tmp_path))

    responses = _run_stdio(
        [
            {"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {}},
            {"jsonrpc": "2.0", "id": 2, "method": "tools/list", "params": {}},
        ]
    )

    tools = responses[1]["result"]["tools"]
    assert {tool["name"] for tool in tools} == {
        "search_notes",
        "word_count",
        "add_note",
    }
    assert len(tools) == 3


def test_tools_call_executes_each_tool(tmp_path, monkeypatch):
    monkeypatch.setenv("MCP_SERVER_STARTER_NOTES_DIR", str(tmp_path))
    _write_note(
        tmp_path,
        "alpha.md",
        "# Alpha\n\nThe local scheduler keeps a compact queue for tests.\n",
    )
    _write_note(tmp_path, "beta.md", "# Beta\n\nA parser note mentions tokens.\n")

    responses = _run_stdio(
        [
            {"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {}},
            {
                "jsonrpc": "2.0",
                "id": 2,
                "method": "tools/call",
                "params": {"name": "search_notes", "arguments": {"query": "scheduler"}},
            },
            {
                "jsonrpc": "2.0",
                "id": 3,
                "method": "tools/call",
                "params": {"name": "word_count", "arguments": {"text": "one two\nthree"}},
            },
            {
                "jsonrpc": "2.0",
                "id": 4,
                "method": "tools/call",
                "params": {
                    "name": "add_note",
                    "arguments": {
                        "title": "Release Plan",
                        "content": "Ship the small server.",
                    },
                },
            },
        ]
    )

    search_result = _json_content(responses[1])
    count_result = _json_content(responses[2])
    add_result = _json_content(responses[3])

    assert search_result["matches"] == [
        {
            "file": "alpha.md",
            "snippet": "# Alpha The local scheduler keeps a compact queue for tests.",
        }
    ]
    assert count_result == {
        "word_count": 3,
        "character_count": 13,
        "non_whitespace_character_count": 11,
        "line_count": 2,
    }
    assert add_result["file"] == "release-plan.md"
    assert (tmp_path / "release-plan.md").read_text(encoding="utf-8") == (
        "# Release Plan\n\nShip the small server.\n"
    )


def test_resources_read_returns_note_listing(tmp_path, monkeypatch):
    monkeypatch.setenv("MCP_SERVER_STARTER_NOTES_DIR", str(tmp_path))
    _write_note(tmp_path, "alpha.md", "# Alpha\n\nFirst note.\n")
    _write_note(tmp_path, "beta.md", "# Beta\n\nSecond note.\n")

    responses = _run_stdio(
        [
            {"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {}},
            {"jsonrpc": "2.0", "id": 2, "method": "resources/list", "params": {}},
            {
                "jsonrpc": "2.0",
                "id": 3,
                "method": "resources/read",
                "params": {"uri": "notes://"},
            },
        ]
    )

    resources = responses[1]["result"]["resources"]
    result = responses[2]["result"]
    assert [resource["uri"] for resource in resources] == ["notes://"]
    assert len(result["contents"]) == 1
    assert result["contents"][0]["mimeType"] == "text/markdown"
    assert result["contents"][0]["text"] == "# Notes\n\n- alpha.md: Alpha\n- beta.md: Beta\n"
