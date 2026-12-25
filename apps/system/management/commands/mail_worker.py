import time
import logging
from django.core.management.base import BaseCommand
from django.db import close_old_connections
from apps.system.mail import process_one

logger=logging.getLogger(__name__)

class Command(BaseCommand):
    help='Deliver the persistent SMTP outbox without blocking workflow requests.'
    def add_arguments(self,parser): parser.add_argument('--once',action='store_true')
    def handle(self,*args,**options):
        try:
            while True:
                close_old_connections()
                try: processed=process_one()
                except Exception:
                    logger.error('Mail worker unavailable; inspect database/configuration. Credentials omitted.')
                    if options['once']: raise
                    processed=False
                if options['once']: return
                if not processed: time.sleep(3)
        except KeyboardInterrupt: pass
