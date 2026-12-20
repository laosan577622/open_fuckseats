import ctypes
import json
import os
import re
import shutil
import socket
import ssl
import subprocess
import sys
import tempfile
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from concurrent.futures import Future
from pathlib import Path

from app_paths import is_frozen
from secure_env import env


APP_NAME = "不想排座位"
MACOS_PACKAGE_IDENTIFIER = "xyz.577622.fuckseats.pkg"
MAX_LOCAL_UPDATE_PACKAGE_BYTES = 2 * 1024 * 1024 * 1024
DEFAULT_UPDATE_MANIFEST_URL = "https://apps.577622.xyz/api/user_a6d12cebda652894/7h4sjhx0azr/api.json"
MACOS_UPDATE_MANIFEST_URL = "https://apps.577622.xyz/api/user_a6d12cebda652894/pgth9eyr8uf6/api.json"
DEFAULT_UPDATE_DETAILS_URL = "https://apps.577622.xyz/api/user_a6d12cebda652894/7h4sjhx0azr/update.txt"
MACOS_UPDATE_DETAILS_URL = "https://apps.577622.xyz/api/user_a6d12cebda652894/pgth9eyr8uf6/update.txt"
MAX_UPDATE_JSON_BYTES = 1024 * 1024
MAX_UPDATE_DETAILS_BYTES = 256 * 1024
LOCAL_RELEASE_MANIFEST_RELATIVE_PATHS = (
    ("runtime", "release.json"),
    ("website", "public", "api.json"),
)
DEFAULT_WINDOWS_INSTALLER_ARGS = (
    "/SP- /NORESTART"
)
DOWNLOAD_CHUNK_SIZE = 1024 * 128
VERSION_RE = re.compile(
    r"v?(\d+(?:\.\d+)*)(?:-([0-9A-Za-z-]+(?:\.[0-9A-Za-z-]+)*))?"
    r"(?:\+[0-9A-Za-z-]+(?:\.[0-9A-Za-z-]+)*)?"
)
STABLE_VERSION_RE = re.compile(r"(?:0|[1-9]\d*)\.(?:0|[1-9]\d*)\.(?:0|[1-9]\d*)(?:-sp[1-9]\d*)?")
BLOCKED_INSTALLER_FLAG_RE = re.compile(
    r"(?i)(?:^|\s)/(?:verysilent|silent|suppressmsgboxes|closeapplications|forcecloseapplications)(?=\s|$)"
)
UPDATE_STATE_LOCK = threading.Lock()
UPDATE_THREAD_LOCK = threading.RLock()
UPDATE_THREAD = None
UPDATE_CHECK_LOCK = threading.Lock()
# 失败的检查在下次读取状态时自动重试的最短间隔。
UPDATE_CHECK_RETRY_SECONDS = 60
# 超过该时长仍未结束的检查视为失联：不再等待它，但也不会终止它。
UPDATE_CHECK_STALE_SECONDS = 120
UPDATE_CHECK = {
    "sequence": 0,
    "future": None,
    "started_at": 0.0,
    "finished_at": 0.0,
    "result": None,
    "error": "",
    "dismissed_version": "",
}
PREPARED_INSTALLER_PATH = ""
UPDATE_STATE = {
    "state": "idle",
    "message": "",
    "current_version": "0.0.0",
    "target_version": "",
    "latest_version": "",
    "download_url": "",
    "notes": "",
    "published_at": "",
    "mode": "remote_download",
    "package_path": "",
    "signature": "",
    "progress": {
        "received_bytes": 0,
        "total_bytes": 0,
        "percent": None,
    },
    "last_error": "",
}


def is_windows():
    return sys.platform.startswith("win")


def is_macos():
    return sys.platform == "darwin"


def get_platform_name():
    override = env("FUCKSEATS_APP_PLATFORM").strip().lower()
    if override in {"windows", "macos", "linux"}:
        return override
    if sys.platform.startswith("win"):
        return "windows"
    if sys.platform == "darwin":
        return "macos"
    return "linux"


def is_update_api_supported():
    if not (is_windows() or is_macos()):
        return False
    return is_frozen() or (os.getenv("FUCKSEATS_APP_SHELL") or "").strip().lower() == "webview"


def _unique_paths(paths):
    unique = []
    seen = set()
    for item in paths:
        if not item:
            continue
        path = Path(item).resolve()
        key = str(path).lower()
        if key in seen:
            continue
        seen.add(key)
        unique.append(path)
    return unique


