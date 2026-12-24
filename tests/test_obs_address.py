"""OBS sources that survive port changes, and the remembered VPN share."""
import http.client
import json
import socket
import tempfile
import time
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

import server as server_module
from tracker.desktop_backend import LocalBackend
from server import FixedOverlayAddress, RemoteOverlayShare
from tracker.api.overlay import obs_address


class FixedAddressTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name) / 'runtime'
        # Off the real port: a tracker may be open while the tests run.
        probe = socket.socket()
        probe.bind(('127.0.0.1', 0))
        self.port = probe.getsockname()[1]
        probe.close()
        for patcher in (patch.object(FixedOverlayAddress, 'PORT', self.port),
                        patch.object(FixedOverlayAddress, 'RETRY_SECONDS', .05)):
            patcher.start()
            self.addCleanup(patcher.stop)

    def get(self, url, path):
        conn = http.client.HTTPConnection(url.split('//')[1].rstrip('/'), timeout=10)
        conn.request('GET', path)
        response = conn.getresponse()
        data = response.read()
        conn.close()
        return response.status, data

    def wait(self, condition):
        deadline = time.monotonic() + 5
        while not condition() and time.monotonic() < deadline:
            time.sleep(.02)
        self.assertTrue(condition())

    def test_sources_keep_their_address_when_the_usual_ports_are_busy(self):
        holders = []
        for port in (8765, self.port):
            holder = socket.socket()
            self.addCleanup(holder.close)
            try:
                holder.bind(('127.0.0.1', port))
                holder.listen()
            except OSError:
                pass  # Already in use by something else: busy all the same.
            holders.append(holder)
        backend = LocalBackend(self.root, 'principal').start()
        try:
            self.assertNotEqual(backend.server.server_port, 8765)
            status, data = self.get(backend.url, '/api/overlay/address')
            self.assertEqual((status, json.loads(data)),
                             (200, {'base_url': f'http://127.77.87.1:{self.port}', 'ready': True}))
            self.assertEqual(self.get(backend.obs_address.base_url, '/overlay?layer=hp')[0], 200)
            # Switching runs changes the data, not the address.
            created = backend.create_profile('Otra')['created']
            backend.switch_profile(created)
            session = json.loads(self.get(backend.obs_address.base_url, '/api/session')[1])
            self.assertEqual(session['profile'], created)
        finally:
            backend.close()

    def test_the_demo_answers_without_an_address(self):
        request = SimpleNamespace(ctx=SimpleNamespace(obs_address=None), reply=Mock())
        obs_address(request, None)
        request.reply.assert_called_once_with(200, {})

    def test_each_window_has_its_own_address(self):
        self.assertNotEqual(FixedOverlayAddress(1).base_url, FixedOverlayAddress(2).base_url)

    def test_waits_for_a_busy_address_instead_of_moving(self):
        address = FixedOverlayAddress(1)
        holder = server_module.TrackerHTTPServer(address.address, None)
        address.start(server_module.make_handler(object(), 'token'))
        self.addCleanup(address.close)
        self.assertFalse(address.status()['ready'])
        holder.server_close()
        self.wait(lambda: address.status()['ready'])
        self.assertEqual(address.server.server_address, address.address)

    def test_closing_while_waiting_does_not_hang(self):
        address = FixedOverlayAddress(1)
        holder = server_module.TrackerHTTPServer(address.address, None)
        address.start(server_module.make_handler(object(), 'token'))
        address.close()
        holder.server_close()
        self.assertFalse(address.thread.is_alive())


class RememberedShareTests(unittest.TestCase):
    """127.0.0.1 is refused as a VPN address, so the memory file is written by hand."""
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.memory = Path(folder.name) / 'vpn.json'
        probe = socket.socket()
        probe.bind(('127.0.0.1', 0))
        self.port = probe.getsockname()[1]
        probe.close()

    def share(self):
        share = RemoteOverlayShare(object(), object(), memory=self.memory)
        self.addCleanup(share.close)
        return share

    def wait(self, condition):
        deadline = time.monotonic() + 5
        while not condition() and time.monotonic() < deadline:
            time.sleep(.02)
        self.assertTrue(condition())

    def test_restores_the_same_port_once_it_is_free(self):
        self.memory.write_text(json.dumps({'ip': '127.0.0.1', 'port': self.port}))
        holder = server_module.TrackerHTTPServer(('127.0.0.1', self.port), None)
        with patch.object(RemoteOverlayShare, 'RETRY_SECONDS', .05):
            share = self.share()
            share.restore()
            self.wait(lambda: 'warning' in share.status())
            self.assertFalse(share.status()['enabled'])
            holder.server_close()
            self.wait(lambda: share.status()['enabled'])
        self.assertEqual(share.status()['port'], self.port)
        share.close()
        self.assertTrue(self.memory.exists())  # closing the app is not turning it off

    def test_turning_it_off_forgets_it_and_damage_is_ignored(self):
        self.memory.write_text(json.dumps({'ip': '127.0.0.1', 'port': self.port}))
        share = self.share()
        share.configure(False)
        self.assertFalse(self.memory.exists())
        for damaged in ('', '[]', '{"ip":1,"port":2}', '{"ip":"127.0.0.1","port":0}'):
            self.memory.write_text(damaged)
            share.restore()
            self.assertIsNone(share.retry)


if __name__ == '__main__':
    unittest.main()
