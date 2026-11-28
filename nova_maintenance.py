"""Bounded maintenance actions; no arbitrary shell commands."""
import os, re, subprocess, time
from pathlib import Path
from nova_repo_status import REPOSITORIES

ROOT = Path(os.getenv('NOVA_REPO_ROOT', str(Path(__file__).resolve().parent.parent)))

def execute(job):
    action, name, target = job['action'], job.get('name'), job.get('target', '')
    if time.time() > job['expires']:
        raise ValueError('Request expired')
    if action == 'restart':
        if os.name != 'nt': raise ValueError('Windows required')
        subprocess.run(['shutdown.exe','/r','/t','30'], check=True, timeout=10)
        return 'Restart scheduled in 30 seconds'
    if name not in REPOSITORIES or action not in ('install','rollback'):
        raise ValueError('Unsupported action')
    folder = ROOT / name
    if not (folder / '.git').exists(): raise ValueError('Repository missing')
    def git(*args):
        return subprocess.check_output(['git','-C',str(folder),*args], text=True, stderr=subprocess.DEVNULL, timeout=45, env=dict(os.environ,GIT_TERMINAL_PROMPT='0',GCM_INTERACTIVE='Never')).strip()
    branch = git('symbolic-ref','--short','HEAD')
    if branch != ('master' if name == 'Residential-Wiring-Sim-V002' else 'main'): raise ValueError('Unexpected branch')
    if git('status','--porcelain'): raise ValueError('Local changes present')
    for marker in ('MERGE_HEAD','CHERRY_PICK_HEAD','REVERT_HEAD','rebase-merge','rebase-apply'):
        if (folder / '.git' / marker).exists(): raise ValueError('Git operation in progress')
    old = git('rev-parse','HEAD')
    ref = 'refs/nova/recovery/' + branch
    if action == 'install':
        if not re.fullmatch('[0-9a-f]{7,40}',target): raise ValueError('Invalid target')
        git('fetch','--no-tags','--no-recurse-submodules','origin')
        new = git('rev-parse','@{upstream}')
        if not new.startswith(target): raise ValueError('Remote changed; check again')
        if old == new: return 'Already current'
        git('merge-base','--is-ancestor',old,new)
        git('update-ref',ref,old)
        git('-c','merge.autostash=false','merge','--ff-only','--no-overwrite-ignore',new)
    else:
        new = git('rev-parse',ref)
        git('merge-base','--is-ancestor',new,old)
        if old == new: return 'Already at recovery point'
        # keep branch history recoverable; reset --keep refuses conflicting local changes
        git('update-ref','refs/nova/before-rollback/'+branch,old)
        git('reset','--keep',new)
    if git('rev-parse','HEAD') != new: raise ValueError('Verification failed')
    return f'{name}: {old[:7]} -> {new[:7]}; running processes unchanged'
