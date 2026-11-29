import os
import ntpath
from pathlib import Path
from itertools import islice
ROOT = Path(r'C:\Users\risro')
FOLDERS = {'Music','Videos','Pictures','Documents','Downloads','Projects'}
def resolve_parts(parts):
    if not isinstance(parts,list) or not parts or parts[0] not in FOLDERS or len(parts)>20: raise ValueError('Invalid folder')
    p=ROOT
    for part in parts:
        if not isinstance(part,str) or not part or part in ('.','..') or any(c in part for c in '/\\:\x00') or part.endswith((' ','.')): raise ValueError('Invalid folder')
        p=p/part
        if p.is_symlink() or getattr(p.lstat(),'st_file_attributes',0)&1024: raise ValueError('Linked folders are not allowed')
    if not p.resolve().is_relative_to(ROOT.resolve()): raise ValueError('Invalid folder')
    return p

def browse(parts):
    p=resolve_parts(parts)
    rows=[]
    with os.scandir(p) as entries:
        for e in islice(entries,501):
            st=e.stat(follow_symlinks=False)
            if e.is_symlink() or getattr(st,'st_file_attributes',0)&1024: continue
            rows.append(dict(name=e.name,folder=e.is_dir(follow_symlinks=False),size=st.st_size))
    return sorted(rows[:500],key=lambda x:(not x['folder'],x['name'].casefold()))


# Bounded transfers; never overwrite existing files.
import base64
LIMIT = 8 * 1024 * 1024
def reserved_filename(name):
    # pathlib.Path.is_reserved was removed in Python 3.15.
    if hasattr(ntpath, 'isreserved'):
        return ntpath.isreserved(name)
    stem = name.split('.', 1)[0].rstrip(' ').upper()
    return (any(ord(c) < 32 or c in '<>"|?*' for c in name)
            or stem in {'CON', 'PRN', 'AUX', 'NUL', 'CONIN$', 'CONOUT$'}
            or stem in {prefix + digit for prefix in ('COM', 'LPT') for digit in '123456789¹²³'})

def execute_storage(task):
    op=task.get('op','browse')
    parts=task['parts']
    if op=='browse': return {'rows':browse(parts)}
    if len(parts)<2: raise ValueError('File required')
    if op=='read':
        p=resolve_parts(parts)
        if not p.is_file(): raise ValueError('File required')
        with p.open('rb') as f: data=f.read(LIMIT+1)
        if len(data)>LIMIT: raise ValueError('File exceeds 8 MiB limit')
        return {'data':base64.b64encode(data).decode('ascii'),'modified':int(p.stat().st_mtime*1000)}
    if op=='delete':
        import uuid
        p=resolve_parts(parts)
        if not p.is_file(): raise ValueError('Only files can be deleted')
        recovery=ROOT / '.nova-recovery'
        recovery.mkdir(exist_ok=True)
        if recovery.is_symlink() or getattr(recovery.lstat(),'st_file_attributes',0)&1024 or not recovery.is_dir(): raise ValueError('Invalid recovery folder')
        target=recovery / uuid.uuid4().hex
        target.mkdir()
        import json
        (target/'original.json').write_text(json.dumps(parts),encoding='utf-8')
        p.rename(target/'file')
        return {'deleted':True}
    if op=='upload':
        parent=resolve_parts(parts[:-1]); name=parts[-1]
        if not isinstance(name,str) or not name or name in ('.','..') or any(c in name for c in '/\\:\x00') or name.endswith((' ','.')) or reserved_filename(name): raise ValueError('Invalid filename')
        data=base64.b64decode(task['data'],validate=True)
        if len(data)>LIMIT: raise ValueError('File exceeds 8 MiB limit')
        try:
            with (parent/name).open('xb') as f: f.write(data)
        except PermissionError:
            raise ValueError('Windows denied write access to the destination folder') from None
        return {'uploaded':True}
    raise ValueError('Invalid operation')
