"""Integrity/scope regression tests for the reusable VM harness (no VM needed)."""
from pathlib import Path
import importlib.util
import json
import stat
import sys
import zipfile

import pytest

HERE = Path(__file__).parents[1] / 'scripts/windows-vm'
spec = importlib.util.spec_from_file_location('hvm_common', HERE / 'common.py')
common = importlib.util.module_from_spec(spec)
spec.loader.exec_module(common)


def job():
    return {'schema': 1, 'run_id': 'test-run', 'nonce': 'a' * 32,
            'source_sha256': 'b' * 64, 'version': '1.2.3b4',
            'guest_root': r'C:\Users\Example\hvt\test-run',
            'guest_share': r'\\host\Testing\test-run',
            'guest_python': r'C:\Python\python.exe', 'wheelhouse': r'\\host\Testing\wheels'}


@pytest.mark.parametrize('name', ['../escape.py', '/absolute.py', r'C:/escape.py', r'..\escape.py', 'file:stream'])
def test_source_extraction_rejects_windows_and_posix_escape_paths(tmp_path, name):
    archive = tmp_path / 'source.zip'
    with zipfile.ZipFile(archive, 'w') as z: z.writestr(name, 'bad')
    with pytest.raises(ValueError, match='Unsafe'):
        common.extract_sources(archive, tmp_path / 'dest', common.digest(archive))
    assert not (tmp_path / 'escape.py').exists()


def test_source_extraction_rejects_case_duplicates_and_symlinks(tmp_path):
    for link in (False, True):
        archive = tmp_path / ('link.zip' if link else 'duplicate.zip')
        with zipfile.ZipFile(archive, 'w') as z:
            if link:
                entry = zipfile.ZipInfo('link');entry.create_system = 3
                entry.external_attr = (stat.S_IFLNK | 0o777) << 16;z.writestr(entry, '../secret')
            else:
                z.writestr('main.py', 'one');z.writestr('MAIN.py', 'two')
        with pytest.raises(ValueError):
            common.extract_sources(archive, tmp_path / ('link' if link else 'duplicate'), common.digest(archive))


def test_changed_sources_fail_before_extraction(tmp_path):
    source = tmp_path / 'source.zip';source.write_bytes(b'changed')
    with pytest.raises(ValueError, match='hash mismatch'):
        common.extract_sources(source, tmp_path / 'dest', 'a' * 64)
    assert not (tmp_path / 'dest').exists()


@pytest.mark.parametrize('field,value', [('run_id','../old'), ('nonce','old'), ('guest_root',r'C:\other-run'), ('guest_python',r'C:\%USER%\python.exe')])
def test_jobs_reject_stale_or_unscoped_inputs(field, value):
    value_job = job();value_job[field] = value
    with pytest.raises(ValueError):common.check_job(value_job)


@pytest.mark.parametrize('field,value', [('nonce','c' * 32), ('run_id','previous'), ('version','9.0'), ('source_sha256','d' * 64), ('passed',False), ('stages',{}), ('stages',{'pytest':1})])
def test_reports_cannot_claim_another_run_or_failed_stage(field,value):
    value_job = job()
    report = common.identity(value_job, 'source') | {'passed':True,'stages':{'pytest':0}}
    report[field] = value
    with pytest.raises(ValueError):common.check_report(value_job,report,'source')


def test_valid_source_roundtrip_and_report(tmp_path):
    source = tmp_path / 'source.zip'
    with zipfile.ZipFile(source,'w') as z:z.writestr('src/module.py','value=1')
    common.extract_sources(source,tmp_path/'dest',common.digest(source))
    assert (tmp_path/'dest/src/module.py').read_text()=='value=1'
    report=common.identity(job(),'source') | {'passed':True,'stages':{'pytest':0}}
    common.check_report(job(),report,'source')
    assert common.marker(job(),'source') != common.marker(job(),'progress')


def test_isolation_uses_separate_profiles_and_pytest_roots(tmp_path):
    normal=common.isolated_env(tmp_path,'normal')
    elevated=common.isolated_env(tmp_path,'elevated')
    assert normal['APPDATA'] != elevated['APPDATA']
    assert normal['PYTEST_DEBUG_TEMPROOT'] != elevated['PYTEST_DEBUG_TEMPROOT']
    assert normal['QT_QPA_PLATFORM']=='windows'
    with pytest.raises(FileExistsError):common.isolated_env(tmp_path,'normal')


def test_reusable_scripts_offer_help_without_windows_or_gi():
    import subprocess
    for name in ('host.py','guest.py','runtime.py','gui.py','click.py','spice_run.py'):
        result=subprocess.run([sys.executable,str(HERE/name),'--help'],capture_output=True,text=True,timeout=10)
        assert result.returncode==0,(name,result.stderr)


