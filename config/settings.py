import os
import sys
from pathlib import Path

from app_paths import database_path, is_frozen, plugin_directories, resource_root
from database_security import database_encryption_enabled
from instance_secret import get_instance_secret

_WINDOWS_BUNDLE = is_frozen() and sys.platform.startswith('win')
BASE_DIR = resource_root() if _WINDOWS_BUNDLE else Path(__file__).resolve().parent.parent
APP_SHELL = os.getenv('FUCKSEATS_APP_SHELL', 'browser').strip() or 'browser'
SECRET_KEY = get_instance_secret()
DEBUG = not is_frozen() and APP_SHELL != 'webview'

ALLOWED_HOSTS = (
    ['127.0.0.1', 'localhost', '[::1]']
    if is_frozen() or APP_SHELL == 'webview'
    else ['*']
)


INSTALLED_APPS = [
    'django.contrib.admin',
    'django.contrib.auth',
    'django.contrib.contenttypes',
    'django.contrib.sessions',
    'django.contrib.messages',
    'django.contrib.staticfiles',
    'seats.apps.SeatsConfig',
]

MIDDLEWARE = [
    'django.middleware.security.SecurityMiddleware',
    'seats.desktop_auth.DesktopAuthMiddleware',
    'whitenoise.middleware.WhiteNoiseMiddleware',
    'django.contrib.sessions.middleware.SessionMiddleware',
    'django.middleware.common.CommonMiddleware',
    'seats.data_sharing.DataSharingUsageMiddleware',
    'django.middleware.csrf.CsrfViewMiddleware',
    'django.contrib.auth.middleware.AuthenticationMiddleware',
    'django.contrib.messages.middleware.MessageMiddleware',
    'django.middleware.clickjacking.XFrameOptionsMiddleware',
]

ROOT_URLCONF = 'config.urls'

TEMPLATES = [
    {
        'BACKEND': 'django.template.backends.django.DjangoTemplates',
        'DIRS': [] if _WINDOWS_BUNDLE else [BASE_DIR / 'templates'],
        'APP_DIRS': not _WINDOWS_BUNDLE,
        'OPTIONS': {
            'context_processors': [
            'django.template.context_processors.request',
            'django.contrib.auth.context_processors.auth',
            'django.contrib.messages.context_processors.messages',
            'seats.context_processors.app_runtime',
            ],
        },
    },
]

# Windows 成品不访问安装目录里的页面文件，也不加载旧版本残留的模板。
if _WINDOWS_BUNDLE:
    from _fuckseats_templates import TEMPLATES as _embedded_templates

    TEMPLATES[0]['OPTIONS']['loaders'] = [
        ('django.template.loaders.cached.Loader', [
            ('django.template.loaders.locmem.Loader', _embedded_templates),
            'django.template.loaders.app_directories.Loader',
        ]),
    ]

WSGI_APPLICATION = 'config.wsgi.application'


DATABASES = {
    'default': {
        'ENGINE': (
            'config.sqlcipher_backend'
            if database_encryption_enabled()
            else 'django.db.backends.sqlite3'
        ),
        'NAME': database_path(),
    }
}


AUTH_PASSWORD_VALIDATORS = [
    {
        'NAME': 'django.contrib.auth.password_validation.UserAttributeSimilarityValidator',
    },
    {
        'NAME': 'django.contrib.auth.password_validation.MinimumLengthValidator',
    },
    {
        'NAME': 'django.contrib.auth.password_validation.CommonPasswordValidator',
    },
    {
        'NAME': 'django.contrib.auth.password_validation.NumericPasswordValidator',
    },
]


LANGUAGE_CODE = 'zh-hans'

TIME_ZONE = 'Asia/Shanghai'

USE_I18N = True

USE_TZ = True

DEFAULT_AUTO_FIELD = 'django.db.models.AutoField'


STATIC_ROOT = BASE_DIR / 'staticfiles'
STATICFILES_STORAGE = 'whitenoise.storage.CompressedManifestStaticFilesStorage'
STATIC_URL = 'static/'
STATICFILES_DIRS = [BASE_DIR / 'static']
# Source and packaged desktop apps both ship static/ without requiring collectstatic.
WHITENOISE_USE_FINDERS = True


PLUGIN_DIRS = plugin_directories()
PLUGIN_MARKETPLACE_URL = os.getenv('PLUGIN_MARKETPLACE_URL', '').strip()
PLUGIN_REQUIRE_TRUSTED_SIGNATURE = os.getenv(
    'PLUGIN_REQUIRE_TRUSTED_SIGNATURE', '0'
).strip().lower() in {'1', 'true', 'yes', 'on'}

OPENAI_API_KEY = os.getenv('OPENAI_API_KEY', '').strip()
OPENAI_BASE_URL = os.getenv('OPENAI_BASE_URL', '').strip()
OPENAI_MODEL = os.getenv('OPENAI_MODEL', 'gpt-4.1-mini').strip() or 'gpt-4.1-mini'
WENDAO_AI_URL = 'https://ai.577622.xyz'

# 原有 AI 赋能工作台和聊天接口保持关闭；Open API 的 AI 类工具单独开放，
# 供外部 AI 工具调用班级能力和同步操作状态。
AI_FEATURE_ENABLED = False
OPEN_API_AI_TOOLS_ENABLED = os.getenv(
    'OPEN_API_AI_TOOLS_ENABLED',
    '1',
).strip().lower() not in {'0', 'false', 'no', 'off'}

# Official service integration is fixed; user environment variables cannot redirect it.
# Public OAuth client: no client secret is embedded in desktop packages.
WENDAO_OAUTH_SITE = 'https://ai.577622.xyz'
WENDAO_OAUTH_CLIENT_ID = 'dx_client_fuckseats_desktop'
WENDAO_OAUTH_REDIRECT_URI = 'http://127.0.0.1:23948/ai/connect/callback/'
