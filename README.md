# mcp-server-starter

A small Model Context Protocol server for local markdown notes. It is meant to
be easy to read, easy to test, and safe to run without network access.

## What MCP Is

Model Context Protocol, or MCP, is a standard way for an AI client to talk to
external tools and data sources. An MCP server describes the tools and resources
it offers, then accepts structured requests from a client over a transport such
as stdio.

In practice, this lets a client ask for a tool list, call a tool with JSON
arguments, or read a named resource. The server owns the actual implementation,
so tools can be small local actions like searching notes or counting words.

This project implements the MCP stdio JSON-RPC protocol directly without the
official SDK. The protocol surface is intentionally small, so the server can be
read as a compact reference for `initialize`, `tools/list`, `tools/call`,
`resources/list`, and `resources/read`.

## Tools And Resource

Tools:

- `search_notes(query: str)`: searches markdown files in `data/notes/` and
  returns matching filenames with snippets.
- `word_count(text: str)`: returns word, character, non-whitespace character,
  and line counts.
- `add_note(title: str, content: str)`: creates a new markdown note in
  `data/notes/` using a stable filename based on the title.

Resource:

- `notes://`: returns a markdown list of available notes.

## Quickstart

```bash
python -m venv .venv
source .venv/bin/activate
python -m pip install -e ".[dev]"
python -m mcpserver
```

The server speaks MCP over stdio. It does not open a web port.

## Client Config Example

Many MCP clients use JSON configuration under `mcpServers`. Adjust the path for
your checkout:

```json
{
  "mcpServers": {
    "notes-starter": {
      "command": "python",
      "args": ["-m", "mcpserver"],
      "cwd": "/path/to/mcp-server-starter"
    }
  }
}
```

If you run the server from an activated virtual environment, use that
environment's Python path as the `command`.

## Architecture

```mermaid
flowchart LR
    Client[MCP client] -->|stdio JSON-RPC| Server[Minimal stdio server]
    Server --> Tools[Tools]
    Server --> Resource[notes:// resource]
    Tools --> Notes[data/notes/*.md]
    Resource --> Notes
```

## Tests

Run the checks locally:

```bash
pytest
ruff check .
```

The tests use a small in-process stdio harness that sends newline-delimited
JSON-RPC messages through the same server loop used by `python -m mcpserver`.
They verify the MCP handshake, tool listing, tool calls, and resource reading
without starting a subprocess.

## License

MIT. See `LICENSE`.

## 日本語メモ

これはローカルの Markdown ノートを扱う小さな MCP サーバーです。stdio 経由で
動作し、ノート検索、文字数カウント、ノート追加、ノート一覧リソースを提供し
ます。テストは `pytest`、静的チェックは `ruff check .` で実行できます。
