#!/usr/bin/env python3
"""Drive rg600l-eif-confirm against a fake libmipc_msg under ASan/UBSan.

Covers the contract recovered from r43 mtk_netagent, the E5 vendor log, the
SDK and the Y5 A trial: the netagent client registers PS0 INTERNAL_EIF; an
IFUP whose transaction the modem's call table (DATA_GET_CALL) shows on that
interface with a non-IMS, non-emergency APN type gets one INTERNAL_EIF_REQ
(TRANSID uint32, CMD IFUP uint8), with one r43-width resend on
INVALID_PARAMETERS; nothing else is ever answered.
This checks behaviour only. Target ABI and modem acceptance need hardware.
"""
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

HERE = Path(__file__).resolve().parent
SOURCE = HERE.parents[2] / 'distribution/openwrt/feed/modem-runtime/modem-runtime-rg600l/src/eif-confirm.c'
FAKE = HERE / 'fake-mipc.c'
CC = shutil.which('cc') or shutil.which('gcc')
SAN = ['-fsanitize=address,undefined', '-fno-sanitize-recover=undefined',
       '-fno-omit-frame-pointer', '-g', '-O1']


DEFAULT = '0,402,2,1;1,101,1,1;2,502,2,1'


def eif(transaction, cmd=0):
    return f'0x10,0x4302,{transaction},{cmd}'


