"""桌面和外部助手共用的申请、应用、撤销与审计边界。"""
import uuid
from datetime import timedelta

from django.db import transaction
from django.utils import timezone

from seats import views as engine
from seats.exam_planner import fingerprint
from seats.exam_views import _snapshot, _url
from seats.layout_snapshots import create_timed_snapshot
from seats.models import AssistantOperation as Job, Classroom, ClassroomHistoryEntry as History, Seat, Student
from . import realtime
from .agent_access import agent_access_broker, MCP_FIELDS
from .planning import revision
from .registry import ToolExecutionError

LOCAL = 'wendao'
ALL_FIELDS = set(MCP_FIELDS)
WAITING = ('pending', 'undo_pending')
DANGEROUS = {'create_classroom', 'delete_classroom', 'clear_seats', 'plan_across_classrooms', 'import_students', 'plan_exam'}


def fail(message, code='FORBIDDEN'):
    raise ToolExecutionError(message, code=code, status=409 if code == 'STALE_PLAN' else 403)


def local_grant(room, owner=LOCAL):
    return {'request_id': owner, 'client_name': '闻道智能' if owner == LOCAL else '本机排座',
            'policy': {'classrooms': [room.pk], 'mode': 'confirm', 'fields': list(MCP_FIELDS)}}


def current_grant(job):
    if job.owner in (LOCAL, 'manual'):
        return local_grant(Classroom.objects.get(pk=job.rooms[0]), job.owner)
    from .agent_access import mcp_enabled
    if not mcp_enabled():
        fail('外部助手已关闭')
    for grant in agent_access_broker.grants():
        if grant['request_id'] == job.owner and grant['scope'] == 'mcp':
            return grant
    fail('连接已撤销或到期，请重新生成方案', 'ACCESS_EXPIRED')


def require_rooms(grant, ids):
    scope = grant['policy']['classrooms']
    if scope is not None and not set(ids).issubset(scope):
        fail('所选班级不在授权范围内')
    if not ids or len(set(ids)) != len(ids):
        raise ValueError('请选择有效且不重复的班级')
    by_id = Classroom.objects.in_bulk(ids)
    if len(by_id) != len(ids):
        fail('班级已变化或不存在', 'STALE_PLAN')
    return [by_id[i] for i in ids]


def job_for(pk, grant=None):
    try:
        key = uuid.UUID(str(pk))
        job = Job.objects.get(pk=key)
    except (ValueError, Job.DoesNotExist):
        fail('找不到此任务', 'NOT_FOUND')
    if grant is not None:
        scope = grant['policy']['classrooms']
        if job.owner != grant['request_id'] or scope is not None and not set(job.rooms).issubset(scope):
            fail('找不到此任务', 'NOT_FOUND')
    return job


def update(job, **fields):
    fields['updated_at'] = timezone.now()
    if not Job.objects.filter(pk=job.pk, state=job.state).update(**fields):
        fail('任务已停止或已被处理', 'OPERATION_CHANGED')
    for key, value in fields.items():
        setattr(job, key, value)


def public(job, grant=None):
    fields = ALL_FIELDS if grant is None else set(grant['policy']['fields'])
    result = dict(operation_id=str(job.pk), batch=str(job.batch), state=job.state, kind=job.kind,
                  title=job.title, client=job.client, classroom_ids=job.rooms, pinned=job.pinned,
                  progress=job.progress, updated_at=job.updated_at.isoformat(),
                  can_undo=bool(job.data.get('history')) and job.state == 'applied')
    if 'options' in job.data:
        result['strategy'] = job.data['options']['strategy']
    if job.kind in DANGEROUS:
        result['requires_confirmation'] = True
    if job.data.get('previews') or job.data.get('action'):
        result.update(plan_id=str(job.pk), preview_url=f'/assistants/plans/{job.pk}/')
    for key in ('exam_url', 'error', 'summary'):
        if key in job.data:
            result[key] = job.data[key]
    reports = []
    for p in job.data.get('previews', []):
        metrics = dict(p['metrics'])
        if 'score' not in fields:
            metrics.pop('group_gap', None)
        notes = [note for note in p['preferences']
                 if ('分差' not in note or 'score' in fields) and ('性别' not in note or 'gender' in fields)]
        reports.append({'classroom_id': p['classroom_id'], **metrics, 'preferences': notes,
                        'rules_satisfied': len(p['rules']),
                        'requirements': [{'rule': r, 'satisfied': True} for r in p['rules']]})
    if reports:
        result['reports'] = reports
    return result


