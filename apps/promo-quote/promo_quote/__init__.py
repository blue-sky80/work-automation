"""판촉물 업체용 거래처·제품·견적(버전관리)·일정·제안서 웹앱."""

from __future__ import annotations

import os
from datetime import date
from pathlib import Path

import click
from flask import Flask, jsonify, render_template, request

from . import db as db_module
from . import repository
from .scheduling import SCOPE_LABELS, STAGES, STATUSES
from .validation import QUOTE_STATUSES

DEFAULT_DATABASE = Path(__file__).resolve().parent.parent / "data" / "promo_quote.db"


def comma(value) -> str:
    if value is None or value == "":
        return "-"
    try:
        return f"{int(value):,}"
    except (TypeError, ValueError):
        return str(value)


def won(value) -> str:
    text = comma(value)
    return text if text == "-" else f"{text}원"


def date_dot(value) -> str:
    text = "" if value is None else str(value).strip()
    if not text:
        return "-"
    try:
        parsed = date.fromisoformat(text[:10])
    except ValueError:
        return text
    return parsed.strftime("%Y.%m.%d")


def draft_totals(draft: dict) -> dict:
    """작성 중인 견적 폼의 미리보기 합계(오류가 있으면 0)."""
    from . import pricing

    items = [
        item
        for item in (draft.get("items") or [])
        if any(str(item.get(key) or "").strip() for key in ("name", "spec", "unit_price"))
    ]
    extras = [
        extra
        for extra in (draft.get("extras") or [])
        if str(extra.get("label") or "").strip() or str(extra.get("amount") or "").strip()
    ]
    try:
        return pricing.calculate(items, extras)
    except Exception:  # 미리보기이므로 계산 불가 시 0으로 표시
        return {
            "items": [],
            "extras": [],
            "item_total": 0,
            "extra_total": 0,
            "supply_total": 0,
            "vat_total": 0,
            "grand_total": 0,
        }


def create_app(test_config: dict | None = None) -> Flask:
    app = Flask(__name__)
    app.config.from_mapping(
        SECRET_KEY=os.environ.get("PROMO_QUOTE_SECRET_KEY", "promo-quote-dev-secret"),
        DATABASE=os.environ.get("PROMO_QUOTE_DATABASE") or str(DEFAULT_DATABASE),
        MAX_CONTENT_LENGTH=8 * 1024 * 1024,
    )
    if test_config:
        app.config.update(test_config)
    app.json.ensure_ascii = False

    db_module.init_app(app)

    from .views import pages
    from .api import api

    app.register_blueprint(pages)
    app.register_blueprint(api)

    app.add_template_filter(comma, "comma")
    app.add_template_filter(won, "won")
    app.add_template_filter(date_dot, "date_dot")

    @app.context_processor
    def inject_globals():
        return {
            "quote_statuses": QUOTE_STATUSES,
            "stages": STAGES,
            "schedule_statuses": STATUSES,
            "scope_labels": SCOPE_LABELS,
            "today_text": date.today().isoformat(),
            "draft_totals": draft_totals,
        }

    def _wants_json() -> bool:
        return request.path.startswith("/api/") or request.path.endswith(".json")

    @app.errorhandler(repository.NotFound)
    def handle_not_found(exc):
        if _wants_json():
            return jsonify({"ok": False, "error": "not_found", "message": str(exc)}), 404
        return render_template("error.html", code=404, message=str(exc)), 404

    @app.errorhandler(repository.Conflict)
    def handle_conflict(exc):
        if _wants_json():
            return jsonify({"ok": False, "error": "conflict", "message": str(exc)}), 409
        return render_template("error.html", code=409, message=str(exc)), 409

    @app.errorhandler(404)
    def handle_404(exc):
        if _wants_json():
            return jsonify({"ok": False, "error": "not_found", "message": "요청한 경로를 찾을 수 없습니다."}), 404
        return render_template("error.html", code=404, message="페이지를 찾을 수 없습니다."), 404

    @app.errorhandler(413)
    def handle_413(exc):
        if _wants_json():
            return jsonify({"ok": False, "error": "too_large", "message": "업로드 용량이 너무 큽니다."}), 413
        return render_template("error.html", code=413, message="업로드 용량이 너무 큽니다."), 413

    @app.cli.command("init-db")
    def init_db_command() -> None:
        """빈 데이터베이스에 테이블을 만듭니다."""
        db_module.init_db()
        click.echo(f"데이터베이스를 준비했습니다: {app.config['DATABASE']}")

    @app.cli.command("seed-demo")
    def seed_demo_command() -> None:
        """화면 확인용 예제 데이터를 넣습니다(빈 DB일 때만)."""
        from .demo import seed_demo

        with app.app_context():
            created = seed_demo(db_module.get_db())
        click.echo("예제 데이터를 넣었습니다." if created else "이미 데이터가 있어 예제를 넣지 않았습니다.")

    @app.cli.command("routes")
    def routes_command() -> None:  # pragma: no cover - 수동 확인용
        """등록된 URL 목록을 출력합니다."""
        for rule in sorted(app.url_map.iter_rules(), key=lambda item: str(item)):
            click.echo(f"{','.join(sorted(rule.methods - {'HEAD', 'OPTIONS'})):18} {rule}")

    return app
