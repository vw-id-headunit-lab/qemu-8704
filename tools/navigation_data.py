import argparse
from datetime import datetime, timezone
import hashlib
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
import shlex
import signal
from socketserver import TCPServer
import threading
import time
from urllib.parse import urlsplit


RESOURCES = (
    ('navigation_status', 1337, '/navinterface/navigationStatus/'),
    ('navigation_entries', 1337, '/navinterface/navigationEntries/'),
    ('car_positions', 49501, '/guidance/carPositions/'),
    ('maneuvers', 49501, '/guidance/maneuvers/'),
    ('lanes', 49501, '/guidance/lanes/'),
    ('lane_directions', 49501, '/guidance/laneDirections/'),
    ('road_attributes', 49501, '/guidance/roadAttributes/'),
    ('direction_hints', 49501, '/guidance/directionHints/'),
    ('driving_contexts', 49501, '/guidance/drivingContexts/'),
)


PUBLISHED_RESOURCES = RESOURCES + (
    ('guidance_information', 1337, '/navinterface/guidanceInformation/'),
    ('route_information', 1337, '/navigation/routeInformation/'),
    ('additional_car_positions', 1337, '/AdditionalGuidance/carPositions/'),
    ('guidance_links', 1337, '/AdditionalGuidance/guidanceLinks/'),
    ('route_links', 1337, '/AdditionalGuidance/links/'),
    ('cross_lanes', 1337, '/AdditionalGuidance/crossLanes/'),
    ('extended_guidance_lanes', 1337, '/AdditionalGuidance/extendedGuidanceLanes/'),
    ('turn_links', 1337, '/AdditionalGuidance/turnLinks/'),
    ('travel_details', 1337, '/AdditionalGuidance/travelDetails/'),
    ('simple_guides', 1337, '/AdditionalGuidance/simpleGuides/'),
    ('special_guides', 1337, '/AdditionalGuidance/specialGuides/'),
    ('local_information', 49501, '/guidance/localInformation/'),
    ('signs', 49501, '/guidance/signs/'),
)


def guest_command(resources=None, timeout=.5):
    resources = RESOURCES if resources is None else resources
    script = '''import json,time,urllib.request,urllib.error
opener=urllib.request.build_opener(urllib.request.ProxyHandler({}));rows=[]
for key,port,path in RESOURCES:
 row={"key":key,"port":port,"path":path,"captured_guest_unix":time.time()}
 try:
  with opener.open("http://[::1]:"+str(port)+path,timeout=.5)as response:
   raw=response.read(262145);row.update(http_status=response.status,raw_text=raw[:262144].decode("utf-8","replace"),truncated=len(raw)>262144)
 except urllib.error.HTTPError as error:row.update(http_status=error.code,raw_text=error.read(4096).decode("utf-8","replace"))
 except Exception as error:row["error"]=str(error)
 rows.append(row)
print(json.dumps(rows,ensure_ascii=False))'''
    if timeout != .5:
        script = script.replace('timeout=.5', 'timeout=' + repr(timeout))
    return '/usr/bin/python3 -c ' + shlex.quote('RESOURCES=' + repr(resources) + '\n' + script)


