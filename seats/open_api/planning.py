"""内存排座。通过行列坐标冻结预览结果，提交时不重新求解。"""
from collections import defaultdict
from copy import copy
import hashlib
import json
import random

from seats import views as engine
from seats.arrangement_preferences import current_deskmates, load_preferences, optimize_deskmates
from seats.constraints import compile_constraint_maps, ConstraintServiceError
from seats.models import SeatCellType
from seats.seat_rotation import optimize_positions


def revision(rooms):
    digest = hashlib.sha256()
    for room in rooms:
        state = [room.classroom_group_id, load_preferences(room), engine._capture_history_state(room)]
        digest.update(json.dumps(state, sort_keys=True, ensure_ascii=False, default=str).encode())
    return digest.hexdigest()


def point(s):
    return [s.row, s.col] if s else None


def placements(assigned):
    return {str(sid): point(seat) for sid, seat in assigned.items()}


def layout(room):
    return [{'row': s.row, 'col': s.col, 'kind': s.cell_type, 'group': s.group_id, 'student': s.student_id}
            for s in room.seats.order_by('row', 'col')]


def validate_assignments(students, assigned, maps):
    if len({seat.pk for seat in assigned.values()}) != len(assigned):
        raise ValueError('同一座位分配给了多个学生')
    for student in students:
        if student.pk in assigned and not engine._seat_is_valid(student, assigned[student.pk], assigned, maps):
            raise ValueError(f'学生 #{student.pk} 的位置与行列、相邻、固定座位或标签规则冲突')


def anchored(maps, sid, pos):
    if sid in maps[0] and maps[0][sid] != pos:
        raise ValueError(f'学生 #{sid} 的临时要求与固定座位冲突')
    maps[0][sid] = pos


