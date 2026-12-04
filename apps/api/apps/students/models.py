import uuid
from django.db import models
class Student(models.Model):   # Phase 3 builds the rest of the student module on this mapping
    id = models.UUIDField(primary_key=True, default=uuid.uuid4)
    tenant_id = models.UUIDField(); code = models.TextField(); full_name = models.TextField()
    student_phone_e164 = models.TextField(null=True); parent_phone_e164 = models.TextField()
    status = models.TextField(default="active"); created_by = models.UUIDField()
    class Meta: managed = False; db_table = "students"
