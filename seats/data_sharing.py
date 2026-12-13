from __future__ import annotations

import json
import math
import os
import platform
import queue
import re
import ssl
import sys
import threading
import time
import urllib.request
import uuid
from typing import Any

from django.conf import settings
from django.db import DatabaseError
from django.utils import timezone

from .models import CloudSession, FrontendKVStore


OFFICIAL_DATA_SHARING_BASE_URL = 'https://fuckseatsapi.577622.xyz'
DATA_SHARING_USAGE_URL = f'{OFFICIAL_DATA_SHARING_BASE_URL}/api/improve/events'
DATA_SHARING_LOGS_URL = f'{OFFICIAL_DATA_SHARING_BASE_URL}/api/improve/logs'
DATA_SHARING_ENABLED_KEY = 'data_sharing_enabled'
DATA_SHARING_INSTALL_ID_KEY = 'data_sharing_install_id'
DATA_SHARING_LOG_RETENTION_DAYS_KEY = 'data_sharing_log_retention_days'
DATA_SHARING_PROMPT_SEEN_VERSION_KEY = 'data_sharing_prompt_seen_version'
DATA_SHARING_DEFAULT_LOG_RETENTION_DAYS = 30
DATA_SHARING_MAX_LOG_RETENTION_DAYS = 365

_QUEUE: queue.Queue[tuple[str, str, dict[str, Any]]] = queue.Queue(maxsize=1000)
_WORKER_LOCK = threading.Lock()
_WORKER_STARTED = False
# 桌面进程内所有页面、接口与日志共享一次会话，不使用登录凭据或持久化标识。
_SESSION_ID = uuid.uuid4().hex
_POLL_ACTIONS = frozenset({
    'realtime_status', 'classroom_state', 'network_status', 'desktop_update_state',
    'desktop_update_status', 'desktop_startup_update_result', 'cloud_sync_status',
    'ai_session_status', 'wendao_status', 'drop_status', 'agent_access_pending',
})
_TRANSPORT_ACTIONS = frozenset({'frontend_improve_events', 'frontend_improve_logs'})
_TRUE_VALUES = {'1', 'true', 'yes', 'on', 'enabled', 'enable', '是', '开启'}


def _kv_get(key: str, default: str = '') -> str:
    try:
        row = FrontendKVStore.objects.filter(key=key).first()
        if not row:
            return default
        return str(row.value or default)
    except Exception:
        return default


def _kv_set(key: str, value: Any) -> str:
    text = str(value if value is not None else '')
    FrontendKVStore.objects.update_or_create(key=key, defaults={'value': text})
    return text


def _bool_value(value: Any, default: bool = False) -> bool:
    if value in (None, ''):
        return default
    return str(value).strip().lower() in _TRUE_VALUES


def get_data_sharing_enabled() -> bool:
    return _bool_value(_kv_get(DATA_SHARING_ENABLED_KEY, '0'), False)


def set_data_sharing_enabled(enabled: Any) -> bool:
    global _SESSION_ID
    value = _bool_value(enabled, False)
    _kv_set(DATA_SHARING_ENABLED_KEY, '1' if value else '0')
    if not value:
        # 作废尚未发送的队列项。再次启用时不串联两次授权期间的活动。
        _SESSION_ID = uuid.uuid4().hex
    return value


def get_data_sharing_log_retention_days() -> int:
    try:
        days = int(_kv_get(DATA_SHARING_LOG_RETENTION_DAYS_KEY, str(DATA_SHARING_DEFAULT_LOG_RETENTION_DAYS)))
    except (TypeError, ValueError):
        days = DATA_SHARING_DEFAULT_LOG_RETENTION_DAYS
    return max(1, min(DATA_SHARING_MAX_LOG_RETENTION_DAYS, days))


def set_data_sharing_log_retention_days(days: Any) -> int:
    try:
        value = int(days)
    except (TypeError, ValueError):
        value = DATA_SHARING_DEFAULT_LOG_RETENTION_DAYS
    value = max(1, min(DATA_SHARING_MAX_LOG_RETENTION_DAYS, value))
    _kv_set(DATA_SHARING_LOG_RETENTION_DAYS_KEY, value)
    return value


def get_or_create_install_id() -> str:
    current = _kv_get(DATA_SHARING_INSTALL_ID_KEY, '').strip()
    if current:
        return current
    generated = uuid.uuid4().hex
    try:
        return _kv_set(DATA_SHARING_INSTALL_ID_KEY, generated)
    except Exception:
        return generated


def get_data_sharing_user_uid() -> str:
    try:
        session = CloudSession.objects.order_by('-updated_at').first()
        if not session or session.token_expires_at <= timezone.now():
            return ''
        return str(session.uid or '').strip()[:64]
    except Exception:
        return ''


def get_data_sharing_prompt_seen_version() -> str:
    return _kv_get(DATA_SHARING_PROMPT_SEEN_VERSION_KEY, '').strip()


def set_data_sharing_prompt_seen_version(version: str) -> str:
    return _kv_set(DATA_SHARING_PROMPT_SEEN_VERSION_KEY, str(version or '').strip())


