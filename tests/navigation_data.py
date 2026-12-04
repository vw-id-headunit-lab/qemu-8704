from pathlib import Path
import importlib.util
import contextlib
import io
import json
import shlex
import sys
import tempfile
import threading
import types
import urllib.error
import urllib.request
from unittest.mock import patch

root = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('navigation_data_under_test', root / 'tools/navigation_data.py')
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)


def receipt(resources=None):
    rows = []
    for key, port, path in (module.RESOURCES if resources is None else resources):
        data = [{'status': 'navi-starting-up'}] if key == 'navigation_status' else []
        rows.append(dict(key=key, port=port, path=path, http_status=200,
                         raw_text=json.dumps(dict(status='ok', data=data, timestamp=17))))
    return dict(exit=0, stdout=json.dumps(rows), guest='linux', uid=65534,
                session='/fixture', qemu_pid=123, kernel='fixture', firmware='8704')


assert len(module.RESOURCES) == 9
assert len(module.PUBLISHED_RESOURCES) == 22
assert module.PUBLISHED_RESOURCES[:9] == module.RESOURCES
assert len({item[0] for item in module.PUBLISHED_RESOURCES}) == 22
full_receipt = receipt(module.PUBLISHED_RESOURCES)
full_sample = module.normalize_receipt(full_receipt, module.PUBLISHED_RESOURCES)
assert len(full_sample['resources']) == 22
assert full_sample['resources']['route_links']['quality'] == 'empty'
assert full_sample['resources']['cross_lanes']['provider_timestamp'] == 17
fake_guest = types.ModuleType('hvf_guest_command')
commands = []
def fake_run(guest, command):
    assert guest == 'linux'
    commands.append(command)
    return full_receipt
fake_guest.run = fake_run
fake_guest.session = lambda guest: (Path('/fixture'), {'qemu_pid': 123}, 0)
with patch.dict(sys.modules, {'hvf_guest_command': fake_guest}):
    actual = module.capture()
assert actual['resources'] == full_sample['resources']
assert len(commands) == 1 and len(commands[0].encode('utf-8')) <= 4096
assert 'timeout=0.25' in commands[0]
assert 'timeout=.25' in module.guest_command().replace('timeout=.5', 'timeout=.25')
bad_extra = dict(full_receipt)
extra_rows = json.loads(bad_extra['stdout'])
extra_rows[-1]['http_status'] = 503
bad_extra['stdout'] = json.dumps(extra_rows)
partial = module.normalize_receipt(bad_extra, module.PUBLISHED_RESOURCES)
assert partial['summary']['capture_state'] == 'partial'
assert partial['resources']['signs']['quality'] == 'http_error'


sample = module.normalize_receipt(receipt())
assert sample['summary']['navigation_status'] == 'navi-starting-up'
assert sample['summary']['capture_state'] == 'ok'
assert sample['resources']['lanes']['quality'] == 'empty'
assert sample['resources']['lanes']['provider_timestamp'] == 17
assert 'trafficLight' not in json.dumps(sample)

for kind in ('http', 'json', 'truncated', 'schema'):
    value = receipt()
    rows = json.loads(value['stdout'])
    if kind == 'http':
        rows[0]['http_status'] = 404
    elif kind == 'json':
        rows[0]['raw_text'] = '{'
    elif kind == 'truncated':
        rows[0]['truncated'] = True
    else:
        rows[0]['raw_text'] = '[]'
    value['stdout'] = json.dumps(rows)
    result = module.normalize_receipt(value)
    assert result['resources']['navigation_status']['quality'] in ('http_error', 'invalid_json', 'truncated', 'unexpected_schema')
    assert result['summary']['capture_state'] == 'partial'

value = receipt()
rows = json.loads(value['stdout'])
for row in rows:
    row['http_status'] = 503
value['stdout'] = json.dumps(rows)
assert module.normalize_receipt(value)['summary']['capture_state'] == 'unavailable'

