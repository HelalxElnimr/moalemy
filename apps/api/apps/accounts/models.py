import uuid
from django.contrib.postgres.fields import ArrayField
from django.db import models

class _U(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4)
    class Meta: abstract = True; managed = False

class User(_U):
    phone_e164 = models.TextField(unique=True); full_name = models.TextField(); password_hash = models.TextField()
    is_active = models.BooleanField(default=True); phone_verified_at = models.DateTimeField(null=True)
    failed_logins = models.IntegerField(default=0); locked_until = models.DateTimeField(null=True)
    totp_secret_enc = models.BinaryField(null=True)
    created_at = models.DateTimeField(auto_now_add=True); updated_at = models.DateTimeField(auto_now=True)
    class Meta: managed = False; db_table = "users"

class PlatformRoleAssignment(models.Model):
    pk = models.CompositePrimaryKey("user_id", "role")
    user = models.ForeignKey(User, models.DO_NOTHING, db_column="user_id"); role = models.TextField()
    granted_by = models.ForeignKey(User, models.DO_NOTHING, db_column="granted_by", related_name="+")
    created_at = models.DateTimeField(auto_now_add=True)
    class Meta: managed = False; db_table = "platform_role_assignments"

class Tenant(_U):
    name = models.TextField(); owner_user = models.ForeignKey(User, models.DO_NOTHING, db_column="owner_user_id")
    timezone = models.TextField(default="Africa/Cairo"); currency = models.CharField(max_length=3, default="EGP")
    status = models.TextField(default="active")
    class Meta: managed = False; db_table = "tenants"

class TenantMembership(_U):
    tenant = models.ForeignKey(Tenant, models.DO_NOTHING); user = models.ForeignKey(User, models.DO_NOTHING)
    role = models.TextField(); is_active = models.BooleanField(default=True)
    invited_by = models.ForeignKey(User, models.DO_NOTHING, null=True, related_name="+", db_column="invited_by")
    class Meta: managed = False; db_table = "tenant_memberships"

class SecretaryPermission(models.Model):
    pk = models.CompositePrimaryKey("membership_id", "permission")
    membership = models.ForeignKey(TenantMembership, models.DO_NOTHING); permission = models.TextField()
    class Meta: managed = False; db_table = "secretary_permissions"

class Invitation(_U):
    tenant = models.ForeignKey(Tenant, models.DO_NOTHING, null=True); kind = models.TextField()
    invitee_name = models.TextField(null=True); phone_e164 = models.TextField(); student_id = models.UUIDField(null=True)
    permissions = ArrayField(models.TextField(), default=list)
    token_hash = models.BinaryField(); expires_at = models.DateTimeField(); used_at = models.DateTimeField(null=True)
    created_by = models.ForeignKey(User, models.DO_NOTHING, db_column="created_by", related_name="+")
    created_at = models.DateTimeField(auto_now_add=True)
    class Meta: managed = False; db_table = "invitations"

class ParentStudentLink(_U):
    parent_user = models.ForeignKey(User, models.DO_NOTHING); tenant = models.ForeignKey(Tenant, models.DO_NOTHING)
    student_id = models.UUIDField(); relationship = models.TextField(default="parent"); status = models.TextField(default="pending")
    verified_by_invitation = models.ForeignKey(Invitation, models.DO_NOTHING, null=True, db_column="verified_by_invitation"); verified_at = models.DateTimeField(null=True)
    class Meta: managed = False; db_table = "parent_student_links"