def should_show_data_sharing_prompt() -> bool:
    seen = get_data_sharing_prompt_seen_version()
    current = _get_app_version()
    return seen != current


def get_data_sharing_config() -> dict[str, Any]:
    local_log_retention_days = get_data_sharing_log_retention_days()
    return {
        'enabled': get_data_sharing_enabled(),
        'official_base_url': OFFICIAL_DATA_SHARING_BASE_URL,
        'usage_url': DATA_SHARING_USAGE_URL,
        'logs_url': DATA_SHARING_LOGS_URL,
        'upload_only_official': True,
        'local_log_retention_days': local_log_retention_days,
        'log_retention_days': local_log_retention_days,
        'show_prompt': should_show_data_sharing_prompt(),
        'prompt_version': _get_app_version(),
    }


def _get_app_version() -> str:
    try:
        import desktop_runtime

        return str(desktop_runtime.get_current_version() or '0.0.0')
    except Exception:
        return str(os.getenv('FUCKSEATS_APP_VERSION') or '0.0.0')


def _client_payload() -> dict[str, Any]:
    payload = {
        'install_id': get_or_create_install_id(),
        'session_id': _SESSION_ID,
        'app_version': _get_app_version(),
        'platform': sys.platform,
        'source': 'local-django',
        'metadata': {
            'app_shell': str(getattr(settings, 'APP_SHELL', 'browser') or 'browser'),
            'python': f'{sys.version_info.major}.{sys.version_info.minor}',
            'system': platform.system().lower(),
            'local_log_retention_days': get_data_sharing_log_retention_days(),
        },
    }
    uid = get_data_sharing_user_uid()
    if uid:
        payload['uid'] = uid
    return payload


def _ssl_context():
    try:
        import certifi

        return ssl.create_default_context(cafile=certifi.where())
    except Exception:
        return ssl.create_default_context()


def _post_json(url: str, payload: dict[str, Any], timeout: int = 4) -> None:
    data = json.dumps(payload, ensure_ascii=False).encode('utf-8')
    request = urllib.request.Request(
        url,
        data=data,
        method='POST',
        headers={
            'Accept': 'application/json',
            'Content-Type': 'application/json',
            'User-Agent': f'FuckSeatsDataSharing/{_get_app_version()}',
        },
    )
    with urllib.request.urlopen(request, timeout=timeout, context=_ssl_context()) as response:
        response.read()


def _send_batch(batch) -> None:
    session_id = _SESSION_ID
    grouped = {'usage': [], 'log': []}
    for queued_session, kind, item in batch:
        if queued_session == session_id:
            grouped[kind].append(item)
    if not any(grouped.values()) or not get_data_sharing_enabled():
        return
    client = _client_payload()
    for kind, key, url in (
        ('usage', 'events', DATA_SHARING_USAGE_URL),
        ('log', 'logs', DATA_SHARING_LOGS_URL),
    ):
        if grouped[kind] and session_id == _SESSION_ID:
            try:
                _post_json(url, {'client': client, key: grouped[kind]})
            except (OSError, ValueError):
                continue


def _worker_loop() -> None:
    while True:
        batch = [_QUEUE.get()]
        deadline = time.monotonic() + 0.15
        while len(batch) < 50:
            try:
                batch.append(_QUEUE.get(timeout=max(0, deadline - time.monotonic())))
            except queue.Empty:
                break
        try:
            _send_batch(batch)
        except Exception:
            # 统计失败不得中断应用或结束后续批次的处理。
            pass


def _ensure_worker() -> None:
    global _WORKER_STARTED
    if _WORKER_STARTED:
        return
    with _WORKER_LOCK:
        if _WORKER_STARTED:
            return
        thread = threading.Thread(target=_worker_loop, name='fuckseats-data-sharing', daemon=True)
        thread.start()
        _WORKER_STARTED = True


def _enqueue(kind: str, item: dict[str, Any]) -> None:
    session_id = _SESSION_ID
    if not get_data_sharing_enabled():
        return
    _ensure_worker()
    try:
        _QUEUE.put_nowait((session_id, kind, item))
    except queue.Full:
        pass


def _event_timestamp(value):
    if value is None:
        return time.time()
    try:
        timestamp = float(value)
    except (TypeError, ValueError, OverflowError):
        return time.time()
    if timestamp > 9_999_999_999:
        timestamp /= 1000
    now = time.time()
    return timestamp if math.isfinite(timestamp) and 0 < timestamp <= now + 60 else now


def _bounded_int(value, default, lower, upper):
    try:
        return max(lower, min(upper, int(value)))
    except (TypeError, ValueError, OverflowError):
        return default