def iter_runtime_roots():
    candidates = []

    env_root = env("FUCKSEATS_RUNTIME_ROOT").strip()
    if env_root:
        candidates.append(env_root)

    meipass = getattr(sys, "_MEIPASS", "")
    if meipass:
        candidates.append(meipass)

    if getattr(sys, "frozen", False):
        candidates.append(Path(sys.executable).resolve().parent)

    candidates.append(Path(__file__).resolve().parent)
    if not is_frozen():
        candidates.append(Path.cwd())

    return _unique_paths(candidates)


def resolve_release_manifest_path(path=None):
    if path:
        return Path(path).resolve()

    for root in iter_runtime_roots():
        for relative_path in LOCAL_RELEASE_MANIFEST_RELATIVE_PATHS:
            candidate = root.joinpath(*relative_path)
            if candidate.exists():
                return candidate

    return iter_runtime_roots()[0].joinpath(*LOCAL_RELEASE_MANIFEST_RELATIVE_PATHS[0])


def load_release_manifest(path=None):
    manifest_path = resolve_release_manifest_path(path)
    try:
        return json.loads(manifest_path.read_text(encoding="utf-8"))
    except Exception:
        return {}


def get_current_version():
    env_version = env("FUCKSEATS_APP_VERSION").strip()
    if env_version:
        return env_version

    manifest = load_release_manifest()
    return str(manifest.get("version") or "0.0.0").strip() or "0.0.0"


def _parse_version_parts(value):
    matched = VERSION_RE.fullmatch(str(value or "").strip())
    if not matched:
        raise ValueError("版本号格式无效")
    parts, prerelease = [int(item) for item in matched[1].split(".")], matched[2]
    service_pack = re.fullmatch(r'sp([1-9]\d*)', prerelease or '')
    if service_pack:
        parts.append(int(service_pack[1]))
        prerelease = None
    return parts, prerelease


def compare_versions(left, right):
    left_parts, left_pre = _parse_version_parts(left)
    right_parts, right_pre = _parse_version_parts(right)
    length = max(len(left_parts), len(right_parts))
    left_parts.extend([0] * (length - len(left_parts)))
    right_parts.extend([0] * (length - len(right_parts)))

    if left_parts < right_parts:
        return -1
    if left_parts > right_parts:
        return 1
    if left_pre == right_pre:
        return 0
    if left_pre is None:
        return 1
    if right_pre is None:
        return -1
    left_ids, right_ids = left_pre.split("."), right_pre.split(".")
    for left_id, right_id in zip(left_ids, right_ids):
        if left_id == right_id:
            continue
        if left_id.isdigit() and right_id.isdigit():
            return (int(left_id) > int(right_id)) - (int(left_id) < int(right_id))
        if left_id.isdigit() != right_id.isdigit():
            return -1 if left_id.isdigit() else 1
        return 1 if left_id > right_id else -1
    return (len(left_ids) > len(right_ids)) - (len(left_ids) < len(right_ids))


def is_newer_version(candidate, current):
    return compare_versions(candidate, current) > 0


def get_update_manifest_url():
    configured = env("FUCKSEATS_UPDATE_MANIFEST_URL").strip()
    return configured or (MACOS_UPDATE_MANIFEST_URL if is_macos() else DEFAULT_UPDATE_MANIFEST_URL)


def get_update_details_url():
    return MACOS_UPDATE_DETAILS_URL if is_macos() else DEFAULT_UPDATE_DETAILS_URL


def build_cache_safe_version(version):
    value = re.sub(r"[^0-9A-Za-z._-]+", "-", str(version or "").strip()).strip(".-")
    return value or "latest"


def add_cache_busting_query(url):
    parsed = urllib.parse.urlsplit(str(url or "").strip())
    query_items = urllib.parse.parse_qsl(parsed.query, keep_blank_values=True)
    query_items.append(("_ts", str(int(time.time()))))
    return urllib.parse.urlunsplit(
        (
            parsed.scheme,
            parsed.netloc,
            parsed.path,
            urllib.parse.urlencode(query_items),
            parsed.fragment,
        )
    )


def _require_https_url(url):
    parsed = urllib.parse.urlsplit(str(url or "").strip())
    if parsed.scheme != "https" or not parsed.hostname or parsed.username or parsed.password:
        raise RuntimeError("更新地址必须使用 HTTPS，且不能包含登录凭据。")


class _UpdateRedirectHandler(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, request, fp, code, message, headers, new_url):
        _require_https_url(new_url)
        return super().redirect_request(request, fp, code, message, headers, new_url)


