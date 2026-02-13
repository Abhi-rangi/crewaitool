#!/usr/bin/env python3
"""
Standalone SQL Agent Demo using local MCP SQL tools.

Usage examples:
  - Info:    python sql_agent_demo.py info
  - List:    python sql_agent_demo.py list
  - Describe python sql_agent_demo.py describe users
  - Sample:  python sql_agent_demo.py sample users 10
  - Query:   python sql_agent_demo.py query "SELECT COUNT(*) AS c FROM users"

DB config through env or flags (override env). Supported env vars:
  DB_TYPE, DB_PATH, DB_HOST, DB_PORT, DB_NAME, DB_USER, DB_PASSWORD
"""

import os
import sys
from crewai import Agent, Task, Crew, Process

from tools.sql_mcp_tool import (
    mcp_sql_execute,
    mcp_sql_list_tables,
    mcp_sql_describe_table,
    mcp_sql_get_table_sample,
    mcp_sql_get_database_info,
)


def build_sql_agent():
    return Agent(
        role='SQL Analyst',
        goal='Run SQL queries via local MCP server and summarize outputs',
        backstory='Queries databases using an MCP server launched via stdio.',
        tools=[
            mcp_sql_execute,
            mcp_sql_list_tables,
            mcp_sql_describe_table,
            mcp_sql_get_table_sample,
            mcp_sql_get_database_info,
        ],
        verbose=False ,
        allow_delegation=False,
    )


def run_simple_action(action: str, args: list[str]):
    agent = build_sql_agent()

    if action == 'info':
        description = 'Get database info via MCP.'
        expected_output = 'Database info'
        task = Task(description=description, agent=agent, expected_output=expected_output)
    elif action == 'list':
        description = 'List all tables via MCP.'
        expected_output = 'Tables list'
        task = Task(description=description, agent=agent, expected_output=expected_output)
    elif action == 'describe':
        if len(args) < 1:
            print('Usage: describe <table_name>')
            sys.exit(2)
        table = args[0]
        description = f"Describe table: {table}"
        expected_output = 'Table schema'
        task = Task(description=description, agent=agent, expected_output=expected_output)
    elif action == 'sample':
        if len(args) < 1:
            print('Usage: sample <table_name> [limit]')
            sys.exit(2)
        table = args[0]
        limit = args[1] if len(args) > 1 else '5'
        description = f"Get sample from table: {table} with limit {limit}"
        expected_output = 'Sample rows'
        task = Task(description=description, agent=agent, expected_output=expected_output)
    elif action == 'query':
        if len(args) < 1:
            print('Usage: query "<SQL>"')
            sys.exit(2)
        sql = args[0]
        description = f"Execute SQL query: {sql}"
        expected_output = 'Query result'
        task = Task(description=description, agent=agent, expected_output=expected_output)
    else:
        print('Unknown action. Use one of: info, list, describe, sample, query')
        sys.exit(2)

    crew = Crew(agents=[agent], tasks=[task], verbose=False , process=Process.sequential)
    result = crew.kickoff()
    print('\n' + '=' * 70)
    print('Result:')
    print('=' * 70)
    print(result)


def main():
    if len(sys.argv) < 2:
        print('Usage: sql_agent_demo.py <action> [args...]')
        print('Actions: info | list | describe <table> | sample <table> [limit] | query "<SQL>"')
        sys.exit(2)
    action = sys.argv[1]
    args = sys.argv[2:]
    run_simple_action(action, args)


if __name__ == '__main__':
    main()