class ClassroomPlan:
    def __init__(self, room, rules=(), students=None):
        self.room = room
        self.students = {st.pk: st for st in (room.students.order_by('pk') if students is None else students)}
        self.cells = list(room.seats.order_by('row', 'col'))
        self.by_point = {(s.row, s.col): s for s in self.cells if s.cell_type == SeatCellType.SEAT}
        self.original = {s.student_id: s for s in self.by_point.values() if s.student_id}
        self.pairs = current_deskmates(self.cells)
        existing = list(room.constraints.filter(enabled=True).select_related('student', 'target_student'))
        self.maps = compile_constraint_maps(room, constraints=existing)
        self.permanent = []
        for rule in existing:
            if rule.constraint_type == 'must_seat':
                anchored(self.maps, rule.student_id, (rule.row, rule.col))
            record = {'type': rule.constraint_type, 'student': rule.student_id, 'target': rule.target_student_id,
                      'row': rule.row, 'col': rule.col, 'distance': rule.distance if rule.target_student_id else None}
            self.permanent.append({key: value for key, value in record.items() if value is not None})
        self.tag_rules = defaultdict(list)
        for tag_rule in room.student_tag_rules.filter(enabled=True).select_related('tag').prefetch_related('tag__memberships'):
            for link in tag_rule.tag.memberships.all():
                self.tag_rules[link.student_id].append({
                    'type': tag_rule.rule_type, 'id': tag_rule.pk,
                    'area': [tag_rule.row_min, tag_rule.row_max, tag_rule.col_min, tag_rule.col_max],
                    'distance': tag_rule.distance,
                })
        self.fixed = self.maps[0].copy()
        self.rules = list(rules)
        frozen = set()
        for i, rule in enumerate(rules, 1):
            kind = rule['type']
            sid, target = rule.get('student'), rule.get('target')
            row, col = rule.get('row'), rule.get('col')
            if kind == 'keep_row':
                expected = {'row'}
            elif kind == 'keep':
                expected = {'student'}
            elif kind.endswith('_together'):
                expected = {'student', 'target'}
            elif kind.endswith('_seat'):
                expected = {'student', 'row', 'col'}
            else:
                expected = {'student', kind.split('_')[1]}
            keys = rule.keys() - {'type'}
            if not expected <= keys or keys - expected - ({'distance'} if kind.endswith('_together') else set()):
                raise ValueError(f'第 {i} 条规则参数不匹配，需要 {sorted(expected)}')
            if (sid and sid not in self.students) or (target and (target not in self.students or sid == target)):
                raise ValueError(f'第 {i} 条规则的学生不存在或重复')
            if (row and row > room.rows) or (col and col > room.cols):
                raise ValueError(f'第 {i} 条规则超出教室范围')
            if kind == 'keep_row':
                for pos, seat in self.by_point.items():
                    if seat.row == row:
                        frozen.add(pos)
                        if seat.student_id:
                            anchored(self.maps, seat.student_id, pos)
            elif kind == 'keep':
                if sid not in self.original:
                    raise ValueError(f'学生 #{sid} 尚未入座，无法保留原位')
                anchored(self.maps, sid, tuple(point(self.original[sid])))
            elif kind == 'must_seat':
                anchored(self.maps, sid, (row, col))
            elif kind == 'forbid_seat':
                self.maps[5].setdefault(sid, set()).add((row, col))
            elif target:
                pairs = self.maps[6 if kind == 'must_together' else 7]
                for a, b in ((sid, target), (target, sid)):
                    pairs.setdefault(a, []).append((b, rule.get('distance', 1)))
            else:
                index = {'must_row': 1, 'must_col': 2, 'forbid_row': 3, 'forbid_col': 4}[kind]
                value = {row or col}
                if index < 3:
                    self.maps[index][sid] = set(self.maps[index].get(sid, value)) & value
                else:
                    self.maps[index].setdefault(sid, set()).update(value)
        self.available = [s for pos, s in self.by_point.items() if pos not in frozen or s.student_id]
        taken = {}
        for sid, pos in self.maps[0].items():
            if pos not in self.by_point or self.by_point[pos] not in self.available:
                raise ValueError(f'学生 #{sid} 要求的座位不可用')
            if pos in taken:
                raise ValueError(f'学生 #{taken[pos]} 和 #{sid} 同时要求第 {pos[0]} 排第 {pos[1]} 列')
            taken[pos] = sid

    def explicit(self, changes):
        assigned = self.original.copy()
        for item in changes:
            action, sid = item['action'], item.get('student')
            if sid not in self.students:
                raise ValueError('请指定本班学生内部 ID')
            if action == 'move' and set(item) == {'action', 'row', 'col', 'student'}:
                seat = self.by_point.get((item['row'], item['col']))
            elif action == 'swap' and set(item) == {'action', 'target', 'student'} and sid in assigned:
                seat = assigned.get(item['target'])
            else:
                raise ValueError('移动需要行列，交换需要两位已入座的学生')
            if not seat:
                raise ValueError('找不到有效目标座位')
            other = next((key for key, value in assigned.items() if value == seat), None)
            if other and sid not in assigned:
                raise ValueError('不能把未入座的学生移到已占用的位置')
            if other:
                assigned[other] = assigned[sid]
            assigned[sid] = seat
        validate_assignments(self.students.values(), assigned, self.maps)
        return assigned

    def solve(self, options, variant=0, base=None):
        students, seats = list(self.students.values()), self.available.copy()
        if not students or len(students) > len(seats):
            raise ValueError(f'学生 {len(students)} 人，可分配座位 {len(seats)} 个，请检查名单与容量')
        mode = options.get('strategy', 'random')
        preferences = {**load_preferences(self.room), **options.get('preferences', {})}
        minimize = preferences.pop('minimize_moves', False) or mode == 'minimal_moves'
        balance = preferences.pop('balance_groups', False) or mode == 'group_balanced'
        if (preferences['avoid_previous_row'] or preferences['avoid_previous_col']) and not preferences['avoid_previous_position']:
            raise ValueError('启用行列轮换前需要开启 avoid_previous_position')
        affinity = None
        rng = random.Random()
        if mode == 'subject_champion':
            students, affinity = engine.plan_subject_champions(students)
            seats = engine.champion_seat_order(seats)
        elif mode == 'student_id':
            students.sort(key=lambda s: engine.natural_tokens(s.student_id or s.name))
        elif mode in ('score_first', 'score_balanced'):
            students = engine._ordered_group_students(students, 'score_spread' if mode == 'score_balanced' else 'score_desc')
        elif mode == 'random':
            rng.shuffle(students)
        if variant:
            if mode in ('random', 'minimal_moves', 'group_balanced'):
                rng.shuffle(seats)
            else:
                seats = sorted(seats, key=lambda s: (s.row, rng.random()))
        reference = self.original if base is None else {
            int(k): self.by_point[tuple(pos)] for k, pos in base.items()
        }
        preserve_base = base is not None or (minimize and mode in ('random', 'minimal_moves', 'group_balanced'))
        if preserve_base and not variant:
            # 先在上版上做最小必要交换，无法局部修复再走完整求解器。
            assigned = reference.copy()
            for sid, pos in self.maps[0].items():
                destination = self.by_point[pos]
                other = next((k for k, s in assigned.items() if s == destination), None)
                if other and sid in assigned:
                    assigned[other] = assigned[sid]
                assigned[sid] = destination
            if (set(assigned) != self.students.keys() or len(set(assigned.values())) != len(students)
                    or not set(assigned.values()).issubset(self.available)
                    or not all(engine._seat_is_valid(st, assigned[st.pk], assigned, self.maps) for st in students)):
                assigned = None
        else:
            assigned = None
        if assigned is None:
            try:
                assigned = engine._plan_seats(students, seats, self.maps)
            except ConstraintServiceError as exc:
                for st in students:
                    if not any(engine._seat_is_valid(st, seat, {}, self.maps) for seat in seats):
                        raise ValueError(f'学生 #{st.pk} 没有符合固定、行列及标签规则的座位') from exc
                if exc.code == 'arrange_search_timeout':
                    raise ValueError('在计算时限内未找到可行方案，请减少相邻或间隔限制重试') from exc
                raise ValueError('可用区域容量不足或相邻、间隔规则冲突，请检查学生关系和座位范围') from exc
        if not assigned:
            raise ValueError('未找到满足规则的可行方案')
        valid = lambda st, seat, positions: engine._seat_is_valid(st, seat, positions, self.maps)
        rotation = (engine._load_rotation_context(self.room, self.cells, preferences)
                    if preferences['avoid_previous_position'] else None)
        preserve = mode in ('score_first', 'score_balanced')
        optimize_positions(students, seats, assigned, rotation, valid, preserve_rows=preserve)
        if balance:
            self._balance(assigned)
        def cost(sid, seat):
            primary = rotation.cost(sid, seat) if rotation and rotation.previous else ()
            return primary + (int(reference.get(sid) != seat),) if minimize else primary

        optimize_deskmates(students, seats, assigned, preferences, self.pairs, valid,
                           preserve_rows=preserve, preserve_groups=balance, affinity=affinity,
                           position_cost=cost if minimize or (rotation and rotation.previous) else None)
        validate_assignments(students, assigned, self.maps)
        return assigned

    def _balance(self, assigned):
        totals, counts = defaultdict(float), defaultdict(int)
        for sid, seat in assigned.items():
            if seat.group_id:
                totals[seat.group_id] += self.students[sid].score or 0
                counts[seat.group_id] += 1
        if len(counts) < 2:
            raise ValueError('均衡小组需要至少两个有学生的小组')
        students = list(self.students.values())
        for _ in range(3):
            changed = False
            for i, a in enumerate(students):
                for b in students[i + 1:]:
                    left, right = assigned[a.pk], assigned[b.pk]
                    x, y = left.group_id, right.group_id
                    if not x or not y or x == y:
                        continue
                    delta = (b.score or 0) - (a.score or 0)
                    if abs((totals[x]+delta)/counts[x] - (totals[y]-delta)/counts[y]) >= abs(
                            totals[x]/counts[x] - totals[y]/counts[y]) - 1e-8:
                        continue
                    assigned[a.pk], assigned[b.pk] = right, left
                    if (engine._seat_is_valid(a, right, assigned, self.maps) and
                            engine._seat_is_valid(b, left, assigned, self.maps)):
                        totals[x] += delta
                        totals[y] -= delta
                        changed = True
                    else:
                        assigned[a.pk], assigned[b.pk] = left, right
            if not changed:
                break

    def describe(self, assigned, options=None):
        options = options or {}
        occupants = {s.pk: sid for sid, s in assigned.items()}
        after = [copy(s) for s in self.cells]
        for cell in after:
            cell.student_id = occupants.get(cell.pk)
        pairs = current_deskmates(after)
        repeated = pairs & self.pairs
        groups = defaultdict(list)
        for sid, seat in assigned.items():
            if seat.group_id:
                groups[seat.group_id].append(self.students[sid].score or 0)
        means = [sum(group)/len(group) for group in groups.values()]
        changes = [{'student': sid, 'from': point(self.original.get(sid)), 'to': point(assigned.get(sid))}
                   for sid in sorted(self.original.keys() | assigned.keys()) if self.original.get(sid) != assigned.get(sid)]
        metrics = {'seated': len(assigned), 'total': len(self.students), 'moved': len(changes),
                   'fixed': len(self.fixed), 'fixed_kept': sum(point(assigned.get(k)) == list(v) for k, v in self.fixed.items()),
                   'repeat_pairs': len(repeated), 'pairs': len(pairs),
                   'group_gap': round(max(means) - min(means), 2) if len(means) > 1 else None}
        prefs = {**load_preferences(self.room), **options.get('preferences', {})} if options else {
            'score': 'none', 'gender': 'none', 'avoid_previous': False, 'avoid_previous_position': False,
        }
        results = []
        if prefs['avoid_previous']:
            results.append(f'仍有 {len(repeated)} 对重复同桌')
        if prefs['gender'] != 'none':
            matched = sum(bool(a.gender and b.gender) and ((a.gender == b.gender) == (prefs['gender'] == 'same'))
                          for left, right in pairs for a, b in [(self.students[left], self.students[right])])
            results.append(f'性别搭配符合 {matched}/{len(pairs)} 对')
        if prefs['score'] != 'none' and pairs:
            diff = sum(abs(self.students[a].score - self.students[b].score) for a, b in pairs) / len(pairs)
            results.append(f'同桌平均分差 {diff:.1f}')
        if prefs['avoid_previous_position']:
            ctx = engine._load_rotation_context(self.room, self.cells, prefs)
            results.append(ctx.message(ctx.report(after)) if ctx.previous else '暂无历史布局，未计算位置轮换')
        if prefs.get('minimize_moves') or options.get('strategy') == 'minimal_moves':
            results.append(f'保留 {len(assigned) - sum(c["to"] is not None for c in changes)} 人原位')
        if prefs.get('balance_groups') or options.get('strategy') == 'group_balanced':
            results.append(f'小组均分差 {metrics["group_gap"]}')
        return {'classroom_id': self.room.pk, 'name': self.room.name, 'rows': self.room.rows,
                'cols': self.room.cols, 'layout': layout(self.room), 'positions': placements(assigned),
                'fixed': list(self.fixed), 'rules': self.rules, 'preferences': results, 'metrics': metrics,
                'permanent': self.permanent, 'tag_rules': {str(k): v for k, v in self.tag_rules.items()},
                'changes': changes, 'pairs': [sorted(p) for p in pairs], 'repeated': [sorted(p) for p in repeated]}