def _create_update_ssl_context():
    try:
        context = ssl.create_default_context()
    except (OSError, ssl.SSLError):
        context = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    try:
        import certifi

        context.load_verify_locations(cafile=certifi.where())
    except (ImportError, OSError, ssl.SSLError) as exc:
        if not context.get_ca_certs():
            raise RuntimeError(f"无法加载更新服务的可信根证书：{exc}") from exc
    context.set_alpn_protocols(["http/1.1"])
    return context


def _open_update_url(request, timeout):
    _require_https_url(request.full_url)
    return urllib.request.build_opener(
        _UpdateRedirectHandler(),
        urllib.request.HTTPSHandler(context=_create_update_ssl_context()),
    ).open(request, timeout=timeout)


def _update_request_error(error, url, timeout):
    hostname = urllib.parse.urlsplit(url).hostname or "未知地址"
    reason = getattr(error, "reason", error)
    if isinstance(error, urllib.error.HTTPError):
        description = f"返回 HTTP {error.code}：{reason}"
    elif isinstance(reason, ssl.SSLCertVerificationError):
        detail = getattr(reason, "verify_message", "") or str(reason)
        description = f"HTTPS 证书验证失败：{detail}。请检查系统时间及网络代理证书。"
    elif isinstance(reason, ssl.SSLError):
        description = f"TLS 连接失败：{reason}"
    elif isinstance(reason, TimeoutError):
        description = f"连接超时（{timeout} 秒）：{reason}"
    elif isinstance(reason, socket.gaierror):
        description = f"域名解析失败：{reason}"
    else:
        description = f"无法连接：{reason}"
    return RuntimeError(f"更新服务（{hostname}）{description}")


def fetch_json(url, timeout=8):
    request = urllib.request.Request(
        add_cache_busting_query(url),
        headers={
            "User-Agent": f"FuckSeatsDesktop/{get_current_version()}",
            "Accept": "application/json",
            "Cache-Control": "no-cache",
            "Pragma": "no-cache",
        },
    )
    try:
        with _open_update_url(request, timeout=timeout) as response:
            content = response.read(MAX_UPDATE_JSON_BYTES + 1)
    except (urllib.error.URLError, OSError) as exc:
        raise _update_request_error(exc, url, timeout) from exc
    if len(content) > MAX_UPDATE_JSON_BYTES:
        raise RuntimeError("远程更新清单过大。")
    try:
        payload = content.decode("utf-8-sig")
        return json.loads(payload)
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        hostname = urllib.parse.urlsplit(url).hostname or "未知地址"
        if content.lstrip().startswith(b"<"):
            raise RuntimeError(f"更新服务（{hostname}）返回了 HTML 页面，可能被访问规则拦截或服务异常。") from exc
        raise RuntimeError(f"更新服务（{hostname}）返回的 JSON 格式无效：{exc}") from exc


def fetch_update_details(timeout=8):
    url = get_update_details_url()
    request = urllib.request.Request(add_cache_busting_query(url), headers={
        'User-Agent': f'FuckSeatsDesktop/{get_current_version()}',
        'Accept': '*/*', 'Cache-Control': 'no-cache',
    })
    try:
        with _open_update_url(request, timeout=timeout) as response:
            content = response.read(MAX_UPDATE_DETAILS_BYTES + 1)
            content_type = response.headers.get('Content-Type', '').lower()
    except (urllib.error.URLError, OSError) as exc:
        raise _update_request_error(exc, url, timeout) from exc
    if len(content) > MAX_UPDATE_DETAILS_BYTES:
        raise RuntimeError('更新说明超过 256 KB，请稍后重试。')
    if 'text/html' in content_type or content.lstrip().lower().startswith((b'<!doctype', b'<html')):
        raise RuntimeError('更新服务返回了网页，暂时无法读取更新说明。')
    try:
        if content.startswith((b'\xff\xfe', b'\xfe\xff')):
            text = content.decode('utf-16').strip()
        else:
            try:
                text = content.decode('utf-8-sig').strip()
            except UnicodeDecodeError:
                # Some published Windows TXT files are GBK despite an UTF-8 header.
                text = content.decode('gb18030').strip()
        return re.sub(r'\Aversion=[^\r\n]+\r?\nurl=https://[^\r\n]+\r?\n(?:\r?\n)?', '', text).strip()
    except UnicodeDecodeError as exc:
        raise RuntimeError('更新说明的文字编码无效。') from exc


