"""仅接受桌面授权的本机 MCP 适配器。原始开放接口凭证不能代替客户端授权。"""
import json
import logging
import re

from django.http import JsonResponse
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_GET, require_POST

from mcp_connector import INFO, URI, dispatch, tool_result
from seats.models import AssistantOperation as Job
from .assistant import constraints, drafts, execute_task, layout, spaces
from .agent_access import mcp_enabled
from .auth import agent_access_error, agent_access_state
from .operations import fail, job_for, require_rooms
from .registry import ToolExecutionError

logger = logging.getLogger(__name__)


def resources(grant):
    items = [('workspace', '授权工作区'), ('classrooms', '班级列表')]
    for room in spaces(grant):
        key = f'classrooms/{room.pk}'
        items.append((key, room.name))
        for part, label in [('overview', '概览'), ('layout', '布局'), ('students', '学生'),
                            ('constraints', '约束'), ('history', '操作记录')]:
            items.append((key + '/' + part, f'{room.name} · {label}'))
    items.extend((f'plans/{p.pk}', p.title) for p in drafts(grant))
    return [{'uri': URI + key, 'name': name, 'mimeType': 'application/json'} for key, name in items]


def read_resource(request, grant, uri):
    if uri in (URI + 'workspace', URI + 'classrooms'):
        return execute_task(request, grant, 'get_workspace', {})
    if uri.startswith(URI + 'plans/'):
        return execute_task(request, grant, 'explain_plan', {'plan_id': uri.split('/')[-1]})
    match = re.fullmatch(r'fuckseats://classrooms/([1-9]\d{0,17})(?:/(overview|layout|seats|students|constraints|history))?', uri)
    if not match:
        raise ValueError('资源不存在')
    pk, part = int(match[1]), match[2]
    room = require_rooms(grant, [pk])[0]
    if part in (None, 'overview', 'students'):
        return execute_task(request, grant, 'search_students' if part == 'students' else 'get_classroom_context',
                            {'classroom_id': pk})
    if part == 'constraints':
        payload = constraints(room)
    elif part == 'history':
        # 历史快照内部含全量学生字段；只允许读取动作元数据。
        payload = {'entries': list(room.history_entries.order_by('-pk').values(
            'id', 'action_type', 'is_applied', 'created_at')[:50])}
    else:
        payload = {'layout': layout(room)}
    Job.objects.create(owner=grant['request_id'], client=grant['client_name'], rooms=[pk], kind='resource',
                       title='读取' + {'constraints': '约束', 'history': '操作记录'}.get(part, '布局'),
                       progress=100, state='done')
    return payload


def call(request, grant, method, params):
    try:
        if not grant or grant.get('scope') != 'mcp' or grant.get('authorization') != 'granted':
            fail('需要在桌面授权 MCP 客户端')
        if method == 'resources/list':
            return {'resources': resources(grant)}
        if method == 'resources/read':
            uri = str(params.get('uri', ''))
            data = read_resource(request, grant, uri)
            return {'contents': [{'uri': uri, 'mimeType': 'application/json',
                                  'text': json.dumps(data, ensure_ascii=False, default=str)}]}
        if method == 'tools/call':
            return tool_result(execute_task(request, grant, params.get('name'), params.get('arguments', {})))
        return {'rpc_error': [-32601, '未知 MCP 方法']}
    except (ValueError, ToolExecutionError) as exc:
        if method.startswith('resources/'):
            return {'rpc_error': [-32002, str(exc)]}
        return tool_result({'code': getattr(exc, 'code', 'INVALID_INPUT'), 'error': str(exc)}, True)
    except Exception:
        logger.exception('MCP 任务异常')
        return tool_result({'code': 'INTERNAL_ERROR', 'error': '处理失败，请在操作记录中核对任务状态'}, True)


def handle_mcp_message(message, request=None):
    grant = agent_access_state(request) if request is not None else None
    mode = (grant or {}).get('policy') or {}
    return dispatch(message, lambda method, params: call(request, grant, method, params), mode.get('mode', 'auto'))


def response(data, status=200):
    return JsonResponse(data, status=status, headers={'X-FuckSeats-MCP': '2', 'Cache-Control': 'no-store'})


@require_GET
def health(request):
    return response({**INFO, 'enabled': mcp_enabled()})


@csrf_exempt
@require_POST
def bridge(request):
    if (request.META.get('REMOTE_ADDR') not in ('127.0.0.1', '::1') or request.headers.get('origin')
            or request.headers.get('sec-fetch-site') or request.content_type != 'application/json'):
        return response({'error': '仅允许本机连接程序'}, 403)
    if not mcp_enabled():
        return response({'error': '已关闭外部助手，请在高级设置中开启'}, 403)
    grant = agent_access_state(request)
    if not grant or grant['authorization'] != 'granted':
        denied = agent_access_error(grant)
        denied['X-FuckSeats-MCP'] = '2'
        return denied
    if grant['scope'] != 'mcp' or not grant.get('policy'):
        return response({'error': '需要独立的 MCP 授权'}, 403)
    try:
        length = int(request.META.get('CONTENT_LENGTH') or 0)
        if not 0 < length <= 8 * 1024 * 1024:
            return response({'error': '消息长度超限'}, 413)
        body = json.loads(request.read(length))
        if not isinstance(body, dict) or not isinstance(body.get('params'), dict):
            raise ValueError
    except (ValueError, RecursionError):
        return response({'error': '无效消息'}, 400)
    return response(call(request, grant, str(body.get('method')), body['params']))