def share_usage_event(
    feature: str,
    action: str,
    *,
    success: bool = True,
    duration_ms: int = 0,
    count: int = 1,
    occurred_at: float | None = None,
    error_code: str = '',
    status_code: int | None = None,
    metadata: dict[str, Any] | None = None,
) -> None:
    metadata = dict(metadata or {})
    code = _bounded_int(status_code or metadata.get('status_code'), 0, 0, 999)
    bucket = str(metadata.get('status_bucket', '')).strip().lower()
    if 100 <= code <= 599:
        bucket = f'{code // 100}xx'
        metadata.update(status_code=code, status_bucket=bucket)
    else:
        code = 0
    success = _bool_value(success, True) and bucket not in {'4xx', '5xx'}
    if not success:
        if not re.fullmatch(r'[A-Za-z][A-Za-z0-9_.-]{0,63}', str(error_code or '')):
            error_code = f'http_{code or bucket}' if bucket in {'4xx', '5xx'} else 'application_error'
        metadata['error_category'] = {'4xx': 'client_error', '5xx': 'server_error'}.get(bucket, 'application_error')
    else:
        metadata.pop('error_category', None)
    _enqueue(
        'usage',
        {
            'feature': str(feature or 'unknown')[:80],
            'action': str(action or 'use')[:80],
            'success': success,
            'error_code': str(error_code) if not success else '',
            'duration_ms': _bounded_int(duration_ms, 0, 0, 86_400_000),
            'count': _bounded_int(count, 1, 1, 100_000),
            'occurred_at': _event_timestamp(occurred_at),
            'metadata': metadata,
        },
    )


def share_log(
    level: str,
    source: str,
    code: str,
    *,
    message: str = '',
    context: dict[str, Any] | None = None,
    occurred_at: float | None = None,
) -> None:
    _enqueue(
        'log',
        {
            'level': str(level or 'INFO').upper()[:16],
            'source': str(source or 'client')[:80],
            'code': str(code or '')[:80],
            'message': str(message or '')[:240],
            'occurred_at': _event_timestamp(occurred_at),
            'context': context or {},
        },
    )


def _feature_for_url_name(url_name: str) -> str:
    name = str(url_name or '')
    if not name:
        return ''
    if name == 'health':
        return ''
    if name.startswith('cloud_'):
        return 'cloud'
    if 'plugin' in name or 'extension' in name:
        return 'plugin'
    if 'ai_' in name or name.startswith('ai'):
        return 'ai'
    if 'arrange' in name or 'seat' in name or 'layout' in name:
        return 'seat_layout'
    if 'student' in name or 'tag' in name:
        return 'student'
    if 'group' in name:
        return 'group'
    if 'constraint' in name or 'suggestion' in name:
        return 'constraint'
    if 'import' in name:
        return 'import'
    if 'export' in name:
        return 'export'
    if 'update' in name:
        return 'update'
    if 'settings' in name:
        return 'settings'
    if 'classroom' in name or name in {'index', 'create_classroom'}:
        return 'classroom'
    return 'other'


def usage_exception_code(exception):
    # 仅按类型分类，不读取异常消息、堆栈、路径或请求正文。
    for error_type, code in (
        (PermissionError, 'permission_denied'), (TimeoutError, 'timeout'),
        (DatabaseError, 'database_error'), (ConnectionError, 'connection_error'),
        (OSError, 'io_error'), (json.JSONDecodeError, 'invalid_json'),
    ):
        if isinstance(exception, error_type):
            return code
    return ''


def _failure_code(request, action, status_code):
    explicit = getattr(request, '_usage_error_code', '')
    if explicit:
        return explicit
    if action in {'desktop_update_state', 'desktop_update_check', 'desktop_update_dismiss'} and status_code == 502:
        return 'update_check_failed'
    if action in {'exam_estimate', 'exam_generate'}:
        if status_code == 409:
            return 'exam_layout_changed'
        if status_code == 400:
            return 'exam_invalid_plan'
    return f'http_{status_code}'


class DataSharingUsageMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def process_exception(self, request, exception):
        request._usage_error_code = usage_exception_code(exception)

    def __call__(self, request):
        started_at = time.monotonic()
        response = self.get_response(request)
        try:
            url_name = getattr(getattr(request, 'resolver_match', None), 'url_name', '') or ''
            action = url_name.removesuffix('_slash')
            if action in _TRANSPORT_ACTIONS:
                return response
            method = str(getattr(request, 'method', '') or '').upper()
            status_code = int(getattr(response, 'status_code', 200) or 200)
            error_code = getattr(request, '_usage_error_code', '')
            success = status_code < 400 and not error_code
            # 仅抑制正常后台读取。轮询失败和同名写操作保留，正常轮询无需查询本地配置。
            if success and method in {'GET', 'HEAD'} and action in _POLL_ACTIONS:
                return response
            feature = _feature_for_url_name(url_name)
            if feature:
                duration_ms = int((time.monotonic() - started_at) * 1000)
                metadata = {'method': method, 'status_bucket': f'{status_code // 100}xx'}
                if action in _POLL_ACTIONS and method in {'GET', 'HEAD'}:
                    metadata['poll'] = True
                share_usage_event(
                    feature,
                    url_name,
                    success=success,
                    status_code=status_code,
                    error_code='' if success else _failure_code(request, action, status_code),
                    duration_ms=duration_ms,
                    metadata=metadata,
                )
        except Exception:
            pass
        return response
