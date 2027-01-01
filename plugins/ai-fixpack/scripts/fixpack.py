#!/usr/bin/env python3
"""AI FixPack. Local, explicit operations with no network or third-party packages."""

import argparse
import difflib
import hashlib
import json
import os
from pathlib import Path
import re
import sys
import uuid
from contextlib import contextmanager
from datetime import datetime, timezone

TEXT_LIMIT = 16 * 1024 * 1024
DIFF_LIMIT = 256 * 1024
LANG = "en"


def tr(en, ru):
    return ru if LANG == "ru" else en


class Failure(Exception):
    pass


def require(condition, en, ru):
    if not condition:
        raise Failure(tr(en, ru))


def timestamp():
    return datetime.now(timezone.utc).isoformat(timespec="microseconds")


def visible(text):
    """Keep control sequences from untrusted filenames and text out of terminals."""
    return re.sub(r"[\x00-\x08\x0b-\x1f\x7f-\x9f\u202a-\u202e\u2066-\u2069]",
                  lambda match: ascii(match.group())[1:-1], text)


def regular(path):
    path = Path(path)
    require(not path.is_symlink() and path.is_file(),
            f"Expected a regular file: {path}", f"Нужен обычный файл: {path}")
    return path


def readable_text(path):
    with regular(path).open("rb") as stream:
        raw = stream.read(TEXT_LIMIT + 1)
    require(len(raw) <= TEXT_LIMIT, "Text limit: 16 MiB.", "Лимит текста — 16 МиБ.")
    require(b"\0" not in raw, "Binary input.", "Получен двоичный файл.")
    return raw.decode("utf-8")


@contextmanager
def new_file(path):
    """Exclusive creation. Never remove an existing file after an open failure."""
    path = Path(path)
    fd = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY | getattr(os, "O_BINARY", 0), 0o600)
    try:
        with os.fdopen(fd, "wb") as stream:
            yield stream
    except BaseException:
        path.unlink(missing_ok=True)
        raise


def save(path, text):
    with new_file(path) as output:
        output.write(text.encode("utf-8"))


def digest(path, target=None):
    state = hashlib.sha256()
    size = 0
    with regular(path).open("rb") as source:
        for chunk in iter(lambda: source.read(1024 * 1024), b""):
            state.update(chunk)
            size += len(chunk)
            if target is not None:
                target.write(chunk)
    return {"bytes": size, "sha256": state.hexdigest()}


def folder(store, kind, create=False):
    base = Path(store)
    require(base.name not in ("", ".", ".."), "Select a dedicated store folder.",
            "Укажите отдельную папку для хранилища.")
    directory = base / kind
    for part in (base, directory):
        require(not part.is_symlink(), "Store symlink refused.", "Ссылка вместо папки хранилища.")
        if create:
            part.mkdir(mode=0o700, exist_ok=True)
        require(not part.exists() or part.is_dir(), "Invalid store.", "Некорректное хранилище.")
    return directory


def record(path):
    item = json.loads(readable_text(path))
    require(isinstance(item, dict), "Invalid record.", "Некорректная запись.")
    return item


def snapshot(args):
    source = regular(args.file)
    root = folder(args.store, "snapshots", create=True)
    identity = uuid.uuid4().hex
    meta = {"id": identity, "name": source.name, "created": timestamp(), "note": args.note}
    # The metadata is published only after closing the complete payload.
    blob = root / (identity + ".bin")
    with new_file(blob) as out:
        meta.update(digest(source, out))
    try:
        save(root / (identity + ".json"), json.dumps(meta, ensure_ascii=False))
    except BaseException:
        blob.unlink(missing_ok=True)
        raise
    return meta, tr("Snapshot saved", "Снимок сохранён") + f"  {identity}  SHA-256 {meta['sha256']}"


def metadata(path):
    item = record(path)
    valid = (item.get("id") == path.stem and type(item.get("bytes")) is int
             and all(isinstance(item.get(k), str) for k in ("name", "created", "note", "sha256"))
             and re.fullmatch("[0-9a-f]{64}", item["sha256"]))
    require(valid, "Invalid snapshot record.", "Повреждена запись снимка.")
    return item


def history(args):
    root = folder(args.store, "snapshots")
    items = [metadata(p) for p in root.glob("*.json") if re.fullmatch("[0-9a-f]{32}", p.stem)]
    items.sort(key=lambda i: i["created"], reverse=True)
    rows = [f"{i['created']}  {i['id']}  {i['name']}  {i['note']}".rstrip() for i in items]
    return {"snapshots": items}, "\n".join(rows) or tr("No snapshots.", "Снимков нет.")


