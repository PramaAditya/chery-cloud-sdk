"""Offline SDK-backed fixture used for first-run demonstrations and protocol tests."""
from pathlib import Path
import json
import time
from urllib.parse import urlsplit

from chery_vehicle_sdk import CheryClient, MemoryStore
from .config import Configuration, Profile
from .controller import Controller
from .agent import AgentAdapter

VIN = 'LAAAAAAAAAAAAAAAA'

class Response:
    status_code = 200
    def __init__(self, value): self.value = value
    def json(self): return self.value

class DemoHTTP:
    def __init__(self):
        self.air = '1'
        self.lock = '0'
        self.calls = []
        self.results = {}
    def request(self, method, url, **kwargs):
        path = urlsplit(url).path
        self.calls.append(path)
        if path.endswith('/car-manage/list'):
            return Response({'status': 200, 'data': [{'vin': VIN, 'platform': 0, 'vehicleName': '离线演示车辆',
                             'powerType': 2, 'airType': '1', 'vehicleTypeId': 'demo', 'autMethod': '0'}]})
        body = kwargs.get('json', {})
        if path == '/asd/v1/rt/data':
            return Response({'code': '000000', 'body': {'vin': VIN, 'airState': self.air, 'engineState': '0',
                    'doorLock': self.lock, 'electricitySurplus': '51', 'electricitymileage': '172',
                    'time': time.strftime('%Y-%m-%d %H:%M:%S'), 'lat': '31.2', 'lon': '121.5'}})
        if path == '/asd/v1/baseData/vehicle/permissions':
            return Response({'code': '000000', 'body': []})
        if path.startswith('/asd/v1/vehicle/drive/record'):
            return Response({'code': '000000', 'body': {'dataList': [], 'points': []}})
        if path == '/asd/v1/vehicle/control/result':
            return Response({'code': '000000', 'body': {'content': {'vin': VIN, 'data': self.results.get(body['seq'])}}})
        if path == '/asc/v1/vc/airControl': self.air = '0' if body.get('airControlType') == '1' else '1'
        elif path == '/asc/v1/vc/lockControl': self.lock = body.get('lockType', '0')
        elif path != '/asc/v1/vc/findCar': raise ValueError('Demo supports air, lock, unlock and find_car only')
        self.results[body['seq']] = {'seq': body['seq'], 'result': '2'}
        return Response({'code': 'A00079'})
    def close(self): pass

def create_demo(state_file, allow_control=False):
    profile = Profile('demo', 'chery', Path('unused-demo-session'), allow_control=allow_control)
    config = Configuration({'demo': profile}, Path(state_file), demo=True)
    store = MemoryStore()
    store.save({'version': 1, 'phone': '', 'device_id': 'demo-device', 'app': {'accessToken': 'demo-app'},
                'sdk': {'sdk_token': 'demo-sdk', 'userId': 'demo-user', 'dtspUserId': 'demo-dtsp'}})
    http = DemoHTTP()
    def factory(profile, session, store):
        from chery_vehicle_sdk import Session
        client = CheryClient(store=store, http=http)
        client.session = Session.from_cache(session)
        return client
    adapter = AgentAdapter(Controller(config, client_factory=factory, stores={'demo': store}))
    return adapter, http
