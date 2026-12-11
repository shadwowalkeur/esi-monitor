name: ESI News Monitor

on:
  schedule:
    - cron: "*/15 * * * *"   # كل 15 دقيقة (الفاصل لا يتأثر بالمنطقة الزمنية)
  workflow_dispatch:          # تشغيل يدوي من تبويب Actions

permissions:
  contents: write             # لحفظ seen.json في المستودع

concurrency:
  group: esi-monitor          # يمنع تداخل تشغيلين
  cancel-in-progress: false

jobs:
  check:
    runs-on: ubuntu-latest
    timeout-minutes: 5
    env:
      TZ: Africa/Algiers
      TELEGRAM_BOT_TOKEN: ${{ secrets.TELEGRAM_BOT_TOKEN }}
      TELEGRAM_CHAT_ID: ${{ secrets.TELEGRAM_CHAT_ID }}
    steps:
      - uses: actions/checkout@v4

      - uses: actions/setup-python@v5
        with:
          python-version: "3.12"

      - name: Install dependencies
        run: pip install requests beautifulsoup4 lxml

      - name: Run monitor
        run: python esi_monitor.py

      - name: Save state
        run: |
          git config user.name "esi-monitor-bot"
          git config user.email "esi-monitor-bot@users.noreply.github.com"
          git add seen.json
          if git diff --cached --quiet; then
            echo "No state change"
          else
            git commit -m "update seen posts [skip ci]"
            git pull --rebase
            git push
          fi