def normalize_receipt(receipt, resources=None):
    if receipt['exit'] != 0:
        raise RuntimeError('Guest collector exited ' + str(receipt['exit']))
    rows = json.loads(receipt['stdout'])
    expected = list(RESOURCES if resources is None else resources)
    if not isinstance(rows, list) or len(rows) != len(expected):
        raise ValueError('Incomplete resource collection')
    resources = {}
    for row, (key, port, path) in zip(rows, expected):
        if not isinstance(row, dict) or (row.get('key'), row.get('port'), row.get('path')) != (key, port, path):
            raise ValueError('Resource identity differs')
        item = dict(row)
        if row.get('http_status') != 200:
            item['quality'] = 'http_error'
        elif row.get('truncated'):
            item['quality'] = 'truncated'
        else:
            try:
                body = json.loads(row.get('raw_text', ''))
            except (TypeError, ValueError):
                item['quality'] = 'invalid_json'
            else:
                item['body'] = body
                if not isinstance(body, dict) or body.get('status') != 'ok' or not isinstance(body.get('data'), list):
                    item['quality'] = 'unexpected_schema'
                else:
                    item['provider_timestamp'] = body.get('timestamp')
                    item['quality'] = 'data' if body['data'] else 'empty'
        resources[key] = item
    status_data = resources['navigation_status'].get('body', {})
    position_data = resources['car_positions'].get('body', {})
    statuses = status_data.get('data', []) if isinstance(status_data, dict) else []
    positions = position_data.get('data', []) if isinstance(position_data, dict) else []
    return {
        'schema': 'meb.navigation.observation.v1',
        'observed_at_utc': datetime.now(timezone.utc).isoformat(),
        'observed_monotonic_ns': time.monotonic_ns(),
        'source': {key: receipt.get(key) for key in ('session', 'qemu_pid', 'guest', 'uid', 'kernel', 'firmware')},
        'transport_stdout_sha256': hashlib.sha256(receipt['stdout'].encode()).hexdigest(),
        'resources': resources,
        'summary': {
            'capture_state': ('ok' if all(value['quality'] in ('data', 'empty') for value in resources.values())
                              else 'partial' if any(value['quality'] in ('data', 'empty') for value in resources.values())
                              else 'unavailable'),
            'navigation_status': statuses[0].get('status') if statuses and isinstance(statuses[0], dict) else None,
            'map_matching_state': positions[0].get('mapMatchingState') if positions and isinstance(positions[0], dict) else None,
            'resource_quality': {key: value['quality'] for key, value in resources.items()},
        },
    }


def capture():
    from hvf_guest_command import run, session
    directory, current, _ = session('linux')
    epoch = (str(directory), current['qemu_pid'])
    receipt = run('linux', guest_command(PUBLISHED_RESOURCES, .25))
    after_directory, after, _ = session('linux')
    if (receipt['session'], receipt['qemu_pid']) != epoch or (str(after_directory), after['qemu_pid']) != epoch:
        raise RuntimeError('HMI session changed during capture')
    return normalize_receipt(receipt, PUBLISHED_RESOURCES)


def service_registry_guest_command():
    script = '''import json,time,urllib.request,urllib.parse
opener=urllib.request.build_opener(urllib.request.ProxyHandler({}));pages=[];seen=set();path='/'
for index in range(8):
 if path in seen:raise ValueError('Registry pagination cycle')
 seen.add(path)
 uri=urllib.parse.urlsplit(path)
 if uri.scheme or uri.netloc or uri.path!='/' or uri.fragment:raise ValueError('Registry next link must stay on the registry root')
 with opener.open('http://[::1]:80'+path,timeout=.5)as response:
  raw=response.read(262145)
  if response.status!=200 or len(raw)>262144:raise ValueError('Registry page unavailable or oversized')
  text=raw.decode('utf-8');body=json.loads(text)
  pages.append(dict(path=path,http_status=response.status,raw_text=text,captured_guest_unix=time.time()))
 paging=body.get('paging',{})
 if not isinstance(paging,dict):raise ValueError('Invalid registry paging')
 path=paging.get('next')
 if not path:break
 if not isinstance(path,str):raise ValueError('Invalid registry next link')
else:raise ValueError('Registry pagination exceeds eight pages')
print(json.dumps(pages,ensure_ascii=False))'''
    return '/usr/bin/python3 -c ' + shlex.quote(script)


