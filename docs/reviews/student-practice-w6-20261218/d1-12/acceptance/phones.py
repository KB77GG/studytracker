"""Bearer tokens of two synthetic students, so that the driver can answer for their phones."""


def run(app, manifest):
    from api.auth_utils import issue_token
    from models import User, db

    tokens = {}
    with app.app_context():
        assert "w6-d0-env-" in str(db.engine.url.database)
        for key in ("b", "c"):  # c is a student without the desktop app
            user = db.session.get(User, manifest["pwa1"]["users"][key]["id"])
            user.wechat_openid = f"synthetic-phone-{key}"
            tokens[key] = issue_token(user)[1]
    return tokens
