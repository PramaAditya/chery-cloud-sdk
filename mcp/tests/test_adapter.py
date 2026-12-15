import contextlib
from dataclasses import replace
from io import StringIO
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import requests
from chery_vehicle_sdk import MemoryStore
from chery_vehicle_mcp import AgentAdapter, Controller, Configuration
from chery_vehicle_mcp.cli import main
from chery_vehicle_mcp.config import AdapterError
from chery_vehicle_mcp.demo import create_demo, VIN, Response

class AdapterTests(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.path = Path(self.directory.name)
        self.adapter, self.http = create_demo(self.path / 'operations.sqlite3', True)
        result = self.adapter.call_tool('list_vehicles', {'profile': 'demo'})
        self.assertTrue(result['ok'])
        self.vehicle = result['data']['vehicles'][0]['vehicle_id']

    def tearDown(self):
        self.adapter.close()
        self.directory.cleanup()

    def call(self, name, **args):
        return self.adapter.call_tool(name, {'profile': 'demo', **args})

    def control(self, request_id='one', **kwargs):
        return self.call('control_vehicle', vehicle_id=self.vehicle, action='air',
                         parameters={'airControlType': '0'}, request_id=request_id, **kwargs)

    def commands(self): return sum(path.startswith('/asc/') for path in self.http.calls)

    def test_default_readonly_and_profile_discovery_does_not_load_credentials(self):
        adapter, http = create_demo(self.path / 'readonly.sqlite3')
        self.assertNotIn('control_vehicle', adapter.names)
        self.assertNotIn('get_vehicle_location', adapter.names)
        result = adapter.call_tool('list_profiles', {})
        self.assertTrue(result['ok'])
        self.assertEqual(http.calls, [])
        self.assertEqual(adapter.controller.runtimes, {})
        self.assertFalse(adapter.call_tool('control_vehicle', {})['ok'])

    def test_control_annotation_and_schemas(self):
        tools = {v['name']: v for v in self.adapter.list_tools()}
        self.assertTrue(tools['control_vehicle']['annotations']['destructiveHint'])
        self.assertFalse(tools['control_vehicle']['annotations']['readOnlyHint'])
        self.assertTrue(tools['get_vehicle_state']['annotations']['readOnlyHint'])
        self.assertFalse(tools['control_vehicle']['inputSchema']['additionalProperties'])

    def test_vehicle_handles_and_raw_state_hide_private_fields(self):
        result = self.call('get_vehicle_state', vehicle_id=self.vehicle, include_raw=True)
        self.assertTrue(result['ok'])
        text = json.dumps(result)
        for value in (VIN, 'demo-sdk', 'demo-app', 'demo-user'):
            self.assertNotIn(value, text)
        raw = result['data']['raw']
        self.assertNotIn('lat', raw); self.assertNotIn('lon', raw); self.assertNotIn('vin', raw)
        self.assertEqual(result['data']['summary']['battery_percent'], 51)

    def test_schema_rejects_unexpected_fields_and_coercion(self):
        for args in ({'profile':'demo','vehicle_id':self.vehicle,'password':'no'},
                     {'profile':'demo','vehicle_id':self.vehicle,'include_raw':'true'}):
            result = self.adapter.call_tool('get_vehicle_state', args)
            self.assertFalse(result['ok']); self.assertEqual(result['error']['code'], 'invalid_parameters')
        self.assertEqual(self.commands(), 0)

    def test_permissions_and_selected_control_schema(self):
        self.assertTrue(self.call('get_vehicle_permissions', vehicle_id=self.vehicle)['ok'])
        catalog = self.call('get_control_catalog', vehicle_id=self.vehicle, action='air')['data']['catalog']
        self.assertEqual(catalog['action'], 'air')
        self.assertEqual(catalog['schema']['path'], '/asc/v1/vc/airControl')
        compact = self.call('get_control_catalog', vehicle_id=self.vehicle)['data']['catalog']
        self.assertEqual(len(compact['actions']), 53)

    def test_accepted_is_distinct_from_success_and_receipt_never_resubmits(self):
        result = self.control()
        self.assertTrue(result['ok']); self.assertEqual(result['data']['status'], 'accepted')
        operation = result['data']['operation_id']
        result = self.call('get_operation', operation_id=operation)
        self.assertTrue(result['ok']); self.assertEqual(result['data']['status'], 'success')
        self.assertEqual(self.commands(), 1)
        self.assertTrue(self.call('get_operation', operation_id=operation)['ok'])
        self.assertEqual(self.commands(), 1)

    def test_request_id_deduplicates_before_and_after_receipt(self):
        first = self.control()['data']
        self.assertEqual(self.control()['data']['operation_id'], first['operation_id'])
        self.assertEqual(self.commands(), 1)
        self.call('get_operation', operation_id=first['operation_id'])
        self.assertEqual(self.control()['data']['status'], 'success')
        self.assertEqual(self.commands(), 1)

    def test_request_id_cannot_change_intent(self):
        self.control()
        result = self.call('control_vehicle', vehicle_id=self.vehicle, action='air',
                           parameters={'airControlType':'1','times':'10','temperature':'24'}, request_id='one')
        self.assertFalse(result['ok']); self.assertEqual(result['error']['code'], 'request_conflict')
        self.assertEqual(self.commands(), 1)

    def test_unresolved_operation_blocks_another_command(self):
        self.control()
        result = self.control(request_id='second')
        self.assertFalse(result['ok']); self.assertEqual(result['error']['code'], 'unresolved_operation')
        self.assertEqual(self.commands(), 1)

    def test_lost_response_keeps_original_ticket_and_no_retry(self):
        original = self.http.request
        def lost(method, url, **kwargs):
            result = original(method, url, **kwargs)
            if '/asc/' in url: raise requests.ConnectionError('sensitive fixture transport detail')
            return result
        self.http.request = lost
        result = self.control()
        self.assertTrue(result['ok']); self.assertEqual(result['data']['status'], 'uncertain')
        self.assertEqual(self.commands(), 1)
        self.http.request = original
        receipt = self.call('get_operation', operation_id=result['data']['operation_id'])
        self.assertEqual(receipt['data']['status'], 'success')
        self.assertEqual(self.commands(), 1)

    def test_restart_restores_journal_without_replay(self):
        first = self.control()['data']
        previous = self.adapter.controller
        self.adapter.close()
        self.adapter = AgentAdapter(Controller(previous.config, client_factory=previous.factory, stores=previous.stores))
        blocked = self.control(request_id='restart-command')
        self.assertEqual(blocked['error']['code'], 'unresolved_operation')
        receipt = self.call('get_operation', operation_id=first['operation_id'])
        self.assertEqual(receipt['data']['status'], 'success')
        self.assertEqual(self.commands(), 1)

    def test_prepared_without_sequence_stays_blocked_until_operator_check(self):
        rt = self.adapter.controller.runtime('demo')
        operation, _ = self.adapter.controller.journal.reserve('demo', rt.account, self.vehicle, 'air', None, 'fixture')
        result = self.call('get_operation', operation_id=operation['id'])
        self.assertEqual(result['data']['status'], 'prepared')
        self.assertFalse(self.control()['ok'])
        self.assertEqual(self.commands(), 0)

    def test_changed_account_cannot_read_previous_operation(self):
        first = self.control()['data']
        previous = self.adapter.controller
        session = previous.stores['demo'].load()
        session['sdk']['userId'] = 'different-account'
        store = MemoryStore(); store.save(session)
        self.adapter = AgentAdapter(Controller(previous.config, client_factory=previous.factory, stores={'demo':store}))
        result = self.call('get_operation', operation_id=first['operation_id'])
        self.assertFalse(result['ok']); self.assertEqual(result['error']['code'], 'operation_not_found')
        self.assertEqual(self.call('list_operations')['data']['operations'], [])

    def test_private_tool_parameters_rejected_before_control(self):
        for params in ({'vin':VIN}, {'password':'secret'}, {'nested':{'accessToken':'secret'}}):
            result = self.call('control_vehicle', vehicle_id=self.vehicle, action='air', parameters=params)
            self.assertFalse(result['ok']); self.assertEqual(result['error']['code'], 'local_credentials_required')
        self.assertEqual(self.commands(), 0)

    def test_invalid_sdk_parameters_do_not_leave_active_reservation(self):
        result = self.call('control_vehicle', vehicle_id=self.vehicle, action='air',
                           parameters={'airControlType':'1','times':10}, request_id='bad')
        self.assertFalse(result['ok']); self.assertEqual(self.commands(), 0)
        self.assertTrue(self.control()['ok'])

    def test_unknown_vehicle_and_journal_permissions(self):
        result = self.call('control_vehicle', vehicle_id='v_unknown', action='lock', parameters={'lockType':'0'})
        self.assertFalse(result['ok']); self.assertEqual(self.commands(), 0)
        self.assertEqual(self.adapter.controller.journal.path.stat().st_mode & 0o777, 0o600)

    def test_location_requires_operator_option(self):
        result = self.call('get_vehicle_location', vehicle_id=self.vehicle)
        self.assertFalse(result['ok'])
        old = self.adapter.controller
        p = replace(old.config.profiles['demo'], allow_location=True)
        cfg = Configuration({'demo':p}, old.config.state_file, demo=True)
        self.adapter = AgentAdapter(Controller(cfg, client_factory=old.factory, stores=old.stores))
        result = self.call('get_vehicle_location', vehicle_id=self.vehicle)
        self.assertTrue(result['ok']); self.assertEqual(result['data']['latitude'], 31.2)

    def test_config_and_local_encrypted_session_import(self):
        config = self.path / 'profiles.json'
        with contextlib.redirect_stdout(StringIO()): self.assertEqual(main(['init','--config',str(config)]), 0)
        cfg = Configuration.from_file(config)
        session = self.adapter.controller.stores['demo'].load()
        source = self.path / 'input.json'; source.write_text(json.dumps(session))
        with patch.dict(os.environ, {'CHERY_MCP_PASSPHRASE':'synthetic local encryption phrase'}):
            with contextlib.redirect_stdout(StringIO()):
                self.assertEqual(main(['import-session','--config',str(config),'--profile','car','--input',str(source)]), 0)
            value = cfg.profiles['car'].store().load()
            self.assertEqual(value['sdk']['sdk_token'], 'demo-sdk')
        self.assertNotIn(b'demo-sdk', (self.path / 'car.session.enc').read_bytes())

    def test_config_boolean_and_unknown_fields_rejected(self):
        path = self.path / 'profiles.json'
        for override in ({'allow_control':'true'}, {'sdk_token':'do-not-accept-inline'}):
            path.write_text(json.dumps({'profiles':{'car':{'provider':'chery','session_file':'x.enc',**override}}}))
            with self.assertRaises(AdapterError): Configuration.from_file(path)

    def test_trips_are_read_only_and_no_global_network_access(self):
        with patch('requests.Session.request', side_effect=AssertionError('Unexpected real network')):
            result = self.call('get_trip_records', vehicle_id=self.vehicle)
            self.assertTrue(result['ok']); self.assertEqual(result['data']['kind'], 'week')
        self.assertEqual(self.commands(), 0)
