window.DataSharing = (function () {
    'use strict';

    var _config = null;
    var _enabled = false;
    var _eventQueue = [];
    var _logQueue = [];
    var _flushTimer = null;
    var _initialized = false;
    var _flushInterval = 30000;
    var _maxQueueSize = 200;
    var _navigationHooked = false;

    function isEnabled() {
        return _enabled && _config && _config.enabled;
    }

    function applyConfig(config) {
        var wasEnabled = isEnabled();
        _config = config;
        _enabled = !!config.enabled;
        if (!_enabled) {
            _eventQueue.length = 0;
            _logQueue.length = 0;
            if (_flushTimer !== null) clearInterval(_flushTimer);
            _flushTimer = null;
        } else if (!wasEnabled) {
            _flushTimer = setInterval(flush, _flushInterval);
            if (!_navigationHooked) {
                hookNavigation();
                _navigationHooked = true;
            }
            trackPageView();
        }
        return config;
    }

    function fetchConfig() {
        return fetch('/cloud/config')
            .then(function (r) { return r.json(); })
            .then(function (data) {
                return applyConfig(data.data_sharing || {});
            })
            .catch(function () {
                applyConfig({});
                return null;
            });
    }

    function init() {
        if (_initialized) return;
        _initialized = true;
        fetchConfig();
        window.addEventListener('beforeunload', flush);
        document.addEventListener('visibilitychange', function () {
            if (document.visibilityState === 'hidden') flush();
        });
    }

    function trackEvent(feature, action, opts) {
        if (!isEnabled()) return;
        opts = opts || {};
        var metadata = sanitizeMetadata(opts.metadata);
        var status = Number(opts.status_code || (opts.metadata && opts.metadata.status_code));
        var hasStatus = Number.isInteger(status) && status >= 100 && status < 600;
        var bucket = String(opts.status_bucket || (opts.metadata && opts.metadata.status_bucket) || '').trim();
        var failed = hasStatus ? status >= 400 : /^[45]xx$/i.test(bucket);
        if (!hasStatus && /^[1-5]xx$/i.test(bucket)) metadata.status_bucket = bucket.toLowerCase();
        _eventQueue.push({
            feature: String(feature || 'unknown').slice(0, 80),
            action: String(action || 'use').slice(0, 80),
            success: !/^(false|0|no|off)$/i.test(String(opts.success).trim()) && !failed,
            status_code: hasStatus ? status : undefined,
            error_code: /^[a-z][a-z0-9_.-]{0,63}$/i.test(opts.error_code || '') ? opts.error_code : undefined,
            duration_ms: Math.max(0, parseInt(opts.duration_ms) || 0),
            count: Math.max(1, parseInt(opts.count) || 1),
            occurred_at: Date.now() / 1000,
            metadata: metadata
        });
        if (_eventQueue.length >= _maxQueueSize) flush();
    }

    function trackLog(level, source, code, opts) {
        if (!isEnabled()) return;
        opts = opts || {};
        _logQueue.push({
            level: String(level || 'INFO').toUpperCase().slice(0, 16),
            source: String(source || 'frontend').slice(0, 80),
            code: String(code || '').slice(0, 80),
            message: sanitizeMessage(opts.message || ''),
            occurred_at: Date.now() / 1000,
            context: sanitizeMetadata(opts.context)
        });
        if (_logQueue.length >= _maxQueueSize) flush();
    }

    function sanitizeMessage(msg) {
        msg = String(msg || '').slice(0, 240);
        msg = msg.replace(/[\w.+-]+@[\w.-]+\.[A-Za-z]{2,}/g, '[email]');
        msg = msg.replace(/\b\d{7,}\b/g, '[number]');
        msg = msg.replace(/(token|secret|password|passwd|pwd|api[_-]?key|authorization|cookie|session)\s*[:=]\s*[^\s,;]+/gi, '$1=[filtered]');
        return msg;
    }

    var SENSITIVE_KEYS = /^(name|student|email|phone|mobile|tel|token|secret|password|passwd|pwd|api[_-]?key|authorization|cookie|session|uid|user|avatar|address|classroom|content|message|prompt|response|snapshot|data|file|path)$/i;

    function sanitizeMetadata(meta) {
        if (!meta || typeof meta !== 'object') return {};
        var result = {};
        var count = 0;
        for (var key in meta) {
            if (!Object.prototype.hasOwnProperty.call(meta, key)) continue;
            if (SENSITIVE_KEYS.test(key)) continue;
            if (count >= 24) break;
            var val = meta[key];
            if (typeof val === 'string') {
                result[key] = sanitizeMessage(val).slice(0, 160);
            } else if (typeof val === 'number' || typeof val === 'boolean' || val === null) {
                result[key] = val;
            }
            count++;
        }
        return result;
    }

    function featureFromPath(path) {
        path = String(path || window.location.pathname);
        if (path === '/' || path === '') return 'classroom';
        if (/\/cloud\//.test(path)) return 'cloud';
        if (/\/plugins\/|\/extensions\//.test(path)) return 'plugin';
        if (/\/ai\//.test(path)) return 'ai';
        if (/\/layout\/|\/arrange|\/seat/.test(path)) return 'seat_layout';
        if (/\/student|\/tag/.test(path)) return 'student';
        if (/\/group\//.test(path)) return 'group';
        if (/\/constraint\//.test(path)) return 'constraint';
        if (/\/import/.test(path)) return 'import';
        if (/\/export/.test(path)) return 'export';
        if (/\/settings/.test(path)) return 'settings';
        if (/\/classroom\//.test(path)) return 'classroom';
        return 'other';
    }

    function trackPageView() {
        trackEvent(featureFromPath(), 'page_view', {
            metadata: { referrer_feature: document.referrer ? featureFromPath(new URL(document.referrer, window.location.origin).pathname) : '' }
        });
    }

    function hookNavigation() {
        var originalPushState = history.pushState;
        var originalReplaceState = history.replaceState;
        history.pushState = function () {
            originalPushState.apply(this, arguments);
            trackPageView();
        };
        history.replaceState = function () {
            originalReplaceState.apply(this, arguments);
        };
        window.addEventListener('popstate', trackPageView);
    }

    function flush() {
        if (!isEnabled()) return;
        var events = _eventQueue.splice(0, _maxQueueSize);
        var logs = _logQueue.splice(0, _maxQueueSize);

        // 安装标识和会话由本地桌面进程统一提供，页面切换和禁用 Web 存储不影响上报。
        if (events.length > 0) {
            sendBeacon('/api/improve/events', { events: events });
        }
        if (logs.length > 0) {
            sendBeacon('/api/improve/logs', { logs: logs });
        }
    }

    function sendBeacon(url, payload) {
        var body = JSON.stringify(payload);
        if (navigator.sendBeacon) {
            var blob = new Blob([body], { type: 'application/json' });
            var sent = navigator.sendBeacon(url, blob);
            if (sent) return;
        }
        fetch(url, {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: body,
            keepalive: true
        }).catch(function () {});
    }

    function trackFetchTiming(url, method, startTime, success, statusCode) {
        if (!isEnabled()) return;
        var duration = Date.now() - startTime;
        var path = url;
        try {
            var u = new URL(url, window.location.origin);
            path = u.pathname;
        } catch (e) {}
        trackEvent(featureFromPath(path), 'api_call', {
            success: success,
            status_code: statusCode,
            duration_ms: duration,
            metadata: { method: method || 'GET' }
        });
    }

    function trackError(source, code, message, context) {
        trackLog('ERROR', source, code, { message: message, context: context });
    }

    function hookGlobalErrors() {
        window.addEventListener('error', function (e) {
            if (!isEnabled()) return;
            trackLog('ERROR', 'window', 'uncaught_error', {
                message: (e.message || '').slice(0, 200),
                context: { filename: (e.filename || '').split('/').pop(), lineno: e.lineno }
            });
        });
        window.addEventListener('unhandledrejection', function (e) {
            if (!isEnabled()) return;
            var reason = e.reason || {};
            trackLog('ERROR', 'promise', 'unhandled_rejection', {
                message: String(reason.message || reason || '').slice(0, 200)
            });
        });
    }

    function setEnabled(enabled) {
        return fetch('/cloud/config', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ data_sharing_enabled: !!enabled })
        })
            .then(function (r) { return r.json(); })
            .then(function (data) {
                return applyConfig(data.data_sharing || {});
            });
    }

    function setLogRetentionDays(days) {
        return fetch('/cloud/config', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ data_sharing_local_log_retention_days: days })
        })
            .then(function (r) { return r.json(); })
            .then(function (data) {
                return applyConfig(data.data_sharing || {});
            });
    }

    var setLocalLogRetentionDays = setLogRetentionDays;

    function getConfig() {
        return _config;
    }

    if (document.readyState === 'loading') {
        document.addEventListener('DOMContentLoaded', function () {
            init();
            hookGlobalErrors();
        });
    } else {
        init();
        hookGlobalErrors();
    }

    return {
        trackEvent: trackEvent,
        trackLog: trackLog,
        trackError: trackError,
        trackFetchTiming: trackFetchTiming,
        flush: flush,
        setEnabled: setEnabled,
        setLogRetentionDays: setLogRetentionDays,
        setLocalLogRetentionDays: setLocalLogRetentionDays,
        getConfig: getConfig,
        refreshConfig: fetchConfig,
        isEnabled: isEnabled,
        featureFromPath: featureFromPath
    };
})();
