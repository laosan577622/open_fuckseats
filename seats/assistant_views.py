"""桌面设置、操作审批及独立方案页。这些路由只由桌面会话访问。"""
from datetime import timedelta
import json
import subprocess

from django.core.paginator import Paginator
from django.http import Http404, JsonResponse
from django.shortcuts import render
from django.utils import timezone
from django.views.decorators.http import require_GET, require_POST

from . import assistant_config as config
from . import assistant_skill
from .models import Classroom, FrontendKVStore, Student
from .open_api.assistant import execute_task
from .open_api.agent_access import agent_access_broker, mcp_enabled, MCP_SWITCH
from .open_api.operations import (DANGEROUS, Job, ToolExecutionError, decide, expire, job_for, public,
                                  authorize_change, current_grant, local_grant)

PAGES = {'connect': '连接 AI 客户端', 'clients': '已授权客户端', 'access': '访问权限',
         'history': '操作记录', 'plans': '排座方案', 'advanced': '高级设置', 'diagnostics': '连接诊断', 'generate': '生成排座方案'}
STATES = {'draft': '待查看', 'running': '计算中', 'applying': '应用中', 'applied': '已应用',
          'cancelled': '已放弃', 'stale': '已失效', 'undo_pending': '待确认撤销', 'done': '已完成',
          'failed': '失败', 'undone': '已撤销', 'pending': '待确认应用'}


def connections():
    return [g for g in agent_access_broker.grants() if g['scope'] == 'mcp']


def status_bar():
    last = timezone.now() - timedelta(seconds=60)
    rows = Job.objects.filter(state__in=('pending', 'running', 'undo_pending')).order_by('-updated_at')
    recent = Job.objects.filter(updated_at__gte=last, state__in=('draft', 'applied', 'failed', 'undone'))
    result = []
    seen = set()
    for job in [*rows[:8], *recent.order_by('-updated_at')[:8]]:
        if job.batch not in seen:
            seen.add(job.batch)
            # 轮询只传状态和变化人数，规则及逐人明细由方案页读取。
            previews = job.data.get('previews', [])
            result.append({
                'operation_id': str(job.pk), 'state': job.state, 'client': job.client, 'title': job.title,
                'progress': job.progress, 'classroom_ids': job.rooms,
                'can_undo': job.state == 'applied' and bool(job.data.get('history')),
                'moved': previews[0]['metrics']['moved'] if len(previews) == 1 else None,
            })
    return result


def record(job):
    return {**public(job), 'state_label': STATES.get(job.state, job.state), 'time': job.updated_at}


