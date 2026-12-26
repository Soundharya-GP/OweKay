from functools import wraps
from urllib.parse import urlparse

from flask import (
    Blueprint,
    flash,
    redirect,
    render_template,
    request,
    session,
    url_for,
)

from app.services import auth_service, balance_service, group_service, user_service
from app.services.auth_service import InvalidCredentialsError
from app.services.group_service import GroupNotFoundError
from app.services.user_service import EmailAlreadyExistsError, PasswordWeakError

web_bp = Blueprint("web", __name__)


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
    try:
        group = group_service.get_group(group_id)
    except GroupNotFoundError:
        return (
            render_template(
                "error.html",
                code=404,
                title="Group not found",
                message="That group does not exist.",
            ),
            404,
        )

    if not any(m.user_id == user_id for m in group.members):
        return (
            render_template(
                "error.html",
                code=403,
                title="Access denied",
                message="You are not a member of this group.",
            ),
            403,
        )

    return render_template("group_placeholder.html", group=group)
