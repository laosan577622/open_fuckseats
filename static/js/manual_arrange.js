(() => {
    'use strict';

    const byId = id => document.getElementById('manual-' + id);
    const root = byId('arrange');
    const list = byId('list');
    const search = byId('search');
    const order = byId('sort');
    const roster = root.querySelector('.side-panel');
    const students = JSON.parse(byId('students').textContent);
    const byStudent = new Map(students.map(student => [student.id, student]));
    const desks = Array.from(root.querySelectorAll('[data-seat-id]'));
    const collator = new Intl.Collator('zh-CN', {numeric: true, sensitivity: 'base'});
    const byName = (a, b) => collator.compare(a.name, b.name);
    const byNumber = (a, b) => Number(!a.student_id) - Number(!b.student_id)
        || collator.compare(a.student_id || '', b.student_id || '');
    const sorters = {
        desc: (a, b) => b.score - a.score,
        asc: (a, b) => a.score - b.score,
        number: byNumber,
        name: byName,
        original: (a, b) => a.id - b.id,
    };
    const undo = [];
    const redo = [];
    let placements = new Map(); // 座位 ID → 学生 ID，名单总是从剩余学生派生。
    let selectedDesk = null;
    let selectedStudent = null;
    let dragged = null;
    let dropTarget = null;
    let suppressClick = false;
    let saving = false;

    const makeSpan = (className, text) => {
        const span = document.createElement('span');
        span.className = className;
        span.textContent = text;
        return span;
    };
    const entries = new Map();
    students.forEach(student => {
        const item = document.createElement('button');
        item.type = 'button';
        item.className = 'unseated-item';
        item.dataset.studentId = student.id;
        const name = makeSpan('unseated-name', student.name);
        const details = [];
        if (student.student_id) details.push('学号 ' + student.student_id);
        if (student.fixed) details.push('固定在 ' + student.fixed.join('-'));
        if (details.length) name.append(makeSpan('unseated-info', details.join(' · ')));
        item.append(name, makeSpan('manual-score', student.score + ' 分'));
        item.title = [student.name, ...details, student.score + ' 分'].join(' · ');
        entries.set(student.id, item);
    });
    const sortList = () => {
        const compare = sorters[order.value];
        const sorted = students.slice().sort((a, b) => compare(a, b) || byNumber(a, b) || byName(a, b) || a.id - b.id);
        list.replaceChildren(...sorted.map(s => entries.get(s.id)));
        list.scrollTop = 0;
    };
    const renderList = () => {
        const seated = new Set(placements.values());
        const term = search.value.trim().toLowerCase();
        let visible = 0;
        for (const student of students) {
            const item = entries.get(student.id);
            item.hidden = seated.has(student.id) || !(student.name + ' ' + (student.student_id || '')).toLowerCase().includes(term);
            if (!item.hidden) visible++;
            item.classList.toggle('selected', selectedStudent === student.id);
            item.setAttribute('aria-pressed', String(selectedStudent === student.id));
        }
        const left = students.length - seated.size;
        byId('count').textContent = left + ' 人';
        byId('empty').hidden = visible > 0;
        byId('empty').textContent = !students.length ? '请先在班级中添加学生'
            : left ? '没有匹配的学生' : '所有学生已入座';
    };

    const render = () => {
        for (const desk of desks) {
            const student = byStudent.get(placements.get(Number(desk.dataset.seatId)));
            desk.classList.toggle('selected', desk === selectedDesk);
            desk.setAttribute('aria-pressed', String(desk === selectedDesk));
            if (Number(desk.dataset.studentId || 0) === (student?.id || 0)) continue;
            desk.classList.toggle('occupied', !!student);
            if (student) desk.dataset.studentId = student.id;
            else delete desk.dataset.studentId;
            desk.querySelector('.seat-name').textContent = student?.name || '';
            desk.querySelector('.seat-info').textContent = student
                ? student.score + ' 分' : desk.dataset.coord;
            desk.title = desk.dataset.label + ' ' + (student
                ? [student.name, student.student_id, student.score + ' 分'].filter(Boolean).join(' · ') : '空座');
            desk.setAttribute('aria-label', desk.title);
        }
        renderList();
        const seated = selectedDesk && placements.get(Number(selectedDesk.dataset.seatId));
        const selected = byStudent.get(seated || selectedStudent);
        byId('remove').hidden = !seated;
        byId('hint').textContent = !desks.length ? '教室没有可用座位，请先编辑布局。'
            : seated ? '已选 ' + selected.name + '，点击其他座位移动或互换。'
            : selected ? '已选 ' + selected.name + '，点击座位入座，原座学生将移回名单。'
            : selectedDesk ? '已选' + selectedDesk.dataset.label + '，点击名单中的学生入座。'
            : '拖到座位上，或依次点击学生和座位。拖回名单可取消入座。';
        byId('progress').textContent = '已入座 ' + placements.size + '/' + students.length;
        byId('undo').disabled = !undo.length || saving;
        byId('redo').disabled = !redo.length || saving;
        byId('clear').disabled = !placements.size || saving;
        byId('apply').disabled = !students.length || !desks.length || saving;
    };
    const select = (desk = null, student = null) => {
        selectedDesk = desk;
        selectedStudent = student;
        render();
    };
    const change = next => {
        undo.push(placements);
        if (undo.length > 100) undo.shift();
        redo.length = 0;
        placements = next;
        byId('error').hidden = true;
        select();
    };
    const step = (from, to) => {
        if (!from.length || saving) return;
        to.push(placements);
        placements = from.pop();
        byId('error').hidden = true;
        select();
    };
    const move = (student, target) => {
        const source = Array.from(placements).find(([, id]) => id === student)?.[0];
        const destination = target ? Number(target.dataset.seatId) : undefined;
        if (source === destination) return;
        const next = new Map(placements);
        if (source) {
            if (next.has(destination)) next.set(source, next.get(destination));
            else next.delete(source);
        }
        if (destination) next.set(destination, student);
        change(next);
    };
    root.addEventListener('click', event => {
        if (saving || (suppressClick && event.detail)) return;
        const desk = event.target.closest('[data-seat-id]');
        const item = event.target.closest('.unseated-item');
        if (item) {
            const id = Number(item.dataset.studentId);
            if (selectedDesk) move(id, selectedDesk);
            else select(null, selectedStudent === id ? null : id);
        } else if (desk) {
            if (selectedDesk === desk) return select();
            const student = selectedStudent || Number(selectedDesk?.dataset.studentId);
            if (student) move(student, desk);
            else select(desk);
        } else if (event.target.closest('.seat-stage')) {
            select();
        }
    });
    search.addEventListener('input', () => {
        selectedStudent = null;
        list.scrollTop = 0;
        render();
    });
    order.addEventListener('change', sortList);
    byId('remove').addEventListener('click', () => move(Number(selectedDesk.dataset.studentId), null));
    byId('undo').addEventListener('click', () => step(undo, redo));
    byId('redo').addEventListener('click', () => step(redo, undo));
    byId('clear').addEventListener('click', () => change(new Map()));
    document.addEventListener('keydown', event => {
        if (saving || event.target.closest('input, textarea, select, [role="dialog"], [contenteditable]')) return;
        const key = event.key.toLowerCase();
        if (key === 'escape') {
            endDrag();
            select();
        }
        if ((event.ctrlKey || event.metaKey) && (key === 'z' || key === 'y')) {
            event.preventDefault();
            if (key === 'y' || event.shiftKey) step(redo, undo);
            else step(undo, redo);
        } else if (key === 'delete' && selectedDesk?.dataset.studentId) {
            move(Number(selectedDesk.dataset.studentId), null);
        }
    });

    // 由同一个指针完成拖放。捕获后即使离开名单或经过其他控件也能收到松手事件。
    const highlight = target => {
        if (target === dropTarget) return;
        dropTarget?.classList.remove('drag-target');
        dropTarget = target;
        dropTarget?.classList.add('drag-target');
    };
    const targetFor = event => {
        const hit = document.elementFromPoint(event.clientX, event.clientY);
        if (!hit || !root.contains(hit)) return null;
        return hit.closest('[data-seat-id]') ||
            (dragged.source.matches('[data-seat-id]') && roster.contains(hit) ? roster : null);
    };
    const endDrag = () => {
        dragged?.ghost?.remove();
        dragged = null;
        highlight(null);
    };
    root.addEventListener('pointerdown', event => {
        if (!event.isPrimary || event.button !== 0 || saving) return;
        suppressClick = false;
        const source = event.target.closest('[data-student-id]');
        if (!source) return;
        source.setPointerCapture(event.pointerId);
        dragged = {
            source, student: Number(source.dataset.studentId), pointer: event.pointerId,
            x: event.clientX, y: event.clientY,
        };
    });
    root.addEventListener('pointermove', event => {
        if (dragged?.pointer !== event.pointerId) return;
        if (!dragged.ghost) {
            if (Math.hypot(event.clientX - dragged.x, event.clientY - dragged.y) < 6) return;
            suppressClick = true;
            dragged.ghost = makeSpan('drag-ghost touch-drag-ghost drag-ghost-text', byStudent.get(dragged.student).name);
            document.body.append(dragged.ghost);
        }
        dragged.ghost.style.transform = 'translate(' + (event.clientX + 10) + 'px,' + (event.clientY - 38) + 'px)';
        highlight(targetFor(event));
    });
    root.addEventListener('pointerup', event => {
        if (dragged?.pointer !== event.pointerId) return;
        const target = dragged.ghost && targetFor(event);
        const student = dragged.student;
        endDrag();
        if (target) move(student, target === roster ? null : target);
    });
    root.addEventListener('lostpointercapture', event => {
        if (dragged?.pointer === event.pointerId) endDrag();
    });
    window.addEventListener('blur', endDrag);

    const guard = event => {
        if (!placements.size && !saving) return;
        event.preventDefault();
        event.returnValue = '';
    };
    window.addEventListener('beforeunload', guard);
    byId('apply').addEventListener('click', async () => {
        if (saving) return;
        const left = students.length - placements.size;
        const summary = placements.size ? '将按草稿安排 ' + placements.size + ' 人入座。' : '将清空全班座位。';
        const warning = left ? '有 ' + left + ' 人将保留在未入座名单中。' : '';
        saving = true;
        render();
        const confirmed = await window.showConfirmModal(summary + warning + '可在班级页撤销本次重排。', {
            title: '替换当前座位安排？', okText: '应用重排', cancelText: '继续编辑', danger: !placements.size,
        });
        if (confirmed) {
            root.inert = true;
            try {
                const response = await fetch(root.dataset.saveUrl, {
                    method: 'POST',
                    headers: {'Content-Type': 'application/json', 'X-CSRFToken': root.dataset.csrf},
                    body: JSON.stringify({
                        revision: root.dataset.revision,
                        assignments: Array.from(placements, ([seat_id, student_id]) => ({seat_id, student_id})),
                        confirm_unseated: left > 0,
                    }),
                });
                const data = await response.json();
                if (response.ok && data.status === 'success') {
                    window.removeEventListener('beforeunload', guard);
                    window.location.replace(document.querySelector('.global-back-button').href);
                    return;
                }
                byId('error').textContent = data.message || '重排未应用，请检查后重试。';
            } catch {
                byId('error').textContent = '未能确认保存结果，请检查连接后重试。';
            }
            byId('error').hidden = false;
            root.inert = false;
        }
        saving = false;
        render();
    });
    sortList();
    render();
})();