@require_GET
def page(request, section, key=None):
    if section not in PAGES:
        raise Http404
    context = dict(section=section, title=PAGES[section], clients=config.CLIENTS, enabled=mcp_enabled())
    if section == 'generate':
        context.update(rooms=Classroom.objects.order_by('name', 'pk'), room_id=request.GET.get('classroom', ''),
                       parent='plans')
    elif section == 'connect' and key:
        if key not in config.CLIENTS:
            raise Http404
        advanced = request.GET.get('advanced') == '1'
        snippet = config.snippet(key, advanced)
        context.update(title=config.CLIENTS[key], client=key, advanced=advanced, snippet=snippet,
                       connection_prompt=config.connection_prompt(key, snippet), parent='connect',
                       can_install=config.target(key) is not None)
        if key == 'doubao':
            context['connector_fields'] = config.doubao_fields(advanced)
    elif section == 'diagnostics' and request.GET.get('client') in config.CLIENTS:
        client = request.GET['client']
        context.update(client=client, client_name=config.CLIENTS[client],
                       advanced=request.GET.get('advanced') == '1', parent=f'connect/{client}')
    elif section in ('clients', 'access'):
        grants = connections()
        if key:
            grant = next((g for g in grants if g['request_id'] == key), None)
            if not grant:
                raise Http404
            context.update(grant=grant, choices=list(Classroom.objects.values('id', 'name')),
                           parent='access', title=grant['client_name'])
        else:
            context['grants'] = grants
    elif section in ('plans', 'history'):
        expire()
        if key:
            try:
                job = job_for(key)
            except ToolExecutionError:
                raise Http404
            bundle = []
            ids = set()
            for candidate in Job.objects.filter(batch=job.batch).order_by('created_at'):
                if candidate.state == 'cancelled' and candidate != job:
                    continue
                item = record(candidate)
                item['confirm'] = candidate.kind in DANGEROUS
                item['parts'] = candidate.data.get('previews', [])
                item['options'] = candidate.data.get('options', {})
                item['action'] = candidate.data.get('action', '')
                item['batches'] = candidate.data.get('batches', [])
                if item['parts']:
                    for p in item['parts']:
                        ids.update(int(k) for k in p['positions'])
                        ids.update(c['student'] for c in p['changes'])
                try:
                    authorize_change(candidate, current_grant(candidate))
                    item['writable'] = True
                except (ToolExecutionError, Classroom.DoesNotExist):
                    item['writable'] = False
                bundle.append(item)
            context.update(title='方案详情', parent='plans', plan_key=str(job.pk), bundle=bundle,
                           names={str(s.pk): s.name for s in Student.objects.filter(pk__in=ids)},
                           room_names={str(r.pk): r.name for r in Classroom.objects.filter(pk__in=job.rooms)})
        else:
            jobs = Job.objects.order_by('-updated_at')
            if section == 'plans':
                jobs = jobs.filter(state__in=['draft', 'pending', 'undo_pending']).order_by('-pinned', '-updated_at')
            classroom = request.GET.get('classroom', '')
            if classroom.isdigit() and len(classroom) < 12:
                jobs = jobs.filter(rooms=[int(classroom)])
                context['room_id'] = classroom
            items = Paginator(jobs, 40).get_page(request.GET.get('page'))
            context.update(records=[record(job) for job in items], items=items,
                           room_lookup=dict(Classroom.objects.values_list('pk', 'name')))
    return render(request, 'seats/assistants.html', context)


@require_POST
def action(request):
    try:
        data = json.loads(request.body)
        if not isinstance(data, dict):
            raise ValueError('请求格式错误')
        command = data.get('action')
        if command == 'generate':
            params = data.get('params')
            if not isinstance(params, dict) or type(params.get('classroom_id')) != int:
                raise ValueError('请选择班级')
            room = Classroom.objects.get(pk=params['classroom_id'])
            result = execute_task(request, local_grant(room, 'manual'), 'generate_plans', params)
        elif command in ('apply', 'undo', 'save', 'cancel'):
            job = job_for(data.get('id'))
            if command == 'apply' and job.kind in DANGEROUS and data.get('confirm') != str(job.pk):
                raise ValueError('需要再次确认影响范围')
            job = decide(request, job, command, desktop=True)
            result = record(job)
            result.pop('time')
        elif command == 'policy':
            agent_access_broker.change_policy(data.get('id'), data.get('policy'))
            result = {'message': '访问权限已更新'}
        elif command == 'revoke':
            agent_access_broker.revoke(data.get('id'))
            result = {'message': '已断开连接并撤销授权'}
        elif command in ('preview', 'install') and data.get('client') in config.CLIENTS:
            expected = (data.get('revision') or '') if command == 'install' else None
            result = config.preview(data['client'], expected, data.get('advanced') is True)
        elif command == 'skill_status':
            result = assistant_skill.skill_status(automatic=data.get('automatic') is True)
        elif command == 'skill_seen':
            assistant_skill.mark_seen()
            result = {}
        elif command == 'skill_install':
            result = assistant_skill.install(data.get('revision'))
        elif command == 'diagnose':
            client = data.get('client') or 'other'
            if client not in config.CLIENTS:
                raise ValueError('未知客户端')
            result = config.diagnose(client, data.get('advanced') is True)
        elif command == 'toggle' and type(data.get('enabled')) is bool:
            FrontendKVStore.objects.update_or_create(key=MCP_SWITCH,
                                                     defaults={'value': '1' if data['enabled'] else '0'})
            result = {'enabled': data['enabled']}
        else:
            raise ValueError('未知操作')
        return JsonResponse(result)
    except (ValueError, LookupError, ToolExecutionError, Classroom.DoesNotExist) as exc:
        return JsonResponse({'error': str(exc)}, status=409)
    except (RuntimeError, OSError, ImportError, subprocess.SubprocessError, TypeError, AttributeError):
        return JsonResponse({'error': '无法完成操作，请检查应用权限、连接程序和配置格式'}, status=400)
