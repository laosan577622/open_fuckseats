"""使用随应用分发的文件，向本机固定的两个 Skill 目录导入。"""
import hashlib
import os
from pathlib import Path
import stat
import tempfile
from threading import Lock
from typing import NamedTuple

from app_paths import backups_directory, resource_root
import desktop_runtime
from .models import FrontendKVStore


SKILL_NAME = 'fuckseats-agent-operator'
FILES = ('SKILL.md', 'agents/openai.yaml')
PROMPT_VERSION = 'fuckseats_skill_prompt_version'
_install_lock = Lock()


def bundled():
    root = resource_root() / 'skill' / SKILL_NAME
    return all((root / name).is_file() for name in FILES)


def prompt_due(version):
    previous = FrontendKVStore.objects.filter(key=PROMPT_VERSION).values_list('value', flat=True).first()
    # 旧版没有此键。新装设备在首次完成引导时已记录起始版本。
    if not previous:
        return True
    try:
        return desktop_runtime.is_newer_version(version, previous)
    except ValueError:
        return version != previous


def mark_seen():
    version = desktop_runtime.get_current_version()
    if prompt_due(version):
        FrontendKVStore.objects.update_or_create(key=PROMPT_VERSION, defaults={'value': version})


def _targets():
    seen = set()
    for key in ('codex', 'agents'):
        home = Path(os.environ.get(key.upper() + '_HOME') or Path.home() / ('.' + key))
        if not home.is_absolute() or '..' in home.parts:
            raise ValueError('请将助手的技能目录设为本机绝对路径。')
        destination = home / 'skills' / SKILL_NAME
        if destination not in seen:
            seen.add(destination)
            yield key, destination


class _Change(NamedTuple):
    target: str
    root: Path
    name: str
    old: bytes | None
    content: bytes

    @property
    def path(self):
        return self.root / self.name


def _read(root, name):
    # 从客户端根目录逐级检查，拒绝符号链接和 Windows 联接点。
    path = root / name
    entry = root.parent.parent.parent
    for part in path.relative_to(entry).parts:
        entry = entry / part
        try:
            info = entry.lstat()
        except FileNotFoundError:
            return None
        if stat.S_ISLNK(info.st_mode) or getattr(info, 'st_file_attributes', 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT:
            raise ValueError('Skill 路径包含链接，请检查本机技能目录后重试。')
        if entry == path:
            if not stat.S_ISREG(info.st_mode) or info.st_size > 1024 * 1024:
                raise ValueError('同名 Skill 文件异常，请先检查本地文件。')
        elif not stat.S_ISDIR(info.st_mode):
            raise ValueError('Skill 目录被同名文件占用，请移开后重试。')
    return path.read_bytes()


def _plan():
    source = resource_root() / 'skill' / SKILL_NAME
    if not bundled():
        raise ValueError('应用缺少排座 Skill 文件，请重新安装应用。')
    files = {name: (source / name).read_bytes() for name in FILES}
    if not all(data.strip() for data in files.values()) or (
        f'name: {SKILL_NAME}' not in files['SKILL.md'].decode('utf-8-sig').splitlines()
    ):
        raise ValueError('随应用提供的 Skill 不完整，请重新安装应用。')
    digest = hashlib.sha256()
    changes = []
    exists = False
    for target, root in _targets():
        for name, content in files.items():
            path = root / name
            old = _read(root, name)
            exists = exists or old is not None
            digest.update(os.fsencode(path) + b'\0')
            digest.update(hashlib.sha256(content).digest())
            digest.update(b'-' if old is None else b'+' + hashlib.sha256(old).digest())
            if old != content:
                changes.append(_Change(target, root, name, old, content))
    state = ('update' if exists else 'add') if changes else 'current'
    return {'state': state, 'revision': digest.hexdigest()}, changes


def _replace(path, content):
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix='.fuckseats-')
    try:
        with os.fdopen(fd, 'wb') as stream:
            stream.write(content)
        os.replace(tmp, path)
    finally:
        Path(tmp).unlink(missing_ok=True)


def _apply(changes):
    # 先备份所有将被替换的文件，备份放在客户端不会扫描的应用数据目录。
    backup = None
    for change in changes:
        if change.old is not None:
            if backup is None:
                backup = Path(tempfile.mkdtemp(prefix='skill-', dir=backups_directory()))
            _replace(backup / change.target / change.name, change.old)

    applied = []
    try:
        for change in changes:
            if _read(change.root, change.name) != change.old:
                raise ValueError('本地 Skill 已变化，请重新检查后再导入。')
            _replace(change.path, change.content)
            applied.append(change)
    except (OSError, ValueError):
        failed = False
        for change in reversed(applied):
            try:
                if _read(change.root, change.name) != change.content:
                    failed = True
                elif change.old is None:
                    change.path.unlink()
                else:
                    _replace(change.path, change.old)
            except (OSError, ValueError):
                failed = True
        if failed:
            raise ValueError('部分文件未能恢复，请检查两个 Skill 目录和应用备份。')
        raise
    return {'state': 'current', 'backup': str(backup) if backup else ''}


def skill_status(*, automatic=False):
    with _install_lock:
        if automatic and not prompt_due(desktop_runtime.get_current_version()):
            return {'state': 'skip'}
        return _plan()[0]


def install(revision):
    with _install_lock:
        try:
            status, changes = _plan()
            if changes and revision != status['revision']:
                raise ValueError('本地 Skill 已变化，请重新检查后再导入。')
            return _apply(changes)
        except OSError as exc:
            raise ValueError('无法写入 Skill，请检查目录权限和磁盘空间后重试。') from exc
