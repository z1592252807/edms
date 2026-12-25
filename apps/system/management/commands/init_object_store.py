import time
from django.conf import settings
from django.core.files.storage import default_storage
from django.core.management.base import BaseCommand,CommandError
from botocore.exceptions import ClientError
class Command(BaseCommand):
    help='Initialize the private document bucket with boto3; no mc image required.'
    def handle(self,*args,**options):
        client=default_storage.connection.meta.client
        for attempt in range(30):
            try:
                try:client.head_bucket(Bucket=settings.MINIO_BUCKET_NAME)
                except ClientError as exc:
                    if str(exc.response['Error'].get('Code')) not in ['404','NoSuchBucket']:raise
                    client.create_bucket(Bucket=settings.MINIO_BUCKET_NAME)
                client.delete_bucket_policy(Bucket=settings.MINIO_BUCKET_NAME)
                self.stdout.write('Private document bucket ready.');return
            except Exception:
                if attempt==29:raise CommandError('Object store initialization failed; check service and credentials.')
                time.sleep(2)
