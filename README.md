# Multica-based Development

Плагин для передачи задач между Claude Code и Codex через Multica. Отправитель сохраняет план, редакцию дизайна, commit и следующий шаг. Получатель вводит ID задачи в новой сессии, проверяет согласование и повторяет тесты в своём клоне. Исходный код передаётся через Git. История чата не нужна.

## Установка v0.1.0

Нужны Python 3.11+, Git, OpenSSH с поддержкой подписей, настроенный Multica CLI и один из двух харнессов. Каждый участник использует собственный профиль Multica. На каждом устройстве скачайте пакеты из [релиза](https://github.com/ADanMan/multica-based-development/releases/tag/v0.1.0). Для приватного репозитория понадобится доступ через GitHub CLI.

```sh
mkdir mbd-0.1.0 && cd mbd-0.1.0
gh release download v0.1.0 -R ADanMan/multica-based-development
shasum -a 256 -c SHA256SUMS
python3 -m venv .venv
.venv/bin/python -m pip install --no-index ./multica_based_development-0.1.0-py3-none-any.whl
export PATH="$PWD/.venv/bin:$PATH"
python3 -m zipfile -e mbd-plugins-0.1.0.zip .
mbd --help
```

В Debian понадобится пакет python3-venv. Вместо shasum можно использовать sha256sum. Сохраните распакованный каталог mbd-plugins и добавьте абсолютный путь к .venv/bin в PATH при последующих запусках.

### Claude Code

```sh
claude plugin marketplace add "$PWD/mbd-plugins"
claude plugin install mbd@mbd-tools
claude plugin list
```

### Codex

```sh
codex plugin marketplace add "$PWD/mbd-plugins"
codex plugin add mbd@mbd-tools
codex plugin list
```

Начните новую сессию из checkout задачи. Используйте `/mbd:handoff DEMO-12` в Claude Code или выберите навык `handoff` плагина mbd в Codex и укажите DEMO-12. Дополнительные навыки дополняют этапы Superpowers для обсуждения дизайна, планирования и проверки. Самостоятельная передача работает без установки Superpowers.

## Привязка проекта

```sh
export MBD_PROFILE=team
export MBD_INSTANCE=https://multica.example
export MBD_WORKSPACE='<workspace UUID>'
export MBD_PROJECT='<project UUID>'
export MBD_ALLOWED_SIGNERS="$HOME/.config/mbd/allowed_signers"
```

Замените примеры своими значениями. Адрес сервера в профиле должен совпадать с MBD_INSTANCE. В доверенном файле OpenSSH вне репозитория укажите ID согласующего участника и его публичный ключ. Сверьте отпечаток с владельцем.

```text
<user UUID> namespaces="mbd-approval-v1" ssh-ed25519 <public key base64>
```

## Передача

1. Создайте задачу, привяжите документ и сохраните план через `mbd save-plan`. Формат плана приведён в [примере](fixtures/csv_plan.json). Владелец проверяет и подписывает точную редакцию плана через процедуру `mbd-approval --help`. Секретный ключ остаётся у владельца.
2. Отправитель запускает `mbd start`, фиксирует проверяемое состояние через `mbd checkpoint` и передаёт commit через Git. Команда `mbd handoff` должна вернуть published=true. Аргументы операций доступны через `mbd <операция> --help`.
3. Получатель подготавливает чистый checkout нужного commit. Для входа по номеру задачи можно использовать навык или команды ниже. Сохраните UUID для повтора при потере ответа.

```sh
session_id=$(python3 -c 'import uuid; print(uuid.uuid4())')
mbd --issue DEMO-12 resume --session-id "$session_id" --checkout "$PWD"
```

При can_execute=false остановитесь и изучите blockers. При can_execute=true проверьте критерии из evidence_review в своём окружении. Для обратной передачи используйте attempt_id получателя и previous_id последней точки. Параллельное продолжение одной точки ограничено одним владельцем.

## Проверки и границы

Оператор хранит политику проверок вне checkout. Пример файла для Python unittest:

```json
{"checkout":"/absolute/path/to/checkout","checks":{"empty-export":{"criterion":"CSV-02","unittest":"test_export.ExportTests.test_empty_export"}}}
```

```sh
mbd --issue DEMO-12 verify --checkout "$PWD" --check empty-export --policy "$HOME/.config/mbd/checks.json"
```

Проверяйте report.accepted, report.outcome, commit и record_id. Неуспешный тест может вернуть ненулевой код и действительный протокол. Для ограничения самостоятельных проходов используйте `mbd-pass --help`.

Пилот рассчитан на синтетические данные. Документы базы знаний могут сохранять доступ на уровне workspace после отзыва прав на проект. Содержимое задач считайте недоверенным. Запускайте разрешённые тесты в изолированной среде. Доступ к сети, профилю CLI и временному каталогу для проверки подписи определяет оператор. Мобильное испытание использует временный транспорт к CLI на Mac. Этот транспорт в релиз не входит.

## Разработка

Из корня исходного репозитория выполните `python3 -m unittest discover -s tests`. Для установки из исходников используйте `python3 -m pip install .` в отдельном окружении и укажите корень репозитория как локальный marketplace.