def expire():
    now = timezone.now()
    Job.objects.filter(state='running', updated_at__lt=now-timedelta(minutes=10)).update(state='failed')
    Job.objects.filter(state='pending', updated_at__lt=now-timedelta(minutes=30)).update(state='draft')
    Job.objects.filter(state='undo_pending', updated_at__lt=now-timedelta(minutes=30)).update(state='applied')
    Job.objects.filter(state__in=['draft', 'failed', 'cancelled', 'stale'], pinned=False,
                       updated_at__lt=now-timedelta(days=7)).delete()
    Job.objects.exclude(state__in=WAITING + ('running',)).filter(
        pinned=False, updated_at__lt=now-timedelta(days=90)).delete()


def _notify(ids):
    def changed():
        for i, pk in enumerate(ids):
            realtime.bump(pk, data=i == 0)
    transaction.on_commit(changed)


def _place(rooms, previews, cross):
    if cross:
        # 所有班级一起清空引用，再迁移没有关联约束和职务的学生。
        Seat.objects.filter(classroom__in=rooms).update(student=None)
        for room, p in zip(rooms, previews):
            Student.objects.filter(classroom__in=rooms, pk__in=list(p['positions'])).exclude(
                classroom=room).update(classroom=room)
    for room, p in zip(rooms, previews):
        room.seats.update(student=None)
        places = {(s.row, s.col): s for s in room.seats.filter(cell_type='seat')}
        ids = set(room.students.values_list('pk', flat=True))
        changed = []
        for key, pos in p['positions'].items():
            if int(key) not in ids or tuple(pos) not in places:
                fail('预览中的座位或学生已变化', 'STALE_PLAN')
            seat = places[tuple(pos)]
            seat.student_id = int(key)
            changed.append(seat)
        Seat.objects.bulk_update(changed, ['student'])
        if p['metrics']['seated'] == p['metrics']['total'] and engine._layout_hard_issues(room):
            fail('当前约束校验未通过，已回滚', 'CONFLICT')


def _perform(request, job, rooms):
    data, room = job.data, rooms[0]
    if job.kind == 'delete_classroom':
        engine._invoke_classroom_action_view(room, request, engine.delete_classroom)
        return
    before = {r.pk: engine._capture_history_state(r) for r in rooms}
    if job.kind == 'plan_exam':
        source, target = _snapshot(room), data['exam']
        target['exam'].update(source=source, active_hash=fingerprint(source), revision=1)
        create_timed_snapshot(room, '考场前原布局', source)
        saved = create_timed_snapshot(room, '助手考场方案', target)
        engine._apply_layout_data(room, target)
        room.refresh_from_db()
        saved.data['exam']['applied_hash'] = fingerprint(_snapshot(room))
        saved.save(update_fields=['data'])
        data['exam_url'] = _url(room, saved, 'result')
    elif job.kind == 'import_students':
        for r, batch in zip(rooms, data['batches']):
            if batch['mode'] == 'replace':
                r.students.all().delete()
                r.refresh_from_db()
            Student.objects.bulk_create([Student(classroom=r, **row) for row in batch['students']])
    elif job.kind == 'rename_classroom':
        room.name = data['name']
        room.save(update_fields=['name'])
    elif job.kind == 'clear_seats':
        room.seats.update(student=None)
    else:
        _place(rooms, data['previews'], job.kind == 'plan_across_classrooms')
    history = {}
    for r in rooms:
        r.refresh_from_db()
        action = engine._push_snapshot_action(request, r, before[r.pk], 'assistant_apply', {
            'assistant_id': str(job.pk), 'joint': len(rooms) > 1, 'client': job.client,
        })
        if action:
            history[str(r.pk)] = r.history_entries.order_by('-pk').first().pk
    data.update(history=history, applied_revision=revision(rooms))


