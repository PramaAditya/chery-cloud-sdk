"""Synthetic dispatch tests against the actual SDK method signatures."""
from pathlib import Path
import tempfile
import unittest
from unittest.mock import create_autospec, patch

from chery_vehicle_sdk import (CheryClient, CommandResult, CommandTicket, JetourSTSPClient,
    MemoryStore, Session, VehicleState, ZhiyunClient, ZhiyunSession, ZhiyunTicket, ZhiyunReceipt)
from chery_vehicle_mcp import AgentAdapter, Configuration, Controller
from chery_vehicle_mcp.config import Profile
from chery_vehicle_mcp.controller import hide
from chery_vehicle_mcp.demo import VIN


class ProviderTests(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        # No test in this file may reach real cloud HTTP.
        deny = patch('requests.sessions.Session.request', side_effect=AssertionError('Network forbidden'))
        deny.start(); self.addCleanup(deny.stop)

    def adapter(self, provider, platform=0, **options):
        cls = {'qq': CheryClient, 'chery': CheryClient, 'zhiyun': ZhiyunClient, 'jetour': JetourSTSPClient}[provider]
        client = create_autospec(cls, instance=True)
        if provider in ('qq', 'chery'):
            client.session = Session(app={'accessToken':'fixture-app'}, sdk={'sdk_token':'fixture-sdk','userId':'fixture-user'})
            session = client.session.to_cache()
        elif provider == 'zhiyun':
            session = ZhiyunSession('fixture-device','fixture-global')
            client.export_session.return_value = session
            session = session.to_dict()
        else:
            session = {'version':1,'sdk_token':'fixture-sdk','global_id':'fixture-user'}
        store = MemoryStore(); store.save(session)
        profile = Profile('test', provider, Path('unused'), allow_control=True, **options)
        config = Configuration({'test':profile}, Path(self.directory.name) / (provider+str(platform)+'.sqlite3'))
        controller = Controller(config, client_factory=lambda *args:client, stores={'test':store})
        adapter = AgentAdapter(controller); self.addCleanup(adapter.close)
        row = {'vin':VIN,'platform':platform,'vehicleName':'合成车辆'}
        client.vehicles.return_value = [row]
        client.permissions.return_value = []
        if provider == 'qq': client.qq_vehicles.return_value = [{'vinCode':VIN}]
        result = adapter.call_tool('list_vehicles', {'profile':'test'})
        self.assertTrue(result['ok'], result)
        vehicle = result['data']['vehicles'][0]['vehicle_id']
        return adapter, client, vehicle

    def submit(self, adapter, vehicle, action, parameters=None):
        return adapter.call_tool('control_vehicle', {'profile':'test','vehicle_id':vehicle,
            'action':action,'parameters':parameters or {},'request_id':'provider-test'})

    def receipt(self, adapter, result):
        self.assertTrue(result['ok'], result)
        value = adapter.call_tool('get_operation', {'profile':'test','operation_id':result['data']['operation_id']})
        self.assertTrue(value['ok'], value)
        self.assertEqual(value['data']['status'], 'success')

    def test_qq_vehicle_state_object_and_control(self):
        adapter, client, vehicle = self.adapter('qq')
        client.read_ntsp_state.return_value = VehicleState({'vin':VIN,'electricitySurplus':'51'})
        state = adapter.call_tool('get_vehicle_state', {'profile':'test','vehicle_id':vehicle})
        self.assertTrue(state['ok'], state)
        self.assertEqual(state['data']['summary']['battery_percent'], 51)
        client.qq_control.return_value = CommandTicket(VIN,'fixture-seq','air_off')
        client.command_result.return_value = CommandResult('success')
        result = self.submit(adapter, vehicle, 'air_off')
        client.qq_control.assert_called_once_with(VIN,'air_off')
        self.receipt(adapter, result)
        unsupported = adapter.call_tool('get_vehicle_permissions', {'profile':'test','vehicle_id':vehicle})
        self.assertEqual(unsupported['error']['code'], 'unsupported')

    def test_zhiyun_dispatch_and_original_ticket(self):
        adapter, client, vehicle = self.adapter('zhiyun')
        ticket = ZhiyunTicket(VIN,'fixture-seq','1105')
        client.submit.return_value = ticket
        client.receipt.return_value = ZhiyunReceipt('succeeded','0','成功',{})
        result = self.submit(adapter, vehicle, 'air_on', {'temperature':24,'minutes':5})
        client.submit.assert_called_once_with('air_on',VIN,credential='native_passwordless',pin=None,temperature=24,minutes=5)
        self.receipt(adapter, result)
        client.receipt.assert_called_once_with(ticket)

    def test_jetour_ntsp_local_password_and_ticket(self):
        adapter, client, vehicle = self.adapter('jetour',control_pin_env='TEST_CONTROL_PIN')
        client.submit_ntsp_command.return_value = CommandTicket(VIN,'fixture-seq','air',platform=0)
        client.command_result.return_value = CommandResult('success')
        with patch.dict('os.environ', {'TEST_CONTROL_PIN':'fixture-local-password'}):
            result = self.submit(adapter, vehicle, 'air', {'airControlType':'0'})
        client.verify_ntsp_control_password.assert_called_once_with(VIN,'fixture-local-password')
        client.submit_ntsp_command.assert_called_once_with(VIN,'air',{'airControlType':'0'})
        self.assertNotIn('fixture-local-password', str(result))
        self.receipt(adapter, result)

    def test_jetour_stsp_feature_and_model(self):
        adapter, client, vehicle = self.adapter('jetour',2,model_code='fixture-model')
        client.submit_feature.return_value = CommandTicket(VIN,'fixture-seq','fixture-feature',platform=2)
        client.command_result.return_value = CommandResult('success')
        result = self.submit(adapter,vehicle,'stsp:seat_heat',{'level':1})
        client.submit_feature.assert_called_once_with(VIN,'seat_heat',{'level':1},model_code='fixture-model',pcode='')
        self.receipt(adapter,result)

    def test_chery_dtsp_keeps_sdk_route_and_arguments(self):
        adapter, client, vehicle = self.adapter('chery',1)
        client.submit_unverified.return_value = CommandTicket(VIN,'fixture-seq','air',platform=1)
        client.command_result.return_value = CommandResult('success')
        result = self.submit(adapter,vehicle,'air',{'airControlType':'0'})
        client.submit_unverified.assert_called_once_with('air',{'airControlType':'0'},vin=VIN,allow_unverified=True)
        self.receipt(adapter,result)

    def test_redacts_nested_trip_coordinates_and_credential_names(self):
        result = hide({'records':[{'startLat':31.1,'endLongitude':121.1,'startAddress':'fixture',
                       'distance':12,'pcode_token':'fixture-credential','ownerName':'fixture-name'}]})
        self.assertEqual(result, {'records':[{'distance':12}]})
