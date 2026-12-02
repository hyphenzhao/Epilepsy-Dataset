"""一次性初始化脚本：创建管理员账号并绑定 ADMIN 角色。

用法（在 epilepsy_portal 目录下）::

    $env:PORTAL_ADMIN_PASSWORD = "你的密码"
    python _bootstrap_admin.py

可重复执行：已存在则更新密码与角色。
"""

import os
import sys

import django

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "epilepsy_portal.settings.base")
django.setup()

from django.contrib.auth import get_user_model  # noqa: E402

from epilepsy.models import UserProfile, UserRole  # noqa: E402

USERNAME = os.environ.get("PORTAL_ADMIN_USERNAME", "admin")
PASSWORD = os.environ.get("PORTAL_ADMIN_PASSWORD")

if not PASSWORD:
    sys.exit("请先设置环境变量 PORTAL_ADMIN_PASSWORD")

User = get_user_model()
user, created = User.objects.get_or_create(
    username=USERNAME,
    defaults={"email": "admin@localhost", "is_staff": True, "is_superuser": True},
)
user.is_staff = True
user.is_superuser = True
user.is_active = True
user.set_password(PASSWORD)
user.save()

profile, profile_created = UserProfile.objects.get_or_create(user=user)
profile.role = UserRole.ADMIN
profile.save()

print(f"用户 {'已创建' if created else '已更新'}: {user.username}")
print(f"角色 {'已创建' if profile_created else '已更新'}: {profile.role} ({profile.get_role_display()})")
