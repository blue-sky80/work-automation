"""팀원 관리 — GUI 데스크톱 앱 실행 파일.

실행 방법 (가장 쉬운 순서)
1. 같은 폴더의 ``실행하기.bat`` 을 더블클릭  (Windows)
2. 이 파일(gui_app.py)을 VS Code에서 열고 오른쪽 위 **▷ (재생 버튼)**
3. 터미널에서::

       cd apps/team-manager
       python gui_app.py

데이터는 ``apps/team-manager/data/employees.json`` 한 파일에 저장됩니다.
(인사정보라서 Git에는 올라가지 않습니다. 백업은 그 파일 하나만 복사하면 됩니다.)
"""

from __future__ import annotations

import sys
from pathlib import Path

# `python gui_app.py` 로 실행해도 team_manager 패키지를 찾도록 경로를 잡아 줍니다.
sys.path.insert(0, str(Path(__file__).resolve().parent))

from team_manager.gui import main  # noqa: E402

if __name__ == "__main__":
    raise SystemExit(main())
