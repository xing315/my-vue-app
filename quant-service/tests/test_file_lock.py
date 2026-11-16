import subprocess
import sys
from pathlib import Path

import pytest

from app.file_lock import exclusive_lock


def test_lock_blocks_other_process_and_releases(tmp_path):
    path = tmp_path / 'account.lock'
    script = '''
import sys
from pathlib import Path
from app.file_lock import exclusive_lock
print('ready', flush=True)
with exclusive_lock(Path(sys.argv[1])):
    print('acquired', flush=True)
'''
    child = None
    try:
        with exclusive_lock(path):
            child = subprocess.Popen(
                [sys.executable, '-c', script, str(path)],
                cwd=Path(__file__).resolve().parents[1],
                stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
            )
            assert child.stdout.readline().strip() == 'ready'
            with pytest.raises(subprocess.TimeoutExpired):
                child.wait(timeout=0.3)
        output, errors = child.communicate(timeout=10)
        assert child.returncode == 0, errors
        assert output.strip() == 'acquired'
    finally:
        if child is not None:
            if child.poll() is None:
                child.kill()
            child.communicate()


def test_exception_releases_lock(tmp_path):
    path = tmp_path / 'account.lock'
    with pytest.raises(ValueError):
        with exclusive_lock(path):
            raise ValueError('interrupted update')
    with exclusive_lock(path):
        pass
