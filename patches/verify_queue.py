#!/usr/bin/env python3
"""Isolated regression checks for patched collection enqueue; no Qt required."""
from __future__ import annotations
import ast
import contextlib
from pathlib import Path
import sys

src=(Path(sys.argv[1])/"waves/waves_ui/backend.py").read_text()
tree=ast.parse(src)
cls=next(x for x in tree.body if isinstance(x,ast.ClassDef) and x.name=="WavesBridge")
fn=next(x for x in cls.body if isinstance(x,ast.FunctionDef) and x.name=="_enqueue_collections")
fn.decorator_list=[]
fn.returns=None
for arg in fn.args.args: arg.annotation=None
class Timer:
    scheduled=[]
    @classmethod
    def singleShot(cls,delay,cb):
        assert delay==0
        cls.scheduled.append(cb)
from types import SimpleNamespace
env={"QtCore":SimpleNamespace(QTimer=Timer)}
exec(compile(ast.Module(body=[fn],type_ignores=[]),"queue-regression","exec"),env)
class Bridge:
    _enqueue_collections=env["_enqueue_collections"]
    _scan_gen=1
    def __init__(self): self.calls=[]
    @contextlib.contextmanager
    def _queue_batch(self): yield
    def downloadPlaylist(self,key):self.calls.append(("playlist",key))
    def downloadMix(self,key):self.calls.append(("mix",key))
    def drain(self):
        while Timer.scheduled:
            Timer.scheduled.pop(0)()
b=Bridge()
b._enqueue_collections(1,"playlist",range(15))
assert len(b.calls)==4 and len(Timer.scheduled)==1
b.drain()
assert b.calls==[("playlist",str(i)) for i in range(15)]
print("PASS: batch preserves 15 tasks, FIFO order, no duplicates")
b.calls=[];Timer.scheduled=[]
b._enqueue_collections(1,"mix",range(10))
assert len(b.calls)==4
b._scan_gen=2
b.drain()
assert len(b.calls)==4
print("PASS: queued continuation cancelled after generation changes")
b.calls=[];Timer.scheduled=[]
b._enqueue_collections(1,"playlist",["stale"])
assert not b.calls and not Timer.scheduled
print("PASS: stale generation never schedules tasks")
