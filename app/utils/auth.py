from functools import wraps

from flask_jwt_extended import get_jwt_identity, jwt_required

from app.services import group_service
from app.utils.errors import NotGroupMemberError


def get_current_user_id():
    return int(get_jwt_identity())


def require_group_member(fn):
    @wraps(fn)
    @jwt_required()
    def wrapper(*args, **kwargs):
        group_id = kwargs.get("group_id")
        user_id = get_current_user_id()

        group = group_service.get_group(group_id)

        is_member = any(member.user_id == user_id for member in group.members)
        if not is_member:
            raise NotGroupMemberError("You are not a member of this group")

        return fn(*args, **kwargs)

    return wrapper
