import hashlib
import json
from pathlib import Path
import tempfile
import threading
import queue
import unittest
from omega_guarded_ledger import ControlState, GuardedLedger
from omega_local_telemetry import cpu_percent
from factory import Ledger
from runtime_batch import run_batch


class GuardedRuntimeTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.path = Path(self.tmp.name) / "fixture.sqlite"
        self.control = ControlState()
        self.readings = (20, 30, 70)
        self.sample_calls = 0
        self.clock_value = 100
        self.clock_calls = 0
        self.on_clock = lambda: None
        self.on_sample = lambda: None
        self.ledger = GuardedLedger(self.path, self.control, self.sample, clock=self.clock)
        self.addCleanup(self.ledger.close)
        self.rows = [{"id": "a", "depends": []}, {"id": "b", "depends": ["a"]}]
        self.calls = []
        self.handlers = {"a": lambda: self.output("a"), "b": lambda: self.output("b")}
        self.verifiers = {"a": lambda b: b == b"a", "b": lambda b: b == b"b"}

    def clock(self):
        self.clock_calls += 1
        self.on_clock()
        return self.clock_value

    def sample(self):
        self.sample_calls += 1
        self.on_sample()
        return self.readings

    def output(self, task):
        self.calls.append(task)
        return task.encode("ascii")

    def run_batch(self, limit=2):
        return run_batch(self.ledger, self.rows, "fixture", self.handlers, self.verifiers, limit=limit)

    def test_startup_stop_and_pause_no_claim(self):
        for mode in ("STOP", "PAUSE"):
            self.control.set(mode, 1)
            result = self.run_batch()
            self.assertEqual(result["outcomes"], [])
            self.assertEqual(self.ledger.last_admission.reason, "NOT_PLAY")
        self.assertEqual(self.sample_calls, 0)
        self.assertEqual(self.calls, [])
        self.assertEqual(self.ledger.db.execute("SELECT SUM(attempts) FROM task").fetchone()[0], 0)

    def test_play_pause_resume_persistent_evidence(self):
        self.control.set("PLAY", 1)
        self.assertEqual(self.run_batch(1)["states"], {"a": "PASS", "b": "READY"})
        self.control.set("PAUSE", 1)
        self.assertEqual(self.run_batch()["outcomes"], [])
        self.control.set("PLAY", 1)
        self.assertEqual(self.run_batch()["states"], {"a": "PASS", "b": "PASS"})
        self.assertEqual(self.calls, ["a", "b"])
        readback = Ledger(self.path)
        try:
            self.assertEqual(readback.db.execute("PRAGMA integrity_check").fetchone()[0], "ok")
            for task, state, evidence, attempts in readback.db.execute("SELECT id,state,evidence,attempts FROM task ORDER BY id"):
                self.assertEqual((state, attempts), ("PASS", 1))
                self.assertEqual(json.loads(evidence)["sha256"], hashlib.sha256(task.encode()).hexdigest())
        finally:
            readback.close()

    def test_stop_after_first_handler_denies_next_claim(self):
        self.control.set("PLAY", 1)
        def first():
            self.control.set("STOP", 0)
            return self.output("a")
        self.handlers["a"] = first
        self.assertEqual(self.run_batch()["states"], {"a": "PASS", "b": "READY"})
        self.assertEqual(self.calls, ["a"])
        self.assertEqual(self.ledger.last_admission.reason, "NOT_PLAY")

    def test_resource_pressure_no_attempts(self):
        self.control.set("PLAY", 1)
        for readings in ((85, 30, 70), (20, 85, 70), (20, 30, 10)):
            self.readings = readings
            self.assertEqual(self.run_batch()["outcomes"], [])
            self.assertEqual(self.ledger.last_admission.reason, "RESOURCE_PAUSE")
        self.assertEqual(self.ledger.db.execute("SELECT SUM(attempts) FROM task").fetchone()[0], 0)

    def test_invalid_sample_and_exception_fail_closed(self):
        self.control.set("PLAY", 1)
        for readings in ((float("nan"), 30, 70), (20, 30), [20, 30, 70]):
            self.readings = readings
            self.assertEqual(self.run_batch()["outcomes"], [])
        def fail():
            raise OSError("synthetic failure")
        self.on_sample = fail
        self.assertEqual(self.run_batch()["outcomes"], [])
        self.assertEqual(self.ledger.last_admission.reason, "LOCAL_SAMPLE_FAILED")
        self.assertEqual(self.calls, [])

    def test_stop_during_sample(self):
        self.control.set("PLAY", 1)
        self.on_sample = lambda: self.control.set("STOP", 0)
        self.assertEqual(self.run_batch()["outcomes"], [])
        self.assertEqual(self.ledger.last_admission.reason, "CONTROL_CHANGED")

    def test_aba_during_sample(self):
        self.control.set("PLAY", 1)
        def change():
            self.control.set("STOP", 0)
            self.control.set("PLAY", 1)
        self.on_sample = change
        self.assertEqual(self.run_batch()["outcomes"], [])
        self.assertEqual(self.ledger.last_admission.reason, "CONTROL_CHANGED")

    def test_expiry_before_sql_claim(self):
        self.control.set("PLAY", 1)
        def tick():
            if self.clock_calls == 3:
                self.clock_value += 3
        self.on_clock = tick
        self.assertEqual(self.run_batch()["outcomes"], [])
        self.assertEqual(self.ledger.last_admission.reason, "STALE_TELEMETRY")
        self.assertEqual(self.ledger.db.execute("SELECT SUM(attempts) FROM task").fetchone()[0], 0)

    def test_expiry_before_commit_rolls_back_claim(self):
        self.control.set("PLAY", 1)
        def tick():
            if self.clock_calls == 4:
                self.clock_value += 3
        self.on_clock = tick
        self.assertEqual(self.run_batch()["outcomes"], [])
        self.assertEqual(self.ledger.last_admission.reason, "STALE_TELEMETRY")
        self.assertEqual(self.ledger.db.execute("SELECT state,attempts,token FROM task WHERE id='a'").fetchone(), ("PENDING", 0, None))
        self.assertFalse(self.ledger.db.in_transaction)
        self.assertEqual(self.calls, [])

    def test_clock_regression_rolls_back(self):
        self.control.set("PLAY", 1)
        def tick():
            if self.clock_calls == 4:
                self.clock_value -= 1
        self.on_clock = tick
        self.assertEqual(self.run_batch()["outcomes"], [])
        self.assertEqual(self.ledger.last_admission.reason, "STALE_TELEMETRY")
        self.assertEqual(self.calls, [])

    def test_no_scope_and_zero_workers_fail_closed(self):
        self.control.set("PLAY", 0)
        self.assertEqual(self.run_batch()["outcomes"], [])
        self.assertEqual(self.ledger.last_admission.reason, "NO_WORKERS")
        self.control.set("PLAY", 1)
        self.assertIsNone(self.ledger.claim("fixture"))
        self.assertEqual(self.ledger.last_admission.reason, "EXPLICIT_SCOPE_REQUIRED")
        self.assertEqual(self.sample_calls, 0)

    def test_verifier_failure_not_pass(self):
        self.control.set("PLAY", 1)
        self.verifiers["a"] = lambda b: False
        self.assertEqual(self.run_batch()["states"], {"a": "FAILED", "b": "BLOCKED_FAILED_DEPENDENCY"})
        self.assertEqual(self.calls, ["a"])

    def test_cpu_malformed_snapshots(self):
        for first, second in (((1, 2, 3, 4), (2, 4, 6)),
                              ((1, 2, 3), (2, 4, 6, 8)),
                              ((3, 2, 1), (4, 4, 2)),
                              ((1, 2, 3), (2, 4, 2**64)),
                              ([1, 2, 3], (2, 4, 6))):
            with self.subTest(first=first, second=second):
                with self.assertRaises(ValueError):
                    cpu_percent(first, second)

    def test_invalid_control_inputs(self):
        for mode, workers in (("play", 1), ("PLAY", True), ("PLAY", -1)):
            with self.assertRaises(ValueError):
                self.control.set(mode, workers)
        self.assertEqual(self.control.snapshot(), ("STOP", 0, 0))

    def test_control_change_before_commit_rolls_back(self):
        self.control.set("PLAY", 1)
        def change():
            if self.clock_calls == 4:
                self.control.set("STOP", 0)
        self.on_clock = change
        self.assertEqual(self.run_batch()["outcomes"], [])
        self.assertEqual(self.ledger.last_admission.reason, "CONTROL_CHANGED")
        self.assertEqual(self.ledger.db.execute("SELECT state,attempts,token FROM task WHERE id='a'").fetchone(), ("PENDING", 0, None))

    def test_stop_while_sqlite_waits_for_writer(self):
        # Use separate real SQLite connections. The trace fires at BEGIN before
        # the worker can acquire the held write lock, not after a timed sleep.
        self.ledger.add("a")
        self.control.set("PLAY", 1)
        ready, start, begin = threading.Event(), threading.Event(), threading.Event()
        results = queue.Queue()
        def worker():
            other = None
            try:
                other = GuardedLedger(self.path, self.control, lambda: (20, 30, 70), max_age=10)
                other.db.set_trace_callback(lambda sql: begin.set() if sql == "BEGIN IMMEDIATE" else None)
                ready.set()
                if not start.wait(3):
                    raise RuntimeError("start timeout")
                claim = other.claim("fixture", allowed=["a"])
                results.put((claim, other.last_admission.reason))
            except Exception as exc:
                results.put(("ERROR", type(exc).__name__))
            finally:
                if other is not None:
                    other.close()
        thread = threading.Thread(target=worker, daemon=True)
        thread.start()
        self.assertTrue(ready.wait(3))
        with self.ledger.transaction():
            start.set()
            self.assertTrue(begin.wait(3))
            self.control.set("STOP", 0)
        thread.join(5)
        self.assertFalse(thread.is_alive())
        self.assertEqual(results.get_nowait(), (None, "CONTROL_CHANGED"))
        self.assertEqual(self.ledger.db.execute("SELECT state,attempts FROM task WHERE id='a'").fetchone(), ("PENDING", 0))

    def test_250_tasks_pause_resume_and_readback(self):
        self.rows = [{"id": f"T{i:03}", "depends": [] if i == 0 else [f"T{i-1:03}"]} for i in range(250)]
        self.handlers = {r["id"]: (lambda key=r["id"]: self.output(key)) for r in self.rows}
        self.verifiers = {r["id"]: (lambda data, key=r["id"]: data == key.encode()) for r in self.rows}
        self.control.set("PLAY", 1)
        self.assertEqual(len(self.run_batch(125)["outcomes"]), 125)
        self.control.set("PAUSE", 1)
        self.assertEqual(self.run_batch(250)["outcomes"], [])
        self.control.set("PLAY", 1)
        self.assertEqual(len(self.run_batch(250)["outcomes"]), 125)
        self.assertEqual(len(set(self.calls)), 250)
        self.assertEqual(len(self.calls), 250)
        readback = Ledger(self.path)
        try:
            self.assertEqual(readback.db.execute("PRAGMA integrity_check").fetchone()[0], "ok")
            rows = readback.db.execute("SELECT id,state,evidence,attempts FROM task").fetchall()
            self.assertEqual(len(rows), 250)
            for task, state, evidence, attempts in rows:
                self.assertEqual((state, attempts), ("PASS", 1))
                self.assertEqual(json.loads(evidence)["sha256"], hashlib.sha256(task.encode()).hexdigest())
        finally:
            readback.close()