def restore(args):
    require(re.fullmatch("[0-9a-f]{32}", args.id), "Invalid snapshot ID.", "Неверный ID снимка.")
    root = folder(args.store, "snapshots")
    meta = metadata(root / (args.id + ".json"))
    with new_file(args.output) as out:
        copied = digest(root / (args.id + ".bin"), out)
        require(all(copied[k] == meta[k] for k in copied),
                "Snapshot integrity check failed.", "Проверка целостности снимка не пройдена.")
    return {"id": args.id, "output": args.output, **copied}, tr("Restored to ", "Восстановлено в ") + args.output


def load_decisions(store):
    """Append-only records. A stale concurrent writer cannot replace another entry."""
    root = folder(store, "decisions")
    current = {}
    count = 0
    files = sorted(p for p in root.iterdir() if p.suffix == ".json") if root.exists() else []
    for path in files:
        data = record(path)
        key, value = data.get("key"), data.get("value")
        count += 1
        valid = (path.name == f"{count:08d}.json" and isinstance(key, str) and key.strip()
                 and isinstance(value, str) and value.strip() and "previous" in data
                 and data["previous"] == current.get(key))
        require(valid, "Invalid decision history.", "Повреждена история решений.")
        current[key] = value
    return current, count


def decide(args):
    values, count = load_decisions(args.store)
    if args.command == "decisions":
        rows = [f"{key} = {value}" for key, value in values.items()]
        return {"decisions": values}, "\n".join(rows) or tr("No decisions.", "Решений нет.")
    key, value = args.key, args.value
    require(key.strip() and key == key.strip() and value.strip()
            and key.isprintable() and value.isprintable(),
            "Use nonempty single-line keys and values.", "Нужны непустые однострочные ключи и значения.")
    previous = values.get(key)
    if args.command == "lock":
        require(previous is None, "Already locked. Use change.", "Уже закреплено. Используйте change.")
    else:
        require(previous is not None and previous == args.was,
                "Missing key or old value differs.", "Ключ не найден или прежнее значение отличается.")
        require(previous != value, "Value unchanged.", "Значение не изменилось.")
    item = {"key": key, "value": value, "previous": previous, "created": timestamp()}
    root = folder(args.store, "decisions", create=True)
    save(root / f"{count + 1:08d}.json", json.dumps(item, ensure_ascii=False))
    return item, tr("Locked", "Закреплено") + f"  {key} = {value}"


def export_context(args):
    values, _ = load_decisions(args.store)
    lines = ["# " + tr("Project context", "Контекст проекта"), ""]
    for title, body in (
        (tr("Goal", "Цель"), args.goal),
        (tr("Approved decisions", "Согласованные решения"),
         "\n".join(f"{key} = {value}" for key, value in values.items())
         or tr("No decisions recorded.", "Решений пока нет.")),
        (tr("Current status", "Текущее состояние"), args.status),
        (tr("Evidence", "Подтверждения"), args.evidence),
        (tr("Next step", "Следующий шаг"), args.next),
    ):
        if body:
            lines += ["## " + title, "", *("    " + line for line in body.splitlines()), ""]
    save(args.output, "\n".join(lines))
    return {"output": args.output, "count": len(values)}, tr("Saved ", "Сохранено в ") + args.output


def save_edit(args, source, updated):
    decisions, _ = load_decisions(args.store)
    for key, value in decisions.items():
        require(updated.count(value) >= source.count(value),
                f"Locked literal would be lost: {key}", f"Исчезнет закреплённый текст: {key}")
    save(args.output, updated)


def replace(args):
    require(args.old and args.old != args.new and args.expect > 0,
            "Specify a nonempty target, a different replacement and a positive count.",
            "Нужны непустой образец, отличающаяся замена и положительное число совпадений.")
    source = readable_text(args.file)
    count = source.count(args.old)
    require(count == args.expect, f"Expected {args.expect} matches, found {count}.",
            f"Ожидалось совпадений: {args.expect}, найдено: {count}.")
    byte_change = count * (len(args.new.encode()) - len(args.old.encode()))
    require(len(source.encode()) + byte_change <= TEXT_LIMIT,
            "Result exceeds 16 MiB.", "Результат превышает 16 МиБ.")
    save_edit(args, source, source.replace(args.old, args.new))
    return {"output": args.output, "replacements": count}, tr(
        f"Replaced {count} in copy {args.output}", f"Замен в копии {args.output}: {count}")