def normalize_service_registry_receipt(receipt):
    if receipt['exit'] != 0:
        raise RuntimeError('Registry collector exited ' + str(receipt['exit']))
    pages = json.loads(receipt['stdout'])
    if not isinstance(pages, list) or not 1 <= len(pages) <= 8:
        raise ValueError('Expected one to eight registry pages')
    expected_path, total = '/', None
    seen_paths, seen_names, seen_ids = set(), set(), set()
    services = []
    for index, page in enumerate(pages):
        if not isinstance(page, dict) or page.get('path') != expected_path or expected_path in seen_paths:
            raise ValueError('Registry pagination order or cycle')
        uri = urlsplit(expected_path)
        if uri.scheme or uri.netloc or uri.path != '/' or uri.fragment:
            raise ValueError('Registry next link must stay on the registry root')
        seen_paths.add(expected_path)
        if page.get('http_status') != 200 or not isinstance(page.get('raw_text'), str):
            raise ValueError('Registry page unavailable')
        if len(page['raw_text'].encode('utf-8')) > 262144 or page.get('truncated'):
            raise ValueError('Registry page oversized')
        body = json.loads(page['raw_text'])
        if not isinstance(body, dict) or body.get('status') != 'ok' or not isinstance(body.get('data'), list):
            raise ValueError('Invalid registry envelope')
        paging = body.get('paging')
        if not isinstance(paging, dict) or any(type(paging.get(key)) is not int for key in ('offset', 'limit', 'total')):
            raise ValueError('Registry page must declare offset, limit and total')
        if paging['offset'] != len(services) or not 1 <= paging['limit'] <= 1000 or paging['total'] < 0:
            raise ValueError('Invalid registry page bounds')
        if total is None:
            total = paging['total']
        if total != paging['total'] or len(body['data']) > paging['limit']:
            raise ValueError('Registry changed total or exceeded page limit')
        for service in body['data']:
            if not isinstance(service, dict) or any(not isinstance(service.get(key), str) or not service[key] for key in ('id', 'name', 'uri')):
                raise ValueError('Invalid service identity')
            if type(service.get('port')) is not int or not 1 <= service['port'] <= 65535:
                raise ValueError('Invalid service port')
            if service['id'] in seen_ids or service['name'] in seen_names:
                raise ValueError('Duplicate registry service')
            seen_ids.add(service['id'])
            seen_names.add(service['name'])
            services.append(service)
        expected_path = paging.get('next')
        if expected_path is not None and not isinstance(expected_path, str):
            raise ValueError('Invalid registry next link')
        if index < len(pages) - 1 and not expected_path:
            raise ValueError('Unexpected registry page after the last page')
    if expected_path or len(services) != total:
        raise ValueError('Incomplete registry pagination')
    return {
        'schema': 'meb.navigation.services.v1',
        'observed_at_utc': datetime.now(timezone.utc).isoformat(),
        'observed_monotonic_ns': time.monotonic_ns(),
        'source': {key: receipt.get(key) for key in ('session', 'qemu_pid', 'guest', 'uid', 'kernel', 'firmware')},
        'registry_url': 'http://[::1]:80/',
        'transport_stdout_sha256': hashlib.sha256(receipt['stdout'].encode()).hexdigest(),
        'complete': True,
        'total': total,
        'services': services,
        'pages': pages,
    }


def capture_services():
    from hvf_guest_command import run, session
    directory, current, _ = session('linux')
    epoch = (str(directory), current['qemu_pid'])
    receipt = run('linux', service_registry_guest_command())
    after_directory, after, _ = session('linux')
    if (receipt['session'], receipt['qemu_pid']) != epoch or (str(after_directory), after['qemu_pid']) != epoch:
        raise RuntimeError('HMI session changed during registry capture')
    return normalize_service_registry_receipt(receipt)


def write_json(path, value):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, 'x', encoding='utf-8', opener=lambda name, flags: os.open(name, flags, 0o600)) as stream:
        json.dump(value, stream, ensure_ascii=False, indent=2)
        stream.write('\n')


def collect(path, count, interval):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, 'x', encoding='utf-8', opener=lambda name, flags: os.open(name, flags, 0o600)) as stream:
        for index in range(count):
            snapshot = capture()
            stream.write(json.dumps(snapshot, ensure_ascii=False) + '\n')
            stream.flush()
            if index + 1 < count:
                time.sleep(interval)
    return {'path': str(path.resolve()), 'samples': count}


class NavigationServer(ThreadingHTTPServer):
    daemon_threads = True

    def server_bind(self):
        TCPServer.server_bind(self)
        self.server_name, self.server_port = self.server_address

    def __init__(self, port, interval, capture_fn=capture):
        self.interval = interval
        self.capture_fn = capture_fn
        self.snapshot = None
        self.last_error = None
        self.lock = threading.Lock()
        self.stopped = threading.Event()
        super().__init__(('127.0.0.1', port), NavigationHandler)

    def refresh(self):
        while not self.stopped.is_set():
            try:
                snapshot = self.capture_fn()
            except Exception as error:
                with self.lock:
                    self.last_error = str(error)
            else:
                with self.lock:
                    self.snapshot = snapshot
                    self.last_error = None
            self.stopped.wait(self.interval)


