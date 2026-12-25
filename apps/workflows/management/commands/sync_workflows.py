import time
from django.core.management.base import BaseCommand
from django.utils import timezone
from django.db import close_old_connections
from apps.workflows.models import WorkflowCommand
from apps.workflows.dispatch import dispatch
class Command(BaseCommand):
    help='Deliver durable idempotent Flowable commands; failed commands use bounded backoff.'
    def add_arguments(self,parser):
        parser.add_argument('--loop',action='store_true')
        parser.add_argument('--interval',type=int,default=5)
    def handle(self,*args,**options):
        try:
            while True:
                close_old_connections()
                ids=list(WorkflowCommand.objects.exclude(status='done').filter(next_retry_at__lte=timezone.now()).values_list('pk',flat=True)[:50])
                for uid in ids: dispatch(uid)
                if not options['loop']: break
                time.sleep(max(1,options['interval']))
        except KeyboardInterrupt: pass