def _build_progress_payload(received_bytes=0, total_bytes=0):
    received_bytes = max(0, int(received_bytes or 0))
    total_bytes = max(0, int(total_bytes or 0))
    percent = None
    if total_bytes > 0:
        percent = int((received_bytes / total_bytes) * 100)
    return {
        "received_bytes": received_bytes,
        "total_bytes": total_bytes,
        "percent": percent,
    }


def _update_state(**kwargs):
    with UPDATE_STATE_LOCK:
        if "progress" in kwargs and kwargs["progress"] is not None:
            progress = kwargs.pop("progress")
            UPDATE_STATE["progress"] = _build_progress_payload(
                progress.get("received_bytes", 0),
                progress.get("total_bytes", 0),
            )
        for key, value in kwargs.items():
            UPDATE_STATE[key] = value
        UPDATE_STATE["current_version"] = get_current_version()


def get_update_status():
    with UPDATE_STATE_LOCK:
        payload = dict(UPDATE_STATE)
        payload["progress"] = dict(UPDATE_STATE.get("progress") or {})
    payload["current_version"] = get_current_version()
    payload["platform"] = get_platform_name()
    payload["supported"] = is_update_api_supported()
    payload["network_used"] = payload["mode"] == "remote_download"
    return payload


def _set_prepared_installer_path(path=""):
    global PREPARED_INSTALLER_PATH
    with UPDATE_STATE_LOCK:
        PREPARED_INSTALLER_PATH = str(Path(path).absolute()) if path else ""


def _get_prepared_installer_path():
    with UPDATE_STATE_LOCK:
        return PREPARED_INSTALLER_PATH


def reset_update_state():
    _set_prepared_installer_path("")
    _update_state(
        state="idle",
        message="",
        target_version="",
        latest_version="",
        download_url="",
        notes="",
        published_at="",
        mode="remote_download",
        package_path="",
        signature="",
        progress=_build_progress_payload(),
        last_error="",
    )


def download_file(url, destination, timeout=60, progress_callback=None):
    _require_https_url(url)
    # 原子替换旧包，不跟随目标文件上的符号链接。
    destination = Path(destination).absolute()
    destination.parent.mkdir(parents=True, exist_ok=True)
    temp_path = None

    request = urllib.request.Request(
        str(url).strip(),
        headers={
            "User-Agent": f"FuckSeatsDesktop/{get_current_version()}",
            "Cache-Control": "no-cache",
        },
    )
    try:
        with tempfile.NamedTemporaryFile(
            mode="wb", dir=destination.parent, prefix=destination.name + ".", suffix=".part", delete=False
        ) as output:
            temp_path = Path(output.name)
            with _open_update_url(request, timeout=timeout) as response:
                if response.status != 200:
                    raise RuntimeError("更新服务器未返回完整安装包。")
                total_bytes = int(response.headers.get("Content-Length") or 0)
                if total_bytes < 0 or total_bytes > MAX_LOCAL_UPDATE_PACKAGE_BYTES:
                    raise RuntimeError("更新安装包大小无效。")
                received_bytes = 0
                if callable(progress_callback):
                    progress_callback(0, total_bytes)
                while True:
                    chunk = response.read(DOWNLOAD_CHUNK_SIZE)
                    if not chunk:
                        break
                    received_bytes += len(chunk)
                    if received_bytes > MAX_LOCAL_UPDATE_PACKAGE_BYTES:
                        raise RuntimeError("更新安装包超出大小限制。")
                    output.write(chunk)
                    if callable(progress_callback):
                        progress_callback(received_bytes, total_bytes)
        if received_bytes <= 0 or (total_bytes and received_bytes != total_bytes):
            raise RuntimeError("更新安装包下载不完整，请重试。")
        temp_path.replace(destination)
        return destination
    finally:
        if temp_path is not None:
            temp_path.unlink(missing_ok=True)


def get_windows_update_cache_dir():
    from app_paths import temp_directory

    return temp_directory() / "updates"


def prepare_windows_update_installer(download_url, version, progress_callback=None):
    safe_version = build_cache_safe_version(version)
    cache_dir = get_windows_update_cache_dir() / safe_version
    installer_path = cache_dir / f"FuckSeatsSetup-{safe_version}.exe"
    download_file(download_url, installer_path, progress_callback=progress_callback)
    try:
        with installer_path.open("rb") as source:
            if source.read(2) != b"MZ":
                raise RuntimeError("下载内容不是 Windows 安装程序。")
        return installer_path
    except Exception:
        installer_path.unlink(missing_ok=True)
        raise


