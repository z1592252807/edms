from django.test import SimpleTestCase,override_settings
from django.core.files.uploadedfile import SimpleUploadedFile
from rest_framework.exceptions import ValidationError
from apps.storage.services import validate_upload

@override_settings(EDMS_MAX_UPLOAD_BYTES=500*1024*1024)
class UploadLimitTests(SimpleTestCase):
 def test_500_mb_limit_boundary_without_allocating_large_buffer(self):
  for declared_size in (50*1024*1024+1,500*1024*1024):
   upload=SimpleUploadedFile('design.txt',b'synthetic size-boundary unit test')
   upload.size=declared_size
   self.assertEqual(validate_upload(upload)[0],'design.txt')
  upload=SimpleUploadedFile('oversized.txt',b'x');upload.size=500*1024*1024+1
  with self.assertRaises(ValidationError):validate_upload(upload)
