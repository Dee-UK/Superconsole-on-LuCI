#!/usr/bin/env python3
"""Exercise the native helper against qlril callback ordering, without a modem."""
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

SOURCE = Path(__file__).with_name('network-scan.c')
STUB = r'''
#include <stdint.h>
#include <stdlib.h>
#include <string.h>
#include <pthread.h>
#include <unistd.h>
static void (*cb)(const void *);
static void emit(unsigned status,unsigned count) {
    unsigned char result[4552]={0};
    memcpy(result,&status,4); result[4]=count;
    cb(result);
}
static void *later(void *unused) {
    (void)unused; usleep(100000); emit(1,32); return 0;
}
int ql_nw_init(int unused) { (void)unused; return 0; }
int ql_nw_cell_band_scan(const int32_t *req,void (*callback)(const void *)) {
    cb=callback;
    const char *mode=getenv("FAKE_SCAN");
    if(req[0]) {
        if(!strcmp(mode,"natural")) emit(0,3);
        if(!strcmp(mode,"empty")) emit(0,0);
        return 0;
    }
    if(!strcmp(mode,"result_first")) { emit(1,32); emit(0,0); }
    else {
        emit(0,0);
        if(strcmp(mode,"ack_only")) {
            pthread_t thread; pthread_create(&thread,0,later,0); pthread_detach(thread);
        }
    }
    return 0;
}
'''

class ScanCallbacks(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.root = Path(cls.tmp.name)
        stub = cls.root/'sdk.c'
        stub.write_text(STUB)
        cc = os.environ.get('CC', 'cc')
        shared = '-dynamiclib' if sys.platform == 'darwin' else '-shared'
        subprocess.run([cc, shared, '-fPIC', '-pthread', str(stub), '-o', str(cls.root/'libqlril.so')], check=True)
        # Isolate the helper's local lock from other test runs and real tools.
        source = cls.root/'scan.c'
        source.write_text(SOURCE.read_text().replace('/tmp/modemctl-network-scan.lock', str(cls.root/'scan.lock')))
        cls.exe = cls.root/'scan'
        subprocess.run([cc, '-std=c11', '-D_DEFAULT_SOURCE', str(source), '-ldl', '-o', str(cls.exe)], check=True)

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def run_mode(self, mode):
        env = dict(os.environ, FAKE_SCAN=mode)
        env['DYLD_LIBRARY_PATH' if sys.platform == 'darwin' else 'LD_LIBRARY_PATH'] = str(self.root)
        return subprocess.run([str(self.exe), '2', '120'], input='stop\n', text=True, capture_output=True, env=env, timeout=15)

    def test_scan_results(self):
        for mode, status, count in [('ack_first',1,32), ('result_first',1,32), ('natural',0,3), ('empty',0,0)]:
            with self.subTest(mode=mode):
                run = self.run_mode(mode)
                self.assertEqual(run.returncode, 0, run.stderr)
                rows = [line[5:] for line in run.stdout.splitlines() if line.startswith('SCAN ')]
                self.assertEqual(len(rows), 1)
                raw = bytes.fromhex(rows[0])
                self.assertEqual(len(raw), 4552)
                self.assertEqual((int.from_bytes(raw[:4], 'little'), raw[4]), (status,count))

    def test_phase_budgets_and_deadline(self):
        env = dict(os.environ, FAKE_SCAN='ack_first')
        env['DYLD_LIBRARY_PATH' if sys.platform == 'darwin' else 'LD_LIBRARY_PATH'] = str(self.root)
        for limit in ('60', '150', '300'):
            run = subprocess.run([str(self.exe), '2', limit], input='stop\n', text=True, capture_output=True, env=env, timeout=5)
            self.assertEqual(run.returncode, 0, run.stderr)
        for limit in ('0', '-1', '601', 'bad'):
            run = subprocess.run([str(self.exe), '2', limit], capture_output=True, env=env, timeout=5)
            self.assertEqual(run.returncode, 2)
        # Keep stdin open: EOF means Stop, not expiry of the scan deadline.
        with tempfile.TemporaryFile() as output:
            proc = subprocess.Popen([str(self.exe), '2', '1'], stdin=subprocess.PIPE, stdout=output, stderr=subprocess.PIPE, env=env)
            try:
                proc.wait(timeout=5)
                self.assertEqual(proc.returncode, 0)
                output.seek(0)
                text = output.read().decode()
                self.assertIn('FINISH timeout', text)
                self.assertIn('SCAN 0100000020', text)
            finally:
                if proc.poll() is None: proc.kill(); proc.wait()
                proc.stdin.close()
                proc.stderr.close()

    def test_acknowledgement_is_not_a_result(self):
        run = self.run_mode('ack_only')
        self.assertNotEqual(run.returncode, 0)
        self.assertNotIn('SCAN ', run.stdout)
        self.assertIn('original scan result was not received', run.stderr)

if __name__ == '__main__':
    unittest.main()
