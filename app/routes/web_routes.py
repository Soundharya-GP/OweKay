from functools import wraps
from urllib.parse import urlparse
import uuid

from flask import (
    Blueprint,
    flash,
    redirect,
    render_template,
    request,
    session,
    url_for,
)

from app.repositories import user_repository
from app.services import (
    activity_service,
    auth_service,
    balance_service,
    cross_group_service,
    expense_service,
    group_service,
    settle_up_service,
    settlement_service,
    user_service,
)
from app.services.auth_service import InvalidCredentialsError
from app.services.expense_service import (
    InvalidAmountError,
    InvalidSplitError,
    InvalidSplitTypeError,
    PayerNotMemberError,
)
from app.services.group_service import (
    AlreadyMemberError,
    GroupNotFoundError,
)
from app.services.settlement_service import (
    IdempotencyConflictError,
    InvalidSettlementError,
    InvalidStateTransitionError,
    NotSettlementReceiverError,
    SettlementNotFoundError,
)
from app.services.settlement_states import CONFIRMED, PENDING, REJECTED
from app.services.user_service import (
    EmailAlreadyExistsError,
    PasswordWeakError,
    UserNotFoundError,
)
from app.utils.money import parse_rupees_to_paise

web_bp = Blueprint("web", __name__)

CATEGORIES = ["food", "travel", "rent", "utilities", "entertainment", "other"]


def _is_safe_next_url(target):
    if not target or not isinstance(target, str):
        return False
    parsed = urlparse(target)
    return (
        parsed.scheme == ""
        and parsed.netloc == ""
        and target.startswith("/")
        and not target.startswith("//")
        and "\\" not in target
    )


def login_required_web(fn):
    @wraps(fn)
    def wrapper(*args, **kwargs):
        if "user_id" not in session:
            next_path = request.path
            if request.query_string:
                next_path = f"{request.path}?{request.query_string.decode('utf-8', errors='ignore')}"
            return redirect(url_for("web.login", next=next_path))
        return fn(*args, **kwargs)

    return wrapper


def _load_member_group(group_id, user_id):
    try:
        group = group_service.get_group(group_id)
    except GroupNotFoundError:
        return None, (
            render_template(
                "error.html",
                code=404,
                title="Group not found",
                message="That group does not exist.",
            ),
            404,
        )

    if not any(m.user_id == user_id for m in group.members):
        return None, (
            render_template(
                "error.html",
                code=403,
                title="Access denied",
                message="You are not a member of this group.",
            ),
            403,
        )
    return group, None


def _build_pending_list(group_id, member_names):
    rows = settlement_service.list_settlements(group_id, status=PENDING)
    return [
        {
            "id": s.id,
            "from_user_id": s.from_user_id,
            "from_name": member_names.get(s.from_user_id, s.from_user.name),
            "to_user_id": s.to_user_id,
            "to_name": member_names.get(s.to_user_id, s.to_user.name),
            "amount_paise": s.amount_paise,
            "utr_ref": s.utr_ref,
            "batch_id": s.batch_id,
            "created_at": s.created_at,
        }
        for s in rows
    ]


@web_bp.route("/login", methods=["GET", "POST"])
def login():
    next_url = request.args.get("next") or request.form.get("next") or ""
    if request.method == "POST":
        email = (request.form.get("email") or "").strip()
        password = request.form.get("password") or ""

        if not email or not password:
            flash("Email and password are required.", "error")
            return render_template("login.html", email=email, next_url=next_url), 400

        try:
            result = auth_service.login_user(email, password)
        except InvalidCredentialsError:
            flash("Invalid email or password", "error")
            return render_template("login.html", email=email, next_url=next_url), 401

        session.clear()
        session["user_id"] = result["user"]["id"]
        if _is_safe_next_url(next_url):
            return redirect(next_url)
        return redirect(url_for("web.dashboard"))

    return render_template("login.html", email="", next_url=next_url)


@web_bp.route("/register", methods=["GET", "POST"])
def register():
    if request.method == "POST":
        name = (request.form.get("name") or "").strip()
        email = (request.form.get("email") or "").strip().lower()
        password = request.form.get("password") or ""

        if not name or not email or not password:
            flash("Name, email, and password are required.", "error")
            return render_template("register.html", name=name, email=email), 400

        try:
            user = user_service.register_user(name, email, password)
        except (EmailAlreadyExistsError, PasswordWeakError) as err:
            flash(str(err), "error")
            return render_template("register.html", name=name, email=email), 400

        session.clear()
        session["user_id"] = user.id
        flash("Account created! Welcome to OweKay.", "success")
        return redirect(url_for("web.dashboard"))

    return render_template("register.html", name="", email="")


