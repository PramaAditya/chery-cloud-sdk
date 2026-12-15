"""Shared business operations for MCP clients and agent frameworks."""
from dataclasses import asdict, dataclass
from pathlib import Path
import hashlib
import json
import math
import re
import threading

from chery_vehicle_sdk import (CheryClient, Session, VehicleState, CommandTicket, ZhiyunClient,
    ZhiyunSession, ZhiyunTicket, ZhiyunError, BusinessError, AuthenticationError, CommandUncertain,
    CommandTimeout, ProtocolError, UnsupportedFeature, TransportError, control_catalog,
    stsp_feature_catalog, vehicle_health, vehicle_profile, normalize_zhiyun_state,
    normalize_jetour_stsp_state, jetour_client_from_session)

from .config import AdapterError
from .journal import Journal, ACTIVE

PRIVATE_KEYS = {'vin', 'vincode', 'licenseplate', 'licensenum', 'platenumber', 'phone', 'mobile', 'telephone',
    'account', 'userid', 'dtspuserid', 'stspuserid', 'globalid', 'deviceid', 'devicetoken', 'token',
    'accesstoken', 'refreshtoken', 'sdktoken', 'sdkrefreshtoken', 'appsecret', 'password', 'passwd',
    'pcode', 'pcodetoken', 'pin', 'safepasswd', 'pwdtoken', 'seq', 'sequence', 'sendid', 'iccid', 'sn', 'hostname',
    'ownername', 'owner', 'accountname', 'username', 'realname', 'idcard', 'idcardno', 'licensenumber'}
LOCATION_KEYS = {'lat', 'lon', 'lng', 'latitude', 'longitude', 'points', 'location', 'address', 'position', 'gps', 'route', 'geohash'}

def key_name(value):
    return re.sub(r'[^a-z0-9]', '', value.lower())

def is_location_key(value):
    name = key_name(str(value))
    return name in LOCATION_KEYS or bool(re.fullmatch(
        r'(?:start|end|begin|dest|destination|current|vehicle|car|parking|park|gps)(?:lat|lon|lng|latitude|longitude|address|location|position|coordinates)', name))

def hide(value, secrets=(), include_location=False):
    if isinstance(value, dict):
        return {k: hide(v, secrets, include_location) for k, v in value.items()
                if key_name(str(k)) not in PRIVATE_KEYS and (include_location or not is_location_key(k))}
    if isinstance(value, (list, tuple)):
        return [hide(v, secrets, include_location) for v in value]
    if isinstance(value, str):
        for secret in secrets:
            if len(secret) >= 4: value = value.replace(secret, '[redacted]')
        value = re.sub(r'(?:NTSP)?eyJ[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+', '[token]', value)
        value = re.sub(r'(?<![A-Z0-9])[A-HJ-NPR-Z0-9]{17}(?![A-Z0-9])', '[vin]', value)
        value = re.sub(r'(?<!\d)1\d{10}(?!\d)', '[phone]', value)
        value = re.sub(r'[\u4e00-\u9fff][A-Z][A-Z0-9]{5,6}', '[plate]', value)
        return value
    if isinstance(value, float) and not math.isfinite(value): return None
    return value

def secret_values(value):
    result = []
    if isinstance(value, dict):
        for key, item in value.items():
            if key_name(key) in PRIVATE_KEYS and isinstance(item, str): result.append(item)
            result.extend(secret_values(item))
    return result

def account_id(profile, session):
    sdk = session.get('sdk') or {}
    identity = session.get('phone') or sdk.get('userId') or session.get('global_id')
    if not identity:
        token = session.get('sdk_token') or sdk.get('sdk_token') or (session.get('app') or {}).get('accessToken', '')
        try:
            import base64
            part = token.split('.')[1]
            claims = json.loads(base64.urlsafe_b64decode(part + '=' * (-len(part) % 4)))
            identity = claims.get('user_name') or claims.get('sub')
        except (ValueError, IndexError, TypeError): pass
        identity = identity or token
    if not identity: raise AdapterError('invalid_session', '会话没有可用的账号标识，请在本地重新登录 SDK。')
    return hashlib.sha256((profile.provider + '\0' + str(identity)).encode()).hexdigest()

