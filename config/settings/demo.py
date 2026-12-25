"""Local preview only: explicit SQLite and filesystem substitutes; never production."""
from .test import *  # noqa: F403

DEBUG=True
EDMS_DEMO_MODE=True
ALLOWED_HOSTS=['localhost','127.0.0.1','testserver']
CSRF_TRUSTED_ORIGINS=['http://localhost:5173','http://127.0.0.1:5173','http://localhost:8080','http://127.0.0.1:8080']
DEMO_ROOT=Path(env('EDMS_DEMO_ROOT',default=str(BASE_DIR/'demo-data')))
DEMO_ROOT.mkdir(parents=True,exist_ok=True)
import secrets
secret_file=DEMO_ROOT/'.secret'
try:
    with secret_file.open('x',encoding='utf-8') as handle: handle.write(secrets.token_urlsafe(64))
except FileExistsError:
    pass
SECRET_KEY=secret_file.read_text(encoding='utf-8')
DATABASES={'default':{'ENGINE':'django.db.backends.sqlite3','NAME':str(DEMO_ROOT/'db.sqlite3')}}
STORAGES={
 'default':{'BACKEND':'django.core.files.storage.FileSystemStorage','OPTIONS':{'location':str(DEMO_ROOT/'objects')}},
 'staticfiles':{'BACKEND':'django.contrib.staticfiles.storage.StaticFilesStorage'},
}
# Use the normal hasher even in demo mode. Never inherit test-only MD5 hashing.
PASSWORD_HASHERS=['django.contrib.auth.hashers.PBKDF2PasswordHasher']