@web_bp.route("/logout", methods=["POST"])
def logout():
    session.clear()
    flash("You have been logged out.", "success")
    return redirect(url_for("web.login"))


@web_bp.route("/", methods=["GET"])
@login_required_web
def dashboard():
    user_id = session["user_id"]
    groups = group_service.get_user_groups(user_id)

    group_cards = []
    you_owe_paise = 0
    you_are_owed_paise = 0

    for group in groups:
        bal_data = balance_service.get_group_balances(group.id)
        my_entry = next(
            (b for b in bal_data["balances"] if b["user_id"] == user_id),
            None,
        )
        my_net = my_entry["net_paise"] if my_entry else 0
        if my_net < 0:
            you_owe_paise += abs(my_net)
        elif my_net > 0:
            you_are_owed_paise += my_net

        group_cards.append(
            {
                "id": group.id,
                "name": group.name,
                "member_count": len(group.members),
                "my_net_paise": my_net,
            }
        )

    return render_template(
        "dashboard.html",
        groups=group_cards,
        you_owe_paise=you_owe_paise,
        you_are_owed_paise=you_are_owed_paise,
    )


@web_bp.route("/groups", methods=["POST"])
@login_required_web
def create_group_web():
    name = (request.form.get("name") or "").strip()
    if not name:
        flash("Group name is required.", "error")
        return redirect(url_for("web.dashboard"))

    try:
        group_service.create_group(name, session["user_id"])
    except ValueError as err:
        flash(str(err), "error")
        return redirect(url_for("web.dashboard"))

    flash(f'Group "{name}" created.', "success")
    return redirect(url_for("web.dashboard"))


@web_bp.route("/groups/<int:group_id>", methods=["GET"])
@login_required_web
def group_detail(group_id):
    user_id = session["user_id"]
    group, err_resp = _load_member_group(group_id, user_id)
    if err_resp is not None:
        return err_resp

    member_names = {m.user_id: m.user.name for m in group.members}
    balances_data = balance_service.get_group_balances(group_id)
    expenses = expense_service.get_group_expenses(group_id)
    activities = activity_service.get_group_activity(group_id, limit=10)
    summary = expense_service.get_group_summary(group_id)
    pending_settlements = _build_pending_list(group_id, member_names)

    return render_template(
        "group.html",
        group=group,
        me_id=user_id,
        members=sorted(group.members, key=lambda m: m.user_id),
        member_names=member_names,
        balances=balances_data["balances"],
        expenses=expenses,
        pending_settlements=pending_settlements,
        activities=activities,
        summary=summary,
        categories=CATEGORIES,
    )


@web_bp.route("/groups/<int:group_id>/members", methods=["POST"])
@login_required_web
def add_member_web(group_id):
    user_id = session["user_id"]
    group, err_resp = _load_member_group(group_id, user_id)
    if err_resp is not None:
        return err_resp

    email = (request.form.get("email") or "").strip().lower()
    if not email:
        flash("Email is required.", "error")
        return redirect(url_for("web.group_detail", group_id=group_id))

    target = user_repository.find_by_email(email)
    if target is None:
        flash("No user found with that email.", "error")
        return redirect(url_for("web.group_detail", group_id=group_id))

    try:
        group_service.add_member(group_id, target.id)
    except (AlreadyMemberError, UserNotFoundError, GroupNotFoundError) as err:
        flash(str(err), "error")
        return redirect(url_for("web.group_detail", group_id=group_id))

    flash(f"{target.name} added to {group.name}.", "success")
    return redirect(url_for("web.group_detail", group_id=group_id))