def shell_execute_windows(verb, executable, parameters="", working_directory=None):
    if not is_windows():
        raise RuntimeError("仅支持在 Windows 环境调用 ShellExecuteW。")

    show_normal = 1
    workdir = str(working_directory or "")
    result = ctypes.windll.shell32.ShellExecuteW(
        None,
        str(verb or ""),
        str(executable),
        str(parameters or ""),
        workdir,
        show_normal,
    )
    code = int(result)
    if code <= 32:
        raise OSError(f"ShellExecuteW 执行失败，错误码：{code}")
    return code


def launch_installer_as_admin(installer_path, installer_args=None):
    installer_args = (
        (installer_args or "").strip()
        or env("FUCKSEATS_INSTALLER_ARGS").strip()
        or DEFAULT_WINDOWS_INSTALLER_ARGS
    )
    installer_args = BLOCKED_INSTALLER_FLAG_RE.sub(" ", installer_args)
    installer_args = " ".join(installer_args.split())
    shell_execute_windows(
        "runas",
        Path(installer_path).resolve(),
        installer_args,
        Path(installer_path).resolve().parent,
    )


def fetch_remote_release_manifest():
    data = fetch_json(get_update_manifest_url())
    if not isinstance(data, dict):
        raise RuntimeError("远程更新清单格式无效。")
    return data


def _run_checked(command, error_message):
    result = subprocess.run(
        [str(item) for item in command],
        capture_output=True,
        text=True,
        timeout=120,
        check=False,
    )
    output = "\n".join(part.strip() for part in (result.stdout, result.stderr) if part.strip())
    if result.returncode != 0:
        raise RuntimeError(f"{error_message}{f'：{output}' if output else ''}")
    return output


def _allow_unsigned_macos_package():
    return not getattr(sys, "frozen", False) and str(
        os.getenv("FUCKSEATS_MACOS_ALLOW_UNSIGNED_UPDATE") or ""
    ).strip().lower() in {"1", "true", "yes", "on"}


def _expected_macos_team_id():
    configured = env("FUCKSEATS_MACOS_TEAM_ID").strip()
    if configured:
        return configured
    return str(load_release_manifest().get("team_id") or "").strip()


def _inspect_macos_package_metadata(package_path):
    package_path = Path(package_path).resolve(strict=True)
    with tempfile.TemporaryDirectory(prefix="fuckseats-pkg-inspect-") as temp_root:
        expanded = Path(temp_root) / "expanded"
        _run_checked(
            ["/usr/sbin/pkgutil", "--expand", str(package_path), str(expanded)],
            "无法读取升级包内容",
        )
        package_info_files = list(expanded.rglob("PackageInfo"))
        if not package_info_files:
            raise RuntimeError("升级包缺少 PackageInfo")
        root = ET.parse(package_info_files[0]).getroot()
        identifier = str(root.attrib.get("identifier") or "").strip()
        from release_versions import public_package_version
        version = public_package_version(str(root.attrib.get("version") or "").strip())
        if identifier != MACOS_PACKAGE_IDENTIFIER:
            raise RuntimeError("升级包不是不想排座位的官方 macOS 安装包")
        if not version:
            raise RuntimeError("升级包缺少版本号")
        return {"identifier": identifier, "version": version}


def _verify_macos_package_signature(package_path, *, remote=False):
    expected_team_id = _expected_macos_team_id()
    # 未配置签名团队的发行包允许在线更新，本地自选包仍须检查签名。
    if remote and not expected_team_id:
        return ""
    try:
        signature_output = _run_checked(
            ["/usr/sbin/pkgutil", "--check-signature", str(package_path)],
            "升级包签名校验失败",
        )
        _run_checked(
            ["/usr/sbin/spctl", "--assess", "--type", "install", "--verbose=2", str(package_path)],
            "升级包未通过 macOS 安全检查",
        )
    except RuntimeError:
        if not _allow_unsigned_macos_package():
            raise
        signature_output = "开发模式：允许未签名升级包"
    if expected_team_id and not re.search(r"(?<![A-Za-z0-9])" + re.escape(expected_team_id) + r"(?![A-Za-z0-9])", signature_output):
        raise RuntimeError("升级包签名团队与当前应用不一致")
    return signature_output


def get_macos_update_cache_dir():
    from app_paths import temp_directory

    return temp_directory() / "updates" / "macos"


