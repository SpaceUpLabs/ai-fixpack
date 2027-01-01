# Contributing to AI FixPack

English is the default. Keep the Russian version of each change in the same patch. Use invented examples instead of real conversations, personal data or private files. Never commit `.fixpack/`, downloaded files or access tokens.

1. Reproduce the issue with a small prompt or file. Include what you expected and what you observed.
2. Update the relevant `plugins/ai-fixpack/skills/*/SKILL.md` and both examples if behavior changes. For Lite, edit the JSON catalog in `docs/index.html` and refresh the matching blocks in both READMEs.
3. Run the tests and the build from the repository root.

```sh
python3 -B -m unittest discover -s tests
node --test tests/*.test.mjs
python3 tools/build.py
```

The automated suite exercises the scripts, release contents and builder logic with a simulated DOM. For the optional browser checks, install Playwright for Python, Pillow and Chromium. Set `CHROMIUM` to the browser executable if it differs from `/usr/bin/chromium`. Run `python3 tests/check_image_web.py` and `python3 tests/check_builder_web.py` after the build.

In a compatible assistant, compare [manual examples](docs/examples.md) in fresh conversations with and without the selected rule. Record the model, settings, prompt and observed result, including failures. Do not treat packaging checks as evidence that a model followed instructions.

## Как помочь проекту

Основной язык проекта — английский. Обновляй русский вариант в той же правке. Используй вымышленные примеры. Не включай в репозиторий чужие диалоги, личные данные, ключи или папку `.fixpack/`.

Опиши, как повторить проблему, что ожидалось и что получилось. При изменении поведения обнови файл навыка и примеры на обоих языках. Короткие правила находятся в JSON внутри `docs/index.html`. Обнови их и в обоих README. Запусти команды выше.

Для необязательных проверок в браузере нужны Playwright для Python, Pillow и Chromium. При необходимости укажи путь к браузеру через `CHROMIUM`. После сборки запусти `python3 tests/check_image_web.py` и `python3 tests/check_builder_web.py`.

[Примеры для ручного тестирования](docs/examples.ru.md) проверяй в отдельных новых чатах с включённым и выключенным правилом. Укажи модель, настройки, запрос и наблюдаемый результат. Успешная сборка не гарантирует, что модель всегда выполнит инструкцию.