def cross_classrooms(rooms, args):
    if len(rooms) < 2 or not rooms[0].classroom_group_id or len({r.classroom_group_id for r in rooms}) != 1:
        raise ValueError('请选择同一班级组的至少两个班级')
    protected, free, capacity, origins = {}, [], {}, {}
    for room in rooms:
        # 保留有班级级关联的学生，避免跨班时丢失标签、约束或职务。
        keep = {room.left_guardian_id, room.right_guardian_id}
        keep.update(room.groups.values_list('leader_id', flat=True))
        keep.update(room.student_tag_memberships.values_list('student_id', flat=True))
        for a, b in room.constraints.values_list('student_id', 'target_student_id'):
            keep.update((a, b))
        protected[room.pk] = []
        for student in room.students.order_by('pk'):
            (protected[room.pk] if student.pk in keep else free).append(student)
            origins[student.pk] = room.pk
        capacity[room.pk] = room.seats.filter(cell_type='seat').count() - len(protected[room.pk])
        if capacity[room.pk] < 0:
            raise ValueError('受保护学生超过本班容量')
    mode = args.get('mode', 'ignore_original')
    order = args.get('order', 'student_id')
    if order == 'student_id':
        free.sort(key=lambda s: engine.natural_tokens(s.student_id or s.name))
    else:
        free = engine._ordered_group_students(free, order)
    free_origins = {s.pk: origins[s.pk] for s in free}
    counts = engine._group_target_student_counts(rooms, capacity, len(free), cross_classroom_mode=mode,
                                                  original_classroom_ids=free_origins)
    groups = engine._allocate_group_students_to_classrooms(free, rooms, counts, cross_classroom_mode=mode,
                                                            original_classroom_ids=free_origins)
    previews = []
    for room in rooms:
        members = protected[room.pk] + groups[room.pk]
        plan = ClassroomPlan(room, students=members)
        try:
            assigned = engine._plan_seats(members, plan.available, plan.maps) if members else {}
        except ConstraintServiceError as exc:
            raise ValueError(f'{room.name} 跨班后无法满足约束，请调整分配模式或班级容量') from exc
        if assigned is None:
            raise ValueError('跨班分配后无法同时满足所有约束')
        validate_assignments(members, assigned, plan.maps)
        previews.append(plan.describe(assigned))
    return previews