def _verify_macos_installer(path, version):
    if shutil.disk_usage(path.parent).free < path.stat().st_size * 2:
        raise RuntimeError("可用磁盘空间不足，解包至少需要升级包大小的两倍空间")
    with path.open("rb") as source:
        if source.read(4) != b"xar!":
            raise RuntimeError("下载内容不是 macOS PKG 安装包。")
    _verify_macos_package_signature(path, remote=True)
    metadata = _inspect_macos_package_metadata(path)
    if metadata["version"] != version:
        raise RuntimeError("升级包版本与目标版本不一致，请重新检查更新。")


def prepare_macos_update_installer(download_url, version, progress_callback=None):
    safe_version = build_cache_safe_version(version)
    cache_dir = get_macos_update_cache_dir() / safe_version
    installer_path = cache_dir / f"FuckSeatsSetup-{safe_version}.pkg"
    download_file(download_url, installer_path, progress_callback=progress_callback)
    try:
        _verify_macos_installer(installer_path, version)
        return installer_path
    except Exception:
        installer_path.unlink(missing_ok=True)
        raise


def prepare_macos_local_update(package_path):
    if not is_macos():
        raise RuntimeError("本地 PKG 更新仅支持 macOS")
    if not is_update_api_supported():
        raise RuntimeError("请在 macOS 桌面版中选择本地升级包")

    selected = Path(str(package_path or "")).expanduser()
    if selected.is_symlink():
        raise RuntimeError("升级包不能是符号链接")
    try:
        selected = selected.resolve(strict=True)
    except OSError as exc:
        raise RuntimeError("选择的升级包不存在") from exc
    if not selected.is_file() or selected.suffix.lower() != ".pkg":
        raise RuntimeError("请选择 .pkg 格式的 macOS 升级包")
    size = selected.stat().st_size
    if size <= 0 or size > MAX_LOCAL_UPDATE_PACKAGE_BYTES:
        raise RuntimeError("升级包大小无效或超过 2 GB 限制")
    free_bytes = shutil.disk_usage(selected.parent).free
    if free_bytes < size * 3:
        raise RuntimeError("可用磁盘空间不足，至少需要升级包大小的三倍空间")

    signature_output = _verify_macos_package_signature(selected)

    metadata = _inspect_macos_package_metadata(selected)
    current_version = get_current_version()
    if not is_newer_version(metadata["version"], current_version):
        raise ValueError("升级包版本必须高于当前版本")

    _set_prepared_installer_path(selected)
    _update_state(
        state="ready_to_install",
        message="本地升级包校验完成",
        mode="local_package",
        target_version=metadata["version"],
        latest_version=metadata["version"],
        download_url="",
        notes="升级包来自本地文件，应用不会从服务器下载安装包。",
        package_path=str(selected),
        signature=signature_output,
        progress=_build_progress_payload(size, size),
        last_error="",
    )
    return get_update_status()


def _normalize_remote_manifest(manifest):
    latest_version = str(manifest.get("version") or "").strip()
    download_url = str(manifest.get("download_url") or "").strip()
    notes = str(manifest.get("notes") or "").strip()
    published_at = str(manifest.get("published_at") or manifest.get("updated_at") or "").strip()

    if not latest_version:
        raise RuntimeError("远程更新清单缺少 version。")
    if not STABLE_VERSION_RE.fullmatch(latest_version):
        raise RuntimeError("远程更新清单必须使用正式版本号，例如 3.3.0 或 3.3.0-sp1。")
    if not download_url:
        raise RuntimeError("远程更新清单缺少 download_url。")
    _require_https_url(download_url)
    if is_macos() and not urllib.parse.urlsplit(download_url).path.lower().endswith('.pkg'):
        raise RuntimeError("macOS PKG 安装包尚未发布，请稍后重试。")

    return {
        "latest_version": latest_version,
        "download_url": download_url,
        "notes": notes,
        "published_at": published_at,
    }


def check_for_updates():
    payload = {
        "platform": get_platform_name(),
        "supported": is_update_api_supported(),
        "current_version": get_current_version(),
        "requires_manual_trigger": True,
        "mode": "remote_download",
    }

    manifest = _normalize_remote_manifest(fetch_remote_release_manifest())
    payload.update(manifest)
    payload["update_available"] = is_newer_version(
        manifest["latest_version"],
        payload["current_version"],
    )
    if payload["update_available"] and not payload.get("notes"):
        try:
            payload["notes"] = fetch_update_details(timeout=4)
        except RuntimeError as exc:
            payload["notes_error"] = str(exc)
    return payload


