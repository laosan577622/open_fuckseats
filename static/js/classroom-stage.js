function toggleFullScreen() {
    const doc = document;
    const root = document.documentElement;
    const isFullscreen = doc.fullscreenElement || doc.webkitFullscreenElement || doc.mozFullScreenElement || doc.msFullscreenElement;
    if (!isFullscreen) {
        const enter = root.requestFullscreen || root.webkitRequestFullscreen || root.mozRequestFullScreen || root.msRequestFullscreen;
        if (enter) {
            enter.call(root).catch(() => { });
        }
        return;
    }
    const exit = doc.exitFullscreen || doc.webkitExitFullscreen || doc.mozCancelFullScreen || doc.msExitFullscreen;
    if (exit) {
        exit.call(doc).catch(() => { });
    }
}

document.addEventListener('DOMContentLoaded', () => {
    const root = document.querySelector('.classroom-layout');
    if (!root) return;
    const seatStage = root.querySelector('.seat-stage');
    const seatGrid = root.querySelector('.seat-grid');
    const seatSidePanel = root.querySelector('.side-panel');

    // 参考图的座位格保持固定视觉比例；当真实班级列数更多时，按可用舞台宽度
    // 等比收紧格子，避免最后一列被右侧详情栏裁掉，同时不改变布局数据。
    const syncDesktopSeatDensity = () => {
        if (!seatStage || !seatGrid) return;
        const platform = document.body.dataset.appPlatform || '';
        const isDesktop = window.matchMedia && window.matchMedia('(min-width: 1101px)').matches;
        const isMacDesktop = platform === 'macos'
            && document.body.dataset.appShell === 'webview'
            && window.innerWidth >= 761;
        if (!isDesktop && !isMacDesktop) {
            root.style.removeProperty('--seat-density-scale');
            root.removeAttribute('data-dense-layout');
            return;
        }

        root.style.setProperty('--seat-density-scale', '1');
        const stageRect = seatStage.getBoundingClientRect();
        const panelRect = seatSidePanel?.getBoundingClientRect();
        const visibleStageWidth = platform === 'windows' && panelRect && panelRect.left > stageRect.left
            ? panelRect.left - stageRect.left
            : seatStage.clientWidth;
        const availableWidth = Math.max(0, visibleStageWidth - 56);
        const contentWidth = seatGrid.scrollWidth;
        // Windows/网页端在窄窗口中保留稍大的格子，优先让文字与座位保持
        // 可读比例；超出舞台的部分交给座位区自身横向滚动，不再把格子压成小方块。
        const minimumScale = (platform === 'windows' || platform === 'macos') ? 0.68 : 0.56;
        const scale = contentWidth > availableWidth
            ? Math.max(minimumScale, Math.min(1, availableWidth / contentWidth))
            : 1;
        root.style.setProperty('--seat-density-scale', scale.toFixed(3));
        root.dataset.denseLayout = scale < 0.999 ? '1' : '0';
    };

    syncDesktopSeatDensity();
    window.addEventListener('resize', syncDesktopSeatDensity, { passive: true });
});

let currentScale = 1.0;
const gridContainer = document.getElementById('seat-grid-container');
const zoomLevelDisplay = document.getElementById('zoom-level');

function updateZoom() {
    if (!gridContainer) return;
    gridContainer.style.zoom = currentScale;

    if (zoomLevelDisplay) {
        zoomLevelDisplay.textContent = `${Math.round(currentScale * 100)}%`;
    }
}

function zoomIn() {
    currentScale = Math.min(currentScale + 0.1, 2.0);
    updateZoom();
}

function zoomOut() {
    currentScale = Math.max(currentScale - 0.1, 0.5);
    updateZoom();
}

const stage = document.querySelector('.seat-stage');
if (stage) {
    stage.addEventListener('wheel', function (e) {
        if (e.ctrlKey || e.metaKey) {
            e.preventDefault();
            if (e.deltaY < 0) zoomIn();
            else zoomOut();
        }
    });
}

(function () {

    var snapshotList = document.querySelector('.snapshot-list');
    if (snapshotList) snapshotList.addEventListener('click', function (e) {
        var syncLoadForm = e.target.closest('form[data-sync-snapshot-load]');
        if (syncLoadForm) {
            e.preventDefault();
            window.showConfirmModal('恢复会覆盖当前名单、布局、约束和历史记录；当前版本会先保存为本地快照。确定继续？', { title: '恢复同步前快照' })
                .then(function (confirmed) { if (confirmed) HTMLFormElement.prototype.submit.call(syncLoadForm); });
            return;
        }
        var loadLink = e.target.closest('[data-snapshot-load]');
        if (loadLink) {
            e.preventDefault();
            window.showConfirmModal('加载快照会用该快照覆盖当前全部排座，确定继续？', { title: '加载快照' })
                .then(function (confirmed) { if (confirmed) window.location.href = loadLink.href; });
            return;
        }
        var deleteForm = e.target.closest('form[data-snapshot-delete]');
        if (deleteForm) {
            e.preventDefault();
            window.showConfirmModal('删除后无法恢复，确定删除该快照？', { title: '删除快照' })
                .then(function (confirmed) {
                    if (!confirmed) return;
                    // programmatic submit() 不触发 submit 事件，改为派发让 ajaxifyForm 接管。
                    deleteForm.dispatchEvent(new Event('submit', { cancelable: true, bubbles: true }));
                });
        }
    });
})();
