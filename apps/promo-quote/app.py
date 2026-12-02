"""로컬 실행 진입점.

    python app.py            # http://127.0.0.1:5001
    flask --app app seed-demo
"""

from __future__ import annotations

import os

from promo_quote import create_app

app = create_app()

if __name__ == "__main__":
    app.run(
        host=os.environ.get("HOST", "127.0.0.1"),
        port=int(os.environ.get("PORT", "5001")),
        debug=os.environ.get("FLASK_DEBUG") == "1",
    )
