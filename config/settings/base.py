import os
from pathlib import Path

import environ
from botocore.config import Config

BASE_DIR = Path(__file__).resolve().parents[2]
env = environ.Env()
if os.environ.get("EDMS_CONFIG_FILE"):
    environ.Env.read_env(os.environ["EDMS_CONFIG_FILE"], overwrite=False)
environ.Env.read_env(BASE_DIR / ".env", overwrite=False)

SECRET_KEY = env("DJANGO_SECRET_KEY")
DEBUG = False
ALLOWED_HOSTS = env.list("DJANGO_ALLOWED_HOSTS", default=["*"])
CSRF_TRUSTED_ORIGINS = env.list("DJANGO_CSRF_TRUSTED_ORIGINS", default=[])
INSTALLED_APPS = [
    "django.contrib.admin", "django.contrib.auth", "django.contrib.contenttypes",
    "django.contrib.sessions", "django.contrib.messages", "django.contrib.staticfiles",
    "rest_framework", "storages",
    "apps.users.apps.UsersConfig", "apps.organizations.apps.OrganizationsConfig",
    "apps.documents.apps.DocumentsConfig", "apps.catalogs.apps.CatalogsConfig",
    "apps.tags.apps.TagsConfig", "apps.workflows.apps.WorkflowsConfig",
    "apps.signatures.apps.SignaturesConfig", "apps.search.apps.SearchConfig",
    "apps.storage.apps.StorageConfig", "apps.audit.apps.AuditConfig",
    "apps.system.apps.SystemConfig",
]
MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "whitenoise.middleware.WhiteNoiseMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]
ROOT_URLCONF = "config.urls"
WSGI_APPLICATION = "config.wsgi.application"
ASGI_APPLICATION = "config.asgi.application"
TEMPLATES = [{
    "BACKEND": "django.template.backends.django.DjangoTemplates",
    "DIRS": [], "APP_DIRS": True,
    "OPTIONS": {"context_processors": [
        "django.template.context_processors.request",
        "django.contrib.auth.context_processors.auth",
        "django.contrib.messages.context_processors.messages",
    ]},
}]
DATABASES = {"default": env.db("DATABASE_URL")}
DATABASES["default"]["CONN_MAX_AGE"] = 60
DATABASES["default"]["CONN_HEALTH_CHECKS"] = True
DATABASES["default"]["OPTIONS"] = {"connect_timeout": 5}
REDIS_URL = env("REDIS_URL")
CACHES = {"default": {
    "BACKEND": "django_redis.cache.RedisCache",
    "LOCATION": REDIS_URL,
    "OPTIONS": {"CLIENT_CLASS": "django_redis.client.DefaultClient",
                "SOCKET_CONNECT_TIMEOUT": 3, "SOCKET_TIMEOUT": 3},
    "KEY_PREFIX": "edms",
}}
# Sessions stay in PostgreSQL; Redis is the cache foundation only.
AUTH_USER_MODEL = "users.User"
AUTHENTICATION_BACKENDS = ["apps.users.backends.LocalBackend", "apps.users.backends.LDAPBackend"]
AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator"},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]
REST_FRAMEWORK = {
    "DEFAULT_AUTHENTICATION_CLASSES": ["rest_framework.authentication.SessionAuthentication"],
    "DEFAULT_PERMISSION_CLASSES": ["rest_framework.permissions.IsAuthenticated"],
    "DEFAULT_PAGINATION_CLASS": "rest_framework.pagination.PageNumberPagination",
    "PAGE_SIZE": 25,
    "EXCEPTION_HANDLER": "apps.common.exceptions.handle_exception",
}
MINIO_BUCKET_NAME = env("MINIO_BUCKET_NAME", default="edms-document")
STORAGES = {
    "default": {
        "BACKEND": "storages.backends.s3.S3Storage",
        "OPTIONS": {
            "access_key": env("MINIO_ACCESS_KEY"),
            "secret_key": env("MINIO_SECRET_KEY"),
            "bucket_name": MINIO_BUCKET_NAME,
            "endpoint_url": env("MINIO_ENDPOINT_URL"),
            "region_name": env("MINIO_REGION", default="us-east-1"),
            "default_acl": None, "file_overwrite": False,
            "querystring_auth": True, "querystring_expire": 300,
            "client_config": Config(
                signature_version="s3v4", s3={"addressing_style": "path"},
                connect_timeout=3, read_timeout=3, retries={"max_attempts": 1},
            ),
        },
    },
    "staticfiles": {"BACKEND": "whitenoise.storage.CompressedManifestStaticFilesStorage"},
}
STATIC_URL = "/static/"
STATIC_ROOT = BASE_DIR / "staticfiles"
LANGUAGE_CODE = "zh-hans"
TIME_ZONE = "Asia/Shanghai"
USE_I18N = True
USE_TZ = True
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"
# External integration slots: no LDAP backend / Flowable client is enabled yet.
LDAP_SERVER_URI = env("LDAP_SERVER_URI", default="")
LDAP_USER_SEARCH_BASE = env("LDAP_USER_SEARCH_BASE", default="")
FLOWABLE_BASE_URL = env("FLOWABLE_BASE_URL", default="")
FLOWABLE_REQUEST_TIMEOUT = env.int("FLOWABLE_REQUEST_TIMEOUT", default=10)
LOGGING = {
    "version": 1, "disable_existing_loggers": False,
    "formatters": {"standard": {"format": "{asctime} {levelname} {name}: {message}", "style": "{"}},
    "handlers": {"console": {"class": "logging.StreamHandler", "formatter": "standard"}},
    "root": {"handlers": ["console"], "level": env("LOG_LEVEL", default="INFO")},
}