def undo(args):
    """Reverse only the line edits between two user-selected versions."""
    before, after, current = [readable_text(p) for p in (args.before, args.after, args.current)]
    require(before != after, "Nothing to undo.", "Нет правок для отмены.")
    def bounded_lines(text):
        require(text.count("\n") <= 5000, "Undo limit: 5000 lines.",
                "Для отмены допускается до 5000 строк.")
        lines = text.splitlines(keepends=True)
        require(len(lines) <= 5000, "Undo limit: 5000 lines.",
                "Для отмены допускается до 5000 строк.")
        return lines

    original, edited, latest = map(bounded_lines, (before, after, current))
    conflict = ("Ambiguous or conflicting edit. Compare versions manually.",
                "Правки пересекаются или неоднозначны. Сравните версии вручную.")
    changes = []
    # Refuse to chase a matching phrase that moved across unrelated edits.
    mapping = {}
    if current != after:
        alignment = difflib.SequenceMatcher(None, edited, latest, autojunk=False)
        for i, j, size in alignment.get_matching_blocks():
            mapping.update((i + k, j + k) for k in range(size))
    matcher = difflib.SequenceMatcher(None, edited, original, autojunk=False)
    for tag, start, end, a, b in matcher.get_opcodes():
        if tag == "equal":
            continue
        pos = start
        if current != after:
            # A removed block leaves a gap. Both edges must still identify it.
            left = max(0, start - 1) if start == end else start
            right = min(len(edited), end + 1) if start == end else end
            block = edited[left:right]
            require(block, *conflict)
            for version in (edited, latest):
                matches = [i for i, line in enumerate(version)
                           if line == block[0] and version[i:i + len(block)] == block]
                require(len(matches) == 1, *conflict)
                pos = matches[0] + start - left
            require(all(mapping.get(i) == pos + i - start for i in range(left, right)), *conflict)
            if start == end:
                require((start > 0 or pos == 0) and (end < len(edited) or pos == len(latest)), *conflict)
        require(not changes or changes[-1][1] <= pos, *conflict)
        changes.append((pos, pos + end - start, original[a:b]))
    for start, end, replacement in reversed(changes):
        latest[start:end] = replacement
    result = "".join(latest)
    require(result.splitlines(keepends=True) == latest, *conflict)
    save_edit(args, current, result)
    return {"output": args.output, "blocks": len(changes)}, tr("Saved ", "Сохранено в ") + args.output


def verify(args):
    require(re.fullmatch("[a-fA-F0-9]{64}", args.sha256),
            "Expected 64 hexadecimal digits.", "Укажите 64 шестнадцатеричные цифры.")
    actual = digest(args.file)
    require(actual["sha256"] == args.sha256.lower(),
            "SHA-256 mismatch.", "Контрольная сумма SHA-256 не совпадает.")
    return actual, tr("SHA-256 matches.", "Контрольная сумма SHA-256 совпадает.")


def quote(args):
    require(args.text, "Empty quote.", "Пустая цитата.")
    content = readable_text(args.file)
    index = content.find(args.text)
    require(index >= 0, "No literal match.", "Дословного совпадения нет.")
    prefix = content[:index]
    line = prefix.count("\n") + prefix.count("\r") - prefix.count("\r\n") + 1
    count = content.count(args.text)
    return {"line": line, "matches": count}, tr(
        f"Literal matches: {count}. First line: {line}.",
        f"Дословных совпадений: {count}. Первая строка: {line}.")


def diff(args):
    paths = [regular(args.before), regular(args.after)]
    before, after = map(digest, paths)
    equal = before == after
    result = {"before": before, "after": after, "identical": equal, "diff": None}
    status = tr("Identical", "Одинаковые") if equal else tr("Different", "Различаются")
    lines = ["# " + tr("File comparison", "Сравнение файлов"), "", status, ""]
    for title, item in [(tr("Before", "До"), before), (tr("After", "После"), after)]:
        lines += [f"**{title}**  {item['bytes']} " + tr("bytes", "байт"),
                  "", "    SHA-256 " + item["sha256"], ""]
    if not equal and max(before["bytes"], after["bytes"]) <= DIFF_LIMIT:
        blobs = []
        for path in paths:
            with path.open("rb") as stream:
                blobs.append(stream.read(DIFF_LIMIT + 1))
        for blob, item in zip(blobs, (before, after)):
            require(hashlib.sha256(blob).hexdigest() == item["sha256"],
                    "Input changed during comparison.", "Файл изменился во время сравнения.")
        try:
            texts = [blob.decode("utf-8") for blob in blobs]
        except UnicodeDecodeError:
            texts = []
        if texts and all("\0" not in s and s.count("\n") <= 5000 for s in texts):
            # Preserve the difference between CRLF, LF and no newline at EOF.
            def rows(text):
                return [line.replace("\\", "\\\\").replace("\r", r"\r") for line in text.split("\n")]

            parts = difflib.unified_diff(*map(rows, texts), fromfile="before", tofile="after", lineterm="")
            result["diff"] = "\n".join(parts)
            lines += ["    " + part for part in result["diff"].split("\n")]
    if not equal and result["diff"] is None:
        lines.append(tr("No text preview (size, encoding or binary data).",
                        "Текст недоступен из-за размера, кодировки или двоичных данных."))
    report = visible("\n".join(lines))
    if args.output:
        save(args.output, report + "\n")
        result["output"] = args.output
        return result, status + "  " + args.output
    return result, report


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Failure(tr(message, "Неверные параметры. Справка: --help"))

    def format_help(self):
        message = super().format_help()
        if LANG == "ru":
            message = (message.replace("usage:", "Запуск:").replace("positional arguments:", "Аргументы:")
                       .replace("options:", "Параметры:")
                       .replace("show this help message and exit", "показать справку"))
        return message