@web_bp.route("/groups/<int:group_id>/expenses", methods=["POST"])
@login_required_web
def add_expense_web(group_id):
    user_id = session["user_id"]
    group, err_resp = _load_member_group(group_id, user_id)
    if err_resp is not None:
        return err_resp

    description = (request.form.get("description") or "").strip()
    raw_amount = request.form.get("amount") or ""
    category = (request.form.get("category") or "other").strip()
    split_type = (request.form.get("split_type") or "equal").strip()
    raw_paid_by = request.form.get("paid_by")

    if not description:
        flash("Description is required.", "error")
        return redirect(url_for("web.group_detail", group_id=group_id))

    try:
        amount_paise = parse_rupees_to_paise(raw_amount)
    except ValueError as err:
        flash(str(err), "error")
        return redirect(url_for("web.group_detail", group_id=group_id))

    try:
        paid_by = int(raw_paid_by) if raw_paid_by else user_id
    except ValueError:
        flash("Invalid payer selected.", "error")
        return redirect(url_for("web.group_detail", group_id=group_id))

    splits = None
    if split_type == "exact":
        splits = []
        for member in group.members:
            val = (request.form.get(f"split_{member.user_id}") or "").strip()
            if val:
                try:
                    share_paise = parse_rupees_to_paise(val)
                except ValueError:
                    flash(
                        f"Invalid exact share for {member.user.name}.", "error"
                    )
                    return redirect(url_for("web.group_detail", group_id=group_id))
                splits.append(
                    {"user_id": member.user_id, "share_paise": share_paise}
                )
    elif split_type == "percentage":
        splits = []
        for member in group.members:
            val = (request.form.get(f"split_{member.user_id}") or "").strip()
            if val:
                try:
                    percent = int(val)
                except ValueError:
                    flash(
                        f"Percentage for {member.user.name} must be a whole number.",
                        "error",
                    )
                    return redirect(url_for("web.group_detail", group_id=group_id))
                splits.append(
                    {"user_id": member.user_id, "percent": percent}
                )

    try:
        expense_service.add_expense(
            group_id=group_id,
            paid_by=paid_by,
            description=description,
            amount_paise=amount_paise,
            category=category,
            split_type=split_type,
            splits=splits,
        )
    except (
        InvalidAmountError,
        InvalidSplitError,
        InvalidSplitTypeError,
        PayerNotMemberError,
        GroupNotFoundError,
    ) as err:
        flash(str(err), "error")
        return redirect(url_for("web.group_detail", group_id=group_id))

    flash(f'Expense "{description}" added.', "success")
    return redirect(url_for("web.group_detail", group_id=group_id))


@web_bp.route("/groups/<int:group_id>/settle-up", methods=["GET"])
@login_required_web
def group_settle_up(group_id):
    user_id = session["user_id"]
    group, err_resp = _load_member_group(group_id, user_id)
    if err_resp is not None:
        return err_resp

    member_names = {m.user_id: m.user.name for m in group.members}
    plan = settle_up_service.get_settle_up_plan(group_id)
    pending_settlements = _build_pending_list(group_id, member_names)

    payments = []
    for p in plan["payments"]:
        item = dict(p)
        item["idempotency_key"] = str(uuid.uuid4())
        payments.append(item)

    return render_template(
        "settle_up.html",
        group=group,
        me_id=user_id,
        before_count=plan["before_count"],
        after_count=plan["after_count"],
        payments=payments,
        pending_settlements=pending_settlements,
    )


@web_bp.route("/groups/<int:group_id>/settlements", methods=["POST"])
@login_required_web
def create_settlement_web(group_id):
    user_id = session["user_id"]
    _, err_resp = _load_member_group(group_id, user_id)
    if err_resp is not None:
        return err_resp

    idempotency_key = (request.form.get("idempotency_key") or "").strip()
    raw_to = request.form.get("to_user_id")
    raw_amount = request.form.get("amount_paise")
    utr_ref = request.form.get("utr_ref")

    try:
        to_user_id = int(raw_to)
        amount_paise = int(raw_amount)
    except (TypeError, ValueError):
        flash("Invalid settlement details.", "error")
        return redirect(url_for("web.group_settle_up", group_id=group_id))

    try:
        _, created = settlement_service.record_settlement(
            group_id=group_id,
            from_user_id=user_id,
            to_user_id=to_user_id,
            amount_paise=amount_paise,
            idempotency_key=idempotency_key,
            utr_ref=utr_ref,
        )
    except (
        InvalidSettlementError,
        IdempotencyConflictError,
        GroupNotFoundError,
    ) as err:
        flash(str(err), "error")
        return redirect(url_for("web.group_settle_up", group_id=group_id))

    if created:
        flash("Marked as paid — waiting for receiver to confirm.", "success")
    else:
        flash("Already recorded (duplicate submission ignored).", "success")
    return redirect(url_for("web.group_settle_up", group_id=group_id))


