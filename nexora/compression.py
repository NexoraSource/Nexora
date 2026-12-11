"""ARK compression filesystem operations, independent of the UI."""
from __future__ import annotations
import ctypes
from threading import Event
from collections.abc import Callable, Iterator
import os
import re
import shutil
import subprocess
from functools import lru_cache
from pathlib import Path
from .tool_runtime import parallel_files
from .ark import ark_running_processes

COMPRESSION_SKIP_EXTENSIONS = '.mp4 .webm .mkv .mp3 .ogg .jpg .jpeg .png .gif .zip .7z .rar .gz .bz2 .xz .zst'

_wof_api = None

def link(path: Path) -> bool:
    info=path.lstat()
    return path.is_symlink() or (bool(getattr(info,'st_file_attributes',0)&0x400)
            and getattr(info,'st_reparse_tag',0)!=0x80000017)


def asset_roots(root: Path) -> tuple[Path, list[Path]]:
    root=Path(root).resolve()
    if not (root/'ShooterGame'/'Binaries'/'Win64'/'ShooterGame.exe').is_file():
        raise ValueError('Choose the ARK: Survival Evolved installation folder first.')
    if not (root/'ShooterGame'/'Content').is_dir():raise ValueError('ARK asset folder was not found.')
    if link(root):raise ValueError('Linked ARK folders are not supported.')
    # Compact the complete install, matching CompactGUI. No backup copy is made.
    return root,[root]


def volume(root: Path) -> None:
    from ctypes import wintypes
    api=ctypes.WinDLL('kernel32',use_last_error=True)
    api.GetVolumePathNameW.argtypes=[wintypes.LPCWSTR,wintypes.LPWSTR,wintypes.DWORD]
    api.GetVolumePathNameW.restype=wintypes.BOOL
    api.GetVolumeInformationW.argtypes=[wintypes.LPCWSTR,wintypes.LPWSTR,wintypes.DWORD,
        ctypes.POINTER(wintypes.DWORD),ctypes.POINTER(wintypes.DWORD),ctypes.POINTER(wintypes.DWORD),wintypes.LPWSTR,wintypes.DWORD]
    api.GetVolumeInformationW.restype=wintypes.BOOL
    volume=ctypes.create_unicode_buffer(32768);filesystem=ctypes.create_unicode_buffer(32)
    if not api.GetVolumePathNameW(str(root),volume,len(volume)):
        raise OSError(ctypes.get_last_error(),'Could not identify the ARK drive.')
    if not api.GetVolumeInformationW(volume.value,None,0,None,None,None,filesystem,len(filesystem)):
        raise OSError(ctypes.get_last_error(),'Could not read the ARK drive format.')
    if filesystem.value.upper()!='NTFS':raise ValueError('ARK compression requires an NTFS drive.')


@lru_cache(maxsize=1)
def _compressed_size_api():
    """Configure the immutable Windows API binding once per process."""
    from ctypes import wintypes
    api=ctypes.WinDLL('kernel32',use_last_error=True)
    get=api.GetCompressedFileSizeW
    get.argtypes=[wintypes.LPCWSTR,ctypes.POINTER(wintypes.DWORD)];get.restype=wintypes.DWORD
    return get


def disk_size(path: Path) -> int:
    """Return a file's allocated bytes using a shared API binding."""
    from ctypes import wintypes
    get=_compressed_size_api()
    high=wintypes.DWORD();ctypes.set_last_error(0)
    name=str(path.resolve())
    if not name.startswith('\\\\?\\'):
        name='\\\\?\\UNC\\'+name[2:] if name.startswith('\\\\') else '\\\\?\\'+name
    low=get(name,ctypes.byref(high))
    if low==0xffffffff and ctypes.get_last_error():raise OSError(ctypes.get_last_error(),'Could not read file size.')
    return (high.value<<32)|low


def is_compressed(path, info=None, stored=None):
    info=path.lstat() if info is None else info
    if getattr(info,'st_file_attributes',0)&0x800:return True
    if getattr(info,'st_reparse_tag',0)==0x80000017:return True
    if stored is not None and 0<=stored<info.st_size:return True
    # WOF compression can exist without the usual NTFS compressed attribute.
    global _wof_api
    check=_wof_api
    if check is None:
        try:
            from ctypes import wintypes
            library=ctypes.WinDLL('Wofutil.dll',use_last_error=True)
            check=library.WofIsExternalFile
            check.argtypes=[wintypes.LPCWSTR,ctypes.POINTER(wintypes.BOOL),ctypes.POINTER(wintypes.ULONG),ctypes.c_void_p,ctypes.POINTER(wintypes.ULONG)]
            check.restype=wintypes.LONG
            _wof_api=check
        except (OSError,AttributeError):_wof_api=False;check=False
    if check:
        external=ctypes.c_int();provider=ctypes.c_ulong()
        return check(str(path),ctypes.byref(external),ctypes.byref(provider),None,None)>=0 and bool(external.value) and provider.value==2
    return False