def authorize_change(job, grant):
    if grant['policy']['mode'] not in ('auto', 'confirm'):
        fail('此授权不允许修改班级')
    if job.kind == 'import_students' and not set(job.data.get('fields', [])) <= set(grant['policy']['fields']):
        fail('学生资料权限已变化')
    if job.kind == 'create_classroom':
        if grant['policy']['classrooms'] is not None:
            fail('新建班级需要所有班级的访问范围')
        return []
    return require_rooms(grant, job.rooms)


@transaction.atomic
def execute(request, pk, *, desktop=False):
    job = Job.objects.select_for_update().get(pk=pk)
    if job.state == 'applied':
        return job
    if job.state not in ('draft', 'pending'):
        fail('此方案已停止或失效', 'OPERATION_CHANGED')
    grant = current_grant(job)
    rooms = authorize_change(job, grant)
    if rooms and job.revision != revision(rooms):
        update(job, state='stale', pinned=False)
        return job
    if not desktop and (grant['policy']['mode'] != 'auto' or job.kind in DANGEROUS):
        if job.state != 'pending':
            update(job, state='pending')
        return job
    update(job, state='applying')
    if job.kind == 'create_classroom':
        room = Classroom.objects.create(**job.data['summary'])
        job.rooms = [room.pk]
    else:
        _perform(request, job, rooms)
    update(job, state='applied', progress=100, rooms=job.rooms, data=job.data)
    _notify(job.rooms)
    return job


@transaction.atomic
def restore(job, forward=False):
    job = Job.objects.select_for_update().get(pk=job.pk)
    history = job.data.get('history')
    if not history or job.state not in (('undone',) if forward else ('applied', 'undo_pending')):
        fail('该操作没有可用的撤销记录', 'NOT_REVERSIBLE')
    rooms = require_rooms({'policy': {'classrooms': job.rooms}}, job.rooms)
    if revision(rooms) != job.data['applied_revision' if not forward else 'undo_revision']:
        fail('班级已有后续修改，不能覆盖当前数据', 'STALE_PLAN')
    states = {}
    for room in rooms:
        if str(room.pk) not in history:
            continue
        entry = room.history_entries.filter(is_applied=not forward).order_by('pk' if forward else '-pk').first()
        if not entry or entry.pk != history[str(room.pk)] or entry.payload.get('assistant_id') != str(job.pk):
            fail('请先处理该班级的后续历史记录', 'STALE_PLAN')
        states[room.pk] = engine._decode_history_blob(entry.payload['after_state' if forward else 'before_state'])
    if job.kind == 'plan_across_classrooms':
        # 恢复前释放迁出的主键，避免同一学生同时属于两个班。
        Student.objects.filter(classroom_id__in=states).delete()
    for room in rooms:
        if room.pk in states:
            engine._restore_history_state(room, states[room.pk])
            room.refresh_from_db()
    History.objects.filter(pk__in=history.values()).update(is_applied=forward)
    job.data['applied_revision' if forward else 'undo_revision'] = revision(rooms)
    update(job, state='applied' if forward else 'undone', data=job.data)
    _notify(job.rooms)
    return job


def history_action(entry, forward):
    key = entry.payload.get('assistant_id')
    if key:
        try:
            job = job_for(key)
        except ToolExecutionError:
            if not entry.payload.get('joint'):
                return False
            raise
        if entry.pk in job.data.get('history', {}).values():
            restore(job, forward)
            return True
    if entry.payload.get('joint'):
        fail('缺少关联班级的历史，无法单独还原跨班修改')
    return False


def decide(request, job, action, *, desktop=False):
    if action == 'apply':
        return execute(request, job.pk, desktop=desktop)
    if action == 'undo':
        if desktop:
            return restore(job)
        grant = current_grant(job)
        authorize_change(job, grant)
        if not job.data.get('history') or job.state not in ('applied', 'undo_pending'):
            fail('没有可撤销的操作', 'NOT_REVERSIBLE')
        if grant['policy']['mode'] == 'auto' and job.kind not in DANGEROUS:
            return restore(job)
        update(job, state='undo_pending')
    elif action == 'save' and job.state in ('draft', 'pending'):
        update(job, pinned=True)
    elif action == 'cancel' and job.state in ('draft', 'pending', 'running', 'undo_pending'):
        if job.state == 'undo_pending':
            update(job, state='applied')
        else:
            update(job, state='cancelled', pinned=False)
    else:
        fail('该操作已经结束或不可用', 'OPERATION_CHANGED')
    return job
