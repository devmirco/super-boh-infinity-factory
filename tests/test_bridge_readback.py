import hashlib
import unittest
from bridge_readback import correlate

class BridgeTests(unittest.TestCase):
    def test_correlation(self):
        q={"task_id":"fixture","nonce":"synthetic","kind":"status"}
        r={"task_id":"fixture","kind":"status","result":"PASS","nonce_sha256":hashlib.sha256(b"synthetic").hexdigest()}
        self.assertTrue(correlate(q,r))
        for change in ({"task_id":"other"},{"kind":"ping"},{"result":"FAIL"},{"nonce_sha256":"0"*64}):
            self.assertFalse(correlate(q,{**r,**change}))
        self.assertFalse(correlate({**q,"kind":"shell"},r))