def normalize_options(options: dict | None = None) -> dict:
    options=options or {}
    raw=options.get('extensions',COMPRESSION_SKIP_EXTENSIONS)
    extensions=set()
    if isinstance(raw,str):
        for token in re.split(r'[\s,;]+',raw.strip()):
            if not token:continue
            if not re.fullmatch(r'\.?[A-Za-z0-9]{1,16}',token):
                raise ValueError('Use file extensions such as .png .mp4 .zip, separated by spaces.')
            extensions.add('.'+token.lstrip('.').lower())
    else:extensions=set(raw)
    return {'skip_types':bool(options.get('skip_types',True)),
            'recompress':bool(options.get('recompress',False)),'extensions':extensions}


def scan_assets(root: Path, stop: Event, update: Callable | None = None, options: dict | None = None) -> dict:
    root,roots=asset_roots(root)
    options=normalize_options(options)
    result={'root':str(root),'files':[],'to_compress':[],'compressed_files':[],
            'found':0,'already_compressed':0,'skipped':0,'unreadable_directories':0,
            'logical':0,'stored':0,'largest':0,'queue_logical':0,'queue_largest':0,
            'restore_needed':0,'restore_largest':0,'folder_found':0,
            'folder_logical':0,'folder_stored':0}
    for base in roots:
        # Calculate or update scan error from the supplied values.
        def scan_error(_error):result['unreadable_directories']+=1
        for directory,dirs,files in os.walk(base,followlinks=False,onerror=scan_error):
            if stop.is_set():raise InterruptedError('Scan cancelled.')
            keep=[]
            for name in dirs:
                try:
                    if not link(Path(directory)/name):keep.append(name)
                except OSError:result['unreadable_directories']+=1
            dirs[:]=keep
            for name in files:
                if stop.is_set():raise InterruptedError('Scan cancelled.')
                result['found']+=1;path=Path(directory)/name
                try:
                    info=path.lstat();attrs=getattr(info,'st_file_attributes',0)
                    wof=getattr(info,'st_reparse_tag',0)==0x80000017
                    stored=disk_size(path)
                    result['folder_found']+=1;result['folder_logical']+=info.st_size;result['folder_stored']+=stored
                    if link(path) or attrs&0x4000 or (attrs&0x200 and not wof):
                        result['skipped']+=1;continue
                    if not path.resolve().is_relative_to(base):result['skipped']+=1;continue
                    result['files'].append(str(path));result['logical']+=info.st_size
                    result['stored']+=stored;result['largest']=max(result['largest'],info.st_size)
                    compressed=is_compressed(path,info,stored)
                    if compressed:
                        result['compressed_files'].append(str(path))
                        result['restore_needed']+=max(0,info.st_size-stored)
                        result['restore_largest']=max(result['restore_largest'],info.st_size)
                    if compressed and (not options['recompress'] or attrs&0x800):
                        result['already_compressed']+=1
                    elif info.st_size<4096 or (options['skip_types'] and path.suffix.lower() in options['extensions']):
                        result['skipped']+=1
                    else:
                        result['to_compress'].append(str(path));result['queue_logical']+=info.st_size
                        result['queue_largest']=max(result['queue_largest'],info.st_size)
                except OSError:result['skipped']+=1
                if update and result['found']%300==0:
                    update(0,0,'Scanning: '+format(result['found'],',')+' found · '+format(len(result['to_compress']),',')+' to compress')
    result['free']=shutil.disk_usage(root).free
    return result


