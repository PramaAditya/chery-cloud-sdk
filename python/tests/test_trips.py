import copy
import json
import unittest
from pathlib import Path

from chery_vehicle_sdk import CheryClient, Session, ZhiyunClient, ZhiyunError, ZhiyunSession
from chery_vehicle_sdk.errors import AuthenticationError, BusinessError, ProtocolError, UnsupportedFeature
from test_sdk import CONFIG, FakeHTTP, Response
from test_zhiyun import HTTP


VECTORS = json.loads(Path(__file__).with_name('trip_vectors.json').read_text())
VIN = VECTORS['vin']
Z = VECTORS['zhiyun']
N = VECTORS['ntsp']


class ZhiyunTripTests(unittest.TestCase):
    def client(self, data=None, *, cars=None, reply=None):
        h = HTTP([
            {'resultCode': '0200', 'data': {'vehicleList': [Z['vehicle']] if cars is None else cars}},
            {'resultCode': '0200', 'data': data} if reply is None else reply,
        ])
        return ZhiyunClient(ZhiyunSession('synthetic-trip-device', Z['global_id']), h), h

    def test_tree_not_vehicle_metadata_and_exact_request(self):
        source = copy.deepcopy(Z['data'])
        c, h = self.client(source)
        result = c.trip_records(VIN)
        self.assertEqual(result, source)
        result['dateList'].clear()
        self.assertEqual(source, Z['data'])
        bodies = [call[1]['json'] for call in h.calls]
        self.assertEqual([b['serviceType'] for b in bodies], ['900', '973'])
        self.assertEqual(bodies[-1]['data'], Z['default_request'])
        self.assertTrue(all(b['globalId'] == Z['global_id'] for b in bodies))
        self.assertEqual(set(bodies[-1]['data']), {'vin', 'searchDateId'})

    def test_cursor_empty_and_optional_day_lists(self):
        for data in (Z['valid_empty_data'], Z['valid_optional_lists']):
            c, h = self.client(data)
            self.assertEqual(c.trip_records(VIN, 'cursor-demo'), data)
            self.assertEqual(h.calls[-1][1]['json']['data'], Z['cursor_request'])

    def test_invalid_input_precedes_network(self):
        invalid = [(v, '') for v in (None, True, '', VIN.lower(), VIN[:-1], VIN[:-1] + 'I')]
        invalid += [(VIN, v) for v in (None, False, 2, ' ', 'a b', '\n', '\x7f', '中', 'x' * 129)]
        for vin, cursor in invalid:
            c, h = self.client()
            with self.subTest(vin=vin, cursor=cursor), self.assertRaises(ZhiyunError) as caught:
                c.trip_records(vin, cursor)
            self.assertEqual(caught.exception.kind, 'invalid_input')
            self.assertEqual(h.calls, [])

    def test_unique_current_binding_required(self):
        for cars in ([], [{'vin': 'LVVTEST0000000002'}], [Z['vehicle'], Z['vehicle']]):
            c, h = self.client(Z['data'], cars=cars)
            with self.assertRaises(ZhiyunError) as caught:
                c.trip_records(VIN)
            self.assertEqual(caught.exception.kind, 'invalid_input')
            self.assertEqual(len(h.calls), 1)

    def test_malformed_success_is_protocol_error(self):
        for data in Z['malformed_data']:
            c, h = self.client(data)
            with self.subTest(data=data), self.assertRaises(ZhiyunError) as caught:
                c.trip_records(VIN)
            self.assertEqual(caught.exception.kind, 'protocol')
            self.assertEqual(len(h.calls), 2)

    def test_business_errors_not_empty_or_retried(self):
        for code in ('0204', '0406'):
            c, h = self.client(reply={'resultCode': code, 'resultMsg': 'synthetic trip error'})
            with self.assertRaises(ZhiyunError) as caught:
                c.trip_records(VIN)
            self.assertEqual(caught.exception.code, code)
            self.assertEqual(len(h.calls), 2)
            self.assertEqual(c.export_session().global_id, '' if code == '0406' else Z['global_id'])

    def test_failed_binding_query_never_sends_trip(self):
        h = HTTP([{'resultCode': '0406'}])
        c = ZhiyunClient(ZhiyunSession('synthetic-trip-device', Z['global_id']), h)
        with self.assertRaises(ZhiyunError):
            c.trip_records(VIN)
        self.assertEqual(len(h.calls), 1)
        self.assertEqual(c.export_session().global_id, '')