class NavigationHandler(BaseHTTPRequestHandler):
    def do_GET(self):
        hosts = {'127.0.0.1:' + str(self.server.server_port), 'localhost:' + str(self.server.server_port)}
        origin = self.headers.get('Origin')
        if self.headers.get('Host') not in hosts or (origin and origin not in {'http://' + host for host in hosts}):
            self.respond(403, {'error': 'origin_not_allowed'})
            return
        if self.path not in ('/health', '/v1/navigation'):
            self.respond(404, {'error': 'not_found'})
            return
        with self.server.lock:
            snapshot = self.server.snapshot
            error = self.server.last_error
        ready = snapshot is not None and error is None and snapshot['summary']['capture_state'] != 'unavailable'
        age_ms = max(0, (time.monotonic_ns() - snapshot['observed_monotonic_ns']) / 1e6) if snapshot else None
        if self.path == '/health':
            body = {'ready': ready, 'age_ms': age_ms, 'error': error}
        else:
            body = {'delivery': {'age_ms': age_ms, 'error': error}, 'snapshot': snapshot}
        self.respond(200 if ready else 503, body)

    def respond(self, status, value):
        data = json.dumps(value, ensure_ascii=False).encode()
        self.send_response(status)
        self.send_header('Content-Type', 'application/json; charset=utf-8')
        self.send_header('Content-Length', str(len(data)))
        self.send_header('Cache-Control', 'no-store')
        self.send_header('X-Content-Type-Options', 'nosniff')
        self.end_headers()
        self.wfile.write(data)

    def log_message(self, format, *args):
        pass


def main():
    parser = argparse.ArgumentParser()
    actions = parser.add_subparsers(dest='action', required=True)
    snapshot_parser = actions.add_parser('snapshot')
    snapshot_parser.add_argument('--output', type=Path)
    services_parser = actions.add_parser('services')
    services_parser.add_argument('--output', type=Path)
    collect_parser = actions.add_parser('collect')
    collect_parser.add_argument('--output', type=Path, required=True)
    collect_parser.add_argument('--count', type=int, default=3)
    collect_parser.add_argument('--interval', type=float, default=2)
    server_parser = actions.add_parser('serve')
    server_parser.add_argument('--port', type=int, default=0)
    server_parser.add_argument('--interval', type=float, default=2)
    server_parser.add_argument('--descriptor', type=Path, required=True)
    args = parser.parse_args()
    if hasattr(args, 'interval') and args.interval < 1:
        parser.error('interval must be at least 1 second')
    if args.action == 'services':
        services = capture_services()
        if args.output:
            write_json(args.output, services)
            print(json.dumps({'path': str(args.output.resolve()), 'total': services['total'], 'pages': len(services['pages'])}, ensure_ascii=False))
        else:
            print(json.dumps(services, ensure_ascii=False))
    elif args.action == 'snapshot':
        snapshot = capture()
        if args.output:
            write_json(args.output, snapshot)
            print(json.dumps({'path': str(args.output.resolve()), 'summary': snapshot['summary']}, ensure_ascii=False))
        else:
            print(json.dumps(snapshot, ensure_ascii=False))
    elif args.action == 'collect':
        if args.count < 1:
            parser.error('count must be positive')
        print(json.dumps(collect(args.output, args.count, args.interval), ensure_ascii=False))
    else:
        with NavigationServer(args.port, args.interval) as server:
            record = {'pid': os.getpid(), 'url': 'http://127.0.0.1:' + str(server.server_port), 'interval_seconds': args.interval}
            write_json(args.descriptor, record)
            worker = threading.Thread(target=server.refresh, daemon=True)
            worker.start()
            def stop(signum, frame):
                server.stopped.set()
                threading.Thread(target=server.shutdown, daemon=True).start()
            signal.signal(signal.SIGTERM, stop)
            signal.signal(signal.SIGINT, stop)
            print(json.dumps(record), flush=True)
            try:
                server.serve_forever()
            finally:
                server.stopped.set()
                worker.join(timeout=14)


if __name__ == '__main__':
    main()
