import time
from django.core.management import call_command
from django.core.management.base import BaseCommand
from django.db import close_old_connections
from django.utils import timezone
from apps.system.models import DirectoryConfiguration
class Command(BaseCommand):
    help='Synchronize enabled AD configuration every five minutes or when requested from the admin UI.'
    def handle(self,*args,**options):
        try:
            while True:
                close_old_connections()
                row=DirectoryConfiguration.objects.filter(pk=1,enabled=True).first()
                if row and (row.sync_requested or not row.last_sync_at or (timezone.now()-row.last_sync_at).total_seconds()>=300):
                    version=row.updated_at
                    try:
                        call_command('sync_directory','--disable-missing')
                        status='ok'
                    except Exception:
                        status='error';self.stderr.write('Directory synchronization unavailable; no mass deactivation performed.')
                    DirectoryConfiguration.objects.filter(pk=1,updated_at=version).update(last_sync_at=timezone.now(),last_sync_status=status,sync_requested=False)
                time.sleep(15)
        except KeyboardInterrupt:pass