class CheryTripTests(unittest.TestCase):
    def client(self, platform=0, *, data=None, cars=None, reply=None, dtsp_user=None):
        def handle(method, url, args):
            if url.endswith('/list'):
                return Response({'status': 200, 'data': [{'vin': VIN, 'platform': platform}] if cars is None else cars})
            if reply is not None:
                return Response(reply)
            if platform in (1, '1', 1.0) and not isinstance(platform, bool):
                return Response({'resultCode': '200', 'data': data})
            return Response({'code': '000000', 'body': data})
        h = FakeHTTP(handle)
        c = CheryClient(config=CONFIG, http=h)
        c.session = Session(app={'accessToken': 'synthetic-trip-app'},
                            sdk={'sdk_token': 'synthetic-trip-sdk', 'userId': 'synthetic-ntsp-user',
                                 **({'dtspUserId': dtsp_user} if dtsp_user else {})})
        return c, h

    def test_native_four_routes_without_dtsp_identity(self):
        methods = {'state': 'trip_record_state', 'week': 'trip_records',
                   'last': 'last_trip', 'detail': 'last_trip_detail'}
        for platform in (0, '0', 0.0):
            for kind, method in methods.items():
                c, h = self.client(platform, data=N['data'][kind])
                with self.subTest(platform=platform, method=method):
                    self.assertEqual(getattr(c, method)(VIN), N['data'][kind])
                    self.assertEqual(len(h.calls), 2)
                    self.assertEqual(h.calls[-1][1], CONFIG.ntsp_base + N['routes'][kind])
                    self.assertEqual(h.calls[-1][2]['json'], N['request'])
                    self.assertEqual(h.calls[-1][2]['headers']['userId'], 'synthetic-ntsp-user')
                    self.assertNotIn('x-Rc-Pwd', h.calls[-1][2]['headers'])

    def test_dtsp_original_routes_and_identity(self):
        for platform in (1, '1', 1.0):
            for method, leaf in (('trip_record_state', 'switchData'), ('last_trip', 'lastTime'),
                                 ('last_trip_detail', 'lastTimeDetailed')):
                c, h = self.client(platform, data={'points': []}, dtsp_user='synthetic-dtsp-user')
                self.assertEqual(getattr(c, method)(VIN), {'points': []})
                self.assertTrue(h.calls[-1][1].endswith('/vehicleTripRecord/' + leaf))
                body = json.loads(h.calls[-1][2]['json']['data'])
                self.assertEqual(body, {'vin': VIN, **({'userId': 'synthetic-dtsp-user'} if leaf == 'switchData' else {})})
                self.assertEqual(h.calls[-1][2]['headers']['userId'], 'synthetic-dtsp-user')
                self.assertNotIn('Authorization', h.calls[-1][2]['headers'])
            c, h = self.client(platform, dtsp_user='synthetic-dtsp-user')
            with self.assertRaises(UnsupportedFeature):
                c.trip_records(VIN)
            self.assertEqual(len(h.calls), 1)

    def test_bad_platform_and_selection_send_no_native_query(self):
        for platform in (None, True, False, 2, '2', 0.5, 'unknown'):
            for method in ('trip_record_state', 'last_trip', 'last_trip_detail', 'trip_records'):
                c, h = self.client(platform)
                with self.assertRaises(UnsupportedFeature):
                    getattr(c, method)(VIN)
                self.assertEqual(len(h.calls), 1)
        for cars in ([], [{'vin': 'LVVTEST0000000002', 'platform': 0}],
                     [{'vin': VIN, 'platform': 0}] * 2):
            c, h = self.client(cars=cars)
            with self.assertRaises(ValueError):
                c.trip_records(VIN)
            self.assertEqual(len(h.calls), 1)
        c, h = self.client(cars=[{'vin': 'invalid-vin', 'platform': 0}])
        with self.assertRaises(ProtocolError):
            c.trip_records()
        self.assertEqual(len(h.calls), 1)

    def test_native_raw_shapes_and_decoding(self):
        for body, expected in ((None, None), ([], []), ({}, {}),
                               ('[{"synthetic":true}]', [{'synthetic': True}])):
            c, h = self.client(data=body)
            self.assertEqual(c.trip_records(), expected)
            self.assertEqual(len(h.calls), 2)

    def test_native_error_never_falls_back_or_changes_identity(self):
        c, h = self.client(reply={'code': 'A00088', 'message': 'synthetic trip denied'},
                           dtsp_user='synthetic-other-protocol-user')
        with self.assertRaises(BusinessError) as caught:
            c.last_trip(VIN)
        self.assertEqual(caught.exception.code, 'A00088')
        self.assertEqual(len(h.calls), 2)
        self.assertTrue(h.calls[-1][1].endswith(N['routes']['last']))
        self.assertEqual(h.calls[-1][2]['json'], {'vin': VIN})
        self.assertEqual(c.session.sdk['userId'], 'synthetic-ntsp-user')

    def test_dtsp_recording_state_requires_current_dtsp_user(self):
        c, h = self.client(1, data={})
        with self.assertRaises(AuthenticationError):
            c.trip_record_state(VIN)
        self.assertEqual(len(h.calls), 1)