@unittest.skipUnless(CC, 'needs a host C compiler')
class EifConfirm(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.work = Path(tempfile.mkdtemp())
        cls.fake = cls.work / 'libmipc_msg.so'
        flags = ['-std=gnu11', '-Wall', '-Wextra', '-Werror', *SAN]
        subprocess.run([CC, *flags, '-fPIC', '-shared', '-o', cls.fake, FAKE, '-lpthread'],
                       check=True)
        cls.binary = cls.work / 'eif-confirm'
        libs = ['-ldl'] if os.uname().sysname == 'Linux' else []
        subprocess.run([CC, *flags, '-o', cls.binary, SOURCE, '-lpthread', *libs], check=True)

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.work)

    def run_case(self, events=(), results='', settle='1', init='', args=None, timeout=60,
                 calls=DEFAULT):
        log = self.work / 'log'
        log.unlink(missing_ok=True)
        env = {'PATH': '/usr/bin:/bin', 'FAKE_LOG': str(log), 'FAKE_EVENTS': ';'.join(events),
               'FAKE_RESULTS': results, 'FAKE_SETTLE': settle, 'FAKE_INIT': init,
               'FAKE_CALLS': calls,
               'ASAN_OPTIONS': 'detect_leaks=0', 'UBSAN_OPTIONS': 'print_stacktrace=1'}
        argv = args if args is not None else ['--library', str(self.fake)]
        run = subprocess.run([self.binary, *argv], env=env, capture_output=True, text=True,
                             timeout=timeout, check=False)
        self.assertNotIn('Sanitizer', run.stderr)
        lines = log.read_text().splitlines() if log.exists() else []
        requests = [dict(f.split('=') for f in line.split()[1:])
                    for line in lines if line.startswith('req ')]
        return run, requests, lines

    def sent(self, requests):
        return [(int(r['transid']), int(r['width'])) for r in requests]

    def test_registers_as_netagent_for_ps0_eif_only(self):
        run, requests, lines = self.run_case()
        self.assertEqual(run.returncode, 0, run.stderr)
        self.assertEqual(lines, ['init netagent', 'register ps=16 id=0x4302 api_cb=0'])
        self.assertEqual(requests, [])

    def test_ifup_confirmed_once_with_sdk_message(self):
        run, requests, lines = self.run_case([eif(402)], '0')
        self.assertEqual(run.returncode, 0, run.stderr)
        self.assertEqual(requests, [{'id': '0x0313', 'ps': '16', 'transid': '402', 'cmd': '0',
                                     'width': '1', 'tlvs': '2', 'api_cb': '0'}])
        self.assertEqual([l for l in lines if l.startswith('query')],
                         ['query id=0x0205 call=0'])
        self.assertIn('transaction 402 call 0 interface 2 apn-type 0x1', run.stderr)
        self.assertIn('transaction 402 cmd-width 1 result 0', run.stderr)
        run, requests, _ = self.run_case([eif(101)], '0')
        self.assertEqual(self.sent(requests), [(101, 1)])

    def test_invalid_parameters_resends_once_in_r43_width(self):
        run, requests, _ = self.run_case([eif(402)], '21,0')
        self.assertEqual(self.sent(requests), [(402, 1), (402, 4)])
        self.assertEqual({r['cmd'] for r in requests}, {'0'})
        self.assertIn('cmd-width 4 result 0', run.stderr)
        self.assertEqual(self.sent(self.run_case([eif(402)], '21,21')[1]),
                         [(402, 1), (402, 4)])
        self.assertEqual(self.sent(self.run_case([eif(402)], '2')[1]), [(402, 1)])

    def test_ims_emergency_and_unknown_calls_left_to_the_modem(self):
        for apn_type in (0x0, 0x2, 0x3, 0x100, 0x102):
            with self.subTest(apn_type=apn_type):
                run, requests, _ = self.run_case([eif(101)], calls=f'4,101,1,{apn_type}')
                self.assertEqual(requests, [])
                self.assertIn('left to the modem', run.stderr)
        for calls in ('', '0,401,2,1', '0,402,3,1', '0,402,-,1', '0,402,2,-', '0,-,2,1'):
            with self.subTest(calls=calls):
                run, requests, lines = self.run_case([eif(402)], calls=calls, settle='4')
                self.assertEqual(requests, [])
                self.assertIn('transaction 402: no matching call', run.stderr)
                self.assertEqual(sum(l.startswith('query') for l in lines), 48)
        run, requests, _ = self.run_case([eif(101), eif(402)], calls='0,101,1,2;7,402,2,1')
        self.assertEqual(self.sent(requests), [(402, 1)])

    def test_call_appearing_shortly_after_ifup_is_found(self):
        run, requests, _ = self.run_case([eif(402)], calls='0,402,2,1,1', settle='3')
        self.assertEqual(self.sent(requests), [(402, 1)])

    def test_exactly_once_until_retired(self):
        events = [eif(402), eif(402), eif(402, 4), 'sleep:1', eif(402, 1), eif(402), 'sleep:1',
                  eif(502), 'sleep:1', eif(101)]
        run, requests, _ = self.run_case(events)
        self.assertEqual(self.sent(requests), [(402, 1), (402, 1), (502, 1), (101, 1)])
        self.assertEqual(run.stderr.count('duplicate IFUP ignored'), 1)
        self.assertEqual(run.stderr.count('transaction 402 retired'), 2)

    def test_failed_or_unanswered_confirmation_may_be_retried(self):
        run, requests, _ = self.run_case([eif(402), 'sleep:1', eif(402)], '2,0')
        self.assertEqual(self.sent(requests), [(402, 1), (402, 1)])
        run, requests, _ = self.run_case([eif(402), 'sleep:12', eif(402)],
                                         'late:11:0,0', settle='2')
        self.assertEqual(self.sent(requests), [(402, 1), (402, 1)])
        self.assertIn('transaction 402 no confirmation', run.stderr)
        self.assertIn('late confirmation ignored', run.stderr)
        self.assertEqual(run.stderr.count('transaction 402 cmd-width 1 result 0'), 1)

    def test_other_commands_and_malformed_indications_are_not_answered(self):
        events = [eif(402, 1), eif(402, 4), eif(402, 5), eif(402, 6),
                  '0x20,0x4302,402,0', '0x10,0x4401,402,0', '0x10,0x4302,-,0',
                  '0x10,0x4302,0xffffffff,0', '0x10,0x4302,402,-', '0x10,0x4302,402,w4:0',
                  '0x10,0x4205,2,w4:2,1', eif(303)]
        run, requests, lines = self.run_case(events, settle='4')
        self.assertEqual(run.returncode, 0, run.stderr)
        self.assertEqual(requests, [])
        self.assertEqual(run.stderr.count('malformed indication ignored'), 7)
        self.assertEqual(sum(l.startswith('query') for l in lines), 48)

    def test_startup_failures(self):
        self.assertEqual(self.run_case(init='fail')[0].returncode, 75)
        self.assertEqual(self.run_case(args=['--library', str(self.work / 'absent.so')])[0]
                         .returncode, 69)
        self.assertEqual(self.run_case(args=['--library', 'relative.so'])[0].returncode, 64)
        self.assertEqual(self.run_case(args=[])[0].returncode, 64)


if __name__ == '__main__':
    unittest.main()