for kind in ('exit', 'missing', 'identity'):
    value = receipt()
    if kind == 'exit':
        value['exit'] = 2
    else:
        rows = json.loads(value['stdout'])
        if kind == 'missing':
            rows.pop()
        else:
            rows[0]['path'] = '/other/'
        value['stdout'] = json.dumps(rows)
    try:
        module.normalize_receipt(value)
    except (ValueError, RuntimeError):
        pass
    else:
        raise AssertionError(kind)

with tempfile.TemporaryDirectory() as directory:
    path = Path(directory) / 'sample.json'
    module.write_json(path, sample)
    assert path.stat().st_mode & 0o777 == 0o600
    try:
        module.write_json(path, {})
    except FileExistsError:
        pass
    else:
        raise AssertionError('Existing output replaced')

with patch('socket.getfqdn', side_effect=AssertionError('Unexpected reverse DNS lookup')), module.NavigationServer(0, 1, capture_fn=lambda: sample) as server:
    server.snapshot = sample
    worker = threading.Thread(target=server.refresh, daemon=True)
    serving = threading.Thread(target=server.serve_forever, daemon=True)
    worker.start()
    serving.start()
    base = 'http://127.0.0.1:' + str(server.server_port)
    with urllib.request.urlopen(base + '/v1/navigation', timeout=3) as response:
        body = json.load(response)
        assert body['snapshot']['source']['session'] == '/fixture'
        assert body['delivery']['age_ms'] >= 0
    request = urllib.request.Request(base + '/v1/navigation', headers={'Origin': 'https://example.invalid'})
    try:
        urllib.request.urlopen(request, timeout=3)
    except urllib.error.HTTPError as error:
        assert error.code == 403
    else:
        raise AssertionError('Cross-origin response allowed')
    server.stopped.set()
    worker.join(timeout=2)
    with server.lock:
        server.last_error = 'fixture source unavailable'
    try:
        urllib.request.urlopen(base + '/v1/navigation', timeout=3)
    except urllib.error.HTTPError as error:
        assert error.code == 503
        assert json.load(error)['delivery']['error'] == 'fixture source unavailable'
    else:
        raise AssertionError('Source failure hidden')
    server.stopped.set()
    server.shutdown()
    worker.join(timeout=2)
    serving.join(timeout=2)

def registry_receipt():
    pages = []
    for index, (name, port) in enumerate([('navigation', 1337), ('input', 49611)]):
        paging = dict(limit=1, offset=index, total=2)
        if index == 0:
            paging['next'] = '/?$limit=1&$offset=1'
        body = dict(status='ok', data=[dict(id=str(index), name=name, port=port, uri='/' + name + '/')], paging=paging)
        pages.append(dict(path='/' if index == 0 else '/?$limit=1&$offset=1', http_status=200,
                          raw_text=json.dumps(body), captured_guest_unix=17.0))
    return dict(exit=0, stdout=json.dumps(pages), session='/fixture', qemu_pid=123,
                guest='linux', uid=65534, kernel='fixture', firmware='8704')


