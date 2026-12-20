"""任务服务。调用方只能传入经过认证的 grant，所有读写、资源访问均在这里核对范围。"""
import base64
from io import BytesIO
from zipfile import ZipFile

from django.db import transaction
from django.db.models import Q
from django.utils import timezone
from openpyxl import load_workbook

from seats import views as engine
from seats.arrangement_preferences import load_preferences
from seats.exam_planner import plan_exam, target_snapshot
from seats.exam_views import _snapshot, _summary
from seats.mcp_catalog import EXTRA, MODES, ROW, TOOLS, validate
from seats.models import Classroom
from .operations import (ALL_FIELDS, Job, decide, expire, fail, job_for, public, require_rooms, update)
from .planning import ClassroomPlan, cross_classrooms, layout, revision
from .registry import ToolExecutionError, registry
from .tools import _student_payload

ACTIVE_ROOM = None
TASKS = {
    'generate_plans': '生成排座方案', 'refine_plan': '局部调整', 'preview_changes': '预览修改',
    'plan_across_classrooms': '跨班排座', 'plan_exam': '考场规划', 'import_students': '批量导入学生',
}
ACTIONS = {'apply_plan': 'apply', 'undo_operation': 'undo', 'save_plan': 'save', 'discard_plan': 'cancel'}
READS = {'get_workspace': '查看工作区', 'get_classroom_context': '读取教室', 'search_students': '查询学生',
         'inspect_seating': '分析座位', 'check_constraints': '检查约束', 'compare_plans': '对比方案',
         'explain_plan': '查看排座依据', 'export_result': '导出座位表', 'list_plans': '查看方案'}


def spaces(grant):
    ids = grant['policy']['classrooms']
    return Classroom.objects.order_by('pk') if ids is None else Classroom.objects.filter(pk__in=ids).order_by('pk')


def drafts(grant):
    scope = grant['policy']['classrooms']
    rows = Job.objects.filter(owner=grant['request_id'], state__in=['draft', 'pending']).order_by('-updated_at')
    return [job for job in rows[:150] if scope is None or set(job.rooms) <= set(scope)]


def workspace(grant):
    rooms = list(spaces(grant).values('id', 'name', 'classroom_group_id'))
    return {'classrooms': rooms, 'current_classroom_id': ACTIVE_ROOM if any(r['id'] == ACTIVE_ROOM for r in rooms) else None,
            'mode': grant['policy']['mode'], 'fields': grant['policy']['fields'],
            'plans': [str(job.pk) for job in drafts(grant)[:10]]}


def constraints(room):
    return {'constraints': list(room.constraints.filter(enabled=True).values(
        'id', 'student_id', 'target_student_id', 'constraint_type', 'distance', 'row', 'col')),
        'tag_rules': list(room.student_tag_rules.filter(enabled=True).values(
            'id', 'tag_id', 'rule_type', 'row_min', 'row_max', 'col_min', 'col_max', 'distance'))}


def roster(room, fields, args):
    qs = room.students.order_by('pk')
    if args.get('id'):
        qs = qs.filter(pk=args['id'])
    if args.get('query'):
        query = Q(pk__in=[])
        for k in ('name', 'student_id'):
            if k in fields:
                query |= Q(**{k + '__icontains': args['query']})
        if not fields & {'name', 'student_id'}:
            fail('请使用内部 id，或在桌面允许姓名或学号查询')
        qs = qs.filter(query)
    offset, total = args.get('offset', 0), qs.count()
    data = list(qs.values('id', *sorted(fields), 'assigned_seat__row', 'assigned_seat__col')[offset:offset+100])
    return {'total': total, 'students': data, 'next_offset': offset + 100 if total > offset + 100 else None}


def examine(room, fields, task, args):
    if task == 'search_students':
        return roster(room, fields, args)
    if task == 'check_constraints':
        try:
            plan = ClassroomPlan(room, args.get('rules', []))
            plan.solve({'strategy': 'minimal_moves'})
            return {'feasible': True, 'fixed': len(plan.fixed), 'temporary_rules': len(plan.rules)}
        except ValueError as exc:
            return {'feasible': False, 'issue': str(exc), **constraints(room)}
    plan = ClassroomPlan(room)
    info = {'classroom_id': room.pk, 'name': room.name, 'rows': room.rows, 'cols': room.cols,
            'capacity': len(plan.available), 'students': len(plan.students), 'seated': len(plan.original),
            'unseated': sorted(plan.students.keys() - plan.original.keys()),
            'fixed': len(plan.fixed), 'preferences': load_preferences(room)}
    if task == 'get_classroom_context':
        return {**info, **constraints(room), 'layout': layout(room)}
    info['empty'] = len(plan.available) - len(plan.original)
    info['violations'] = [sid for sid, seat in plan.original.items() if sid in plan.students and
                          not engine._seat_is_valid(plan.students[sid], seat, plan.original, plan.maps)]
    info['groups'] = []
    for group in room.groups.all():
        members = [plan.students[sid] for sid, seat in plan.original.items() if seat.group_id == group.pk]
        entry = {'id': group.pk, 'students': len(members)}
        if members and 'score' in fields:
            entry['average_score'] = round(sum(s.score for s in members)/len(members), 2)
        info['groups'].append(entry)
    return info


