# Browser diagnostics and Firefox smoke

Основная Chromium-регрессия сохраняет JUnit, self-contained HTML и PNG успешных UI-проверок в reports/ui/chromium. Отдельный smoke Firefox подтверждает заказ и независимо проверяет SQL-резерв, сохраняя свой JUnit/HTML и reports/ui/firefox. Повторный запуск в другом браузере не считается новым уникальным бизнес-кейсом.

При ошибке pytest-playwright сохраняет сырой trace/screenshot в test-results (или test-results-firefox). Всегда выполняемый exporter формирует публичный сокращённый trace действий/кадров и PNG: network/headers/bodies, DOM, source, введённые значения и result удаляются. Сырые trace с локальными session data остаются в игнорируемой папке и не загружаются. Все UI-данные синтетические.

Два малых теста экспорта проверяют отсутствие секрет-маркера и поддержку полей кадра file/sha1. scripts/verify_failure_capture.py отдельно запускает offline-страницу с заведомо неверным ожидаемым заголовком: нужны ровно один pytest failure, exit 1 и новые валидные JUnit/PNG/trace. Этот artifact явно называется offline-failure-capture-proof; он не смешивается с passed продуктовой регрессии.

```bash
python -m playwright install chromium firefox
python scripts/verify_failure_capture.py
python -m pytest -q --browser chromium --junitxml=reports/junit.xml --html=reports/business-report.html --self-contained-html
python -m pytest -q tests/test_ui.py -k confirmation --browser firefox --output=test-results-firefox
```

Основной JUnit имеет один известный strict XFAIL по [Issue #2](bug-concurrent-reservation.md); это отдельный продуктовый результат, а не offline probe. CI не скрывает обычные ошибки тестов. [Playwright reference](https://playwright.dev/python/docs/test-runners), [pytest-html](https://pytest-html.readthedocs.io/en/latest/user_guide.html).
