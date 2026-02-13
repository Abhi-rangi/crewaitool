"""
SQL MCP Tool for Crew AI
Wraps a local MCP SQL server (stdio transport) and exposes convenient CrewAI tools.
"""

from crewai.tools import tool
from typing import Dict, Any, Optional
import anyio
from contextlib import asynccontextmanager

# MCP client imports (based on mcp 1.x API)
from mcp.client.session import ClientSession
from mcp.client.stdio import stdio_client, StdioServerParameters


# Path to your local MCP SQL server script
SERVER_PATH = "/Users/abhishek/Documents/antrhopic/sql-mcp-server/server.py"
# Python interpreter to launch the server with
PYTHON_BIN = "/Users/abhishek/Documents/creaitool/venv/bin/python"


@asynccontextmanager
async def _connect_mcp(env: Optional[Dict[str, str]] = None):
    server_params = StdioServerParameters(
        command=PYTHON_BIN,
        args=[SERVER_PATH],
        env=env or {},
    )
    async with stdio_client(server_params) as (read_stream, write_stream):
        session = ClientSession(read_stream, write_stream)
        await session.initialize()
        try:
            yield session
        finally:
            # stdio_client context handles shutdown; no explicit close method required
            pass


async def _call_mcp_tool(tool_name: str, arguments: Dict[str, Any], env: Optional[Dict[str, str]] = None):
    async with _connect_mcp(env) as session:
        result = await session.call_tool(tool_name, arguments)
        return result


def _run(tool_name: str, arguments: Dict[str, Any], env: Optional[Dict[str, str]] = None) -> str:
    try:
        result = anyio.run(_call_mcp_tool, tool_name, arguments, env)
        return str(result)
    except Exception as e:
        return f"Error calling MCP server tool '{tool_name}': {e}"


def _make_env(
    db_type: Optional[str] = None,
    db_path: Optional[str] = None,
    db_host: Optional[str] = None,
    db_port: Optional[str] = None,
    db_name: Optional[str] = None,
    db_user: Optional[str] = None,
    db_password: Optional[str] = None,
) -> Dict[str, str]:
    env: Dict[str, str] = {}
    if db_type is not None:
        env["DB_TYPE"] = db_type
    if db_path is not None:
        env["DB_PATH"] = db_path
    if db_host is not None:
        env["DB_HOST"] = db_host
    if db_port is not None:
        env["DB_PORT"] = db_port
    if db_name is not None:
        env["DB_NAME"] = db_name
    if db_user is not None:
        env["DB_USER"] = db_user
    if db_password is not None:
        env["DB_PASSWORD"] = db_password
    return env


@tool("SQL: Execute Query")
def mcp_sql_execute(
    query: str,
    db_type: Optional[str] = None,
    db_path: Optional[str] = None,
    db_host: Optional[str] = None,
    db_port: Optional[str] = None,
    db_name: Optional[str] = None,
    db_user: Optional[str] = None,
    db_password: Optional[str] = None,
) -> str:
    """
    Execute a SQL query using the local MCP SQL server and return formatted results.
    """
    if not isinstance(query, str) or not query.strip():
        return "Error: query must be a non-empty string"
    env = _make_env(db_type, db_path, db_host, db_port, db_name, db_user, db_password)
    return _run("execute_query", {"query": query}, env)


@tool("SQL: List Tables")
def mcp_sql_list_tables(
    db_type: Optional[str] = None,
    db_path: Optional[str] = None,
    db_host: Optional[str] = None,
    db_port: Optional[str] = None,
    db_name: Optional[str] = None,
    db_user: Optional[str] = None,
    db_password: Optional[str] = None,
) -> str:
    """List all tables in the configured database via MCP server."""
    env = _make_env(db_type, db_path, db_host, db_port, db_name, db_user, db_password)
    return _run("list_tables", {}, env)


@tool("SQL: Describe Table")
def mcp_sql_describe_table(
    table_name: str,
    db_type: Optional[str] = None,
    db_path: Optional[str] = None,
    db_host: Optional[str] = None,
    db_port: Optional[str] = None,
    db_name: Optional[str] = None,
    db_user: Optional[str] = None,
    db_password: Optional[str] = None,
) -> str:
    """Describe the schema of a table via MCP server."""
    if not isinstance(table_name, str) or not table_name.strip():
        return "Error: table_name must be a non-empty string"
    env = _make_env(db_type, db_path, db_host, db_port, db_name, db_user, db_password)
    return _run("describe_table", {"table_name": table_name}, env)


@tool("SQL: Sample Table")
def mcp_sql_get_table_sample(
    table_name: str,
    limit: str = "5",
    db_type: Optional[str] = None,
    db_path: Optional[str] = None,
    db_host: Optional[str] = None,
    db_port: Optional[str] = None,
    db_name: Optional[str] = None,
    db_user: Optional[str] = None,
    db_password: Optional[str] = None,
) -> str:
    """Get sample rows from a table via MCP server."""
    if not isinstance(table_name, str) or not table_name.strip():
        return "Error: table_name must be a non-empty string"
    env = _make_env(db_type, db_path, db_host, db_port, db_name, db_user, db_password)
    return _run("get_table_sample", {"table_name": table_name, "limit": str(limit)}, env)


@tool("SQL: DB Info")
def mcp_sql_get_database_info(
    db_type: Optional[str] = None,
    db_path: Optional[str] = None,
    db_host: Optional[str] = None,
    db_port: Optional[str] = None,
    db_name: Optional[str] = None,
    db_user: Optional[str] = None,
    db_password: Optional[str] = None,
) -> str:
    """Get information about the current database connection via MCP server."""
    env = _make_env(db_type, db_path, db_host, db_port, db_name, db_user, db_password)
    return _run("get_database_info", {}, env)