def _run_update_check(future):
    try:
        payload = check_for_updates()
    except Exception as exc:
        with UPDATE_CHECK_LOCK:
            if UPDATE_CHECK["future"] is future:
                UPDATE_CHECK["error"] = str(exc) or exc.__class__.__name__
                UPDATE_CHECK["finished_at"] = time.monotonic()
        future.set_exception(exc)
        return
    with UPDATE_CHECK_LOCK:
        if UPDATE_CHECK["future"] is future:
            # 已发现的更新一直保留到本次运行结束，后续检查失败也不会清除。
            UPDATE_CHECK["result"] = payload
            UPDATE_CHECK["error"] = ""
            UPDATE_CHECK["finished_at"] = time.monotonic()
    future.set_result(payload)


def request_update_check(mode="startup"):
    """启动或加入后台更新检查，立即返回对应的 Future。

    检查在独立线程中运行：请求结束、页面切换、再次检查、下载或安装都不会中断它，
    它也不占用请求线程和其他操作使用的锁。同一时间只运行一个检查，
    期间到达的请求共用这一次检查的结果。

    mode:
        startup  仅在本次运行尚未检查过时启动；
        retry    仅在上一次检查失败且超过冷却时间后重新检查；
        manual   用户主动检查，获取最新结果并重新允许弹窗提示。
    """
    now = time.monotonic()
    with UPDATE_CHECK_LOCK:
        future = UPDATE_CHECK["future"]
        if mode == "manual":
            UPDATE_CHECK["dismissed_version"] = ""
        if future is not None:
            if not future.done():
                # 只有用户主动检查才会绕开长时间无响应的检查；原检查仍会运行到结束。
                if mode != "manual" or now - UPDATE_CHECK["started_at"] < UPDATE_CHECK_STALE_SECONDS:
                    return future
            elif mode == "startup":
                return future
            elif mode == "retry" and (
                not UPDATE_CHECK["error"] or now - UPDATE_CHECK["finished_at"] < UPDATE_CHECK_RETRY_SECONDS
            ):
                return future
        elif mode == "retry":
            return None
        future = Future()
        UPDATE_CHECK["future"] = future
        UPDATE_CHECK["sequence"] += 1
        UPDATE_CHECK["started_at"] = now
    try:
        threading.Thread(
            target=_run_update_check, args=(future,), name="fuckseats-update-check", daemon=True,
        ).start()
    except RuntimeError as exc:
        with UPDATE_CHECK_LOCK:
            if UPDATE_CHECK["future"] is future:
                UPDATE_CHECK["error"] = f"无法启动更新检查：{exc}"
                UPDATE_CHECK["finished_at"] = time.monotonic()
        future.set_exception(exc)
    return future


def start_startup_update_check():
    return request_update_check("startup")


def dismiss_update(version):
    """记录用户在本次运行中关闭了该版本的更新提示。"""
    version = str(version or "").strip()
    with UPDATE_CHECK_LOCK:
        result = UPDATE_CHECK["result"] or {}
        if version and version == result.get("latest_version"):
            UPDATE_CHECK["dismissed_version"] = version


def get_update_check_state():
    with UPDATE_CHECK_LOCK:
        future = UPDATE_CHECK["future"]
        payload = dict(UPDATE_CHECK["result"] or {})
        error = UPDATE_CHECK["error"]
        sequence = UPDATE_CHECK["sequence"]
        started_at = UPDATE_CHECK["started_at"]
        dismissed_version = UPDATE_CHECK["dismissed_version"]
    payload.setdefault("platform", get_platform_name())
    payload.setdefault("supported", is_update_api_supported())
    payload.setdefault("current_version", get_current_version())
    payload["check_id"] = sequence
    payload["dismissed"] = bool(
        payload.get("update_available") and dismissed_version == payload.get("latest_version")
    )
    if future is None:
        payload["state"] = "idle"
    elif not future.done():
        if time.monotonic() - started_at < UPDATE_CHECK_STALE_SECONDS:
            payload["state"] = "checking"
        else:
            payload["state"] = "error"
            payload["message"] = "更新检查超时，请稍后重试。"
    elif error:
        payload["state"] = "error"
        payload["message"] = error
    else:
        payload["state"] = "checked"
    with UPDATE_STATE_LOCK:
        payload["install_state"] = UPDATE_STATE["state"]
        payload["install_target"] = UPDATE_STATE["target_version"]
    return payload


def reset_update_check_state():
    with UPDATE_CHECK_LOCK:
        UPDATE_CHECK.update(
            sequence=0, future=None, started_at=0.0, finished_at=0.0,
            result=None, error="", dismissed_version="",
        )


