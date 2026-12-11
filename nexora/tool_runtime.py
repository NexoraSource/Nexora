"""UI-independent worker coordination for cancellable file operations."""
from __future__ import annotations
import os
from threading import Event
from collections.abc import Callable
from pathlib import Path

def parallel_files(paths: list[str], operation: Callable[[str], bool], stop: Event, update: Callable, game_running: Callable[[], bool]) -> int:
    from concurrent.futures import ThreadPoolExecutor,wait,FIRST_COMPLETED
    sizes={name:Path(name).stat().st_size for name in paths}
    total_bytes=max(1,sum(sizes.values()));done_bytes=0;done_files=0;errors=0
    workers=max(1,min(8,os.cpu_count() or 2));iterator=iter(paths);pending={}
    with ThreadPoolExecutor(max_workers=workers,thread_name_prefix='NexoraWOF') as pool:
        # Queue one: start the associated work.
        def queue_one():
            if stop.is_set():return False
            try:name=next(iterator)
            except StopIteration:return False
            pending[pool.submit(operation,name)]=name;return True
        for _ in range(workers*2):
            if not queue_one():break
        while pending:
            if game_running():stop.set()
            if stop.is_set():
                for future in pending:future.cancel()
                raise InterruptedError('Cancelled. Completed files stay usable; scan again to refresh the counts.')
            finished,_=wait(tuple(pending),timeout=.25,return_when=FIRST_COMPLETED)
            for future in finished:
                name=pending.pop(future);done_files+=1;done_bytes+=sizes.get(name,0)
                try:
                    if not future.result():errors+=1
                except Exception:errors+=1
                update(done_bytes,total_bytes,
                    'Compressing: '+format(done_files,',')+' / '+format(len(paths),',')+' files')
                queue_one()
    return errors
