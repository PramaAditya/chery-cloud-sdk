"""Generate synthetic trip contracts only; no real accounts or route points."""
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
fixture = {
    'schema_version': 1,
    'vin': 'LVVTEST0000000001',
    'zhiyun': {
        'global_id': 'synthetic-global-trip',
        'service': '973',
        'default_request': {'vin': 'LVVTEST0000000001', 'searchDateId': ''},
        'cursor_request': {'vin': 'LVVTEST0000000001', 'searchDateId': 'cursor-demo'},
        'vehicle': {'vin': 'LVVTEST0000000001', 'is_tracks_open': '1', 'dateList': []},
        'data': {'dateList': [
            {'date': '2026-12-11', 'curDate': '05', 'list': []},
            {'date': '2026-12-12', 'curDate': '06', 'list': [
                {'startTime': '08:10', 'endTime': '08:20', 'mileage': '3.2', 'distance': '10分钟',
                 'points': [{'lat': '0.000000', 'lon': '0.000000'}, {'lat': '0.000001', 'lon': '0.000001'}],
                 'unknownField': {'keep': True}},
                {'startTime': '09:10', 'endTime': '09:12', 'mileage': '0', 'distance': '2分钟', 'points': []},
            ]},
        ], 'unknownTopLevel': 'preserved'},
        'valid_empty_data': {'dateList': []},
        'valid_optional_lists': {'dateList': [{'date': '2026-12-11'}, {'date': '2026-12-12', 'list': None}]},
        'malformed_data': [None, [], {}, {'dateList': None}, {'dateList': {}}, {'dateList': [None]},
                           {'dateList': [{'list': {}}]}, {'dateList': [{'list': [None]}]}],
    },
}
fixture['ntsp'] = {
    'routes': {'state': '/asd/v1/vehicle/drive/record/state',
               'week': '/asd/v1/vehicle/drive/record',
               'last': '/asd/v1/vehicle/drive/record/last',
               'detail': '/asd/v1/vehicle/drive/record/last/detail'},
    'request': {'vin': fixture['vin']},
    'data': {'state': {'switchState': 0, 'positionSwitchState': 1},
             'week': {'dataList': [], 'unknown': True},
             'last': {'mileage': '3.2', 'distance': '10分钟'},
             'detail': {'distance': '10分钟', 'mileage': '3.2',
                        'points': [{'lat': '0.000000', 'lon': '0.000000'}, {'lat': '0.000001', 'lon': '0.000001'}]}},
}
paths = ['protocol/trip_vectors.json', 'python/tests/trip_vectors.json', 'go/testdata/trip_vectors.json',
         'php/tests/trip_vectors.json', 'apple/Tests/CheryVehicleSDKTests/trip_vectors.json',
         'android/src/test/resources/trip_vectors.json', 'harmony/tests/trip_vectors.json']
data = json.dumps(fixture, ensure_ascii=False, indent=2) + '\n'
for path in paths:
    target = ROOT / path
    if '--check' in sys.argv:
        if not target.exists() or target.read_text() != data:
            raise SystemExit('Outdated trip fixture: ' + path)
    else:
        target.write_text(data)
print('Checked seven trip fixtures' if '--check' in sys.argv else 'Generated seven trip fixtures')
