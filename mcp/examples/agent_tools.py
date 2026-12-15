"""Framework-neutral example. CLI --demo is fully offline."""
import argparse
import json
from pathlib import Path
import tempfile

from chery_vehicle_mcp import AgentAdapter

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--config')
    parser.add_argument('--demo', action='store_true')
    args = parser.parse_args()
    with tempfile.TemporaryDirectory(prefix='chery-agent-demo-') as directory:
        if args.demo:
            from chery_vehicle_mcp.demo import create_demo
            adapter, _ = create_demo(Path(directory) / 'operations.sqlite3')
        elif args.config: adapter = AgentAdapter.from_config(args.config)
        else: parser.error('Choose --demo or --config')
        try:
            # Pass list_tools() schemas to your agent framework, then dispatch its explicit calls.
            print(json.dumps(adapter.list_tools(), ensure_ascii=False, indent=2))
            print(json.dumps(adapter.call_tool('list_profiles', {}), ensure_ascii=False))
        finally: adapter.close()

if __name__ == '__main__': main()
