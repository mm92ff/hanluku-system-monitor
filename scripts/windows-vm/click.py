#!/usr/bin/python3
"""Click an observed guest-screen position through the QEMU input API."""
import argparse
import json
import subprocess
import time


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--vm', required=True)
    parser.add_argument('--connection', default='qemu:///system')
    parser.add_argument('--width', required=True, type=int)
    parser.add_argument('--height', required=True, type=int)
    parser.add_argument('--button', choices=('left', 'right'), default='left')
    parser.add_argument('x', type=int)
    parser.add_argument('y', type=int)
    args = parser.parse_args()
    if (args.width < 2 or args.height < 2
            or not 0 <= args.x < args.width or not 0 <= args.y < args.height):
        parser.error('coordinates must be inside the current screenshot dimensions')
    events = [
        {'type': 'abs', 'data': {'axis': 'x', 'value': round(args.x * 32767 / (args.width - 1))}},
        {'type': 'abs', 'data': {'axis': 'y', 'value': round(args.y * 32767 / (args.height - 1))}},
        {'type': 'btn', 'data': {'down': True, 'button': args.button}},
    ]
    for group in [events, [{'type': 'btn', 'data': {'down': False, 'button': args.button}}]]:
        result = subprocess.run(
            ['virsh', '-c', args.connection, 'qemu-monitor-command', args.vm,
             json.dumps({'execute': 'input-send-event', 'arguments': {'events': group}})],
            check=True, capture_output=True, text=True, timeout=10,
        )
        if 'return' not in json.loads(result.stdout):
            raise RuntimeError('QEMU did not acknowledge the input event')
        time.sleep(.1)
    print('Guest pointer action acknowledged')


if __name__ == '__main__':
    main()
