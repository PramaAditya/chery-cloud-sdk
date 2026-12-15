import functools
import inspect
import json
from importlib.resources import files

import anyio
from mcp.server.mcpserver import MCPServer
from mcp.types import CallToolResult, TextContent, ToolAnnotations

from . import __version__

def create_server(adapter):
    instructions = files('chery_vehicle_mcp').joinpath('AGENT.md').read_text()
    server = MCPServer('chery-vehicle', version=__version__, instructions=instructions, log_level='WARNING')
    for tool in adapter.list_tools():
        name = tool['name']
        function = getattr(adapter.controller, name)
        def wrap(name, function):
            @functools.wraps(function)
            async def invoke(**arguments):
                result = await anyio.to_thread.run_sync(functools.partial(adapter.call_tool, name, arguments))
                return CallToolResult(isError=not result['ok'], structuredContent=result,
                                      content=[TextContent(type='text', text=json.dumps(result, ensure_ascii=False))])
            invoke.__signature__ = inspect.signature(function)
            return invoke
        server.add_tool(wrap(name, function), name=name, description=tool['description'],
                        annotations=ToolAnnotations(**tool['annotations']), structured_output=False)
    @server.resource('chery://agent-guide')
    def guide() -> str:
        return instructions
    return server
