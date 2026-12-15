import asyncio
from pathlib import Path
import sys
import tempfile
import unittest

from mcp import ClientSession
from mcp.client.stdio import StdioServerParameters, stdio_client

class StdioTests(unittest.TestCase):
    def test_real_stdio_handshake_and_readonly_tools(self):
        asyncio.run(self.readonly())

    async def readonly(self):
        with tempfile.TemporaryDirectory() as directory:
            server = StdioServerParameters(command=sys.executable, args=['-m','chery_vehicle_mcp','serve','--demo',
                                           '--state-file',str(Path(directory)/'operations.sqlite3')])
            async with stdio_client(server) as streams:
                async with ClientSession(*streams) as client:
                    info = await client.initialize()
                    self.assertEqual(info.server_info.name, 'chery-vehicle')
                    tools = {t.name:t for t in (await client.list_tools()).tools}
                    self.assertNotIn('control_vehicle', tools)
                    self.assertTrue(tools['get_vehicle_state'].annotations.read_only_hint)
                    result = await client.call_tool('list_vehicles', {'profile':'demo'})
                    self.assertFalse(result.is_error)
                    vehicle = result.structured_content['data']['vehicles'][0]['vehicle_id']
                    state = await client.call_tool('get_vehicle_state', {'profile':'demo','vehicle_id':vehicle})
                    self.assertEqual(state.structured_content['data']['summary']['battery_percent'], 51)
                    resources = await client.list_resources()
                    self.assertTrue(any(str(r.uri)=='chery://agent-guide' for r in resources.resources))

    def test_real_stdio_control_and_duplicate_id(self):
        asyncio.run(self.controls())

    async def controls(self):
        with tempfile.TemporaryDirectory() as directory:
            server = StdioServerParameters(command=sys.executable, args=['-m','chery_vehicle_mcp','serve','--demo',
                         '--allow-control','--state-file',str(Path(directory)/'operations.sqlite3')])
            async with stdio_client(server) as streams:
                async with ClientSession(*streams) as client:
                    await client.initialize()
                    tools = {t.name:t for t in (await client.list_tools()).tools}
                    self.assertTrue(tools['control_vehicle'].annotations.destructive_hint)
                    cars = await client.call_tool('list_vehicles', {'profile':'demo'})
                    vehicle = cars.structured_content['data']['vehicles'][0]['vehicle_id']
                    args = {'profile':'demo','vehicle_id':vehicle,'action':'air','parameters':{'airControlType':'0'},'request_id':'stdio-test'}
                    result = await client.call_tool('control_vehicle', args)
                    self.assertFalse(result.is_error)
                    identifier = result.structured_content['data']['operation_id']
                    receipt = await client.call_tool('get_operation', {'profile':'demo','operation_id':identifier})
                    self.assertEqual(receipt.structured_content['data']['status'], 'success')
                    duplicate = await client.call_tool('control_vehicle', args)
                    self.assertEqual(duplicate.structured_content['data']['operation_id'], identifier)
                    bad = await client.call_tool('control_vehicle', {**args,'action':'unlock'})
                    self.assertTrue(bad.is_error)
                    self.assertEqual(bad.structured_content['error']['code'], 'request_conflict')
