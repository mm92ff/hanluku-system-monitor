#!/usr/bin/python3
"""Submit an authorized short Run command and collect only its tagged JSON result."""
import argparse
import json
import subprocess
from pathlib import Path


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--vm', required=True)
    parser.add_argument('--connection', default='qemu:///system')
    parser.add_argument('--uri', required=True)
    parser.add_argument('--command-file', required=True, type=Path)
    parser.add_argument('--marker', required=True, help='Unique prefix emitted by your guest test')
    parser.add_argument('--progress-marker', help='Optional separate prefix for safe progress JSON')
    parser.add_argument('--result', required=True, type=Path)
    parser.add_argument('--timeout', type=int, default=180)
    args = parser.parse_args()
    command = args.command_file.read_text(encoding='utf-8').strip()
    if not command or len(command) > 240 or any(c in command for c in '\r\n\0'):
        parser.error('use one short command (at most 240 characters) launching a known guest file')
    if not 1 <= args.timeout <= 3600:
        parser.error('timeout must be between 1 and 3600 seconds')
    if not args.marker or len(args.marker) > 128:
        parser.error('provide a unique, bounded result marker')
    if args.progress_marker and (args.marker.startswith(args.progress_marker)
                                or args.progress_marker.startswith(args.marker)):
        parser.error('progress and result markers must be distinct, non-overlapping prefixes')

    import gi
    gi.require_version('SpiceClientGLib', '2.0')
    from gi.repository import SpiceClientGLib as S, GLib, GObject

    session = S.Session()
    session.set_property('uri', args.uri)
    loop = GLib.MainLoop()
    state = {'sent': False, 'pasted': False, 'executed': False, 'received': False}

    def key(*keys):
        subprocess.run(['virsh', '-c', args.connection, 'send-key', args.vm,
                        '--codeset', 'linux', '--holdtime', '100', *keys],
                       check=True, timeout=10, capture_output=True)

    def paste(channel, selection, kind):
        if selection != 0 or kind != 1:
            return False
        channel.clipboard_selection_notify(selection, kind, list(command.encode('utf-8')))
        state['pasted'] = True
        return True

    def request(channel):
        if state['executed'] and channel.get_property('agent-connected'):
            channel.clipboard_selection_request(0, 1)
        return False

    def receive(_channel, _selection, _kind, data, *_):
        if not state['executed']:
            return
        value = data if isinstance(data, str) else bytes(data).decode('utf-8', errors='replace')
        value = value.rstrip('\0')
        if len(value) > 1024 * 1024:
            return
        if args.progress_marker and value.startswith(args.progress_marker):
            try:
                progress = json.loads(value[len(args.progress_marker):])
            except ValueError:
                return
            print('Guest progress:', json.dumps(progress, ensure_ascii=True), flush=True)
        if value.startswith(args.marker):
            try:
                result = json.loads(value[len(args.marker):])
            except ValueError:
                print('Tagged response was not valid JSON', flush=True)
                return
            args.result.parent.mkdir(parents=True, exist_ok=True)
            partial = args.result.with_suffix(args.result.suffix + '.part')
            partial.write_text(json.dumps(result, indent=2, ensure_ascii=True) + '\n', encoding='utf-8')
            partial.replace(args.result)
            state['received'] = True
            print('Tagged result received:', args.result, flush=True)
            loop.quit()

    def activate(channel):
        if (not channel.get_property('agent-connected')
                or not channel.get_property('agent-caps-0') & 32 or state['sent']):
            return
        state['sent'] = True
        channel.clipboard_selection_grab(0, [1])
        key('KEY_LEFTMETA', 'KEY_R')

        def enter():
            if not state['pasted']:
                print('No clipboard confirmation; Enter was not sent', flush=True)
                loop.quit()
                return False
            key('KEY_ENTER')
            state['executed'] = True
            print('Authorized guest command submitted', flush=True)
            GLib.timeout_add_seconds(8, request, channel)
            return False

        def put():
            key('KEY_LEFTCTRL', 'KEY_V')
            GLib.timeout_add(500, enter)
            return False

        GLib.timeout_add(700, put)

    def on_channel(_session, channel):
        if isinstance(channel, S.MainChannel):
            GObject.Object.connect(channel, 'main-clipboard-selection-request', paste)
            GObject.Object.connect(channel, 'main-clipboard-selection', receive)
            GObject.Object.connect(channel, 'main-clipboard-selection-grab',
                                   lambda c, *_: request(c))
            GObject.Object.connect(channel, 'main-agent-update', activate)
            activate(channel)

    def timeout():
        print('No matching result before timeout; guest work may still be running', flush=True)
        loop.quit()
        return False

    GObject.Object.connect(session, 'channel-new', on_channel)
    if not session.connect():
        return 2
    GLib.timeout_add_seconds(args.timeout, timeout)
    try:
        loop.run()
    finally:
        session.disconnect()
    # A transport success is not proof that the reported guest test passed.
    return 0 if state['received'] else 1


if __name__ == '__main__':
    raise SystemExit(main())
