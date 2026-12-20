(() => {
    'use strict';
    const byId = id => document.getElementById(id);
    const page = document.querySelector('.as-page');
    const data = id => JSON.parse(byId(id).textContent);
    const make = (tag, cls, text) => {
        const el = document.createElement(tag);
        if (cls) el.className = cls;
        if (text !== undefined) el.textContent = text;
        return el;
    };
    function button(label, action, primary = false) {
        const b = make('button', 'btn ' + (primary ? 'btn-primary' : 'btn-secondary'), label);
        b.type = 'button';
        b.addEventListener('click', action);
        return b;
    }
    function feedback(message, error = false) {
        const area = byId('as-feedback');
        if (!area) {
            if (window.showToast) window.showToast(message);
            return;
        }
        area.classList.toggle('as-danger', error);
        area.textContent = message;
        area.hidden = false;
    }
    const confirm = (message, title) => window.showConfirmModal
        ? window.showConfirmModal(message, { title, okText: '确认', danger: true })
        : Promise.resolve(window.confirm(message));

    async function post(action, options = {}) {
        const res = await fetch('/api/assistants/action/', {
            method: 'POST', credentials: 'same-origin',
            headers: {'Content-Type': 'application/json', 'X-CSRFToken': document.querySelector('meta[name=csrf-token]').content},
            body: JSON.stringify({ action, ...options }),
        });
        const result = await res.json();
        if (!res.ok) throw Error(result.error || '操作失败');
        return result;
    }
    function policy(root, rooms, initial = { mode: 'confirm', classrooms: null, fields: [] }) {
        root.replaceChildren();
        root.classList.add('as-policy');
        const access = make('label', 'as-line', '允许操作');
        const select = make('select');
        select.name = 'permission';
        for (const [value, label] of Object.entries({read:'仅查看',plan:'生成方案',confirm:'确认后修改',auto:'自动执行'})) {
            select.add(new Option(label, value));
        }
        select.value = initial.mode;
        access.append(select);
        const hint = make('p', 'as-note');
        const describe = () => {
            hint.textContent = ({
                read:'只允许查询已选资料。', plan:'可生成并保存草稿，不能应用。',
                confirm:'修改班级前，需要你在方案页确认。', auto:'常规修改直接生效。清空、删除、跨班、考场和导入仍需单独确认。'
            })[select.value];
        };
        select.onchange = describe;
        describe();
        root.append(access, hint);
        function check(group, label, key, value, selected) {
            const row = make('label'), input = make('input');
            input.type = 'checkbox';
            input.name = key;
            input.value = value;
            input.checked = selected;
            row.append(input, document.createTextNode(label));
            group.append(row);
            return input;
        }
        const list = make('div', 'as-checks as-class-checks');
        const all = check(root, '所有班级（包括以后新建的班级）', 'all', '1', initial.classrooms === null);
        rooms.forEach(r => check(list, r.name, 'rooms', r.id, initial.classrooms?.includes(r.id)));
        list.hidden = all.checked;
        all.onchange = () => { list.hidden = all.checked; };
        root.append(list, make('span', 'as-subtitle', '允许返回的学生资料'));
        const fields = make('div', 'as-checks');
        for (const [key, label] of Object.entries({name:'姓名', student_id:'学号', score:'成绩', gender:'性别', custom_data:'自定义信息'})) {
            check(fields, label, 'fields', key, initial.fields.includes(key));
        }
        root.append(fields, make('p', 'as-note', '未勾选的资料留在本机。内部编号、座位与规则仍可用于排座。'));
    }
    function selection(root) {
        const values = name => Array.from(root.querySelectorAll('input[name="' + name + '"]:checked'), el => el.value);
        return {mode: root.querySelector('select').value, fields: values('fields'),
            classrooms: values('all').length ? null : values('rooms').map(Number)};
    }
    window.SeatAssist = {policy, selection, post};
    if (byId('as-policy-form')) policy(byId('as-policy-form'), data('as-rooms'), data('as-scope'));

    byId('as-generate')?.addEventListener('submit', async event => {
        event.preventDefault();
        const form = event.currentTarget;
        const submit = form.querySelector('button');
        const {classroom, strategy, pairs, count} = form.elements;
        const preferences = pairs.value === 'avoid' ? {avoid_previous:true} : pairs.value ? {score:pairs.value} : {};
        submit.disabled = true;
        feedback('正在检查约束并计算候选方案…');
        try {
            const result = await post('generate', {params: {
                classroom_id:Number(classroom.value), strategy:strategy.value, count:Number(count.value), preferences
            }});
            location.href = result.plans[0].preview_url;
        } catch (err) { feedback(err.message, true); }
        finally { submit.disabled = false; }
    });

    // 剪贴板权限可能被系统或桌面 WebView 拒绝。保留可选中的原文供手动复制。
    async function copyText(text, button) {
        byId('as-copy-manual')?.remove();
        if (navigator.clipboard?.writeText) {
            try {
                await navigator.clipboard.writeText(text);
                return true;
            } catch { /* 继续使用当前点击触发的系统复制命令 */ }
        }
        const input = make('textarea', 'as-code as-copy-manual');
        input.id = 'as-copy-manual';
        input.setAttribute('aria-label', '手动复制');
        input.readOnly = true;
        input.value = text;
        button.closest('.settings-row').after(input);
        input.focus({preventScroll: true});
        input.select();
        try {
            if (document.execCommand('copy')) {
                input.remove();
                return true;
            }
        } catch { /* 保留已选中的文本 */ }
        input.scrollIntoView({block: 'nearest'});
        return false;
    }
    document.querySelectorAll('[data-as-copy]').forEach(button => {
        const source = byId(button.dataset.asCopy);
        const caption = button.textContent;
        let resetTimer;
        button.setAttribute('aria-live', 'polite');
        function resetCaption() {
            clearTimeout(resetTimer);
            button.textContent = caption;
            button.style.removeProperty('min-width');
        }
        source.addEventListener('change', () => {
            byId('as-copy-manual')?.remove();
            resetCaption();
        });
        button.addEventListener('click', async () => {
            resetCaption();
            button.disabled = true;
            try {
                const text = source.value ?? source.textContent;
                const copied = await copyText(text, button);
                if (!copied) {
                    feedback('无法自动复制，请手动复制已选中的内容。', true);
                } else if (text === (source.value ?? source.textContent)) {
                    // 逐项填写连接器时，连续的弹窗会挡住下一项。
                    button.style.minWidth = button.offsetWidth + 'px';
                    button.textContent = caption === '复制' ? '成功' : '已复制';
                    resetTimer = setTimeout(resetCaption, 1500);
                }
            } finally {
                button.disabled = false;
            }
        });
    });

    let revision;
    page?.addEventListener('click', async e => {
        const target = e.target.closest('[data-as]');
        if (!target || target.disabled) return;
        const action = target.dataset.as, client = page.dataset.client;
        const args = {client, id: target.dataset.id, revision, advanced: page.dataset.advanced === '1'};
        target.disabled = true;
        try {
            if (action === 'revoke' && !(await confirm('撤销后，该客户端需要重新申请访问。', '断开连接'))) return;
            if (action === 'policy') args.policy = selection(byId('as-policy-form'));
            if (action === 'toggle') args.enabled = target.dataset.next === '1';
            if (action === 'diagnose') feedback('正在启动连接程序…');
            const res = await post(action, args);
            if (action === 'preview') {
                revision = res.revision;
                byId('as-path').textContent = res.path;
                byId('as-change').textContent = res.action + '上方配置，保留其他服务项';
                byId('as-install').hidden = false;
            } else if (['revoke','toggle','cancel'].includes(action)) location.reload();
            else {
                feedback(res.message);
                if (action === 'install') byId('as-install').hidden = true;
            }
        } catch (err) { feedback(err.message, true); }
        finally { target.disabled = false; }
    });

    let activity = '', dismissed = '';
    if (!page?.dataset.plan) window.addEventListener('fuckseats:realtime', event => {
        const room = Number(byId('classroom-root')?.dataset.classroomId);
        const rows = event.detail?.assistant_activity || [];
        const pending = x => x.state === 'pending' || x.state === 'undo_pending';
        const here = x => room && x.classroom_ids.includes(room);
        const job = rows.find(x => pending(x) && here(x)) || rows.find(pending)
            || rows.find(x => here(x) || (!room && x.state === 'running'));
        const key = job ? [job.operation_id, job.state, job.progress].join('/') : '';
        if (activity === key) return;
        activity = key;
        byId('as-activity')?.remove();
        if (!job || key === dismissed) return;
        const bar = make('div','as-activity');
        bar.id = 'as-activity';
        bar.setAttribute('role','status');
        const summary = {draft:'方案已生成',running:'正在计算',pending:'待确认应用',undo_pending:'待确认撤销',
                         applied:'已应用',failed:'操作失败',undone:'已撤销'};
        bar.append(make('span', '', job.client + ' · ' + job.title + ' · ' + summary[job.state]));
        if (job.state === 'running') {
            const progress = make('progress');
            progress.max = 100;
            if (job.progress) progress.value = job.progress;
            bar.append(progress);
        }
        if (job.moved != null) bar.append(make('span','as-note',job.moved + ' 人变动'));
        const link = make('a','btn btn-primary','查看详情');
        link.href = ['running','failed'].includes(job.state) ? '/assistants/history/' : '/assistants/plans/' + job.operation_id + '/';
        bar.append(link);
        if (job.can_undo || job.state === 'running') {
            bar.append(button(job.can_undo ? '撤销本次操作' : '停止', async () => {
                try {
                    if (job.can_undo && !await confirm('班级会恢复到本次操作前。','撤销本次操作')) return;
                    await post(job.can_undo ? 'undo' : 'cancel', {id:job.operation_id});
                    bar.remove();
                } catch (err) { feedback(err.message, true); }
            }));
        }
        const close = button('×', () => { dismissed = key; bar.remove(); });
        close.className = 'as-close';
        close.setAttribute('aria-label','收起提示');
        bar.append(close);
        if (page) page.querySelector('.as-head').after(bar);
        else document.body.append(bar);
    });
    if (!page?.dataset.plan) return;

    const bundle = data('as-bundle'), names = data('as-names'), rooms = data('as-room-names');
    const root = byId('as-plan-root'), actions = byId('as-actions');
    let choice = bundle.find(x => x.operation_id === page.dataset.plan), mode = 'plan', roomIndex = 0;
    const student = id => (names[id] || '学生') + ' #' + id;
    const position = p => p ? p[0] + ' 排 ' + p[1] + ' 列' : '未入座';
    const strategies = {random:'随机排座', student_id:'按学号',score_first:'高分靠前',score_balanced:'成绩互补',
        group_balanced:'小组均衡',minimal_moves:'尽量少移动',subject_champion:'单科王同桌'};
    const ruleText = {keep:'保留原位', keep_row:'整排保留', must_seat:'指定座位', forbid_seat:'禁坐座位',
        must_row:'指定行', must_col:'指定列', forbid_row:'禁坐行', forbid_col:'禁坐列',
        must_together:'靠近', forbid_together:'保持距离'};
    function describeRule(rule) {
        return [rule.student && student(rule.student),ruleText[rule.type],rule.target && student(rule.target),
            rule.row && rule.row+' 排',rule.col && rule.col+' 列',rule.target && ('距离 '+(rule.distance || 1))].filter(Boolean).join(' ');
    }
    function command(label, action, primary=false) {
        const b = button(label, async () => {
            const id = choice.operation_id;
            b.disabled = true;
            try {
                if (['undo','cancel'].includes(action) || (action === 'apply' && choice.confirm)) {
                    const msg = choice.kind === 'delete_classroom' && action === 'apply' ? '删除班级后不能撤销。' :
                        action === 'cancel' ? '此申请将被取消。' : '请确认下列班级的变动。';
                    if (!await confirm(msg + ' ' + choice.classroom_ids.map(k=>rooms[k]).join('、'), label)) return;
                }
                const res = await post(action, {id, confirm:id});
                if (res.state === 'cancelled') location.href = '/assistants/plans/';
                else location.href = res.preview_url || '/assistants/history/';
            } catch (err) { feedback(err.message, true); }
            finally { b.disabled = false; }
        }, primary);
        actions.append(b);
    }
    function grid(p, original, detail) {
        const scroll = make('div','as-scroll');
        const stage = make('div','seat-grid as-grid');
        const positions = new Map(Object.entries(p.positions).map(([id,xy]) => [xy.join(','),Number(id)]));
        const cells = new Map();
        let row;
        const focus = (id) => {
            const change = p.changes.find(c => c.student === id);
            const pair = p.pairs.find(pair => pair.includes(id));
            const target = p.positions[id], prev = change ? change.from : target;
            const info = [student(id), change ? position(prev)+' → '+position(change.to) : position(prev)+' · 位置未变'];
            if (p.fixed.includes(id)) info.push('固定座位');
            if (pair) info.push('同桌 ' + student(pair.find(s => s !== id)) + (p.repeated.some(r => r.includes(id)) ? '（原同桌）' : ''));
            const relevant = p.rules.filter(r => [r.student,r.target].includes(id) || (r.type==='keep_row' && target?.[0]===r.row));
            info.push(...relevant.map(describeRule));
            const permanent = (p.permanent || []).filter(r => r.student===id || r.target===id);
            info.push(...permanent.map(describeRule));
            const areaRules = p.tag_rules?.[id] || [];
            for (const r of areaRules) {
                const [r1,r2,c1,c2] = r.area;
                info.push(r.type==='separate_same_tag' ? '同标签间距大于 '+r.distance :
                    (r.type==='must_area'?'限定':'禁止')+'区域 '+(r1||1)+'–'+(r2||p.rows)+' 排 '+(c1||1)+'–'+(c2||p.cols)+' 列');
            }
            if (choice.options.strategy) info.push('排座依据 · '+strategies[choice.options.strategy]);
            detail.textContent = info.join('　');
            stage.querySelectorAll('.as-focus').forEach(el => el.classList.remove('as-focus'));
            stage.querySelector('svg')?.remove();
            const start = prev && cells.get(prev.join(',')), end = target && cells.get(target.join(','));
            start?.classList.add('as-focus');
            end?.classList.add('as-focus');
            if (start && end && start !== end) {
                const ns = 'http://www.w3.org/2000/svg';
                const svg = document.createElementNS(ns, 'svg');
                const path = document.createElementNS(ns, 'path');
                const centre = el => [el.offsetLeft+el.offsetWidth/2,el.offsetTop+el.offsetHeight/2];
                const [x,y] = centre(start), [a,b] = centre(end), angle = Math.atan2(b-y,a-x);
                const tip = delta => [a-10*Math.cos(angle+delta), b-10*Math.sin(angle+delta)];
                path.setAttribute('d', 'M'+x+','+y+' L'+a+','+b+' M'+tip(.55)+' L'+a+','+b+' '+tip(-.55));
                svg.append(path);
                stage.append(svg);
            }
        };
        p.layout.forEach((c,i) => {
            if (i % p.cols === 0) {
                row = make('div','seat-row');
                stage.append(row);
            }
            const id = original ? c.student : positions.get([c.row,c.col].join(','));
            const seat = make('button','seat cell-'+c.kind+(id?' occupied':''));
            seat.type = 'button';
            seat.disabled = !id;
            if (c.kind === 'seat') {
                const changed = (id||null) !== (c.student||null);
                seat.classList.toggle('as-moved',changed);
                seat.append(make('span','seat-name',id ? names[id] || '#'+id : '空座'));
                const fixed = id && (p.fixed.includes(id) || p.rules.some(r=>r.type==='keep' && r.student===id));
                seat.append(make('span','seat-info', (fixed ? '固定 · ' : '')+c.row+'排'+c.col+'列'));
                if (id) {
                    seat.title = student(id);
                    seat.onclick = () => focus(id);
                }
            } else if (c.kind === 'podium') seat.textContent = '讲台';
            cells.set([c.row,c.col].join(','),seat);
            row.append(seat);
        });
        scroll.append(stage);
        return scroll;
    }
    function comparison() {
        const table = make('table','as-table');
        const metrics = {seated:'入座人数',fixed_kept:'保留固定座位',repeat_pairs:'重复同桌',moved:'位置变动',group_gap:'小组均分差'};
        const top = table.insertRow();
        top.append(make('th','','指标'));
        bundle.forEach(j => {
            const cell = top.insertCell();
            cell.append(button(j.title, () => { choice=j; mode='plan'; render(); }, j===choice));
        });
        Object.entries(metrics).forEach(([k,label]) => {
            const tr = table.insertRow();
            tr.append(make('th','',label));
            bundle.forEach(j => {
                const m = j.reports[roomIndex];
                tr.insertCell().textContent = m[k] === null ? '无分组' : m[k] + (k==='seated'?'/'+m.total:k==='fixed_kept'?'/'+m.fixed:'');
            });
        });
        const wrap = make('div','as-scroll');
        wrap.append(table);
        root.append(wrap);
    }
    function render() {
        root.replaceChildren();
        actions.replaceChildren();
        const p = choice.parts[roomIndex];
        const header = make('div','as-actions as-muted');
        header.append(make('span','',choice.client+' · '+choice.title+' · '+choice.state_label));
        choice.classroom_ids.forEach((id,i) => {
            if (choice.parts.length > 1) header.append(button(rooms[id], () => {roomIndex=i;render();}, roomIndex===i));
            else if (rooms[id]) {
                const link=make('a','',rooms[id]);link.href='/classroom/'+id+'/';header.append(link);
            }
        });
        root.append(header);
        if (choice.state === 'stale') root.append(make('p','as-danger','班级已发生变化，请重新生成方案。'));
        if (['pending','draft'].includes(choice.state)) {
            if (!choice.pinned) command('保存方案','save');
            command('放弃','cancel');
            if (choice.writable && mode === 'plan') command(choice.confirm ? '确认'+choice.title : '应用方案','apply',true);
            if (!choice.writable) root.append(make('p','as-note','当前授权不允许应用此方案。'));
        }
        if (choice.state === 'undo_pending') command('拒绝撤销','cancel');
        if (choice.can_undo || choice.state==='undo_pending') command('撤销本次操作','undo',true);
        if (choice.exam_url) {
            const link=make('a','btn btn-primary','查看搬运方案');link.href=choice.exam_url;actions.append(link);
        }
        if (!p) {
            const summary = choice.summary;
            if (choice.kind==='create_classroom') root.append(make('h2','',summary.name+' · '+summary.rows+' 排 × '+summary.cols+' 列'));
            if (choice.kind==='delete_classroom') root.append(make('p','as-danger','将永久删除整个班级、'+summary.students+' 名学生及 '+summary.snapshots+' 个快照，无法撤销。'));
            if (choice.kind==='rename_classroom') root.append(make('p','','新班级名称 · '+summary.new_name));
            if (choice.kind==='import_students') summary.forEach((item,i) => {
                const batch = choice.batches[i];
                root.append(make('h2','',rooms[item.classroom_id]+' · '+(item.mode==='replace'?'替换 '+item.removed+' 人，':'')+'导入 '+item.count+' 人'));
                const table=make('table','as-table');
                const head=table.insertRow();
                ['姓名','学号','成绩','性别','自定义信息'].forEach(k=>head.append(make('th','',k)));
                batch.students.forEach(s => {
                    const row=table.insertRow();
                    [s.name,s.student_id,s.score,s.gender,JSON.stringify(s.custom_data)].forEach(v=>row.insertCell().textContent=v??'');
                });
                const wrap=make('div','as-scroll');wrap.append(table);root.append(wrap);
            });
            if (choice.kind==='plan_exam') {
                const m=summary.metrics;
                root.append(make('h2','',summary.rows+' 排 × '+summary.cols+' 组 · 搬运 '+m.carried+' 张 · 搬入 '+m.imported+' 张 · 搬出 '+m.exported+' 张'));
                const exam = make('div','as-exam');
                exam.style.gridTemplateColumns='repeat('+summary.cols+',86px)';
                summary.target.slice().sort((a,b)=>a.row-b.row || a.col-b.col).forEach(cell=>{
                    exam.append(make('div','seat cell-seat',({import:'搬入',carry:'移动',keep:'原位'})[cell.kind]+' · '+cell.row+'-'+cell.col));
                });
                root.append(exam);
            }
            return;
        }
        const tabs = make('div','as-tabs');
        const tab = (label, active, fn) => {
            const el=button(label,fn);
            el.setAttribute('aria-pressed',String(active));
            tabs.append(el);
        };
        tab('原布局', mode==='original',()=>{mode='original';render();});
        bundle.forEach(j=>tab(j.title.replace('生成排座方案','方案'),j===choice && mode==='plan',()=>{choice=j;mode='plan';render();}));
        if (bundle.length>1) tab('对比方案',mode==='compare',()=>{mode='compare';render();});
        root.append(tabs);
        if (mode==='compare') return comparison();
        const metrics = p.metrics;
        const facts = [metrics.seated+'/'+metrics.total+' 人入座', metrics.moved+' 人变动',
            metrics.fixed_kept+'/'+metrics.fixed+' 固定座位保留', metrics.repeat_pairs+' 对重复同桌'];
        if (mode!=='original') {
            root.append(make('div','as-summary',facts.join('　')));
            const notes = p.preferences.filter(note=>!note.includes('对重复同桌'));
            if (notes.length) root.append(make('div','as-note',notes.join(' · ')));
            if (p.rules.length) root.append(make('div','as-note','已满足 · '+p.rules.map(describeRule).join('，')));
        }
        const detail = make('p','as-detail','选择学生查看前后位置与排座依据。');
        detail.setAttribute('aria-live','polite');
        root.append(grid(p,mode==='original',detail),detail);
        const changes=make('details','as-changes');
        changes.append(make('summary','','查看全部变化（'+p.changes.length+'）'));
        for (const c of p.changes) changes.append(make('p','',student(c.student)+'　'+position(c.from)+' → '+position(c.to)));
        root.append(changes);
    }
    render();
})();
