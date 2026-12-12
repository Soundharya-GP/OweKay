from sqlalchemy import func

from app.extensions import db
from app.models.activity import Activity
from app.models.expense import Expense
from app.models.expense_split import ExpenseSplit


def add_expense_with_splits(expense, splits, activity):
    try:
        db.session.add(expense)
        db.session.flush()  # Gets expense.id within the same transaction

        for split in splits:
            split.expense_id = expense.id
            db.session.add(split)

        db.session.add(activity)
        db.session.commit()
        return expense
    except Exception:
        db.session.rollback()
        raise


def find_by_group(group_id):
    return (
        Expense.query.filter_by(group_id=group_id)
        .order_by(Expense.created_at.desc(), Expense.id.desc())
        .all()
    )


def get_total_paid_by_group(group_id):
    rows = (
        db.session.query(
            Expense.paid_by,
            func.sum(Expense.amount_paise).label("total_paid"),
        )
        .filter(Expense.group_id == group_id)
        .group_by(Expense.paid_by)
        .all()
    )
    return {row.paid_by: int(row.total_paid) for row in rows}


def get_total_owed_by_group(group_id):
    rows = (
        db.session.query(
            ExpenseSplit.user_id,
            func.sum(ExpenseSplit.share_paise).label("total_owed"),
        )
        .join(Expense, ExpenseSplit.expense_id == Expense.id)
        .filter(Expense.group_id == group_id)
        .group_by(ExpenseSplit.user_id)
        .all()
    )
    return {row.user_id: int(row.total_owed) for row in rows}


def get_category_summary_by_group(group_id):
    category_expr = func.coalesce(
        func.nullif(Expense.category, ""), "other"
    ).label("category")
    total_expr = func.sum(Expense.amount_paise).label("total_paise")
    count_expr = func.count().label("expense_count")

    rows = (
        db.session.query(category_expr, total_expr, count_expr)
        .filter(Expense.group_id == group_id)
        .group_by(category_expr)
        .order_by(total_expr.desc())
        .all()
    )
    return [
        {
            "category": row.category,
            "total_paise": int(row.total_paise),
            "expense_count": int(row.expense_count),
        }
        for row in rows
    ]


def get_pairwise_debts_by_group(group_id):
    return (
        db.session.query(
            Expense.paid_by,
            ExpenseSplit.user_id,
            ExpenseSplit.share_paise,
        )
        .join(Expense, ExpenseSplit.expense_id == Expense.id)
        .filter(
            Expense.group_id == group_id,
            ExpenseSplit.user_id != Expense.paid_by,
        )
        .all()
    )
