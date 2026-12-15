"""Framework-neutral JSON tool registry and dispatcher."""
import inspect
import json
from typing import get_type_hints
from pydantic import ConfigDict, ValidationError, create_model

from .config import Configuration, AdapterError
from .controller import Controller, safe_error

READ_TOOLS = ('list_profiles', 'list_vehicles', 'get_vehicle_state', 'get_vehicle_permissions',
              'get_trip_records', 'get_control_catalog', 'list_operations', 'get_operation')

class AgentAdapter:
    def __init__(self, controller):
        self.controller = controller
        self.names = list(READ_TOOLS)
        if controller.location_enabled: self.names.append('get_vehicle_location')
        if controller.control_enabled: self.names.append('control_vehicle')
        self.models = {}
        for name in self.names:
            function = getattr(controller, name)
            hints = get_type_hints(function)
            fields = {key: (hints.get(key, str), ... if value.default is inspect.Parameter.empty else value.default)
                      for key, value in inspect.signature(function).parameters.items()}
            self.models[name] = create_model(name + '_arguments', __config__=ConfigDict(extra='forbid', strict=True), **fields)

    @classmethod
    def from_config(cls, path):
        return cls(Controller(Configuration.from_file(path)))

    def list_tools(self):
        return [{'name': name, 'description': inspect.getdoc(getattr(self.controller, name)),
                 'inputSchema': self.models[name].model_json_schema(),
                 'annotations': {'readOnlyHint': name != 'control_vehicle',
                                 'destructiveHint': name == 'control_vehicle',
                                 'idempotentHint': name != 'control_vehicle', 'openWorldHint': True}}
                for name in self.names]

    def call_tool(self, name, arguments):
        with self.controller.lock:
            try:
                if name not in self.models:
                    raise AdapterError('unknown_tool', '没有开放该工具，请先查看当前工具列表。')
                try:
                    if isinstance(arguments, str): arguments = json.loads(arguments)
                    values = self.models[name].model_validate(arguments).model_dump()
                except (ValidationError, ValueError, TypeError):
                    raise AdapterError('invalid_parameters', '工具参数未通过 JSON Schema 校验。') from None
                result = {'ok': True, 'demo': self.controller.config.demo,
                          'data': getattr(self.controller, name)(**values)}
            except Exception as error:
                for rt in self.controller.runtimes.values(): self.controller.refresh_secrets(rt)
                secrets = [v for rt in self.controller.runtimes.values() for v in rt.secrets]
                result = {'ok': False, 'error': safe_error(error, secrets)}
            profile = arguments.get('profile') if isinstance(arguments, dict) else None
            rt = self.controller.runtimes.get(profile)
            if rt:
                try: self.controller.persist(rt)
                except Exception:
                    result = {'ok': False, 'data': result.get('data'), 'error': {
                        'code': 'session_save_failed', 'message': '本地会话保存失败，请检查存储；已发送指令仍需查询 list_operations。'}}
            return result

    def close(self):
        self.controller.close()