EDMS_MAX_UPLOAD_BYTES = env.int("EDMS_MAX_UPLOAD_BYTES", default=500 * 1024 * 1024)
DATA_UPLOAD_MAX_MEMORY_SIZE = 2 * 1024 * 1024
FILE_UPLOAD_MAX_MEMORY_SIZE = 2 * 1024 * 1024
SESSION_COOKIE_HTTPONLY = True
SESSION_COOKIE_SAMESITE = "Lax"
SESSION_COOKIE_AGE = 8 * 60 * 60

from config.secrets import secret
from django.core.exceptions import ImproperlyConfigured
LDAP_ENABLED=env.bool('LDAP_ENABLED',default=False)
LDAP_START_TLS=env.bool('LDAP_START_TLS',default=False)
LDAP_CA_CERT_FILE=env('LDAP_CA_CERT_FILE',default='')
LDAP_BIND_DN=env('LDAP_BIND_DN',default='')
LDAP_BIND_PASSWORD=secret('LDAP_BIND_PASSWORD')
LDAP_TIMEOUT=env.int('LDAP_TIMEOUT',default=5)
LDAP_USER_FILTER=env('LDAP_USER_FILTER',default='(&(objectCategory=person)(objectClass=user))')
LDAP_ATTRIBUTES=['objectGUID','sAMAccountName','userPrincipalName','mail','displayName','department','userAccountControl']
WORKFLOW_BACKEND=env('WORKFLOW_BACKEND',default='local')
FLOWABLE_API_USER=env('FLOWABLE_API_USER',default='edms-service')
FLOWABLE_API_PASSWORD=secret('FLOWABLE_API_PASSWORD')
FLOWABLE_CA_CERT_FILE=env('FLOWABLE_CA_CERT_FILE',default='')
FLOWABLE_DEFINITION_KEY=env('FLOWABLE_DEFINITION_KEY',default='edmsApproval')
if LDAP_ENABLED and not all([LDAP_SERVER_URI,LDAP_USER_SEARCH_BASE,LDAP_BIND_DN,LDAP_BIND_PASSWORD]):
    raise ImproperlyConfigured('LDAP configuration incomplete.')
if WORKFLOW_BACKEND not in ['local','flowable']: raise ImproperlyConfigured('Invalid WORKFLOW_BACKEND.')
if WORKFLOW_BACKEND=='flowable' and not all([FLOWABLE_BASE_URL,FLOWABLE_API_PASSWORD]):
    raise ImproperlyConfigured('Flowable configuration incomplete.')
