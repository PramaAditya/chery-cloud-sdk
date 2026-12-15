import json
from pathlib import Path
import unittest
import requests
from unittest.mock import patch
from chery_vehicle_sdk import CheryClient, Config, Session
from chery_vehicle_sdk.models import CommandTicket
from chery_vehicle_sdk.errors import AuthenticationError, CommandUncertain, ProtocolError, UnsupportedFeature
from chery_vehicle_sdk import dtsp
from test_sdk import FakeHTTP, Response, VIN, CONFIG

CAR = {"vin": VIN, "platform": 1, "vehicleTypeId": "model", "autMethod": "1,2"}


class DTSPTests(unittest.TestCase):
    def test_trip_helpers_reject_stsp_without_trip_request(self):
        def handler(method,url,args):
            self.assertTrue(url.endswith('/list'))
            return Response({'status':200,'data':[dict(CAR,platform=2)]})
        h=FakeHTTP(handler)
        c=CheryClient(config=CONFIG,http=h)
        c.session=Session(app={'accessToken':'synthetic-app'})
        with self.assertRaises(UnsupportedFeature):
            c.last_trip(VIN)
        self.assertEqual(len(h.calls),1)

    def test_trip_read_routes_and_user_scope(self):
        for method, leaf in [('trip_record_state','switchData'),('last_trip','lastTime'),('last_trip_detail','lastTimeDetailed')]:
            c,h=self.client({'points': []})
            self.assertEqual(getattr(c,method)(VIN), {'points': []})
            request=h.calls[-1]
            self.assertTrue(request[1].endswith('/vehicleTripRecord/'+leaf))
            payload=json.loads(request[2]['json']['data'])
            self.assertEqual(payload, {'vin':VIN, **({'userId':'dtsp-user'} if leaf=='switchData' else {})})

    def client(self, data):
        def handler(method, url, args):
            if url.endswith("/list"):
                return Response({"status": 200, "data": [CAR]})
            return Response({"resultCode": "200", "data": data})
        http = FakeHTTP(handler)
        c = CheryClient(config=CONFIG, http=http)
        c.session = Session(app={"accessToken": "synthetic-app"},
                            sdk={"sdk_token": "synthetic-sdk", "userId": "ntsp-user", "dtspUserId": "dtsp-user"})
        return c, http

    def test_signature_golden(self):
        result = dtsp.envelope({"vin": VIN}, "synthetic-app-id", "synthetic-secret", "0123456789abcdefghijklmnopqrstuv")
        self.assertEqual(result["sign"], "H9JKD0UPT/P1AIQK0YQBMWGOZXT96Y5XZTXRIPNRVVK=")
        self.assertEqual(result["data"], '{"vin":"LVVTEST0000000001"}')

    def test_state_and_headers_no_ntsp_credential(self):
        c, h = self.client(json.dumps({"vin": VIN, "doorLock": "0", "odometer": "7255"}))
        c.set_control_credential("opaque-synthetic")
        self.assertEqual(c.state().summary()["door_lock"], "locked")
        method, url, args = h.calls[-1]
        self.assertTrue(url.endswith(dtsp.STATE_PATH))
        self.assertEqual(json.loads(args["json"]["data"]), {"vin": VIN})
        self.assertEqual(args["headers"]["userId"], "dtsp-user")
        self.assertEqual(args["headers"]["access_token"], "synthetic-sdk")
        self.assertNotIn("Authorization", args["headers"])
        self.assertNotIn("x-Rc-Pwd", args["headers"])
        self.assertEqual(len(args["headers"]["nonce"]), 32)

    def test_server_sequence_submit_and_receipt(self):
        c, h = self.client({"seq": "server-sequence"})
        ticket = c.start_engine(minutes=15)
        self.assertEqual((ticket.seq, ticket.platform), ("server-sequence", 1))
        self.assertEqual(json.loads(h.calls[-1][2]["json"]["data"]),
                         {"userId": "dtsp-user", "vin": VIN, "engineState": "1", "engineTime": 15})
        c.http.handler = lambda *a: Response({"resultCode": "200", "data": {
            "vin": VIN, "seq": ticket.seq, "result": 0, "num": 1}})
        self.assertTrue(c.command_result(ticket).succeeded)
        self.assertEqual(json.loads(h.calls[-1][2]["json"]["data"]), {"vin": VIN, "seq": ticket.seq})
        self.assertTrue(h.calls[-1][1].endswith(dtsp.RESULT_PATH))

    def test_receipts_pending_failure_mismatch(self):
        ticket = CommandTicket(VIN, "server-sequence", "lock", platform=1)
        base = {"vin": VIN, "seq": ticket.seq, "result": 0}
        for changes in ({"num": 0}, {"asyncLater": 1}, {"seq": "other"}, {"vin": "LVVTEST0000000002"}, {"result": None}):
            self.assertFalse(dtsp.receipt({**base, **changes}, ticket).succeeded)
        self.assertEqual(dtsp.receipt({**base, "result": 1, "codeList": [{"code": 10}]}, ticket).status, "failed")
        self.assertTrue(dtsp.receipt(base, ticket).succeeded)

    def test_dtsp_air_wire(self):
        cases = json.loads(Path(__file__).with_name("control_vectors.json").read_text())["dtsp_air_cases"]
        self.assertTrue(cases)
        for row in cases:
            with self.subTest(params=row["params"]), patch.dict(CAR, row["vehicle"]):
                c, h = self.client({"seq": "air-seq"})
                params = row["params"].copy()
                ticket = c.submit_unverified("air", params, vin=VIN, allow_unverified=True)
                self.assertEqual(params, row["params"])
                self.assertEqual((ticket.platform, ticket.seq, len(h.calls)), (1, "air-seq", 2))
                self.assertTrue(h.calls[-1][1].endswith("/vehicleCommand/airState"))
                body = json.loads(h.calls[-1][2]["json"]["data"])
                self.assertEqual(body, {"vin": VIN, "userId": "dtsp-user", **row["expected"]})

    def test_translation_types_and_window_modes(self):
        for mode, expected in (("0", "0"), ("1", "3"), ("2", "1"), ("3", "2")):
            self.assertEqual(dtsp.translate("window", {"controlType": mode})[1], {"windowState": expected})
        self.assertEqual(dtsp.translate("air", {"airType": "0", "airControlType": "1", "times": "15",
                                                "temperature": "24", "mSeatHeating": "2"})[1],
                         {"airType": 0, "airState": 1, "airTime": "15", "airTemperature": "24", "dSeatHeatingState": "2"})
        self.assertEqual(dtsp.translate("find_car", {"controlType": 3})[1], {})

    def test_unsupported_never_submits(self):
        c, h = self.client({})
        for action, params in (("window", {"lfType": 1}), ("find_car", {"controlType": 1}),
                               ("air", {"airControlType": "1", "times": "15", "airVent": "1"}),
                               ("warm_power", {"switchState": "1"})):
            with self.assertRaises((UnsupportedFeature, ValueError)):
                c.submit_unverified(action, params, allow_unverified=True)
        with self.assertRaises(UnsupportedFeature):
            c.query_ntsp("/asd/v1/rt/data")
        self.assertTrue(all(url.endswith("/list") for _, url, _ in h.calls))

    def test_uncertain_no_retry_and_no_fabricated_sequence(self):
        c, h = self.client({})
        with self.assertRaises(CommandUncertain) as caught:
            c.lock()
        ticket = caught.exception.ticket
        self.assertEqual((ticket.platform, ticket.seq, ticket.accepted), (1, "", False))
        self.assertEqual(len(h.calls), 2)
        with self.assertRaises(ProtocolError):
            c.command_result(ticket)
        self.assertEqual(len(h.calls), 2)

    def test_permissions_body(self):
        c, h = self.client([])
        c.permissions()
        self.assertEqual(json.loads(h.calls[-1][2]["json"]["data"]),
                         {"vin": VIN, "vehicleTypeId": "model", "appRoleTypeList": [1, 2]})
        self.assertTrue(h.calls[-1][1].endswith(dtsp.PERMISSIONS_PATH))

    def test_platform2_requires_its_own_identity(self):
        c, h = self.client({})
        c.http.handler = lambda *a: Response({"status": 200, "data": [{**CAR, "platform": 2}]})
        with self.assertRaises(AuthenticationError): c.state()
        self.assertEqual(len(h.calls), 1)

class DTSPMessageTests(unittest.TestCase):
    def test_service_message_and_association(self):
        t = CommandTicket(VIN, 'message-seq', 'engine_start', platform=1)
        for value, expected in [('车内有钥匙，无法远控', '车内有钥匙，无法远控'), (None, ''), (12, '')]:
            b = dict(vin=VIN, seq=t.seq, result=1, codeMsg=value, codeList=[{'code':'12'}])
            result = dtsp.receipt(b,t)
            self.assertEqual((result.status,result.message,result.reasons), ('failed',expected,({'code':'12'},)))
            b['vin']='other'
            self.assertEqual(dtsp.receipt(b,t).message,'')
        self.assertEqual(dtsp.receipt(dict(vin=VIN,seq=t.seq,result=0),t).message,'')
