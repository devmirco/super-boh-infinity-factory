"""Synthetic episodic-memory contract; no persistence or concurrent writers."""
import unittest
from dataclasses import replace
from hashlib import sha256
from provenance import Span, SourceBinding
from gamma_memory import Episode, EpisodeMemory
from exact_span import exact_window

class EpisodeTests(unittest.TestCase):
    def setUp(self):
        self.original = b'fixture'
        self.text = b'Wind energy'
        self.binding = SourceBinding('P','S','R1',sha256(self.original).hexdigest(),sha256(self.text).hexdigest())
        self.event = Episode('P','U','E1',Span(self.binding,0,4,'Wind'),'Possible trend')
        self.sources = {'S':(self.binding,self.original,self.text)}
        self.memory = EpisodeMemory('P','U',capacity=2)

    def add(self,event=None):
        return self.memory.append('P','U',event or self.event,self.sources.get)

    def recall(self):
        return self.memory.recall('P','U',self.sources.get)

    def test_roundtrip(self):
        self.assertTrue(self.add()); self.assertEqual(self.recall(),(self.event,))
        self.assertEqual(self.recall()[0].evidence.quote,'Wind')
        self.assertEqual(self.recall()[0].inference,'Possible trend')

    def test_idempotent(self):
        self.add(); self.assertFalse(self.add()); self.assertEqual(len(self.recall()),1)

    def test_conflict(self):
        self.add()
        with self.assertRaises(ValueError): self.add(replace(self.event,inference='Changed'))

    def test_scope(self):
        self.add()
        for p,u in [('Q','U'),('P','V')]:
            with self.assertRaises(PermissionError): self.memory.recall(p,u,self.sources.get)
            with self.assertRaises(PermissionError): self.memory.append(p,u,self.event,self.sources.get)
        with self.assertRaises(PermissionError): self.add(replace(self.event,owner='V'))

    def test_revoke(self):
        self.add(); self.sources.clear(); self.assertEqual(self.recall(),())
        with self.assertRaises(ValueError): self.add()

    def test_stale(self):
        self.add(); self.sources['S']=(replace(self.binding,revision='R2'),self.original,self.text)
        self.assertEqual(self.recall(),())

    def test_tamper(self):
        self.add(); self.sources['S']=(self.binding,b'bad',self.text)
        self.assertEqual(self.recall(),())

    def test_forgery(self):
        with self.assertRaises(ValueError): self.add(replace(self.event,evidence=replace(self.event.evidence,quote='Fake')))
        self.assertEqual(self.recall(),())

    def test_order_and_capacity(self):
        self.add(); e2=replace(self.event,event_id='E2'); self.add(e2)
        self.assertEqual(self.recall(),(e2,self.event))
        self.assertEqual(self.memory.recall('P','U',self.sources.get,limit=1),(e2,))
        with self.assertRaises(ValueError): self.add(replace(self.event,event_id='E3'))

    def test_bounds(self):
        for inference in ('x'*2049,'\x00','\ud800',None):
            with self.assertRaises(ValueError): self.add(replace(self.event,inference=inference))
        with self.assertRaises(ValueError): self.memory.recall('P','U',self.sources.get,limit=True)
        with self.assertRaises(ValueError): EpisodeMemory('P','U',capacity=True)

    def test_unavailable_resolver(self):
        self.add()
        def unavailable(_): raise RuntimeError('unavailable')
        with self.assertRaises(RuntimeError): self.memory.recall('P','U',unavailable)

    def test_exact_span_to_memory(self):
        text='\U0001f600 '*100+'Energy in citt\u00e0'+' z'*100
        raw=text.encode()
        binding=replace(self.binding,text_hash=sha256(raw).hexdigest())
        self.sources['S']=(binding,self.original,raw)
        span=Span(binding,*exact_window(text,'CITT\u00c0'))
        event=replace(self.event,evidence=span)
        self.assertTrue(self.add(event))
        self.assertEqual(self.recall()[0].evidence.quote,text[span.start:span.end])

    def test_cross_project_evidence(self):
        b=replace(self.binding,project='Q')
        self.sources['S']=(b,self.original,self.text)
        with self.assertRaises(ValueError): self.add(replace(self.event,evidence=replace(self.event.evidence,binding=b)))

    def test_revocation_does_not_mutate_history(self):
        self.add(); saved=self.sources.pop('S'); self.assertEqual(self.recall(),())
        self.sources['S']=saved; self.assertEqual(self.recall(),(self.event,))