def explain(job, grant, student=None):
    report = public(job, grant)
    descriptions = []
    for p in job.data.get('previews', []):
        ids = set(map(int, p['positions'])) | {change['student'] for change in p['changes']}
        for sid in sorted(ids):
            if student and sid != student:
                continue
            position = p['positions'].get(str(sid))
            before = next((c['from'] for c in p['changes'] if c['student'] == sid), position)
            desk = next((pair for pair in p['pairs'] if sid in pair), None)
            reasons = [r for r in p['rules'] if sid in (r.get('student'), r.get('target')) or
                       (r['type'] == 'keep_row' and position and position[0] == r['row'])]
            descriptions.append(dict(id=sid, classroom_id=p['classroom_id'], previous=before, position=position,
                                     fixed=sid in p['fixed'], rules=reasons, pair=desk, repeated=desk in p['repeated'],
                                     constraints=[r for r in p.get('permanent', []) if sid in
                                                  (r.get('student'), r.get('target'))],
                                     tag_rules=p.get('tag_rules', {}).get(str(sid), []),
                                     strategy=job.data.get('options', {}).get('strategy', job.kind)))
    if student and not descriptions:
        raise ValueError('该方案没有此学生')
    return {**report, 'students': descriptions}


def excel_rows(content):
    try:
        stream = BytesIO(base64.b64decode(content, validate=True))
        with ZipFile(stream) as archive:
            if sum(x.file_size for x in archive.infolist()) > 25_000_000:
                raise ValueError
        book = load_workbook(stream, read_only=True, data_only=True)
        try:
            rows = list(book.active.iter_rows(max_row=202, max_col=60, values_only=True))
            if (book.active.max_row or 0) > 201 or (book.active.max_column or 0) > 60:
                raise ValueError
        finally:
            book.close()
        keys = {'姓名': 'name', '学号': 'student_id', '成绩': 'score', '性别': 'gender'}
        headers = [keys.get(str(cell).strip(), str(cell).strip()) if cell is not None else '' for cell in rows[0]]
        if 'name' not in headers:
            raise ValueError
        result = []
        for row in rows[1:]:
            if not any(v is not None for v in row):
                continue
            record = {}
            for k, v in zip(headers, row):
                if not k or v is None:
                    continue
                if k in ('name', 'student_id'):
                    record[k] = str(v)
                elif k == 'score':
                    record[k] = float(v)
                elif k == 'gender':
                    record[k] = {'男': 'M', '女': 'F'}.get(v, v)
                else:
                    record.setdefault('custom_data', {})[k] = str(v)
            result.append(record)
        return result
    except Exception as exc:
        raise ValueError('Excel 需有姓名表头，每班最多 200 行、60 列，成绩须为数字') from exc


def imports(args, grant, rooms):
    batches, fields, summary = [], set(), []
    for r, item in zip(rooms, args['batches']):
        if ('students' in item) == ('file_base64' in item):
            raise ValueError('每班需要提供 students 或 file_base64 其中之一')
        rows = item.get('students') or excel_rows(item['file_base64'])
        if not 1 <= len(rows) <= 200:
            raise ValueError('每班需提供 1 至 200 名学生')
        for row in rows:
            validate(row, ROW)
            fields.update(row)
        if not fields <= set(grant['policy']['fields']):
            fail('缺少导入所需的学生资料权限')
        records = [_student_payload(row) for row in rows]
        mode = item.get('mode', 'append')
        batches.append(dict(mode=mode, students=records))
        summary.append({'classroom_id': r.pk, 'mode': mode, 'count': len(records),
                        'removed': r.students.count() if mode == 'replace' else 0})
    return {'action': 'import_students', 'batches': batches, 'summary': summary, 'fields': sorted(fields)}


