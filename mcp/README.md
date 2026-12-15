# Chery MCP / Agent 0.1.0

把本仓库 Python 云端 SDK 接入支持 MCP 的客户端或自己的 Agent 程序。提供本地 **stdio MCP 服务**和**通用工具适配器**，无需单独部署业务服务器，也不内置模型或要求模型 API Key。默认只读，车控与位置查询由操作者在本地配置启用。

适配奇瑞、智云、奇瑞 QQ、捷途云端 SDK，不包含蓝牙钥匙。MCP 包为 `0.1.0`，兼容仓库内云端 SDK `0.17.3` / `0.17.4`，使用官方 Python MCP SDK `>=2.3,<3`。本次验证使用 `2.3.0`，开发参考[官方 Python SDK](https://github.com/modelcontextprotocol/python-sdk)。

## 安装与离线演示

需要 Python 3.10+。从仓库安装：

```bash
python3 -m venv .venv-mcp
.venv-mcp/bin/python -m pip install ./python ./mcp
.venv-mcp/bin/chery-mcp --help
```

使用交付压缩包时，在解压目录安装两个 wheel：

```bash
python3 -m venv .venv
.venv/bin/python -m pip install wheels/*.whl
.venv/bin/python examples/agent_tools.py --demo
```

wheel 包含本项目代码，首次安装还会从 Python 包源下载 MCP、requests、cryptography 等依赖。未发布到 PyPI，请使用本地 wheel 路径安装。

先接入离线演示，无需账号或车辆：

```json
{
  "mcpServers": {
    "chery-demo": {
      "command": "/absolute/path/.venv/bin/chery-mcp",
      "args": ["serve", "--demo"]
    }
  }
}
```

按客户端要求填写配置，`command` 使用绝对路径。演示返回 `demo:true`，不联网。追加 `--allow-control` 可模拟空调、门锁和寻车，但不会模拟目录中全部动作。Codex CLI 也可手动登记：

```bash
codex mcp add chery-demo -- /absolute/path/.venv/bin/chery-mcp serve --demo
```

## 本地账号配置

创建只读模板，不覆盖已有文件：

```bash
.venv/bin/chery-mcp init --config ./local/profiles.json
```

```json
{
  "state_file": "~/.local/state/chery-mcp/operations.sqlite3",
  "profiles": {
    "car": {
      "provider": "chery",
      "session_file": "car.session.enc",
      "passphrase_env": "CHERY_MCP_PASSPHRASE",
      "allow_control": false,
      "allow_location": false,
      "allowed_vins": []
    }
  }
}
```

相对文件路径按配置文件所在目录解析，支持 `~`。支持多个账号别名，协议为 `chery`、`qq`、`zhiyun`、`jetour`。别名使用字母、数字、下划线或连字符。

| 字段 | 含义 |
| --- | --- |
| `session_file` | 本机加密 SDK 会话文件 |
| `passphrase_env` | 解密口令的环境变量名称，默认 `CHERY_MCP_PASSPHRASE` |
| `allow_control` | 默认 `false`，启用后允许该账号提交车控 |
| `allow_location` | 默认 `false`，启用后允许独立位置查询 |
| `allowed_vins` | 可选本地车辆范围；空列表使用当前账号车辆列表 |
| `control_pin_env` | 车控密码的环境变量名称，密码不进入工具参数 |
| `control_credential_env` | 原厂车控令牌的环境变量名称，不替代账号授权 |
| `model_code` | 捷途 STSP 车型代码，车辆列表缺失时需补充 |
| `zhiyun_credential` | 智云 `native_passwordless` 或 `numeric_pin` 原厂流程；后者需本地密码 |

QQ 分享账号存在既有车辆发现差异；确实已获授权但列表未返回的车辆，可由操作者把完整 VIN 写入本地 `allowed_vins`。这不创建权限，服务端仍验证原厂授权。其他协议只用该字段过滤账号列表，不添加车辆。

### 准备会话

登录、验证码和设备验证沿用 SDK 的人工流程，不把密码、验证码或 token 交给模型。奇瑞账号可使用现有 CLI 写入同一个加密文件，按提示使用相同加密口令：

```bash
.venv/bin/chery-sdk --cache-file ./local/car.session.enc sms-send
.venv/bin/chery-sdk --cache-file ./local/car.session.enc login-sms
```

其他协议通过 SDK 完成登录后导出正常会话，再本地导入。支持 `Session.to_cache()`、`ZhiyunSession.to_dict()` 和捷途 SDK 的会话格式：

```bash
.venv/bin/chery-mcp import-session --config ./local/profiles.json --profile car
```

命令隐藏输入并加密保存，也可用 `--input /absolute/path/local-session.json` 读取本地文件。仅校验格式和加密保存，不验证云端有效性、不发短信、不领取钥匙。明文会话不应加入仓库。

MCP 启动进程必须能读取 `passphrase_env` 对应变量。通过客户端的本地 `env` 配置或受保护启动脚本提供；客户端不一定继承终端的自定义变量。不要把口令值写入共享配置。登录态失效时在本地重新登录；更换账号或导入新会话后重启 MCP。

实际账号配置中将参数改为：

```json
{
  "mcpServers": {
    "chery": {
      "command": "/absolute/path/.venv/bin/chery-mcp",
      "args": ["serve", "--config", "/absolute/path/local/profiles.json"]
    }
  }
}
```

目前仅提供本地 stdio，不提供公开 HTTP 服务。标准输出用于 MCP 消息，不能混入应用日志。

## 工具与覆盖范围

| 工具 | 行为 |
| --- | --- |
| `list_profiles` | 本地账号别名及能力开关；不读取凭据、不联网 |
| `list_vehicles` | 当前账号车辆，返回 `vehicle_id` 和 VIN 后四位 |
| `get_vehicle_state` | 车况、电量、续航、胎压告警和电瓶；`include_raw=true` 仍脱敏 |
| `get_vehicle_permissions` | 原厂权限及既有车型能力证据，未知保持未知 |
| `get_trip_records` | 奇瑞与智云既有行程查询，不开启记录开关 |
| `get_control_catalog` | 协议动作目录，指定 `action` 查看单项参数 |
| `list_operations` | 当前账号本机最近 50 条操作，用于恢复原指令 |
| `get_operation` | 查询原票据回执，不重发指令 |
| `get_vehicle_location` | 配置启用时出现，读取本次车况有效坐标 |
| `control_vehicle` | 配置启用时出现，提交用户明确要求的单次控制 |

多个账号中任一账号启用控制或位置，对应工具会出现在总列表；调用仍检查目标账号的开关。控制目录只是请求格式，不证明车辆具备硬件或当前账号有权限。

| 协议 | 范围与限制 |
| --- | --- |
| 奇瑞 | NTSP/DTSP/STSP 车况、权限、行程及既有控制；STSP 高级动作使用 `stsp:` 前缀 |
| 智云 | 独立会话、车况、权限、历史行程、既有控制及回执 |
| QQ | 车辆、NTSP 车况、门锁/车窗/空调通用控制及回执；本适配器未暴露预约充电、独立权限及行程 |
| 捷途 | NTSP/STSP 车况、原权限、既有控制及回执；本适配器未暴露行程，统一车型能力返回 `null` |

位置工具只读取本次车况已有坐标，不额外调用专用定位或追踪接口；缺失返回 `location_unavailable`。普通车况和行程默认删除常见坐标、轨迹与地址字段。

## 车控与断线恢复

本地将目标账号 `allow_control` 设为 `true`，配置必要车控密码后重启。车控工具带 `destructiveHint`，是否显示确认由客户端决定。

先取 `list_vehicles` 的 `vehicle_id`，再查 `get_control_catalog`。`control_vehicle` 返回 `operation_id` 和 `status`：`accepted` 只表示受理，`success` 才表示本次回执成功。用 `get_operation` 查原票据，必要时再读带时间戳的车况或由现场确认。不会自动轮询、自动发送相反动作或把未知改成成功。

Agent 框架应把本次工具调用 ID 传入 `request_id`。同一 ID、账号、车辆和参数重复调用返回原操作；同 ID 换参数返回 `request_conflict`。新一次用户操作用新 ID。省略 ID 时不能按调用 ID 去重，但同车已有未决操作仍被阻止。

本地 SQLite 在发送前保存 `prepared`，之后保存原票据。`prepared`、`accepted`、`pending`、`intermediate`、`uncertain`、`requires_vehicle_confirmation` 均阻止同车新指令。重启后先调 `list_operations` / `get_operation`，不会重放车控。

进程在发出指令后、保存票据前退出时，可能只有 `prepared` 而无票据。先人工确认实车，不能猜测送达结果。确认后可在本地终端解除未决标记：

```bash
.venv/bin/chery-mcp mark-checked \
  --config ./local/profiles.json --profile car \
  --operation-id op_example --vehicle-checked
```

之后重启 MCP。该命令只记录操作者已核对，不发送车控；没有对应模型工具。

## 接自己的 Agent

`AgentAdapter` 不绑定模型框架。把 `list_tools()` 的 JSON Schema 转成所用框架的函数定义，将明确的工具调用交给 `call_tool()`：

```python
from chery_vehicle_mcp import AgentAdapter

adapter = AgentAdapter.from_config("/absolute/path/local/profiles.json")
try:
    tools = adapter.list_tools()
    functions = [{"type": "function", "function": {
        "name": t["name"], "description": t["description"],
        "parameters": t["inputSchema"]
    }} for t in tools]
    result = adapter.call_tool("list_profiles", {})
finally:
    adapter.close()
```

`call_tool` 接受字典或 JSON 字符串，返回 `{ok,data}` 或 `{ok:false,error:{code,message,business_code?}}`；MCP 同时将错误映射为 `isError=true`。类型严格校验，禁止工具参数传 VIN、密码或 token。会话保存失败时指令仍可能已发送，应查原操作。

[AGENT.md](src/chery_vehicle_mcp/AGENT.md) 随包分发，MCP 通过 server instructions 和 `chery://agent-guide` 资源提供。自建 Agent 时也应加入这份说明，明确受理与执行、实车与演示的区别。

## 本地数据与验证

登录态使用现有 SDK 加密文件；操作库权限为 `0600`。操作库为恢复回执保存必要的完整 VIN 和票据序号，保留在本机，不保存账号 token 或车控密码。备份时按敏感本地数据管理。

输出删除已知凭据、完整 VIN、常见身份字段并默认隐藏位置。这是常见字段脱敏，不能保证识别所有自由文本个人信息；分享前仍需检查。示例和测试使用合成数据。

```bash
python -m unittest discover -s mcp/tests -v
```

测试覆盖官方 MCP 客户端与 stdio 子进程握手、工具 Schema、离线车况、协议分发、原票据恢复、同 ID 去重、跨账号隔离和隐私字段处理。本次未进行实车或真实账号联网测试。
