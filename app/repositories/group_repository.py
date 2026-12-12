from app.extensions import db
from app.models.activity import Activity
from app.models.group import Group
from app.models.group_member import GroupMember


def create_group_with_creator(name, created_by, activity_message):
    try:
        group = Group(name=name, created_by=created_by)
        db.session.add(group)
        db.session.flush()  # Assigns group.id within the same transaction

        member = GroupMember(group_id=group.id, user_id=created_by)
        db.session.add(member)

        activity = Activity(
            group_id=group.id,
            user_id=created_by,
            message=activity_message,
        )
        db.session.add(activity)

        db.session.commit()
        return group
    except Exception:
        db.session.rollback()
        raise


def find_by_id(group_id):
    return db.session.get(Group, group_id)


def find_groups_by_user(user_id):
    return (
        Group.query.join(GroupMember, Group.id == GroupMember.group_id)
        .filter(GroupMember.user_id == user_id)
        .order_by(Group.id.asc())
        .all()
    )


def find_member(group_id, user_id):
    return GroupMember.query.filter_by(
        group_id=group_id, user_id=user_id
    ).first()


def add_member(member, activity):
    try:
        db.session.add(member)
        db.session.add(activity)
        db.session.commit()
        return member
    except Exception:
        db.session.rollback()
        raise
