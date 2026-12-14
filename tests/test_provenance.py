import unittest
from dataclasses import replace
from hashlib import sha256
from provenance import SourceBinding, Span, verify_span, MAX_TEXT

class ProvenanceTests(unittest.TestCase):
    def setUp(self):
        self.original = b'fixture binary source'
        self.text = 'citt\u00e0 energia'.encode()
        self.record = SourceBinding('A','DOC','V1',sha256(self.original).hexdigest(),sha256(self.text).hexdigest())
        self.span = Span(self.record,0,5,'citt\u00e0')
    def verify(self, **kw):
        args = dict(span=self.span,trusted=self.record,original=self.original,text=self.text,authorized_project='A',current_revision='V1')
        args.update(kw)
        return verify_span(**args)
    def test_valid_unicode(self): self.assertTrue(self.verify())
    def test_original_tampering(self): self.assertFalse(self.verify(original=b'changed'))
    def test_text_tampering(self): self.assertFalse(self.verify(text=b'changed'))
    def test_wrong_project(self): self.assertFalse(self.verify(authorized_project='B'))
    def test_stale_revision(self): self.assertFalse(self.verify(current_revision='V2'))
    def test_forged_source(self): self.assertFalse(self.verify(span=replace(self.span,binding=replace(self.record,source='OTHER'))))
    def test_forged_quote(self): self.assertFalse(self.verify(span=replace(self.span,quote='hello')))
    def test_invalid_bounds(self):
        for start,end in [(-1,5),(0,999),(5,5),(False,5),(0,True)]:
            with self.subTest(start=start,end=end): self.assertFalse(self.verify(span=replace(self.span,start=start,end=end)))
    def test_invalid_utf8_even_with_matching_hash(self):
        data=b'\xff'; record=replace(self.record,text_hash=sha256(data).hexdigest())
        self.assertFalse(self.verify(text=data,trusted=record,span=replace(self.span,binding=record)))
    def test_bounds_and_types(self):
        for data in [b'',b'a'*(MAX_TEXT+1),'text',bytearray(self.text)]: self.assertFalse(self.verify(text=data))
    def test_invalid_registry(self):
        for record in [replace(self.record,source='../file'),replace(self.record,original_hash='bad')]:
            self.assertFalse(self.verify(trusted=record,span=replace(self.span,binding=record)))
    def test_exact_quote_no_normalization(self): self.assertFalse(self.verify(span=replace(self.span,quote='citta\u0300')))

if __name__ == '__main__': unittest.main()