def test_version_is_read_from_current_project():
    from hanluku_system_monitor import __version__
    assert common.project_version(HERE.parents[1])==__version__


def test_host_metadata_roundtrip_preserves_the_original_configuration(tmp_path,monkeypatch):
    monkeypatch.syspath_prepend(str(HERE))
    spec=importlib.util.spec_from_file_location('hvm_host_test',HERE/'host.py')
    host=importlib.util.module_from_spec(spec);spec.loader.exec_module(host)
    directory=tmp_path/'test-run';directory.mkdir()
    (directory/'source.zip').write_bytes(b'prepared snapshot')
    value_job=job();value_job['source_sha256']=common.digest(directory/'source.zip')
    config={'vm':'example','connection':'qemu:///system','host_share':str(tmp_path),
            'guest_share':r'\\host\Testing','guest_workspace':r'C:\hvt',
            'guest_python':r'C:\Python\python.exe','wheelhouse':r'\\host\wheels'}
    common.write_json(directory/'job.json',value_job)
    common.write_json(directory/'host.json',{'config':config,'inspection':{'state':'running','spice':'spice://example'}})
    _,_,loaded=host.load(directory)
    assert loaded==config
    monkeypatch.setattr(host,'virsh',lambda _,action,*args:'running' if action=='domstate' else 'spice://example')
    assert host.inspect(loaded)['state']=='running'


def test_prepared_sources_include_windows_launcher_but_not_profiles_or_secrets(tmp_path,monkeypatch,capsys):
    monkeypatch.syspath_prepend(str(HERE))
    spec=importlib.util.spec_from_file_location('hvm_host_prepare_test',HERE/'host.py')
    host=importlib.util.module_from_spec(spec);spec.loader.exec_module(host)
    root=tmp_path/'repo';root.mkdir()
    files={'pyproject.toml':'[project]\nversion="1.2.3b4"\n',
           'src/hanluku_system_monitor/__init__.py':'__version__="1.2.3b4"\n',
           'start-hanluku-system-monitor.bat':'@echo off\n',
           'main.py':'pass\n','requirements.txt':'-e .\n','requirements-dev.txt':'-e .[dev]\n',
           'src/client_secret.json':'private', '.venv/private.py':'private',
           'test-results/profile.json':'private'}
    for name,text in files.items():
        path=root/name;path.parent.mkdir(parents=True,exist_ok=True);path.write_text(text)
    config={'vm':'example','connection':'qemu:///system','host_share':str(tmp_path/'share'),
            'guest_share':r'\\host\Testing','guest_workspace':r'C:\hvt',
            'guest_python':r'C:\Python\python.exe','wheelhouse':r'\\host\wheels'}
    cfg=tmp_path/'config.json';common.write_json(cfg,config)
    monkeypatch.setattr(host,'ROOT',root)
    monkeypatch.setattr(host,'inspect',lambda _: {'vm':'example','state':'running','spice':'spice://example'})
    monkeypatch.setattr(host.subprocess,'check_output',lambda *a,**kw:'\0'.join(files).encode())
    from types import SimpleNamespace
    host.prepare(SimpleNamespace(config=cfg,build_exe=False,existing_exe=None))
    directory=Path(capsys.readouterr().out.strip())
    with zipfile.ZipFile(directory/'source.zip') as z:
        assert {'start-hanluku-system-monitor.bat','main.py','requirements.txt','requirements-dev.txt'} <= set(z.namelist())
        assert not any('private' in n or 'client_secret' in n or 'profile' in n for n in z.namelist())
    _,_,loaded=host.load(directory)
    assert loaded==config


@pytest.mark.parametrize('filename',['../other.exe','/other.exe',r'C:\other.exe',r'nested\other.exe','not-an-exe.txt'])
def test_host_finish_rejects_unsafe_artifact_paths(tmp_path,monkeypatch,filename):
    monkeypatch.syspath_prepend(str(HERE))
    spec=importlib.util.spec_from_file_location('hvm_host_finish_test',HERE/'host.py')
    host=importlib.util.module_from_spec(spec);spec.loader.exec_module(host)
    directory=tmp_path/'test-run';directory.mkdir()
    (directory/'source.zip').write_bytes(b'prepared snapshot')
    value_job=job();value_job['source_sha256']=common.digest(directory/'source.zip')
    common.write_json(directory/'job.json',value_job)
    common.write_json(directory/'host.json',{'config':{}})
    artifact={'filename':filename,'sha256':'e'*64}
    for kind in ('source','runtime'):
        common.write_json(directory/(kind+'.json'),common.identity(value_job,kind) | {'passed':True,'stages':{'checked':0},'artifact':artifact})
    from types import SimpleNamespace
    with pytest.raises(ValueError,match='Unsafe artifact'):
        host.finish(SimpleNamespace(run_dir=directory,copy_desktop=True))