def _run_manual_update_task(manifest):
    try:
        prepare_installer = prepare_macos_update_installer if is_macos() else prepare_windows_update_installer

        def _on_progress(received_bytes, total_bytes):
            _update_state(
                state="downloading",
                message="正在下载更新安装包",
                progress=_build_progress_payload(received_bytes, total_bytes),
            )

        installer_path = prepare_installer(
            manifest["download_url"],
            manifest["latest_version"],
            progress_callback=_on_progress,
        )
        size = installer_path.stat().st_size
        _set_prepared_installer_path(installer_path)
        _update_state(
            state="ready_to_install",
            message="更新安装包已准备完成，请点击开始安装",
            progress=_build_progress_payload(size, size),
        )
    except Exception as exc:
        _set_prepared_installer_path("")
        _update_state(
            state="error",
            message=str(exc),
            last_error=str(exc),
        )


def start_manual_update(target_version="", package_path=""):
    with UPDATE_THREAD_LOCK:
        return _start_manual_update(target_version, package_path)


def _start_manual_update(target_version="", package_path=""):
    global UPDATE_THREAD

    if UPDATE_THREAD is not None and UPDATE_THREAD.is_alive():
        return get_update_status()
    if is_macos() and package_path:
        return prepare_macos_local_update(package_path)

    if not is_update_api_supported():
        raise RuntimeError("请在 Windows 或 macOS 桌面版中更新应用。")

    manifest = _normalize_remote_manifest(fetch_remote_release_manifest())
    current_version = get_current_version()
    latest_version = manifest["latest_version"]

    requested_target = str(target_version or "").strip()
    if requested_target and requested_target != latest_version:
        raise ValueError("目标版本与远端最新版本不一致，请重新检查更新。")

    if not is_newer_version(latest_version, current_version):
        _set_prepared_installer_path("")
        _update_state(
            state="up_to_date",
            mode="remote_download",
            message="当前已是最新版本",
            target_version=latest_version,
            latest_version=latest_version,
            download_url=manifest["download_url"],
            notes=manifest["notes"],
            published_at=manifest["published_at"],
            progress=_build_progress_payload(),
            last_error="",
        )
        return get_update_status()

    with UPDATE_THREAD_LOCK:
        if UPDATE_THREAD is not None and UPDATE_THREAD.is_alive():
            return get_update_status()

        _set_prepared_installer_path("")
        _update_state(
            state="downloading",
            mode="remote_download",
            message="已开始下载更新安装包",
            package_path="",
            signature="",
            target_version=latest_version,
            latest_version=latest_version,
            download_url=manifest["download_url"],
            notes=manifest["notes"],
            published_at=manifest["published_at"],
            progress=_build_progress_payload(),
            last_error="",
        )
        UPDATE_THREAD = threading.Thread(
            target=_run_manual_update_task,
            args=(manifest,),
            daemon=True,
            name="fuckseats-manual-updater",
        )
        UPDATE_THREAD.start()

    return get_update_status()


def launch_prepared_update():
    with UPDATE_THREAD_LOCK:
        return _launch_prepared_update()


def _launch_prepared_update():
    if not is_update_api_supported():
        raise RuntimeError("请在 Windows 或 macOS 桌面版中更新应用。")

    current_status = get_update_status()
    state = str(current_status.get("state") or "").strip().lower()
    installer_path_text = _get_prepared_installer_path()

    if state == "downloading":
        raise RuntimeError("更新安装包仍在下载，请稍后再试。")
    if state == "installer_started":
        return current_status
    if not installer_path_text:
        raise RuntimeError("更新安装包尚未准备完成，请稍后重试。")

    installer_path = Path(installer_path_text)
    if installer_path.is_symlink() or not installer_path.is_file():
        _set_prepared_installer_path("")
        raise RuntimeError("更新安装包不存在，请重新选择升级包。")

    try:
        from database_security import backup_database_for_update

        backup_database_for_update(current_status.get("target_version") or "unknown")
        if is_macos():
            subprocess.Popen(["/usr/bin/open", str(installer_path)], close_fds=True)
        else:
            launch_installer_as_admin(installer_path)
        _set_prepared_installer_path("")
        _update_state(
            state="installer_started",
            message="安装器已启动，桌面程序即将退出",
            last_error="",
        )
        return get_update_status()
    except Exception as exc:
        _update_state(
            state="error",
            message=str(exc),
            last_error=str(exc),
        )
        raise


reset_update_state()
