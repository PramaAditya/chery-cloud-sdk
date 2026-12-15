import argparse
import getpass
import json
import logging
import os
from pathlib import Path
import sys

from chery_vehicle_sdk import Session, ZhiyunSession, jetour_client_from_session
from .agent import AgentAdapter
from .config import Configuration, AdapterError
from .controller import Controller, safe_error

EXAMPLE = {
    'state_file': '~/.local/state/chery-mcp/operations.sqlite3',
    'profiles': {'car': {'provider': 'chery', 'session_file': 'car.session.enc',
        'passphrase_env': 'CHERY_MCP_PASSPHRASE', 'allow_control': False,
        'allow_location': False, 'allowed_vins': []}}
}

def main(argv=None):
    parser = argparse.ArgumentParser(description='Local Chery cloud MCP and agent bridge')
    sub = parser.add_subparsers(dest='command', required=True)
    init = sub.add_parser('init', help='Create a local read-only configuration template')
    init.add_argument('--config', required=True)
    serve = sub.add_parser('serve', help='Run the stdio MCP server')
    serve.add_argument('--config')
    serve.add_argument('--demo', action='store_true')
    serve.add_argument('--allow-control', action='store_true', help='Enable simulated controls in demo mode only')
    serve.add_argument('--state-file', help='Optional demo journal file')
    imp = sub.add_parser('import-session', help='Encrypt a locally exported SDK session')
    imp.add_argument('--config', required=True)
    imp.add_argument('--profile', required=True)
    imp.add_argument('--input', help='Local JSON file; omit to paste JSON with hidden input')
    resolve = sub.add_parser('mark-checked', help='Locally resolve an operation after physically checking the vehicle')
    resolve.add_argument('--config', required=True)
    resolve.add_argument('--profile', required=True)
    resolve.add_argument('--operation-id', required=True)
    resolve.add_argument('--vehicle-checked', action='store_true', required=True)
    args = parser.parse_args(argv)
    adapter = None
    try:
        if args.command == 'init':
            path = Path(args.config).expanduser()
            path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
            with path.open('x') as file: file.write(json.dumps(EXAMPLE, ensure_ascii=False, indent=2) + '\n')
            os.chmod(path, 0o600)
            print('{"created":true,"read_only":true}')
            return 0
        if args.command == 'serve':
            if args.demo:
                from .demo import create_demo
                path = Path(args.state_file).expanduser() if args.state_file else Path.home() / '.local/state/chery-mcp/demo.sqlite3'
                adapter, _ = create_demo(path, args.allow_control)
            else:
                if not args.config or args.allow_control or args.state_file:
                    parser.error('Use --config for real accounts. Control permissions belong in the local configuration.')
                adapter = AgentAdapter.from_config(args.config)
            from .server import create_server
            logging.getLogger('mcp').setLevel(logging.WARNING)
            create_server(adapter).run(transport='stdio')
            return 0
        config = Configuration.from_file(args.config)
        if args.profile not in config.profiles: raise AdapterError('profile_not_found', '没有找到该本地账号配置。')
        profile = config.profiles[args.profile]
        if not os.environ.get(profile.passphrase_env):
            os.environ[profile.passphrase_env] = getpass.getpass('Local session encryption passphrase: ')
        if args.command == 'import-session':
            raw = Path(args.input).expanduser().read_text() if args.input else getpass.getpass('SDK session JSON (hidden): ')
            value = json.loads(raw)
            if profile.provider in ('chery','qq'): value = Session.from_cache(value).to_cache()
            elif profile.provider == 'zhiyun': value = ZhiyunSession.from_dict(value).to_dict()
            else:
                client = jetour_client_from_session(value)
                client.close()
            profile.store().save(value)
            print('{"imported":true,"encrypted":true}')
            return 0
        controller = Controller(config)
        rt = controller.runtime(args.profile)
        op = controller.journal.get(args.operation_id)
        if op['profile'] != args.profile or op['account'] != rt.account:
            raise AdapterError('operation_not_found', '当前账号没有该操作记录。')
        controller.journal.update(args.operation_id, 'checked', details={'operator_reported_vehicle_checked': True})
        controller.close()
        print('{"marked_checked":true,"restart_server":true}')
        return 0
    except (KeyboardInterrupt, EOFError):
        return 130
    except Exception as error:
        print(json.dumps({'ok': False, 'error': safe_error(error)}, ensure_ascii=False), file=sys.stderr)
        return 1
    finally:
        if adapter: adapter.close()

if __name__ == '__main__':
    raise SystemExit(main())
