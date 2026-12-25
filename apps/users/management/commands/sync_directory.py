from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand,CommandError
from django.db import transaction
from apps.users.directory import DirectoryClient,DirectoryUnavailable
from apps.users.backends import sync_person

class Command(BaseCommand):
    help='Synchronize AD accounts; disable missing accounts only after a complete successful directory query.'
    def add_arguments(self,parser):
        parser.add_argument('--disable-missing',action='store_true')
    def handle(self,*args,**options):
        from apps.system.directory_config import effective_directory
        if not effective_directory().enabled: raise CommandError('Enable directory authentication in system settings first.')
        try:
            client=DirectoryClient();people=client.all_people()
        except DirectoryUnavailable: raise CommandError('Directory query failed; no users were disabled.')
        if options['disable_missing'] and not people: raise CommandError('Empty directory result: refusing mass deactivation.')
        with transaction.atomic():
            from apps.system.models import DirectoryConfiguration
            current=DirectoryConfiguration.objects.select_for_update().filter(pk=1).first()
            if current and (not current.enabled or current.updated_at!=client.config.config_version):raise CommandError("Directory configuration changed; synchronization aborted.")
            for person in people: sync_person(person,config_version=client.config.config_version)
            disabled=0
            if options['disable_missing']:
                disabled=get_user_model().objects.filter(auth_source='ldap').exclude(external_id__in=[p.external_id for p in people]).update(is_active=False)
        self.stdout.write(f'Synchronized {len(people)} directory identities; deactivated {disabled} missing accounts.')
