from enum import Enum


class RoleName(str, Enum):
    ADMIN = "ADMIN"
    EMPLOYEE = "EMPLOYEE"


class Perm(str, Enum):
    DOCUMENTS_UPLOAD = "documents:upload"
    DOCUMENTS_READ_OWN = "documents:read_own"
    DOCUMENTS_READ_ALL = "documents:read_all"
    DOCUMENTS_DOWNLOAD = "documents:download"
    DOCUMENTS_DELETE = "documents:delete"
    DOCUMENTS_RESTORE = "documents:restore"
    DOCUMENTS_ARCHIVE = "documents:archive"

    POLICIES_READ = "policies:read"
    POLICIES_SEARCH = "policies:search"
    POLICIES_EDIT = "policies:edit"
    POLICIES_VERIFY = "policies:verify"

    DASHBOARD_VIEW = "dashboard:view"
    DASHBOARD_VIEW_ALL = "dashboard:view_all"

    EMPLOYEES_MANAGE = "employees:manage"
    AUDIT_READ = "audit:read"
    SETTINGS_MANAGE = "settings:manage"


DEFAULT_ROLE_PERMISSIONS: dict[str, list[str]] = {
    RoleName.ADMIN.value: [p.value for p in Perm],
    RoleName.EMPLOYEE.value: [
        Perm.DOCUMENTS_UPLOAD.value,
        Perm.DOCUMENTS_READ_OWN.value,
        Perm.DOCUMENTS_DOWNLOAD.value,
        Perm.POLICIES_READ.value,
        Perm.POLICIES_SEARCH.value,
        Perm.DASHBOARD_VIEW.value,
    ],
}
