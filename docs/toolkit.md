# Local file tools

[Русский](toolkit.ru.md)

Run `plugins/ai-fixpack/scripts/fixpack.py` with Python 3.9 or later. It uses the standard library and runs offline. On Windows you can use `py -3` in place of `python3`. Each command is separate. Reading a skill or starting a chat does not start the script.

## Try a small edit

Save this as a UTF-8 file named `draft.txt` in your project folder. Run the examples from that folder. If the script is elsewhere, use its full path.

```text
Title: Spring
Price: 20 USD
```

```sh
python3 plugins/ai-fixpack/scripts/fixpack.py snapshot draft.txt --note "Approved draft"
python3 plugins/ai-fixpack/scripts/fixpack.py lock currency USD
python3 plugins/ai-fixpack/scripts/fixpack.py replace draft.txt edited.txt --old Spring --new Summer
python3 plugins/ai-fixpack/scripts/fixpack.py diff draft.txt edited.txt --output changes.md
python3 plugins/ai-fixpack/scripts/fixpack.py quote edited.txt "20 USD"
```

Only the title changes. Open `changes.md` to see the before and after hashes and the changed line. Every output needs a new filename in an existing folder outside the store. A second run with the same output name stops.

## Keep the later work

Suppose someone later changes the price. You want the old title back and the new price kept.

```sh
python3 plugins/ai-fixpack/scripts/fixpack.py replace edited.txt current.txt --old "20 USD" --new "25 USD"
python3 plugins/ai-fixpack/scripts/fixpack.py undo draft.txt edited.txt current.txt recovered.txt
python3 plugins/ai-fixpack/scripts/fixpack.py diff current.txt recovered.txt
```

The result contains `Spring` and `25 USD`. **UndoAI** reverses the line changes between the first two files against the third. Choose versions that isolate only the edits to undo. The tool cannot infer authorship. Missing or ambiguous line matches and overlapping changes can stop the operation. Review the diff, especially if lines moved. The limit is 5,000 lines per input.

For a **whole-file restore**, run `python3 plugins/ai-fixpack/scripts/fixpack.py history`. Copy the 32-character ID from the selected snapshot, then replace `ID` in the following command.

```sh
python3 plugins/ai-fixpack/scripts/fixpack.py restore ID restored.txt
```

Snapshots support binary files too. Each stores the bytes, original name, UTC timestamp, note and SHA-256. Restore checks size and hash before keeping the new file. File permissions, dates and later changes are not restored. A snapshot must exist first.

## Keep decisions across sessions

```sh
python3 plugins/ai-fixpack/scripts/fixpack.py decisions
python3 plugins/ai-fixpack/scripts/fixpack.py change currency EUR --was USD
python3 plugins/ai-fixpack/scripts/fixpack.py export handoff.md --goal "Publish prices" --status "Draft ready" --evidence "changes.md" --next "Check converted prices"
```

**MemoryLock** records case-sensitive keys and single-line values. A second `lock` on an existing key fails. `change` requires the exact previous value and adds a history entry. Changing a decision leaves existing files untouched.

Both `replace` and `undo` refuse to reduce the count of an active locked literal in the starting text. This count cannot tell whether a value has moved, changed meaning or was missing from the start. No protection applies in other editors. Whole-file restore returns the saved bytes even if decisions have since changed.

**ContextBridge** exports current decisions and the optional fields above. Review the Markdown before sharing. Attach any referenced files separately. The tool does not read chats, upload files or update a model's memory.

## Check the result

- **OnlyThis** replaces exactly one case-sensitive literal by default. To change two occurrences, add `--expect 2`. Counts use non-overlapping matches. To change just one repeated phrase, include enough surrounding text to make it unique. Use `--new ""` to remove a match.
- **ProofOfWork** compares byte counts and SHA-256 for any two files. `diff` prints a Markdown report unless you set `--output`. For small UTF-8 files it shows changed lines. The preview limit per file is 256 KiB and 5,000 line breaks. It escapes backslashes and displays carriage returns as `\r`. To check a known hash, replace `HASH` in `python3 plugins/ai-fixpack/scripts/fixpack.py verify edited.txt HASH` with all 64 hexadecimal digits from a trusted source. A match confirms byte identity only.
- **FactCheck** uses `quote FILE TEXT` for literal matches and reports the count and first line. Read the surrounding passage to judge the claim. An exact match does not establish that the claim is true.

## Storage and automation

Put global options before the command, for example `python3 plugins/ai-fixpack/scripts/fixpack.py --lang ru --store .fixpack --json history`. English is the default. Use `--help` or `COMMAND --help` for syntax. JSON uses stable English keys and an `ok` flag. Success exits with 0. A failed check or operation returns a nonzero status. A completed comparison succeeds even when the files differ, so inspect `identical`.

The default store is `.fixpack` under the current working directory. Use a separate store per project. Keep the same working directory or pass the same absolute `--store` path to every command. File inputs must be ordinary files. Text operations accept UTF-8 up to 16 MiB per input without NUL characters. Binary snapshot and verification stream the bytes.

Snapshots and decisions are local, unencrypted copies. Keep the store private and outside version control. Avoid secrets in arguments, which may remain in shell history. Keep a separate backup for important files. Anyone with write access to the store can alter the records and hashes.
