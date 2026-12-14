import unittest
from exact_span import exact_window

class WindowTests(unittest.TestCase):
    def test_unicode_offsets(self):
        text='\U0001f600 '*100+'Energia citt\u00e0'+' z'*100
        a,b,q=exact_window(text,'CITT\u00c0')
        self.assertEqual(q,text[a:b]); self.assertIn('citt\u00e0',q); self.assertLessEqual(b-a,160)
    def test_no_invented_accent_fold(self):
        self.assertIsNone(exact_window('citt\u00e0','citta'))
    def test_literal_not_operator(self):
        self.assertIsNone(exact_window('hello','.*'))
    def test_word_boundary(self):
        self.assertIsNone(exact_window('sunflower','sun'))
    def test_tail(self):
        text='a '*500+'needle'; a,b,q=exact_window(text,'needle',64)
        self.assertEqual(b,len(text)); self.assertEqual(q,text[a:b]); self.assertIn('needle',q)
    def test_bounds(self):
        for query,width in [('a'*65,160),('a '*17,160),('a',True),('a',513)]:
            with self.assertRaises(ValueError): exact_window('a',query,width)
    def test_markup_is_literal(self):
        self.assertEqual(exact_window('<script>x</script>','script')[2],'<script>x</script>')
