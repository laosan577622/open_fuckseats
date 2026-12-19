window.LayoutImportPage = (options = {}) => {
    const root = document.getElementById('import-layout-root');
    if (!root) return;
    const lifecycle = new AbortController();
    const fetch = options.fetch || window.fetch.bind(window);

    const uploadForm = document.getElementById('seat-layout-upload-form');
    const uploadBtn = document.getElementById('seat-layout-upload-btn');
    const previewBtn = document.getElementById('seat-layout-preview-btn');
    const confirmBtn = document.getElementById('seat-layout-confirm-btn');
    const cancelBtn = document.getElementById('layout-import-cancel-btn');
    const hint = document.getElementById('layout-import-hint');

    const importUrl = root.dataset.importUrl || '';
    const backUrl = root.dataset.backUrl || '/';
    const classroomId = root.dataset.classroomId || '';
    const importReturnSyncKey = classroomId ? `fuckseats_cloud_import_return_${classroomId}` : '';
    const markImportReturn = () => {
        if (options.onExit) return;
        if (!importReturnSyncKey) return;
        try {
            sessionStorage.setItem(importReturnSyncKey, '1');
        } catch (error) {
            // 浏览器禁用存储时，显式返回 URL 仍可跳过本次入口同步。
        }
    };

    let seatLayoutFileId = null;
    let seatLayoutTransform = 'none';
    let lastPreview = null;
    const notify = (message) => {
        if (!message) return;
        if (typeof window.showToast === 'function') {
            window.showToast(message);
            return;
        }
        console.warn(message);
    };

    const setHint = (text) => {
        if (!hint) return;
        hint.textContent = text || '';
    };

    const exitPage = (completed = false) => {
        if (!root.isConnected) return;
        if (options.onExit) { options.onExit(completed); return; }
        markImportReturn();
        window.location.href = backUrl;
    };

    const resetColumnScrollTop = () => {
        if ('scrollRestoration' in history) {
            history.scrollRestoration = 'manual';
        }
        window.scrollTo(0, 0);
        requestAnimationFrame(() => {
            document.querySelectorAll('.options-left, .options-right').forEach((panel) => {
                panel.scrollTop = 0;
            });
        });
    };

    const escapeHtml = (text) => {
        return String(text ?? '')
            .replaceAll('&', '&amp;')
            .replaceAll('<', '&lt;')
            .replaceAll('>', '&gt;')
            .replaceAll('"', '&quot;')
            .replaceAll("'", '&#39;');
    };

    const getTransformLabel = (transform) => {
        if (transform === 'flip_ud') return '上下翻转';
        if (transform === 'flip_lr') return '左右翻转';
        if (transform === 'rotate_180') return '180°旋转';
        return '原始方向';
    };

    const setTransform = (transform, silent = false) => {
        seatLayoutTransform = transform || 'none';
        document.querySelectorAll('.seat-layout-transform-btn').forEach((button) => {
            button.classList.toggle('active', button.dataset.layoutTransform === seatLayoutTransform);
        });
        if (!silent && seatLayoutFileId) {
            refreshPreview();
        }
    };

    const getOptions = (includeReplaceStudents = false) => {
        const options = {
            start_row: document.getElementById('seat-layout-start-row')?.value || '',
            end_row: document.getElementById('seat-layout-end-row')?.value || '',
            auto_detect_names: document.getElementById('seat-layout-auto-name')?.checked ? '1' : '0',
            manual_name_terms: document.getElementById('seat-layout-manual-names')?.value || '',
            manual_podium_terms: document.getElementById('seat-layout-manual-podium')?.value || '',
            manual_empty_terms: document.getElementById('seat-layout-manual-empty')?.value || '',
            manual_aisle_terms: document.getElementById('seat-layout-manual-aisle')?.value || '',
            layout_transform: seatLayoutTransform
        };
        if (includeReplaceStudents) {
            options.replace_students = document.getElementById('seat-layout-replace-students')?.checked ? '1' : '0';
        }
        return options;
    };

    const renderPreviewRows = (targetId, rows) => {
        const target = document.getElementById(targetId);
        if (!target) return;
        if (!rows || !rows.length) {
            target.innerHTML = '<div style="text-align:center; color: var(--text-secondary); padding: 14px;">暂无预览</div>';
            return;
        }
        let html = '<table class="preview-table seat-layout-preview-table"><tbody>';
        rows.forEach((row) => {
            html += `<tr><th>第${row.row_index}排</th>`;
            (row.cells || []).forEach((cell) => {
                html += `<td class="seat-layout-cell type-${cell.cell_type}">${escapeHtml(cell.label)}</td>`;
            });
            html += '</tr>';
        });
        html += '</tbody></table>';
        target.innerHTML = html;
    };

    const discardLayoutFile = () => {
        if (options.fetch || !seatLayoutFileId || !root.dataset.canDiscard || !navigator.sendBeacon) return;
        const formData = new FormData();
        formData.append('action', 'discard');
        formData.append('file_id', seatLayoutFileId);
        formData.append('csrfmiddlewaretoken', uploadForm.elements.namedItem('csrfmiddlewaretoken')?.value || '');
        navigator.sendBeacon(importUrl, formData);
    };
    window.addEventListener('pagehide', discardLayoutFile, { signal: lifecycle.signal });

    const applyPreviewData = (data) => {
        if (!data) return;
        lastPreview = structuredClone(data);
        setTransform(data.layout_transform || seatLayoutTransform, true);
        if (data.file_id) {
            if (data.file_id !== seatLayoutFileId) discardLayoutFile();
            seatLayoutFileId = data.file_id;
            const fileIdInput = document.getElementById('seat-layout-file-id');
            if (fileIdInput) fileIdInput.value = data.file_id;
        }

        const config = document.getElementById('seat-layout-config');
        if (config) config.style.display = 'block';

        const startInput = document.getElementById('seat-layout-start-row');
        const endInput = document.getElementById('seat-layout-end-row');
        if (startInput) {
            startInput.value = data.start_row || '';
            if (data.bounds) {
                startInput.min = data.bounds.min_row;
                startInput.max = data.bounds.max_row;
            }
        }
        if (endInput) {
            endInput.value = data.end_row || '';
            if (data.bounds) {
                endInput.min = data.bounds.min_row;
                endInput.max = data.bounds.max_row;
            }
        }

        renderPreviewRows('seat-layout-front-preview', data.front_preview || []);
        renderPreviewRows('seat-layout-back-preview', data.back_preview || []);

        const stats = data.stats || {};
        const meta = document.getElementById('seat-layout-preview-meta');
        if (meta) {
            meta.textContent = `方向：${getTransformLabel(seatLayoutTransform)}；识别网格 ${data.grid_rows || 0} x ${data.grid_cols || 0}；座位 ${stats.seat || 0}，走廊 ${stats.aisle || 0}，讲台 ${stats.podium || 0}，空位 ${stats.empty || 0}，姓名 ${stats.named || 0}`;
        }
    };

    const sendImport = (action, includeReplaceStudents = false) => {
        if (!importUrl) {
            return Promise.reject(new Error('未找到导入接口'));
        }
        if (!seatLayoutFileId) {
            return Promise.reject(new Error('请先上传并识别座位表文件'));
        }
        const formData = new FormData();
        formData.append('action', action);
        formData.append('file_id', seatLayoutFileId);
        const options = getOptions(includeReplaceStudents);
        Object.keys(options).forEach((key) => {
            formData.append(key, options[key]);
        });

        const csrf = uploadForm?.querySelector('input[name="csrfmiddlewaretoken"]')?.value || '';
        return fetch(importUrl, {
            method: 'POST',
            headers: {
                'X-Requested-With': 'XMLHttpRequest',
                'X-CSRFToken': csrf
            },
            body: formData
        }).then(async (response) => {
            const data = await response.json().catch(() => ({}));
            if (!response.ok || data.status === 'error') {
                throw new Error(data.message || '导入失败');
            }
            return data;
        });
    };

    const refreshPreview = () => {
        const originalText = previewBtn ? previewBtn.textContent : '';
        if (previewBtn) {
            previewBtn.textContent = '预览中...';
            previewBtn.disabled = true;
        }
        sendImport('preview')
            .then((data) => {
                if (data.file_id !== seatLayoutFileId) return;
                applyPreviewData(data);
                setHint('预览已更新。');
            })
            .catch((error) => {
                setHint('');
                notify(error?.message || '预览失败');
            })
            .finally(() => {
                if (previewBtn) {
                    previewBtn.textContent = originalText;
                    previewBtn.disabled = false;
                }
            });
    };

    resetColumnScrollTop();

    document.querySelectorAll('.seat-layout-transform-btn').forEach((button) => {
        button.addEventListener('click', () => {
            setTransform(button.dataset.layoutTransform || 'none');
        });
    });

    if (cancelBtn) {
        cancelBtn.addEventListener('click', () => {
            exitPage();
        });
    }

    const fileInput = document.getElementById('layout-import-file');
    const fileName = document.getElementById('layout-import-file-name');
    window.FuckSeatsDesktop?.bindExcelPicker?.(fileInput, {
        hint,
        signal: lifecycle.signal,
        onPreview: (data, filename) => {
            applyPreviewData(data);
            if (fileName) fileName.textContent = filename;
        },
    });

    if (fileInput && fileName) {
        fileInput.addEventListener('change', () => {
            fileName.textContent = fileInput.files?.[0]?.name || '未选择文件';
        });
    }

    if (uploadForm) {
        uploadForm.addEventListener('submit', async (event) => {
            event.preventDefault();
            discardLayoutFile();
            seatLayoutFileId = null;
            setTransform('none', true);
            setHint('正在上传并识别文件...');

            const originalText = uploadBtn ? uploadBtn.textContent : '';
            if (uploadBtn) {
                uploadBtn.textContent = '识别中...';
                uploadBtn.disabled = true;
            }

            const formData = new FormData(uploadForm);
            formData.append('action', 'upload');
            const csrf = uploadForm.querySelector('input[name="csrfmiddlewaretoken"]')?.value || '';

            try {
                const response = await fetch(uploadForm.action || importUrl, {
                    method: 'POST',
                    headers: {
                        'X-Requested-With': 'XMLHttpRequest',
                        'X-CSRFToken': csrf
                    },
                    body: formData
                });
                const data = await response.json().catch(() => ({}));
                if (!response.ok) {
                    throw new Error(data.message || '识别失败');
                }
                if (data.status !== 'ready') {
                    throw new Error(data.message || '识别失败');
                }
                applyPreviewData(data);
                setHint(data.message || '文件解析完成，请确认范围后导入。');
            } catch (error) {
                setHint('');
                notify(error?.message || '识别失败');
            } finally {
                if (uploadBtn) {
                    uploadBtn.textContent = originalText;
                    uploadBtn.disabled = false;
                }
            }
        });
    }

    if (previewBtn) {
        previewBtn.addEventListener('click', () => {
            refreshPreview();
        });
    }

    if (confirmBtn) {
        confirmBtn.addEventListener('click', async () => {
            const replaceStudents = document.getElementById('seat-layout-replace-students')?.checked;
            if (replaceStudents) {
                const confirmed = window.showConfirmModal
                    ? await window.showConfirmModal('已勾选“导入前清空现有学生”，导入后现有学生及其约束将被删除。确定继续吗？', { title: '清空并导入', okText: '继续导入', danger: true })
                    : window.confirm('已勾选“导入前清空现有学生”，导入后现有学生及其约束将被删除。确定继续吗？');
                if (!confirmed) return;
            }
            const originalText = confirmBtn.textContent;
            confirmBtn.textContent = '导入中...';
            confirmBtn.disabled = true;
            setHint('正在导入，请稍候...');

            sendImport('confirm', true)
                .then((data) => {
                    seatLayoutFileId = null;
                    setHint(`${data.message || '导入成功'}，正在返回...`);
                    setTimeout(() => exitPage(true), 220);
                })
                .catch((error) => {
                    setHint('');
                    notify(error?.message || '导入失败');
                })
                .finally(() => {
                    confirmBtn.textContent = originalText;
                    confirmBtn.disabled = false;
            });
        });
    }

    renderPreviewRows('seat-layout-front-preview', []);
    renderPreviewRows('seat-layout-back-preview', []);
    const getState = () => ({preview:lastPreview, settings:getOptions(true)});
    const restore = (saved) => {
        if (!saved?.preview) return;
        applyPreviewData(saved.preview);
        const ids = {start_row:'start-row',end_row:'end-row',auto_detect_names:'auto-name',manual_name_terms:'manual-names',manual_podium_terms:'manual-podium',manual_empty_terms:'manual-empty',manual_aisle_terms:'manual-aisle',replace_students:'replace-students'};
        Object.entries(ids).forEach(([key,suffix])=>{const input=document.getElementById(`seat-layout-${suffix}`);if(input?.type==='checkbox')input.checked=saved.settings[key]==='1';else if(input)input.value=saved.settings[key] || '';});
        setTransform(saved.settings.layout_transform,true);
    };
    return {getState,restore,destroy(){lifecycle.abort();}};
};
document.addEventListener('DOMContentLoaded', () => window.LayoutImportPage());
