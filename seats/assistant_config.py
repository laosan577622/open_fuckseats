"""只编辑预定义客户端的用户配置。预览和写入检查同一个文件版本。"""
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile

from app_paths import is_frozen
from .mcp_catalog import MEMORY_INSTRUCTION

PROJECT_ROOT = Path(__file__).resolve().parent.parent
CLIENTS = {
    'codex': 'Codex', 'workbuddy': 'WorkBuddy', 'doubao': '豆包工作',
    'antigravity': 'Antigravity', 'claude': 'Claude Code', 'cursor': 'Cursor',
    'other': '其他 MCP 客户端',
}


def command(client, advanced=False):
    args = ['--client', CLIENTS[client]]
    if advanced:
        args.append('--advanced')
    if is_frozen():
        binary = Path(sys.executable).with_name('FuckSeatsMCP.exe' if os.name == 'nt' else 'FuckSeatsMCP')
        return [str(binary), *args]
    return [sys.executable, str(PROJECT_ROOT / 'manage.py'), 'open_api_mcp', *args]


def target(client):
    home = Path.home()
    if client == 'codex':
        return Path(os.environ.get('CODEX_HOME') or home / '.codex') / 'config.toml'
    if client == 'antigravity':
        return home / '.gemini' / 'config' / 'mcp_config.json'
    if client == 'workbuddy':
        # WorkBuddy AI 和 WorkBuddy 桌面版可能同时留下目录。只有日志的目录不能代表当前配置。
        roots = [home / '.workbuddy-ai', home / '.workbuddy']
        for marker in ('mcp.json', 'connectors', 'mcp-tool-list.json', 'settings.json'):
            for root in roots:
                if (root / marker).exists():
                    return root / 'mcp.json'
        return (roots[0] if roots[0].is_dir() else roots[1]) / 'mcp.json'
    if client == 'claude':
        return home / '.claude.json'
    if client == 'cursor':
        return home / '.cursor' / 'mcp.json'
    return None


def doubao_fields(advanced=False):
    binary, *args = command('doubao', advanced)
    return [('服务器名称', 'fuckseats'), ('传输类型', 'STDIO'), ('命令', binary),
            *((f'参数 {i}', arg) for i, arg in enumerate(args, 1))]


def snippet(client, advanced=False):
    if client == 'doubao':
        return '\n'.join(f'{label}  {value}' for label, value in doubao_fields(advanced)) + '\n环境变量  留空'
    binary, *args = command(client, advanced)
    if client == 'codex':
        return ('[mcp_servers.fuckseats]\ncommand = ' + json.dumps(binary, ensure_ascii=False) +
                '\nargs = ' + json.dumps(args, ensure_ascii=False) + '\n')
    server = {'command': binary, 'args': args}
    if client != 'antigravity':
        server['type'] = 'stdio'
    return json.dumps({'mcpServers': {'fuckseats': server}}, indent=2, ensure_ascii=False)


def connection_prompt(client, config):
    label = CLIENTS[client] if client != 'other' else '当前 MCP 客户端'
    if client == 'doubao':
        instructions = ('在桌面端选择「本地电脑」，从「插件 → 添加 → 新建自定义连接器」选择 STDIO。'
                        '按下方字段填写。命令只填可执行文件路径，参数按顺序逐个添加，不要拼成一行。'
                        '如已有同名连接器，先核对配置，避免重复创建。')
    else:
        destination = '用户配置'
        if client == 'workbuddy':
            destination = f'「连接器 → 自定义连接器」的用户配置文件 {target(client)}'
        elif client == 'antigravity':
            destination = f'桌面版、IDE 和 CLI 共用的全局 MCP 配置文件 {target(client)}'
        instructions = (f'请先检查{destination}，只合并下方的 fuckseats 服务项，保留其他配置。'
                        '如果配置相同就跳过写入。')
    return (f'请帮我在{label}中接入「不想排座位」的本机 MCP 服务（fuckseats，stdio）。\n'
            f'{instructions}如果无法直接配置，请告诉我如何在客户端手动添加。\n'
            '配置后请检查能否发现 get_workspace，并用它验证连接。需要重新加载、信任或授权时请提醒我操作。'
            '不要索取密钥、读取学生名单或修改班级。\n\n'
            f'{MEMORY_INSTRUCTION}\n\n本次连接配置\n{config}')


def merged(client, old, advanced=False):
    new = snippet(client, advanced)
    if client != 'codex':
        try:
            doc = json.loads(old or '{}')
        except json.JSONDecodeError as exc:
            raise ValueError('现有配置不是标准 JSON，请复制配置后在客户端手动合并') from exc
        if not isinstance(doc, dict) or not isinstance(doc.setdefault('mcpServers', {}), dict):
            raise ValueError('客户端配置不是有效的 JSON 对象')
        doc['mcpServers'].update(json.loads(new)['mcpServers'])
        return json.dumps(doc, indent=2, ensure_ascii=False) + '\n'
    import tomllib
    doc = tomllib.loads(old)
    pattern = r'(?ms)^\s*\[mcp_servers\.fuckseats\]\s*.*?(?=^\s*\[|\Z)'
    candidate = (re.sub(pattern, lambda _: '\n' + new, old, count=1) if re.search(pattern, old)
                 else old.rstrip() + '\n\n' + new)
    doc.setdefault('mcp_servers', {})['fuckseats'] = tomllib.loads(new)['mcp_servers']['fuckseats']
    if tomllib.loads(candidate) != doc:
        raise ValueError('配置包含复合表，请复制配置后手动合并')
    return candidate


def preview(client, expected=None, advanced=False):
    path = target(client)
    if not path or path.is_symlink() or not path.is_absolute():
        raise ValueError('此配置路径不支持自动写入')
    raw = path.read_bytes() if path.exists() else b''
    old = raw.decode('utf-8-sig')
    changed = merged(client, old, advanced)
    token = hashlib.sha256(os.fsencode(path) + b'\0' + raw + b'\0' + changed.encode()).hexdigest()
    if expected is None:
        return {'path': str(path), 'snippet': snippet(client, advanced), 'revision': token,
                'action': '更新' if 'fuckseats' in old else '新增'}
    if not expected or expected != token:
        raise ValueError('配置发生变化，请重新预览')
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix='.fuckseats-')
    try:
        with os.fdopen(fd, 'w', encoding='utf-8', newline='') as stream:
            stream.write(changed)
        if (path.read_bytes() if path.exists() else b'') != raw:
            raise ValueError('其他程序更新了配置，请重新预览')
        os.replace(tmp, path)
    finally:
        Path(tmp).unlink(missing_ok=True)
    if client == 'workbuddy':
        return {'message': '配置已更新，请到 WorkBuddy 的「自定义连接器」中确认信任并启用该服务'}
    return {'message': '配置已更新，请重新加载客户端的 MCP 服务'}


def diagnose(client='other', advanced=False):
    probe = b'{"jsonrpc":"2.0","id":1,"method":"tools/list"}\n'
    result = subprocess.run(command(client, advanced), input=probe, timeout=30, capture_output=True,
                            creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0), check=True,
                            env={**os.environ, 'PYINSTALLER_RESET_ENVIRONMENT': '1'})
    tools = json.loads(result.stdout)['result']['tools']
    if not any(t.get('name') == 'get_workspace' for t in tools):
        raise ValueError('连接程序版本不匹配')
    return {'message': f'标准输入输出正常，发现 {len(tools)} 个任务工具'}
