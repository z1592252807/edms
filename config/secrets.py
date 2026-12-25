import os
from pathlib import Path
from django.core.exceptions import ImproperlyConfigured

def secret(name, default=''):
    value=os.environ.get(name)
    path=os.environ.get(name+'_FILE')
    if value and path: raise ImproperlyConfigured(f'Configure {name} or {name}_FILE, not both.')
    if path:
        try: return Path(path).read_text(encoding='utf-8').strip()
        except OSError as exc: raise ImproperlyConfigured(f'Unable to read {name}_FILE') from exc
    return value if value is not None else default
