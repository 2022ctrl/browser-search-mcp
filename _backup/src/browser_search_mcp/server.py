"""
browser-search-mcp: MCP server for searching browser bookmarks and history.

Provides tools for Claude to search through Chrome, Firefox, Edge, and Brave
bookmarks and browsing history across Windows, macOS, and Linux.
"""

import asyncio
import json
import sys
from typing import Optional

from mcp.server import Server
from mcp.server.stdio import run_server
from mcp.types import Tool, TextContent

from .browser_paths import (
    list_all_browsers,
    read_bookmarks_chromium,
    query_history,
)


server = Server("browser-search-mcp")


@server.list_tools()
async def list_tools() -> list[Tool]:
    return [
        Tool(
            name="list_browsers",
            description=(
                "List all available browser profiles on this system. "
                "Shows Chrome, Firefox, Edge, and Brave profiles with their data paths."
            ),
            inputSchema={
                "type": "object",
                "properties": {},
                "required": [],
            },
        ),
        Tool(
            name="search_bookmarks",
            description=(
                "Search browser bookmarks by keyword. Searches title, URL, and folder name. "
                "Returns matching bookmarks with their URL, title, and folder path."
            ),
            inputSchema={
                "type": "object",
                "properties": {
                    "query": {
                        "type": "string",
                        "description": "Search keyword to match against bookmark title, URL, or folder",
                    },
                    "browser": {
                        "type": "string",
                        "description": "Browser name to search (e.g. 'Chrome', 'Firefox', 'Edge'). Searches all browsers if omitted.",
                    },
                    "limit": {
                        "type": "integer",
                        "description": "Maximum number of results to return (default: 20)",
                        "default": 20,
                    },
                },
                "required": ["query"],
            },
        ),
        Tool(
            name="search_history",
            description=(
                "Search browser history by keyword. Searches URL and page title. "
                "Returns matching entries with URL, title, and visit count."
            ),
            inputSchema={
                "type": "object",
                "properties": {
                    "query": {
                        "type": "string",
                        "description": "Search keyword to match against history URL or title",
                    },
                    "browser": {
                        "type": "string",
                        "description": "Browser name to search (e.g. 'Chrome', 'Firefox', 'Edge'). Searches all browsers if omitted.",
                    },
                    "days": {
                        "type": "integer",
                        "description": "Only include history from the last N days (default: 30)",
                        "default": 30,
                    },
                    "limit": {
                        "type": "integer",
                        "description": "Maximum number of results (default: 30)",
                        "default": 30,
                    },
                },
                "required": ["query"],
            },
        ),
        Tool(
            name="list_bookmarks",
            description=(
                "List all bookmarks organized by folder structure. "
                "Optionally filter by folder name. Good for browsing bookmark tree."
            ),
            inputSchema={
                "type": "object",
                "properties": {
                    "browser": {
                        "type": "string",
                        "description": "Browser name (e.g. 'Chrome', 'Edge'). Uses first available browser if omitted.",
                    },
                    "folder": {
                        "type": "string",
                        "description": "Filter to a specific folder path (e.g. 'Bookmarks Bar/Dev')",
                    },
                    "limit": {
                        "type": "integer",
                        "description": "Maximum number of bookmarks to return (default: 100)",
                        "default": 100,
                    },
                },
                "required": [],
            },
        ),
    ]


@server.call_tool()
async def call_tool(name: str, arguments: dict) -> list[TextContent]:
    if name == "list_browsers":
        return _list_browsers()
    elif name == "search_bookmarks":
        return _search_bookmarks(
            query=arguments["query"],
            browser=arguments.get("browser"),
            limit=arguments.get("limit", 20),
        )
    elif name == "search_history":
        return _search_history(
            query=arguments["query"],
            browser=arguments.get("browser"),
            days=arguments.get("days", 30),
            limit=arguments.get("limit", 30),
        )
    elif name == "list_bookmarks":
        return _list_bookmarks(
            browser=arguments.get("browser"),
            folder=arguments.get("folder"),
            limit=arguments.get("limit", 100),
        )
    else:
        return [TextContent(type="text", text=f"Unknown tool: {name}")]


def _list_browsers() -> list[TextContent]:
    browsers = list_all_browsers()
    if not browsers:
        return [TextContent(type="text", text="No browser profiles found on this system.")]

    lines = [f"Found {len(browsers)} browser profile(s):\n"]
    for b in browsers:
        lines.append(f"  {b.name}")
        if b.bookmarks_path:
            lines.append(f"    Bookmarks: {b.bookmarks_path}")
        if b.history_path:
            lines.append(f"    History:   {b.history_path}")
        lines.append("")

    return [TextContent(type="text", text="\n".join(lines))]