registry = registry_receipt()
discovered = module.normalize_service_registry_receipt(registry)
assert discovered['complete'] is True and discovered['total'] == 2
assert discovered['services'][1]['name'] == 'input' and discovered['services'][1]['port'] == 49611
assert len(discovered['pages']) == 2 and discovered['source']['qemu_pid'] == 123
for kind in ['partial', 'external', 'cycle', 'total', 'offset', 'duplicate_id', 'duplicate_name',
             'port', 'truncated', 'oversized', 'http', 'extra', 'next', 'paging', 'schema']:
    value = registry_receipt()
    pages = json.loads(value['stdout'])
    first, last = json.loads(pages[0]['raw_text']), json.loads(pages[1]['raw_text'])
    if kind == 'partial':
        pages = pages[:1]
    elif kind == 'external':
        first['paging']['next'] = pages[1]['path'] = 'http://example.invalid/'
    elif kind == 'cycle':
        first['paging']['next'] = pages[1]['path'] = '/'
    elif kind == 'total':
        last['paging']['total'] = 3
    elif kind == 'offset':
        last['paging']['offset'] = 0
    elif kind == 'duplicate_id':
        last['data'][0]['id'] = first['data'][0]['id']
    elif kind == 'duplicate_name':
        last['data'][0]['name'] = first['data'][0]['name']
    elif kind == 'port':
        last['data'][0]['port'] = True
    elif kind == 'truncated':
        pages[1]['truncated'] = True
    elif kind == 'http':
        pages[1]['http_status'] = 503
    elif kind == 'extra':
        first['paging'].pop('next')
    elif kind == 'next':
        last['paging']['next'] = '/?$limit=1&$offset=2'
    elif kind == 'paging':
        first.pop('paging')
    elif kind == 'schema':
        last['data'] = {}
    pages[0]['raw_text'] = json.dumps(first)
    if len(pages) == 2:
        pages[1]['raw_text'] = 'x' * 262145 if kind == 'oversized' else json.dumps(last)
    value['stdout'] = json.dumps(pages)
    try:
        module.normalize_service_registry_receipt(value)
    except ValueError:
        pass
    else:
        raise AssertionError('Incomplete or malformed registry accepted: ' + kind)

registry_guest = types.ModuleType('hvf_guest_command')
registry_commands = []
registry_guest.run = lambda guest, command: (registry_commands.append((guest, command)) or registry)
registry_guest.session = lambda guest: (Path('/fixture'), {'qemu_pid': 123}, 0)
with patch.dict(sys.modules, {'hvf_guest_command': registry_guest}):
    actual_registry = module.capture_services()
assert actual_registry['services'] == discovered['services']
assert registry_commands[0][0] == 'linux' and len(registry_commands[0][1].encode()) <= 4096
with patch.dict(sys.modules, {'hvf_guest_command': registry_guest}):
    with patch.object(registry_guest, 'session', side_effect=[(Path('/fixture'), {'qemu_pid': 123}, 0),
                                                           (Path('/fixture'), {'qemu_pid': 124}, 0)]):
        try:
            module.capture_services()
        except RuntimeError:
            pass
        else:
            raise AssertionError('Registry session change hidden')

class RegistryPageResponse:
    status = 200

    def __init__(self, text):
        self.body = text.encode()

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False

    def read(self, size):
        return self.body[:size]


class RegistryFixtureOpener:
    def __init__(self, pages):
        self.pages = pages
        self.urls = []

    def open(self, url, timeout):
        row = self.pages[len(self.urls)]
        assert url == 'http://[::1]:80' + row['path']
        self.urls.append(url)
        return RegistryPageResponse(row['raw_text'])


script = shlex.split(module.service_registry_guest_command())[2]
fixture_opener = RegistryFixtureOpener(json.loads(registry['stdout']))
with patch('urllib.request.build_opener', return_value=fixture_opener), contextlib.redirect_stdout(io.StringIO()) as output:
    exec(compile(script, '<registry-collector>', 'exec'), {})
assert len(fixture_opener.urls) == len(json.loads(output.getvalue())) == 2
for next_link in ['/', 'http://example.invalid/']:
    pages = json.loads(registry['stdout'])[:1]
    body = json.loads(pages[0]['raw_text'])
    body['paging']['next'] = next_link
    pages[0]['raw_text'] = json.dumps(body)
    fixture_opener = RegistryFixtureOpener(pages)
    with patch('urllib.request.build_opener', return_value=fixture_opener), contextlib.redirect_stdout(io.StringIO()):
        try:
            exec(compile(script, '<registry-collector>', 'exec'), {})
        except ValueError:
            pass
        else:
            raise AssertionError('Unsafe collector pagination accepted')
    assert len(fixture_opener.urls) == 1

print('NAVIGATION_DATA_UNIT_PASS raw_resources=9 published_resources=22 empty_preserved=1 errors_visible=1 private_exclusive_output=1 local_http=1 origin=1 source_failure=1 reverse_dns_free=1')