def _resolve_settlement_web(group_id, settlement_id, target_status):
    user_id = session["user_id"]
    _, err_resp = _load_member_group(group_id, user_id)
    if err_resp is not None:
        return err_resp

    next_url = request.form.get("next") or ""
    redirect_to = (
        next_url
        if _is_safe_next_url(next_url)
        else url_for("web.group_detail", group_id=group_id)
    )

    try:
        settlement_service.resolve_settlement(
            group_id=group_id,
            settlement_id=settlement_id,
            actor_user_id=user_id,
            target_status=target_status,
        )
    except (SettlementNotFoundError, NotSettlementReceiverError) as err:
        flash(str(err), "error")
        return redirect(redirect_to)
    except InvalidStateTransitionError as err:
        flash(str(err), "error")
        return redirect(redirect_to)

    verb = "confirmed" if target_status == CONFIRMED else "rejected"
    flash(f"Settlement {verb}.", "success")
    return redirect(redirect_to)


@web_bp.route(
    "/groups/<int:group_id>/settlements/<int:settlement_id>/confirm",
    methods=["POST"],
)
@login_required_web
def confirm_settlement_web(group_id, settlement_id):
    return _resolve_settlement_web(group_id, settlement_id, CONFIRMED)


@web_bp.route(
    "/groups/<int:group_id>/settlements/<int:settlement_id>/reject",
    methods=["POST"],
)
@login_required_web
def reject_settlement_web(group_id, settlement_id):
    return _resolve_settlement_web(group_id, settlement_id, REJECTED)


@web_bp.route("/settle-up-all", methods=["GET"])
@login_required_web
def settle_up_all_page():
    user_id = session["user_id"]
    summary = cross_group_service.get_cross_group_summary(user_id)
    pending_batches = cross_group_service.get_pending_batches_for_user(user_id)

    counterparties = []
    for cp in summary["counterparties"]:
        item = dict(cp)
        item["idempotency_key"] = str(uuid.uuid4())
        counterparties.append(item)

    return render_template(
        "settle_up_all.html",
        counterparties=counterparties,
        total_before=summary["total_payments_before"],
        total_after=summary["total_payments_after"],
        waiting_for_me=pending_batches["waiting_for_me"],
        started_by_me=pending_batches["started_by_me"],
    )


@web_bp.route("/settle-up-all", methods=["POST"])
@login_required_web
def settle_up_all_submit():
    user_id = session["user_id"]
    idempotency_key = (request.form.get("idempotency_key") or "").strip()
    raw_cp = request.form.get("counterparty_user_id")

    try:
        counterparty_user_id = int(raw_cp)
    except (TypeError, ValueError):
        flash("Invalid counterparty selected.", "error")
        return redirect(url_for("web.settle_up_all_page"))

    try:
        result = cross_group_service.execute_cross_group_settlement(
            me_id=user_id,
            counterparty_user_id=counterparty_user_id,
            idempotency_key=idempotency_key,
        )
    except (
        InvalidSettlementError,
        IdempotencyConflictError,
        InvalidStateTransitionError,
        UserNotFoundError,
    ) as err:
        flash(str(err), "error")
        return redirect(url_for("web.settle_up_all_page"))

    if result["created"]:
        flash(
            "Cross-group settlement created — waiting for confirmation.",
            "success",
        )
    else:
        flash("Already created (duplicate submission ignored).", "success")
    return redirect(url_for("web.settle_up_all_page"))


def _resolve_batch_web(batch_id, target_status):
    user_id = session["user_id"]
    try:
        cross_group_service.resolve_cross_group_batch(
            me_id=user_id,
            batch_id=batch_id,
            target_status=target_status,
        )
    except (
        SettlementNotFoundError,
        NotSettlementReceiverError,
        InvalidStateTransitionError,
    ) as err:
        flash(str(err), "error")
        return redirect(url_for("web.settle_up_all_page"))

    verb = "confirmed" if target_status == CONFIRMED else "rejected"
    flash(f"Cross-group batch {verb}.", "success")
    return redirect(url_for("web.settle_up_all_page"))


@web_bp.route("/settle-up-all/<batch_id>/confirm", methods=["POST"])
@login_required_web
def confirm_batch_web(batch_id):
    return _resolve_batch_web(batch_id, CONFIRMED)


@web_bp.route("/settle-up-all/<batch_id>/reject", methods=["POST"])
@login_required_web
def reject_batch_web(batch_id):
    return _resolve_batch_web(batch_id, REJECTED)


@web_bp.route("/profile", methods=["GET", "POST"])
@login_required_web
def profile():
    user_id = session["user_id"]
    user = user_service.get_user(user_id)

    if request.method == "POST":
        upi_id = request.form.get("upi_id")
        try:
            user_service.update_upi_id(user_id, upi_id)
        except ValueError as err:
            flash(str(err), "error")
            return render_template("profile.html", user=user), 400

        flash("UPI ID saved.", "success")
        return redirect(url_for("web.profile"))

    return render_template("profile.html", user=user)
