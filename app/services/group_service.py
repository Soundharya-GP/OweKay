from sqlalchemy.exc import IntegrityError

from app.models.activity import Activity
from app.models.group_member import GroupMember
from app.repositories import group_repository
from app.services import user_service
from app.services.user_service import UserNotFoundError


class GroupNotFoundError(Exception):
    pass


class AlreadyMemberError(Exception):
    pass


def create_group(name, created_by):
    if not isinstance(name, str) or not name.strip():
        raise ValueError("Group name is required")

    clean_name = name.strip()
    creator = user_service.get_user(created_by)
    activity_message = f"{creator.name} created the group {clean_name}"
    return group_repository.create_group_with_creator(
        clean_name, created_by, activity_message
    )


def get_group(group_id):
    group = group_repository.find_by_id(group_id)
    if group is None:
        raise GroupNotFoundError("Group not found")
    return group


def get_user_groups(user_id):
    return group_repository.find_groups_by_user(user_id)


def add_member(group_id, user_id):
    get_group(group_id)
    user = user_service.get_user(user_id)

    existing = group_repository.find_member(group_id, user_id)
    if existing is not None:
        raise AlreadyMemberError("User is already a member of this group")

    member = GroupMember(group_id=group_id, user_id=user_id)
    activity = Activity(
        group_id=group_id,
        user_id=user_id,
        message=f"{user.name} joined the group",
    )
    try:
        return group_repository.add_member(member, activity)
    except IntegrityError:
        raise AlreadyMemberError("User is already a member of this group")
