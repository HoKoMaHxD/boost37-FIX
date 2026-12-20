import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import AsyncMock, Mock
from one_time_login import LoginError, login, parse_ticket, save_token


class LoginTests(unittest.IsolatedAsyncioTestCase):
    async def test_success_saves_only_selected_slot_without_probe(self):
        with tempfile.TemporaryDirectory() as root:
            path = Path(root)
            save_token('old-slot-one', 1, path)
            http = Mock()
            http.request = AsyncMock(side_effect=[{'method': 'one_time_login'}, {'token': 'new-test-token'}])
            ask = AsyncMock(return_value='https://discord.com/login?ticket=sample-ticket')
            await login(http, lambda *args: args, 'owner@example.test', ask, 2, path)
            self.assertEqual(json.loads((path / 'reader-token-2.json').read_text()), {'token': 'new-test-token'})
            self.assertEqual(json.loads((path / 'reader-token-1.json').read_text()), {'token': 'old-slot-one'})
            self.assertEqual(http.request.await_count, 2)
            http.request.assert_any_await(('POST', '/auth/one-time-login'), json={'ticket': 'sample-ticket'})
            if os.name == 'posix':
                self.assertEqual((path / 'reader-token-2.json').stat().st_mode & 0o777, 0o600)

    async def test_ineligible_or_mfa_never_consumes_ticket(self):
        for response in ({'method': 'password_reset'}, {}, None, {'method': 'one_time_login', 'mfa': True}):
            http = Mock()
            http.request = AsyncMock(return_value=response)
            ask = AsyncMock()
            with tempfile.TemporaryDirectory() as root, self.assertRaises(LoginError):
                await login(http, lambda *args: args, 'owner@example.test', ask, 1, Path(root))
            ask.assert_not_awaited()
            self.assertEqual(http.request.await_count, 1)

    async def test_failed_exchange_preserves_existing_token(self):
        with tempfile.TemporaryDirectory() as root:
            path = Path(root)
            save_token('existing-token', 1, path)
            for response in ({'mfa': True}, {}, {'token': 'bad\ntoken'}):
                http = Mock()
                http.request = AsyncMock(side_effect=[{'method': 'one_time_login'}, response])
                with self.assertRaises(LoginError):
                    await login(http, lambda *args: args, 'owner@example.test', AsyncMock(return_value='ticket'), 1, path)
                self.assertEqual(json.loads((path / 'reader-token-1.json').read_text()), {'token': 'existing-token'})

    def test_ticket_validation(self):
        self.assertEqual(parse_ticket('sample-ticket'), 'sample-ticket')
        self.assertEqual(parse_ticket('https://discord.com/login?token=a%2Eb'), 'a.b')
        for url in ('https://evil.test/?ticket=a', 'https://discord.com.evil.test/?ticket=a',
                    'http://discord.com/?ticket=a', 'https://discord.com/reset?token=a',
                    'https://discord.com/reset#token=a', 'https://discord.com/?ticket=a&token=b',
                    'https://discord.com/?ticket=a&ticket=b', '', 'bad ticket'):
            with self.subTest(url=url), self.assertRaises(LoginError):
                parse_ticket(url)


if __name__ == '__main__':
    unittest.main()
