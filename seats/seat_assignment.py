"""在内存中完成硬约束匹配。只有完整方案才能交给排座偏好和持久化步骤。"""

from collections import deque
from time import monotonic

from .constraints import ConstraintServiceError


def _match_seats(candidates):
    """先排可选位置少的学生，再沿增广路径腾挪座位，同等条件保留策略顺序。"""
    assignments = {}
    occupants = {}
    for start in sorted(candidates, key=lambda sid: len(candidates[sid])):
        pending = deque([start])
        parent = {start: None}
        while pending:
            sid = pending.popleft()
            for seat in candidates[sid]:
                other = occupants.get(seat.pk)
                if other is None:
                    # 找到空位，沿着占座关系反向移动，直到起点也有位置。
                    while sid is not None:
                        occupants[seat.pk] = sid
                        seat, assignments[sid] = assignments.get(sid), seat
                        sid = parent[sid]
                    break
                if other not in parent:
                    parent[other] = sid
                    pending.append(other)
            else:
                continue
            break
        else:
            return None
    return assignments


def match_constrained_seats(students, seats, is_valid, must_pairs, forbid_pairs, *, preferred_groups=None):
    """行列、区域和固定座位用二分图匹配，仅对违反距离规则的学生做有界搜索。"""
    by_id = {student.pk: student for student in students}
    candidates = {}
    neighbours = {}
    for sid, student in by_id.items():
        available = [seat for seat in seats if is_valid(student, seat, {})]
        if preferred_groups:
            # 分组策略推算的组别让位于固定位置和实际容量，未分组的位置最后使用。
            group = preferred_groups.get(sid)
            available.sort(key=lambda seat: (seat.group_id is None, seat.group_id != group))
        candidates[sid] = tuple(available)
        if not candidates[sid]:
            raise ConstraintServiceError(f'{student.name} 没有符合条件的座位，请检查固定座位、行列和标签区域。',
                                         code='arrange_no_candidate')
        linked = {other for pairs in (must_pairs, forbid_pairs) for other, _ in pairs.get(sid, ())}
        if linked:
            neighbours[sid] = linked.intersection(by_id)

    initial = _match_seats(candidates)
    if initial is None:
        raise ConstraintServiceError('符合约束的座位数量不足，请检查重复固定的座位、指定区域和小组容量。',
                                     code='arrange_constraint_capacity')
    if not neighbours:
        return initial

    # 每次只固定一个冲突端点。与它有距离要求的学生先缩小范围，再检查所有人能否入座。
    deadline = monotonic() + 0.5

    def alternatives(options, assignments):
        conflicts = [sid for sid in neighbours if not is_valid(by_id[sid], assignments[sid], assignments)]
        if not conflicts:
            yield assignments, None
            return
        sid = min(conflicts, key=lambda key: (len(options[key]), -len(neighbours[key])))
        for seat in options[sid]:
            if monotonic() >= deadline:
                raise ConstraintServiceError('排座计算已达时限，原布局未变。请减少相邻或间隔限制后重试。',
                                             code='arrange_search_timeout')
            narrowed = options.copy()
            narrowed[sid] = (seat,)
            for other in neighbours[sid]:
                narrowed[other] = tuple(
                    candidate for candidate in options[other]
                    if candidate.pk != seat.pk and is_valid(by_id[other], candidate, {sid: seat})
                )
                if not narrowed[other]:
                    break
            else:
                match = _match_seats(narrowed)
                if match is not None:
                    yield match, narrowed

    stack = [alternatives(candidates, initial)]
    while stack:
        branch = next(stack[-1], None)
        if branch is None:
            stack.pop()
            continue
        assignments, options = branch
        if options is None:
            return assignments
        stack.append(alternatives(options, assignments))
    raise ConstraintServiceError('没有满足全部相邻或间隔要求的座位方案，请检查学生关系和标签规则。',
                                 code='arrange_distance_conflict')
