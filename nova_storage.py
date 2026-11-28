import os
from pathlib import Path
from itertools import islice
ROOT = Path(r'C:\Users\risro\Documents')
FOLDERS = {'Music','Videos','Pictures','Documents','Downloads','Projects'}
def browse(parts):
    if not isinstance(parts,list) or not parts or parts[0] not in FOLDERS or len(parts)>20: raise ValueError('Invalid folder')
    p=ROOT
    for part in parts:
        if not isinstance(part,str) or not part or part in ('.','..') or any(c in part for c in '/\\:\x00') or part.endswith((' ','.')): raise ValueError('Invalid folder')
        p=p/part
        if p.is_symlink() or getattr(p.lstat(),'st_file_attributes',0)&1024: raise ValueError('Linked folders are not allowed')
    if not p.resolve().is_relative_to(ROOT.resolve()): raise ValueError('Invalid folder')
    rows=[]
    with os.scandir(p) as entries:
        for e in islice(entries,501):
            st=e.stat(follow_symlinks=False)
            if e.is_symlink() or getattr(st,'st_file_attributes',0)&1024: continue
            rows.append(dict(name=e.name,folder=e.is_dir(follow_symlinks=False),size=st.st_size))
    return sorted(rows[:500],key=lambda x:(not x['folder'],x['name'].casefold()))