@dataclass
class Runtime:
    profile: object
    client: object
    store: object
    account: str
    secrets: list

class Controller:
    def __init__(self, configuration, *, client_factory=None, stores=None):
        self.config = configuration
        self.journal = Journal(configuration.state_file)
        self.factory = client_factory
        self.stores = stores or {}
        self.runtimes = {}
        self.lock = threading.RLock()

    @property
    def control_enabled(self):
        return any(p.allow_control for p in self.config.profiles.values())

    @property
    def location_enabled(self):
        return any(p.allow_location for p in self.config.profiles.values())

    def runtime(self, name):
        if name not in self.config.profiles: raise AdapterError('profile_not_found', '没有找到该本地账号配置。')
        if name in self.runtimes: return self.runtimes[name]
        profile = self.config.profiles[name]
        store = self.stores.get(name) or profile.store()
        session = store.load()
        if not session: raise AdapterError('login_required', '加密会话为空，请先在本地导入 SDK 会话。')
        if self.factory:
            client = self.factory(profile, session, store)
        elif profile.provider in ('chery', 'qq'):
            client = CheryClient(store=store)
            client.session = Session.from_cache(session)
        elif profile.provider == 'zhiyun':
            client = ZhiyunClient(ZhiyunSession.from_dict(session))
        else:
            client = jetour_client_from_session(session)
        runtime = Runtime(profile, client, store, account_id(profile, session), secret_values(session))
        self.runtimes[name] = runtime
        return runtime

    def persist(self, runtime):
        client = runtime.client
        if runtime.profile.provider in ('chery', 'qq'): value = client.session.to_cache()
        elif runtime.profile.provider == 'zhiyun': value = client.export_session().to_dict()
        else: return
        runtime.store.save(value)

    def clean(self, runtime, value, include_location=False):
        self.refresh_secrets(runtime)
        return hide(value, runtime.secrets, include_location)

    def refresh_secrets(self, runtime):
        if runtime.profile.provider in ('chery', 'qq'):
            runtime.secrets.extend(v for v in secret_values(runtime.client.session.to_cache()) if v not in runtime.secrets)

    def vehicles(self, runtime):
        provider = runtime.profile.provider
        rows = runtime.client.qq_vehicles() if provider == 'qq' else runtime.client.vehicles()
        if not isinstance(rows, list): raise ProtocolError('Invalid vehicle list')
        found = {}
        for row in rows:
            vin = row.get('vinCode') if provider == 'qq' else row.get('vin')
            if not isinstance(vin, str) or not re.fullmatch(r'[A-HJ-NPR-Z0-9]{17}', vin):
                raise ProtocolError('Vehicle list contains an invalid VIN')
            if vin in found: raise ProtocolError('Vehicle list contains duplicate VINs')
            found[vin] = dict(row, vin=vin)
        if provider == 'qq':
            for vin in runtime.profile.allowed_vins:
                found.setdefault(vin, {'vin': vin, 'vehicleName': '本地指定的已授权 QQ 车辆', 'source': 'operator_config'})
        if runtime.profile.allowed_vins:
            found = {vin: row for vin, row in found.items() if vin in runtime.profile.allowed_vins}
        result = {}
        for vin, row in found.items():
            vehicle = 'v_' + hashlib.sha256((runtime.profile.name + '\0' + vin).encode()).hexdigest()[:16]
            if vehicle in result: raise ProtocolError('Vehicle handle collision')
            result[vehicle] = row
        return result

    def resolve(self, runtime, vehicle_id):
        row = self.vehicles(runtime).get(vehicle_id)
        if row is None: raise AdapterError('vehicle_not_found', '当前账号车辆列表中没有该 vehicle_id，请重新获取车辆列表。')
        return row

    def list_profiles(self) -> dict:
        """列出本地账号别名和启用能力，不读取或返回凭证。"""
        return {'profiles': [{'profile': p.name, 'provider': p.provider, 'allow_control': p.allow_control,
                             'allow_location': p.allow_location} for p in self.config.profiles.values()], 'demo': self.config.demo}

    def list_vehicles(self, profile: str) -> dict:
        """查询账号有权使用的车辆，返回后续工具需要的 vehicle_id。"""
        rt = self.runtime(profile)
        rows = self.vehicles(rt)
        return {'vehicles': [{'vehicle_id': key, 'vin_suffix': row['vin'][-4:],
                 'name': self.clean(rt, str(row.get('vehicleName') or row.get('carName') or row.get('modelName') or '我的车辆'))[:100],
                 'platform': row.get('platform'), 'power_type': row.get('powerType')} for key, row in rows.items()]}

    def raw_state(self, rt, row):
        vin, provider = row['vin'], rt.profile.provider
        if provider == 'chery': raw = rt.client.state(vin).values
        elif provider == 'qq': raw = rt.client.read_ntsp_state(vin).values
        elif provider == 'zhiyun': raw = rt.client.vehicle_state(vin)
        else: raw = rt.client.state(vin)
        if not isinstance(raw, dict) or ('vin' in raw and raw['vin'] != vin): raise ProtocolError('Vehicle state VIN mismatch')
        protocol = 'zhiyun' if provider == 'zhiyun' else 'qq' if provider == 'qq' else {'0': 'ntsp', '1': 'dtsp', '2': 'stsp'}.get(str(row.get('platform')), '')
        return raw, protocol

    def get_vehicle_state(self, profile: str, vehicle_id: str, include_raw: bool = False) -> dict:
        """读取车况、电量、续航、胎压和电瓶状态，默认隐藏位置及原始字段。"""
        rt = self.runtime(profile)
        row = self.resolve(rt, vehicle_id)
        raw, protocol = self.raw_state(rt, row)
        if protocol == 'zhiyun': summary = normalize_zhiyun_state(raw)
        else:
            common = normalize_jetour_stsp_state(raw) if rt.profile.provider == 'jetour' and protocol == 'stsp' else raw
            summary = VehicleState(common).summary()
        result = {'vehicle_id': vehicle_id, 'protocol': protocol, 'summary': summary, 'health': vehicle_health(raw, protocol)}
        if include_raw: result['raw'] = raw
        return self.clean(rt, result)

    def get_vehicle_permissions(self, profile: str, vehicle_id: str) -> dict:
        """读取车辆权限和车型能力；未知值保持未知，不据此自动控车。"""
        rt = self.runtime(profile)
        row = self.resolve(rt, vehicle_id)
        if rt.profile.provider == 'qq': raise UnsupportedFeature('QQ permission query is not independently implemented')
        permissions = rt.client.permissions(row['vin'])
        capabilities = None if rt.profile.provider == 'jetour' else vehicle_profile(
            row, 'zhiyun0300' if rt.profile.provider == 'zhiyun' else 'chery', permissions)
        return self.clean(rt, {'permissions': permissions, 'capabilities': capabilities})

    def get_trip_records(self, profile: str, vehicle_id: str, kind: str = 'auto', cursor: str = '') -> dict:
        """只读行程，kind 可为 auto、week、latest、detail、state 或 history。"""
        rt = self.runtime(profile)
        row = self.resolve(rt, vehicle_id)
        provider, vin = rt.profile.provider, row['vin']
        if provider == 'zhiyun':
            if kind not in ('auto', 'history'): raise UnsupportedFeature('Zhiyun uses history trips')
            value = rt.client.trip_records(vin, cursor)
        elif provider == 'chery':
            if cursor: raise AdapterError('invalid_parameters', '奇瑞行程不使用智云翻页游标。')
            if kind == 'auto': kind = 'week' if str(row.get('platform')) == '0' else 'latest'
            methods = {'week': 'trip_records', 'latest': 'last_trip', 'detail': 'last_trip_detail', 'state': 'trip_record_state'}
            if kind not in methods: raise AdapterError('invalid_parameters', '该行程类型不适用于奇瑞。')
            value = getattr(rt.client, methods[kind])(vin)
        else: raise UnsupportedFeature('Trip queries are available through Chery and Zhiyun adapters')
        return self.clean(rt, {'kind': kind, 'data': value})

    def get_vehicle_location(self, profile: str, vehicle_id: str) -> dict:
        """显式读取当前车辆位置，需要操作者在本地开启 allow_location。"""
        rt = self.runtime(profile)
        if not rt.profile.allow_location: raise AdapterError('location_disabled', '该本地账号配置未开放位置查询。')
        raw, protocol = self.raw_state(rt, self.resolve(rt, vehicle_id))
        lat = raw.get('lat', raw.get('latitude'))
        lon = raw.get('lon', raw.get('lng', raw.get('longitude')))
        try: lat, lon = float(lat), float(lon)
        except (ValueError, TypeError): raise AdapterError('location_unavailable', '本次车况没有有效位置。') from None
        if not math.isfinite(lat) or not math.isfinite(lon) or not (-90 <= lat <= 90 and -180 <= lon <= 180) or (lat == 0 and lon == 0):
            raise AdapterError('location_unavailable', '本次车况没有有效位置。')
        return {'latitude': lat, 'longitude': lon, 'data_time': raw.get('time'), 'protocol': protocol}

    def get_control_catalog(self, profile: str, vehicle_id: str, action: str = '') -> dict:
        """查看当前协议的指令格式，目录存在不代表车辆具备全部硬件。"""
        rt = self.runtime(profile)
        row = self.resolve(rt, vehicle_id)
        if rt.profile.provider == 'qq':
            catalog = {'actions': ['lock','unlock','window_open','window_close','window_vent','air_on','air_off']}
        elif rt.profile.provider == 'zhiyun':
            catalog = {'actions': ['find_car','lock','unlock','engine_on','engine_off','air_on','air_off','air_temp',
                'window_open','window_close','window_vent','sunroof_open','sunroof_close','sunroof_vent',
                'trunk_unlock','electric_tailgate_open','electric_tailgate_close'],
                'parameter_names': ['minutes','temperature','air_type','sunroof_type']}
        else:
            catalog = control_catalog()
            if rt.profile.provider == 'chery' and str(row.get('platform')) == '1':
                catalog = {k: v for k, v in catalog.items() if k in {'lock','engine','air','window','tailgate','find_car','seat'}}
            if str(row.get('platform')) == '2':
                catalog = {'common': catalog, 'stsp_features': stsp_feature_catalog()['features'], 'feature_prefix': 'stsp:'}
        if 'actions' in catalog:
            if action and action not in catalog['actions']: raise UnsupportedFeature('Unsupported action')
            if action: catalog = {'action': action, **{k: v for k, v in catalog.items() if k != 'actions'}}
        elif action:
            if 'common' in catalog:
                selected = catalog['stsp_features'].get(action[5:]) if action.startswith('stsp:') else catalog['common'].get(action)
            else: selected = catalog.get(action)
            if selected is None: raise UnsupportedFeature('Unsupported action')
            catalog = {'action': action, 'schema': selected}
        else:
            common = catalog.get('common', catalog)
            features = catalog.get('stsp_features', {})
            catalog = {'actions': [{'action': name, 'label': value.get('label', name)} for name, value in common.items()],
                       'stsp_features': ['stsp:' + name for name in features]}
        return self.clean(rt, {'allow_control': rt.profile.allow_control, 'catalog': catalog, 'hardware_support_verified': False})

    def control_vehicle(self, profile: str, vehicle_id: str, action: str, parameters: dict | None = None,
                        request_id: str | None = None) -> dict:
        """按用户明确要求提交一次车控，返回 operation_id，随后查询原回执。"""
        rt = self.runtime(profile)
        if not rt.profile.allow_control: raise AdapterError('control_disabled', '该本地账号配置未开放车控。')
        if not re.fullmatch(r'[a-z][a-z0-9_:]{0,79}', action): raise AdapterError('invalid_parameters', '控制动作名称不正确。')
        parameters = {} if parameters is None else parameters
        if type(parameters) is not dict: raise AdapterError('invalid_parameters', '控制参数必须是 JSON 对象。')
        try: intent_json = json.dumps(parameters, ensure_ascii=False, allow_nan=False, sort_keys=True)
        except (ValueError, TypeError): raise AdapterError('invalid_parameters', '控制参数不是有效 JSON。') from None
        if len(intent_json.encode()) > 65536: raise AdapterError('invalid_parameters', '控制参数过长。')
        def reject_secrets(value):
            if isinstance(value, dict):
                if any(key_name(str(k)) in PRIVATE_KEYS for k in value):
                    raise AdapterError('local_credentials_required', '车辆和凭证由本地配置绑定，请勿把 VIN、密码或 token 传给工具。')
                for v in value.values(): reject_secrets(v)
            elif isinstance(value, list):
                for v in value: reject_secrets(v)
        reject_secrets(parameters)
        if request_id is not None and (not isinstance(request_id, str) or not re.fullmatch(r'[A-Za-z0-9_.:-]{1,128}', request_id)):
            raise AdapterError('invalid_parameters', 'request_id 格式不正确。')
        row = self.resolve(rt, vehicle_id)
        intent = hashlib.sha256((vehicle_id + '\0' + action + '\0' + intent_json).encode()).hexdigest()
        operation, created = self.journal.reserve(profile, rt.account, vehicle_id, action, request_id, intent)
        if not created: return self.operation_view(operation)
        identifier = operation['id']
        ticket = None
        try:
            provider = rt.profile.provider
            pin = rt.profile.secret('control_pin_env')
            credential = rt.profile.secret('control_credential_env')
            rt.secrets.extend(v for v in (pin, credential) if v and v not in rt.secrets)
            if provider in ('chery', 'qq'):
                if credential: rt.client.set_control_credential(credential)
                if provider == 'qq':
                    if parameters: raise AdapterError('invalid_parameters', 'QQ 通用车控不接受额外参数。')
                    ticket = rt.client.qq_control(row['vin'], action)
                elif action == 'unlock':
                    if parameters: raise AdapterError('invalid_parameters', '解锁不接受额外参数。')
                    ticket = rt.client.unlock(row['vin'], allow_unverified=True)
                elif action.startswith('stsp:'):
                    if str(row.get('platform')) != '2': raise UnsupportedFeature('STSP feature requires platform 2')
                    options = {'pcode': pin}
                    if rt.profile.model_code: options['model_code'] = rt.profile.model_code
                    ticket = rt.client.submit_stsp_feature(row['vin'], action[5:], parameters, **options)
                else:
                    params = dict(parameters)
                    if action == 'glove_box_control':
                        if not pin: raise AdapterError('local_credentials_required', '请由操作者配置手套箱密码的本地环境变量。')
                        params['password'] = pin
                    ticket = rt.client.submit_unverified(action, params, vin=row['vin'], allow_unverified=True)
            elif provider == 'zhiyun':
                ticket = rt.client.submit(action, row['vin'], credential=rt.profile.zhiyun_credential, pin=pin or None, **parameters)
            else:
                if str(row.get('platform')) == '0':
                    if pin: rt.client.verify_ntsp_control_password(row['vin'], pin)
                    elif credential: rt.client.set_ntsp_control_credential(credential)
                    else: raise AdapterError('local_credentials_required', '请由操作者在本地配置捷途 NTSP 车控凭证。')
                    ticket = rt.client.submit_ntsp_command(row['vin'], action, parameters)
                else:
                    model = rt.profile.model_code or row.get('modelCode')
                    if not model: raise AdapterError('model_code_required', '该捷途 STSP 车辆缺少 modelCode，请补充本地配置。')
                    if credential: rt.client.set_control_credential(credential)
                    if action.startswith('stsp:'):
                        ticket = rt.client.submit_feature(row['vin'], action[5:], parameters, model_code=model, pcode=pin)
                    else: ticket = rt.client.submit_control(row['vin'], action, parameters, model_code=model, pcode=pin)
            return self.operation_view(self.journal.update(identifier, 'accepted', ticket=asdict(ticket), details={'accepted': True}))
        except (CommandUncertain, CommandTimeout) as error:
            ticket = error.ticket
            return self.operation_view(self.journal.update(identifier, 'uncertain', ticket=asdict(ticket), details={'accepted': False, 'message': '指令是否送达尚未确认，请查询原操作，切勿自动重发。'}))
        except (AdapterError, ValueError, TypeError, UnsupportedFeature, BusinessError, AuthenticationError) as error:
            self.journal.update(identifier, 'failed', details={'accepted': False, 'error': safe_error(error, rt.secrets)})
            raise
        except ZhiyunError as error:
            status = 'uncertain' if error.kind in ('uncertain','transport','protocol') else 'failed'
            self.journal.update(identifier, status, details={'accepted': False, 'error': safe_error(error, rt.secrets)})
            if status == 'uncertain': return self.operation_view(self.journal.get(identifier))
            raise
        except Exception:
            self.journal.update(identifier, 'uncertain', details={'message': '发生未确认错误，已保留操作记录。'})
            return self.operation_view(self.journal.get(identifier))
        finally:
            if rt.profile.provider in ('chery', 'qq'): rt.client.set_control_credential('')

    def operation_view(self, operation):
        return {'operation_id': operation['id'], 'profile': operation['profile'], 'vehicle_id': operation['vehicle'],
                'action': operation['action'], 'status': operation['status'], 'details': json.loads(operation['details']),
                'has_receipt_ticket': bool(operation['ticket']), 'automatic_retry': False}

    def list_operations(self, profile: str) -> dict:
        """列出当前账号本地操作记录，用于恢复断线前的原指令。"""
        rt = self.runtime(profile)
        return {'operations': [self.operation_view(row) for row in self.journal.rows(profile, rt.account)]}

    def get_operation(self, profile: str, operation_id: str) -> dict:
        """只查询已保存操作的原票据回执，不重新发送车控。"""
        rt = self.runtime(profile)
        operation = self.journal.get(operation_id)
        if operation['profile'] != profile or operation['account'] != rt.account:
            raise AdapterError('operation_not_found', '当前账号没有该操作记录。')
        row = self.resolve(rt, operation['vehicle'])
        if operation['status'] not in ACTIVE: return self.operation_view(operation)
        if not operation['ticket']: return self.operation_view(operation)
        ticket_data = json.loads(operation['ticket'])
        if ticket_data.get('vin') != row['vin']: raise ProtocolError('Stored ticket vehicle mismatch')
        if rt.profile.provider == 'zhiyun':
            ticket = ZhiyunTicket(**ticket_data)
            result = rt.client.receipt(ticket)
            status = {'succeeded': 'success'}.get(result.status, result.status)
            details = {'result_code': result.result, 'message': self.clean(rt, result.message)}
        else:
            ticket = CommandTicket(**ticket_data)
            if not ticket.seq: return self.operation_view(operation)
            try: result = rt.client.command_result(ticket)
            except BusinessError as error:
                if error.code == '1008': return self.operation_view(operation)
                raise
            status = result.status
            details = {'result_code': result.result_code, 'message': self.clean(rt, result.message), 'reasons': self.clean(rt, result.reasons)}
        return self.operation_view(self.journal.update(operation_id, status, details=details))

    def close(self):
        for rt in self.runtimes.values():
            close = getattr(rt.client, 'close', None)
            if close: close()

def safe_error(error, secrets=()):
    if isinstance(error, AdapterError): return {'code': error.code, 'message': error.message}
    if isinstance(error, BusinessError):
        return {'code': 'business_error', 'business_code': error.code, 'message': hide(error.server_message or '服务端拒绝该请求。', secrets)}
    if isinstance(error, ZhiyunError): return {'code': error.kind, 'business_code': error.code, 'message': hide(error.server_message, secrets)}
    if isinstance(error, AuthenticationError): return {'code': 'login_required', 'message': '账号登录态已失效，请在本地重新登录并导入会话。'}
    if isinstance(error, UnsupportedFeature): return {'code': 'unsupported', 'message': '当前协议尚未封装或不支持该操作。'}
    if isinstance(error, (ValueError, TypeError)): return {'code': 'invalid_parameters', 'message': '参数未通过现有 SDK 校验。'}
    if isinstance(error, TransportError): return {'code': 'transport_error', 'message': '云端请求没有取得有效响应，请核对原操作状态。'}
    return {'code': 'adapter_error', 'message': '处理失败，详细内容未返回给模型。请检查本地配置和 SDK。'}