def prepare(task, args, rooms, grant):
    room = rooms[0]
    if task == 'plan_across_classrooms':
        return {'previews': cross_classrooms(rooms, args)}
    if task == 'plan_exam':
        source = _snapshot(room)
        plan = plan_exam(source, args['rows'], args['cols'])
        summary = _summary(plan)
        for key in ('source', 'target'):
            for cell in summary[key]:
                cell.pop('name', None)
        summary.pop('instructions', None)
        return {'action': task, 'exam': target_snapshot(source, plan), 'summary': summary}
    if task == 'import_students':
        return imports(args, grant, rooms)
    changes = args['changes']
    action = changes[0]['action']
    plan = ClassroomPlan(room)
    if action in ('move', 'swap'):
        return {'previews': [plan.describe(plan.explicit(changes))], 'changes': changes}
    if len(changes) > 1 or set(changes[0]) != ({'action', 'name'} if action == 'rename_classroom' else {'action'}):
        raise ValueError('清空、重命名或删除班级须单独预览')
    if action == 'clear_seats':
        return {'action': action, 'previews': [plan.describe({})]}
    if action == 'rename_classroom':
        name = changes[0]['name'].strip()
        if not name or len(name) > 100:
            raise ValueError('班级名称应为 1–100 个字符')
        return {'action': action, 'name': name, 'summary': {'new_name': name}}
    return {'action': action, 'summary': {'students': room.students.count(), 'snapshots': room.layout_snapshots.count()}}


