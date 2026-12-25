from rest_framework.permissions import BasePermission, SAFE_METHODS

class AdminOrReadOnly(BasePermission):
    def has_permission(self, request, view):
        return bool(request.user.is_authenticated and (request.method in SAFE_METHODS or request.user.is_staff))

class StaffOnly(BasePermission):
    def has_permission(self, request, view):
        return bool(request.user.is_authenticated and request.user.is_staff)