def wof_file(filename: str, mode: str) -> bool:
    """Compress one file through the same Windows WOF API used by CompactGUI."""
    from ctypes import wintypes
    algorithms={'XPRESS4K':0,'XPRESS8K':2,'XPRESS16K':3,'LZX':1}
    # WofInfo groups the state and behavior for this part of Nexora.
    class WofInfo(ctypes.Structure):
        _fields_=[('algorithm',wintypes.DWORD),('flags',wintypes.DWORD)]
    kernel=ctypes.WinDLL('kernel32',use_last_error=True)
    create=kernel.CreateFileW
    create.argtypes=[wintypes.LPCWSTR,wintypes.DWORD,wintypes.DWORD,ctypes.c_void_p,
                     wintypes.DWORD,wintypes.DWORD,wintypes.HANDLE]
    create.restype=wintypes.HANDLE
    close=kernel.CloseHandle;close.argtypes=[wintypes.HANDLE];close.restype=wintypes.BOOL
    handle=create(str(filename),0x40000000,0x1|0x2|0x4,None,3,0x80,None)
    invalid=ctypes.c_void_p(-1).value
    if not handle or handle==invalid:return False
    try:
        api=ctypes.WinDLL('Wofutil.dll',use_last_error=True).WofSetFileDataLocation
        api.argtypes=[wintypes.HANDLE,wintypes.DWORD,ctypes.c_void_p,wintypes.DWORD]
        api.restype=ctypes.c_long
        info=WofInfo(algorithms[mode],0)
        result=api(handle,2,ctypes.byref(info),ctypes.sizeof(info))
        # ERROR_COMPRESSION_NOT_BENEFICIAL means Windows tried the file and
        # correctly left it alone; CompactGUI treats that as success too.
        return result>=0 or ctypes.c_uint32(result).value==0x80070158
    finally:close(handle)


def parallel_wof(paths: list[str], mode: str, stop: Event, update: Callable) -> int:
    return parallel_files(paths, lambda name: wof_file(name, mode), stop, update, ark_running_processes)


def worker( root, action, mode, stop, options=None, update=None, finished=None):
    summary=None
    try:
        options=normalize_options(options)
        root,roots=asset_roots(root);volume(root)
        summary=scan_assets(root,stop,update,options)
        if action=='SCAN':
            finished(True,'Scan complete.',summary);return
        paths=summary['to_compress'] if action=='COMPRESS' else summary['compressed_files']
        if not paths:
            message='Nothing to compress. Files are already compressed or skipped.' if action=='COMPRESS' else 'No compressed assets need restoring.'
            finished(True,message,summary);return
        executable=Path(os.environ.get('SystemRoot','C:/Windows'))/'System32'/'compact.exe'
        if not executable.is_file():raise ValueError('Windows compact.exe was not found.')
        required=(max(summary['queue_largest']*2,summary['queue_logical']//2) if action=='COMPRESS' else
                  summary['restore_needed']+summary['restore_largest'])+512*1024**2
        if summary['free']<required:
            raise ValueError('Not enough working space. Free at least '+format_bytes(required)+' on the ARK drive before starting.')
        modes=[mode] if action=='COMPRESS' else ['RESTORE_EXE','RESTORE_NTFS']
        total=len(paths);done=0;errors=0;before_stored=summary['folder_stored']
        if action=='COMPRESS':
            if ark_running_processes():raise InterruptedError('Stopped because ARK opened. Close ARK, then continue.')
            errors=parallel_wof(paths,mode,stop,update)
        else:
            for batch in batches(paths):
                if stop.is_set():raise InterruptedError('Cancelled. Completed files stay usable; scan again to refresh the counts.')
                if ark_running_processes():raise InterruptedError('Stopped because ARK opened. Close ARK, then continue.')
                for phase in modes:
                    arguments=build_command(executable,batch,phase)
                    result=subprocess.run(arguments,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,
                        creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0),shell=False)
                    if result.returncode:
                        details=result.stdout.decode('mbcs',errors='replace')[-1200:].strip()
                        raise OSError('Windows could not process some files. '+details)
                done+=len(batch)
                update(done,total,'Restoring: '+format(done,',')+' / '+format(total,',')+' files')
        summary=scan_assets(root,stop,options=options)
        summary['run_before_stored']=before_stored
        summary['run_saved']=max(0,before_stored-summary['folder_stored'])
        message='Compression complete.' if action=='COMPRESS' else 'Uncompressed assets restored.'
        if errors:message='Finished with file errors. Some assets could not be changed.'
        finished(not errors,message,summary)
    except InterruptedError as exc:finished(False,str(exc),None)
    except Exception as exc:finished(False,str(exc),summary)


def batches(paths: list[str]) -> Iterator[list[str]]:
    batch=[];length=0
    for path in paths:
        if batch and (len(batch)>=24 or length+len(path)>6000):yield batch;batch=[];length=0
        batch.append(path);length+=len(path)+3
    if batch:yield batch


def build_command(executable: Path, paths: list[str], mode: str) -> list[str]:
    if mode not in ('XPRESS4K','XPRESS8K','XPRESS16K','LZX','RESTORE_EXE','RESTORE_NTFS'):
        raise ValueError('Unsupported compression mode.')
    switches=['/U','/EXE'] if mode=='RESTORE_EXE' else ['/U'] if mode=='RESTORE_NTFS' else ['/C','/EXE:'+mode]
    return [str(executable),*switches,'/A','/F','/Q',*paths]


def format_bytes(value: int) -> str:
    return f'{value/1024**3:.2f} GB'