def parser():
    p = Parser(prog="fixpack.py", description=tr("Local file toolkit", "Локальные инструменты для файлов"))
    p.add_argument("--lang", choices=("en", "ru"), default="en", help=tr("Output language", "Язык вывода"))
    p.add_argument("--store", default=".fixpack", help=tr("Project store", "Хранилище проекта"))
    p.add_argument("--json", action="store_true", help=tr("JSON output", "Вывод JSON"))
    commands = p.add_subparsers(dest="command", required=True, title=tr("Commands", "Команды"))

    def add(name, callback, en, ru, fields=""):
        sub = commands.add_parser(name, help=tr(en, ru), description=tr(en, ru))
        sub.set_defaults(callback=callback)
        for field in fields.split():
            sub.add_argument(field, metavar=field.upper())
        return sub

    edit = add("replace", replace, "Replace text in a copy", "Заменить текст в копии", "file output")
    edit.add_argument("--old", required=True)
    edit.add_argument("--new", required=True)
    edit.add_argument("--expect", type=int, default=1, help=tr("Expected count (default 1)", "Число совпадений (обычно 1)"))
    add("snapshot", snapshot, "Save a file version", "Сохранить версию", "file").add_argument("--note", default="")
    add("history", history, "List file versions", "Показать версии")
    add("restore", restore, "Restore to a new file", "Восстановить в новый файл", "id output")
    add("undo", undo, "Undo selected line edits", "Отменить выбранные правки по строкам",
        "before after current output")
    add("lock", decide, "Record an approved decision", "Закрепить решение", "key value")
    add("change", decide, "Change a decision", "Изменить решение", "key value").add_argument("--was", required=True)
    add("decisions", decide, "List approved decisions", "Показать решения")
    bridge = add("export", export_context, "Export context to Markdown", "Экспортировать в Markdown", "output")
    bridge.add_argument("--goal", default="")
    bridge.add_argument("--status", default="")
    bridge.add_argument("--evidence", default="")
    bridge.add_argument("--next", default="")
    add("diff", diff, "Compare files", "Сравнить файлы", "before after").add_argument("--output")
    add("verify", verify, "Check SHA-256", "Проверить SHA-256", "file sha256")
    add("quote", quote, "Find an exact quote", "Найти точную цитату", "file text")
    return p


def main(argv=None):
    global LANG
    argv = sys.argv[1:] if argv is None else argv
    LANG = "ru" if any(arg == "--lang=ru" or (arg == "--lang" and argv[i+1:i+2] == ["ru"])
                       for i, arg in enumerate(argv)) else "en"
    try:
        args = parser().parse_args(argv)
        if getattr(args, "output", None):
            base = Path(args.store).resolve()
            output = Path(args.output).resolve()
            require(base != output and base not in output.parents,
                    "Output must be outside the store.", "Выходной файл должен быть вне хранилища.")
        data, message = args.callback(args)
        print(json.dumps({"ok": True, **data}, ensure_ascii=False) if args.json else visible(message))
        return 0
    except Failure as exc:
        error = str(exc)
    except FileExistsError:
        error = tr("File already exists. Choose a new name.", "Файл уже существует. Выберите другое имя.")
    except (ValueError, RecursionError):
        error = tr("Invalid UTF-8 or malformed record.", "Неверная кодировка UTF-8 или повреждённая запись.")
    except (OSError, RuntimeError) as exc:
        error = tr("File operation failed", "Ошибка при работе с файлом") + f" ({type(exc).__name__})"
    if "--json" in argv:
        print(json.dumps({"ok": False, "error": error}, ensure_ascii=False))
    else:
        print(tr("Error: ", "Ошибка: ") + visible(error), file=sys.stderr)
    return 1


if __name__ == "__main__":
    sys.exit(main())