def generate(job, args, rooms, grant, parent):
    room = rooms[0]
    options = dict(parent.data['options']) if parent else {}
    base = parent.data['previews'][0]['positions'] if parent else None
    if parent and 'strategy' in args and args['strategy'] != options.get('strategy'):
        base = None
    if parent and parent.revision != job.revision:
        fail('原布局已改变，请重新生成方案', 'STALE_PLAN')
    rules = [] if args.get('replace_rules') else options.get('rules', [])
    options.update(strategy=args.get('strategy', options.get('strategy', 'random')),
                   rules=rules + args.get('rules', []),
                   preferences={**options.get('preferences', {}), **args.get('preferences', {})})
    if len(options['rules']) > 200:
        raise ValueError('临时规则最多 200 条')
    if options['strategy'] == 'subject_champion' and 'custom_data' not in grant['policy']['fields']:
        fail('单科王同桌需要自定义信息权限')
    planner = ClassroomPlan(room, options['rules'])
    count = args.get('count', 1 if parent else 3)
    distinct, candidates = set(), []
    for i in range(count * 3):
        if not Job.objects.filter(pk=job.pk, state='running').exists():
            fail('任务已停止', 'CANCELLED')
        assigned = planner.solve(options, i, base)
        signature = tuple(sorted((key, value.pk) for key, value in assigned.items()))
        if signature not in distinct:
            distinct.add(signature)
            candidates.append({'options': options, 'previews': [planner.describe(assigned, options)]})
            update(job, progress=len(candidates)*90//count)
        if len(candidates) == count:
            break
    return candidates


def create(request, grant, task, args, rooms, parent=None):
    expire()
    job = Job.objects.create(owner=grant['request_id'], client=grant['client_name'], rooms=[r.pk for r in rooms],
                             kind=task, title=TASKS[task], state='running', revision=revision(rooms))
    try:
        if task in ('generate_plans', 'refine_plan'):
            candidates = generate(job, args, rooms, grant, parent)
        else:
            candidates = [prepare(task, args, rooms, grant)]
        results = []
        with transaction.atomic():
            if revision(require_rooms(grant, job.rooms)) != job.revision:
                fail('计算期间班级数据发生改变，请重新预览', 'STALE_PLAN')
            for index, data in enumerate(candidates):
                action = data.get('action', task)
                title = {'clear_seats': '清空座位', 'delete_classroom': '删除班级',
                         'rename_classroom': '重命名班级'}.get(action, TASKS[task])
                if task in ('generate_plans', 'refine_plan'):
                    title += ' ' + chr(65 + index)
                if not index:
                    update(job, state='draft', title=title, data=data, progress=100, kind=action)
                    candidate = job
                else:
                    candidate = Job.objects.create(owner=job.owner, client=job.client, rooms=job.rooms, kind=task,
                                                   batch=job.batch, revision=job.revision, state='draft',
                                                   title=title, progress=100, data=data)
                results.append(public(candidate, grant))
        return {'plans': results, 'requested': args.get('count', 3 if task == 'generate_plans' else 1),
                'generated': len(results), 'state': 'draft'}
    except Exception as exc:
        reason = str(exc)[:300] if isinstance(exc, (ValueError, ToolExecutionError)) else '计算失败，请重新生成方案'
        Job.objects.filter(pk=job.pk, state='running').update(
            state='failed', data={'error': reason}, updated_at=timezone.now())
        raise


def extra_task(request, grant, task, args):
    if task == 'create_classroom':
        if grant['policy']['classrooms'] is not None:
            fail('新建班级需要所有班级的访问范围')
        if not args['name'].strip():
            raise ValueError('班级名称不能为空')
        expire()
        job = Job.objects.create(owner=grant['request_id'], client=grant['client_name'], rooms=[],
                                 kind=task, title='新建班级', state='draft', progress=100, data={
                                     'action': task, 'summary': {'name': args['name'].strip(),
                                                               'rows': args.get('rows', 6), 'cols': args.get('cols', 8)}})
        return {'plans': [public(job, grant)], 'state': 'draft', 'generated': 1, 'requested': 1}
    aliases = {'list_classrooms': 'get_workspace', 'get_classroom': 'get_classroom_context',
               'get_seat_map': 'get_classroom_context', 'list_students': 'search_students'}
    if task in aliases:
        return execute_task(request, grant, aliases[task], args)
    params = {'classroom_id': args['classroom_id']}
    if task == 'arrange_seats':
        return execute_task(request, grant, 'generate_plans', dict(params, count=1, strategy=args['mode']))
    if task == 'swap_students':
        change = dict(action='swap', student=args['student_a'], target=args['student_b'])
    elif task == 'move_student':
        change = dict(action='move', student=args['student'], row=args['row'], col=args['col'])
    else:
        change = {'action': 'clear_seats' if task == 'clear_all_seats' else 'delete_classroom'}
    return execute_task(request, grant, 'preview_changes', dict(params, changes=[change]))


def execute_task(request, grant, task, args):
    if not isinstance(task, str) or task not in TOOLS:
        raise ToolExecutionError('未知工具', code='TOOL_NOT_FOUND')
    definition, policy = TOOLS[task], grant['policy']
    if MODES.index(policy['mode']) < MODES.index(definition['level']):
        fail('当前权限不允许此操作')
    validate(args, definition['inputSchema'])
    if task in EXTRA:
        return extra_task(request, grant, task, args)
    fields = set(policy['fields'])
    parent = None
    if task == 'get_workspace':
        result, ids = workspace(grant), []
    elif task == 'list_plans':
        ids = [args['classroom_id']] if args else []
        if ids:
            require_rooms(grant, ids)
        result = {'plans': [public(job, grant) for job in drafts(grant) if not ids or ids[0] in job.rooms]}
    elif task == 'compare_plans':
        jobs = [job_for(k, grant) for k in args['plan_ids']]
        if any((j.rooms, j.revision) != (jobs[0].rooms, jobs[0].revision) for j in jobs):
            raise ValueError('只能对比同一版班级数据的方案')
        ids = jobs[0].rooms
        result = {'plans': [{**public(j, grant), 'changes': [p['changes'] for p in j.data.get('previews', [])]}
                            for j in jobs]}
    elif task in ACTIONS or task in ('explain_plan', 'get_operation_status'):
        job = job_for(args.get('plan_id') or args.get('operation_id'), grant)
        if task in ACTIONS:
            job = decide(request, job, ACTIONS[task])
        if task != 'explain_plan':
            return public(job, grant)
        result, ids = explain(job, grant, args.get('student')), job.rooms
    else:
        if task == 'refine_plan':
            parent = job_for(args['plan_id'], grant)
            if parent.state not in ('draft', 'pending') or 'options' not in parent.data:
                raise ValueError('只能继续调整未应用的排座候选')
            ids = parent.rooms
        elif task == 'import_students':
            ids = [b['classroom_id'] for b in args['batches']]
        else:
            ids = args.get('classroom_ids') or [args['classroom_id']]
        rooms = require_rooms(grant, ids)
        if task in TASKS:
            return create(request, grant, task, args, rooms, parent)
        if task == 'export_result':
            if not ALL_FIELDS <= fields:
                fail('导出文件需要所有学生字段权限')
            name = 'export_' + ('seats_file' if args['format'] == 'seats' else args['format'])
            result = {'files': []}
            with transaction.atomic():
                for room in rooms:
                    file = registry.execute(name, classroom_id=room.pk, request=request)['result']
                    if not file.get('bytes'):
                        raise ValueError('导出失败')
                    result['files'].append({'classroom_id': room.pk, **file})
                # 只读导出不应触发用户的“导出时保存快照”偏好。
                transaction.set_rollback(True)
        else:
            result = examine(rooms[0], fields, task, args)
    Job.objects.create(owner=grant['request_id'], client=grant['client_name'], kind=task, title=READS[task],
                       rooms=ids, progress=100, state='done')
    return result
