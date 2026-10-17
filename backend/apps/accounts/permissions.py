from rest_framework.permissions import SAFE_METHODS, BasePermission


class IsStaffRole(BasePermission):
    def has_permission(self, request, view):
        u = request.user
        return bool(u and u.is_authenticated and u.is_staff_role)


class IsAdminRole(BasePermission):
    def has_permission(self, request, view):
        u = request.user
        return bool(u and u.is_authenticated and getattr(u, 'role', None) == 'admin')


class IsAdminOrStaffReadOnly(BasePermission):
    """Any staff role may read; only admins may write (D1)."""

    def has_permission(self, request, view):
        u = request.user
        if not (u and u.is_authenticated and u.is_staff_role):
            return False
        if request.method in SAFE_METHODS:
            return True
        return u.role == 'admin'