def _search_bookmarks(query: str, browser: Optional[str] = None, limit: int = 20) -> list[TextContent]:
    browsers = list_all_browsers()
    query_lower = query.lower()

    if browser:
        browsers = [b for b in browsers if browser.lower() in b.name.lower()]
        if not browsers:
            return [TextContent(type="text", text=f"No browser profile matching '{browser}' found.")]

    results = []
    for b in browsers:
        if not b.bookmarks_path:
            continue
        bookmarks = read_bookmarks_chromium(b.bookmarks_path)
        for bm in bookmarks:
            if (query_lower in bm["title"].lower()
                or query_lower in bm["url"].lower()
                or query_lower in bm["folder"].lower()):
                results.append({**bm, "browser": b.name})

    results = results[:limit]

    if not results:
        return [TextContent(type="text", text=f"No bookmarks found matching '{query}'.")]

    lines = [f"Found {len(results)} bookmark(s) matching '{query}':\n"]
    for r in results:
        lines.append(f"  [{r['browser']}] {r['title']}")
        lines.append(f"    {r['url']}")
        if r['folder']:
            lines.append(f"    Folder: {r['folder']}")
        lines.append("")

    return [TextContent(type="text", text="\n".join(lines))]


def _search_history(query: str, browser: Optional[str] = None,
                    days: int = 30, limit: int = 30) -> list[TextContent]:
    browsers = list_all_browsers()

    if browser:
        browsers = [b for b in browsers if browser.lower() in b.name.lower()]
        if not browsers:
            return [TextContent(type="text", text=f"No browser profile matching '{browser}' found.")]

    results = []
    for b in browsers:
        if not b.history_path:
            continue
        try:
            entries = query_history(b.history_path, query=query, days=days, limit=limit)
            for entry in entries:
                results.append({**entry, "browser": b.name})
        except Exception as e:
            results.append({"browser": b.name, "url": "", "title": f"(error: {e})", "visit_count": 0})

    results = sorted(results, key=lambda x: x.get("visit_count", 0), reverse=True)[:limit]

    if not results:
        return [TextContent(type="text", text=f"No history found matching '{query}' (last {days} days).")]

    lines = [f"Found {len(results)} history entries matching '{query}' (last {days} days):\n"]
    for r in results:
        lines.append(f"  [{r['browser']}] {r['title']}")
        lines.append(f"    {r['url']}")
        lines.append(f"    Visits: {r['visit_count']}")
        lines.append("")

    return [TextContent(type="text", text="\n".join(lines))]


def _list_bookmarks(browser: Optional[str] = None, folder: Optional[str] = None,
                    limit: int = 100) -> list[TextContent]:
    browsers = list_all_browsers()

    if browser:
        browsers = [b for b in browsers if browser.lower() in b.name.lower()]
        if not browsers:
            return [TextContent(type="text", text=f"No browser profile matching '{browser}' found.")]

    all_bookmarks = []
    for b in browsers:
        if not b.bookmarks_path:
            continue
        bookmarks = read_bookmarks_chromium(b.bookmarks_path)
        for bm in bookmarks:
            all_bookmarks.append({**bm, "browser": b.name})

    if folder:
        folder_lower = folder.lower()
        all_bookmarks = [bm for bm in all_bookmarks if folder_lower in bm["folder"].lower()]

    all_bookmarks = all_bookmarks[:limit]

    if not all_bookmarks:
        msg = f"No bookmarks found"
        if folder:
            msg += f" in folder '{folder}'"
        return [TextContent(type="text", text=msg + ".")]

    # Group by folder
    by_folder: dict[str, list] = {}
    for bm in all_bookmarks:
        key = f"[{bm['browser']}] {bm['folder']}"
        by_folder.setdefault(key, []).append(bm)

    lines = [f"Bookmarks ({len(all_bookmarks)} total):\n"]
    for folder_path, bms in by_folder.items():
        lines.append(f"  {folder_path}/")
        for bm in bms:
            lines.append(f"    {bm['title']}  —  {bm['url']}")
        lines.append("")

    return [TextContent(type="text", text="\n".join(lines))]


def main():
    """Entry point for the MCP server."""
    asyncio.run(run_server(server))


if __name__ == "__main__":
    main()
