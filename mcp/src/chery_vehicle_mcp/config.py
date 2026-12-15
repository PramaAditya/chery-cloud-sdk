from dataclasses import dataclass
from pathlib import Path
import json
import os
import re

from chery_vehicle_sdk import EncryptedFileStore

class AdapterError(Exception):
    def __init__(self, code, message):
        self.code, self.message = code, message
        super().__init__(message)

@dataclass(frozen=True)
class Profile:
    name: str
    provider: str
    session_file: Path
    passphrase_env: str = 'CHERY_MCP_PASSPHRASE'
    allow_control: bool = False
    allow_location: bool = False
    allowed_vins: tuple = ()
    control_pin_env: str = ''
    control_credential_env: str = ''
    model_code: str = ''
    zhiyun_credential: str = 'native_passwordless'

    def store(self):
        phrase = os.environ.get(self.passphrase_env)
        if not phrase:
            raise AdapterError('session_locked', '本机尚未提供会话解密口令，请由操作者配置环境变量。')
        return EncryptedFileStore(self.session_file, phrase)

    def secret(self, field):
        key = getattr(self, field)
        return os.environ.get(key, '') if key else ''

@dataclass(frozen=True)
class Configuration:
    profiles: dict
    state_file: Path
    demo: bool = False

    @classmethod
    def from_file(cls, path):
        path = Path(path).expanduser().resolve()
        try:
            raw = json.loads(path.read_text())
        except (OSError, ValueError):
            raise AdapterError('configuration', '无法读取本地 MCP 配置。') from None
        if type(raw) is not dict or set(raw) - {'profiles', 'state_file'}:
            raise AdapterError('configuration', 'MCP 配置字段不正确。')
        rows = raw.get('profiles')
        if type(rows) is not dict or not 1 <= len(rows) <= 32:
            raise AdapterError('configuration', '请配置 1 到 32 个本地账号配置。')
        result = {}
        allowed = set(Profile.__dataclass_fields__) - {'name'}
        for name, row in rows.items():
            if not isinstance(name, str) or not re.fullmatch(r'[A-Za-z0-9_-]{1,48}', name):
                raise AdapterError('configuration', '账号配置名只能使用字母、数字、下划线和连字符。')
            if type(row) is not dict or set(row) - allowed or row.get('provider') not in ('chery', 'qq', 'zhiyun', 'jetour'):
                raise AdapterError('configuration', '账号协议或配置字段不正确。')
            for flag in ('allow_control', 'allow_location'):
                if flag in row and type(row[flag]) is not bool:
                    raise AdapterError('configuration', '权限开关必须是 JSON 布尔值。')
            vins = row.get('allowed_vins', [])
            if type(vins) is not list or any(not isinstance(v, str) or not re.fullmatch(r'[A-HJ-NPR-Z0-9]{17}', v) for v in vins) or len(vins) != len(set(vins)):
                raise AdapterError('configuration', '车辆范围需要使用不重复的有效 VIN 列表。')
            for key in ('passphrase_env', 'control_pin_env', 'control_credential_env'):
                value = row.get(key, '')
                if not isinstance(value, str) or (value and not re.fullmatch(r'[A-Z_][A-Z0-9_]{0,127}', value)):
                    raise AdapterError('configuration', '凭证配置只接受环境变量名称。')
            if not isinstance(row.get('session_file'), str) or not row['session_file']:
                raise AdapterError('configuration', '请指定加密会话文件。')
            session = Path(row['session_file']).expanduser()
            if not session.is_absolute(): session = path.parent / session
            values = dict(row, session_file=session, allowed_vins=tuple(vins))
            if values.get('zhiyun_credential', 'native_passwordless') not in ('native_passwordless', 'numeric_pin'):
                raise AdapterError('configuration', '智云车控密码模式不正确。')
            if 'model_code' in values and (not isinstance(values['model_code'], str) or len(values['model_code']) > 128):
                raise AdapterError('configuration', '车型代码格式不正确。')
            result[name] = Profile(name=name, **values)
        state = Path(raw.get('state_file', '~/.local/state/chery-mcp/operations.sqlite3')).expanduser()
        if not state.is_absolute(): state = path.parent / state
        return cls(result, state)
