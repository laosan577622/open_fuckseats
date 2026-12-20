(() => {
    'use strict';
    const dialog = document.getElementById('skill-dialog');
    const trigger = document.getElementById('skill-open');
    const title = document.getElementById('skill-title');
    const description = document.getElementById('skill-description');
    const example = document.getElementById('skill-example');
    const note = document.getElementById('skill-note');
    const backup = document.getElementById('skill-backup');
    const accept = document.getElementById('skill-accept');
    const later = document.getElementById('skill-later');
    const close = document.getElementById('skill-close');
    const {post} = window.SeatAssist;
    const popup = 'assistant_skill';
    let revision, busy = false;

    function render(state, heading, message, detail, primary, secondary) {
        dialog.dataset.state = state;
        title.textContent = heading;
        description.textContent = message;
        example.hidden = state !== 'add' && state !== 'update';
        note.textContent = detail;
        backup.hidden = true;
        backup.open = false;
        accept.textContent = primary;
        later.textContent = secondary;
    }

    function ready(heading, path) {
        render('current', heading, '重新加载 AI 助手，让新会话识别 Skill。\n首次使用时，还需要配置 MCP 连接。',
            '班级和学生资料的访问权限由你单独授权。', '配置 MCP', '完成');
        if (path) {
            backup.querySelector('p').textContent = path;
            backup.hidden = false;
        }
    }

    function failed(error) {
        render('error', '暂时无法导入', error.message || '请检查本机目录的写入权限。',
            '你也可以稍后在「设置 → 外部助手」中重试。', '重新检查', '关闭');
    }

    async function inspect(automatic) {
        try {
            const status = await post('skill_status', {automatic});
            if (status.state === 'skip') return false;
            revision = status.revision;
            if (status.state === 'current') {
                if (automatic) {
                    await post('skill_seen');
                    return false;
                }
                ready('排座 Skill 已是最新版本');
            } else if (status.state === 'update') {
                render('update', '更新排座 Skill', '新版 Skill 加入了 MCP 配置指南。\n连接后，让 AI 帮你生成和比较排座方案。',
                    '更新本机技能目录，替换前会备份原文件。', '更新 Skill', '稍后再说');
            } else {
                render('add', '让 AI 学会排座位', '为 AI 助手添加排座 Skill 并连接 MCP，\n就能用一句话生成和比较排座方案。',
                    '仅导入本机技能目录，访问班级需另行授权。', '一键添加', '暂不添加');
            }
        } catch (error) {
            if (automatic) return false;
            failed(error);
        }
        return true;
    }

    function open(automatic) {
        window.PopupManager.request(popup, async () => {
            try {
                if (!await inspect(automatic) || (automatic && document.hidden)) return;
                dialog.showModal();
                // 页面预热、排队等待期间退出及被其他弹窗阻挡时都不消耗本次推荐。
                if (automatic) post('skill_seen').catch(() => window.showToast('本次推荐状态未保存'));
            } finally {
                if (!dialog.open) window.PopupManager.notifyDismissed(popup);
            }
        }, null, {priority: 50});
    }

    dialog.addEventListener('close', () => window.PopupManager.notifyDismissed(popup));
    dialog.addEventListener('cancel', event => { if (busy) event.preventDefault(); });
    dialog.addEventListener('keydown', event => event.stopPropagation());
    close.onclick = later.onclick = () => dialog.close();
    accept.onclick = async () => {
        if (busy) return;
        const state = dialog.dataset.state;
        if (state === 'current') {
            location.href = '/assistants/connect/';
            return;
        }
        busy = accept.disabled = close.disabled = later.disabled = true;
        accept.textContent = state === 'error' ? '检查中…' : '正在导入…';
        try {
            if (state === 'error') {
                await inspect(false);
            } else {
                const result = await post('skill_install', {revision});
                ready(state === 'add' ? '已添加排座 Skill' : '已更新排座 Skill', result.backup);
                if (trigger) trigger.querySelector('span').textContent = '已是最新版本';
            }
        } catch (error) {
            failed(error);
        } finally {
            busy = accept.disabled = close.disabled = later.disabled = false;
            title.focus();
        }
    };

    if (trigger) {
        trigger.onclick = () => open(false);
        return;
    }

    // 等待更新和公告入队，避免抢占首次启动引导、授权或其他正在进行的操作。
    async function recommend() {
        await window.OnboardingStore?.ready;
        if (!window.OnboardingStore?.isComplete() || window.FUCKSEATS_ONBOARDING_ACTIVE) return;
        if (document.hidden) {
            document.addEventListener('visibilitychange', recommend, {once: true});
            return;
        }
        if (document.querySelector('.modal-visible, dialog[open]')) {
            const observer = new MutationObserver(() => {
                if (document.querySelector('.modal-visible, dialog[open]')) return;
                observer.disconnect();
                recommend();
            });
            observer.observe(document.body, {subtree: true, childList: true, attributeFilter: ['class', 'open']});
            return;
        }
        open(true);
    }
    if (window.FUCKSEATS_ANNOUNCEMENT_CHECK_COMPLETE) recommend();
    else {
        const start = () => {
            clearTimeout(timer);
            window.removeEventListener('fuckseats:announcement-check-complete', start);
            recommend();
        };
        const timer = setTimeout(start, 15000);
        window.addEventListener('fuckseats:announcement-check-complete', start);
    }
})();
