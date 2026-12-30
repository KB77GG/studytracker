"""D5.18 Mac 脱敏回件索引核对。退出 1 拒绝，退出 2 仍阻断。"""

import hashlib
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import isolation as fs
import rules
from isolation import require

ERRORS = {
    "arguments": "仅接受一个隔离目录绝对路径。合成演练须在路径前指定 --synthetic。",
    "baseline": "内部记录异常。停止核对，复查冻结树及外部摘要。",
    "directory": "目录不安全或不可读。使用本机隔离目录的规范绝对路径，逐层排除链接。",
    "index": "需要唯一、非空的 index.json。检查严格 UTF-8、JSON 语法和字段类型。",
    "duplicate": "存在重复键、文件名、文件摘要或同件重复用途。请核清后去重。",
    "schema": "索引结构、字段、取值或答复组合不符。请按本版格式重新脱敏整理。",
    "mode": "索引模式与命令不符。演练目录只按合成模式核对。",
    "target": "原件身份不符。逐项复核版本、平台、主包摘要、提交、任务、尝试号和声明。",
    "name": "文件代号不合规。仅用小写 f 加三位数字及 .bin，禁止路径和网址。",
    "file": "存在链接、特殊文件或不可读对象。请重新隔离成单一链接的普通文件。",
    "size": "长度不符、空件或超限。请检查原始字节数、数量及整批容量。",
    "extra": "包含索引外的对象。请在新目录中仅放入列明的普通文件和索引。",
    "missing": "已登记的文件未到。请补齐或如实将该组改为部分回复并只登记在手件。",
    "digest": "文件与登记的摘要不符。隔离错件，重新向来源核对原始清单。",
    "drill": "演练标识或合成内容不符。请将演练与人工索引分开。",
    "surrogate": "已知主包、独立包、原生二进制、内部记录或旧演练不能充当对应材料。",
    "changed": "核对期间对象发生变化。请冻结隔离副本后重试。",
}
# 已知错件按字节摘要排除，不能从未命中此表推断内容正确。
SURROGATES = {
    rules.TARGET["zipSha256"],
    *rules.PINS.values(),
    "74a88d4c5c043eb173a47be0b67b423e30fc3cda5147d5337ede6738ca3c0eae",
    "4c7fd73b77c3662b46a30d82793d5cf1fed7b6758cf296fee8d44c3eb20705e9",
    "82ad36e0e33d49ca1b8e24f018d0feb74f642c1f8c2f1d3d119a344d2fc1d40c",
    "0459c34824d9b04804b1ca3917244eaf6f1892127b40942a8bf4836e68ac6180",
    "20442f6ca2a8042033cb802d39a546f4b8d28a1ba4087d9227ff0bb569fea1b2",
    "af6925f4012b9aae03791338a138be22e2edecfe54d1bd9b96cf5e6c2ca9116d",
    "aab4061c463d00b4a506031bbbc294bc392264ca03d79156a547fad8ddc98ebf",
    "4f7d6193867ecd6f74d0414ba653eeecb661f6c1d027a4f99d84cab5d49b55fd",
}


def unique(pairs):
    result = dict(pairs)
    require(len(result) == len(pairs), "duplicate")
    return result


def reject_number(_):
    raise fs.Rejected("schema")


def exact(value, keys):
    require(isinstance(value, dict) and value.keys() == set(keys))


def parse(data, mode):
    doc = json.loads(
        data.decode("utf-8"),
        object_pairs_hook=unique,
        parse_constant=reject_number,
        parse_float=reject_number,
    )
    exact(doc, ("schema", "mode", "target", "builderRequests"))
    require(doc["schema"] == rules.SCHEMA)
    require(doc["mode"] == mode, "mode")
    require(doc["target"] == rules.TARGET, "target")
    rows = doc["builderRequests"]
    exact(rows, rules.ROLES)
    return rows


def validate_file(group, item):
    exact(item, ("name", "roles", "bytes", "sha256", "basis"))
    name, roles, size, digest = (item[k] for k in ("name", "roles", "bytes", "sha256"))
    require(isinstance(name, str) and re.fullmatch(r"f[0-9]{3}\.bin", name), "name")
    require(isinstance(roles, list) and roles)
    require(all(isinstance(k, str) and k in rules.ROLES[group] for k in roles))
    require(len(set(roles)) == len(roles), "duplicate")
    require(type(size) is int and 0 < size <= fs.MAX_FILE, "size")
    require(isinstance(digest, str) and re.fullmatch("[0-9a-f]{64}", digest))
    require(digest not in SURROGATES, "surrogate")
    require(item["basis"] in ("reported", "local"))


def validate_row(group, row):
    exact(row, ("answer", "transfer", "files"))
    answer, transfer, files = row["answer"], row["transfer"], row["files"]
    require(isinstance(answer, str) and answer in rules.ANSWERS)
    require(isinstance(transfer, str) and transfer in rules.TRANSFER)
    require(isinstance(files, list))
    if answer == "none":
        require(transfer == "unknown" and not files)
    if answer == "unavailable":
        require(transfer in ("unknown", "denied") and not files)
    for item in files:
        validate_file(group, item)


def check_batch(path, mode, context):
    context["stage"] = "directory"
    with fs.batch(path) as (fd, entries):
        context["stage"] = "index"
        data = fs.small(fd, "index.json", entries["index.json"])
        rows = parse(data, mode)
        context["stage"] = "schema"
        files = {}
        hashes = set()
        total = 0
        for group in rules.ROLES:
            context["group"] = group
            validate_row(group, rows[group])
            for position, item in enumerate(rows[group]["files"], 1):
                name, digest = item["name"], item["sha256"]
                require(name not in files and digest not in hashes, "duplicate")
                files[name] = (group, position, item)
                hashes.add(digest)
                total += item["bytes"]
        del context["group"]
        require(len(files) <= fs.MAX_FILES and total <= fs.MAX_TOTAL, "size")
        require(entries.keys() <= {"index.json", *files}, "extra")
        for name, (group, position, item) in files.items():
            context.update(stage="file", group=group, position=position)
            require(name in entries, "missing")
            fs.verify_bytes(fd, entries[name], group, item, mode == "synthetic")
        context.clear()
        context["stage"] = "changed"
    groups = {k: rules.describe(k, rows[k]) for k in rules.ROLES}
    return dict(
        indexSha256=hashlib.sha256(data).hexdigest(),
        groups=groups,
        filesChecked=len(files),
        internalRecord=dict(
            target=rules.TARGET.copy(),
            scope="D5.17 仅验签主 ZIP 来源。本次只对照固定记录，未重验签。",
        ),
        independentReview=dict(
            scope="仅复算长度和摘要。上游自述与本地登记均不能独立证明来源或内容。",
            issuerVerified=False,
            contentsVerified=False,
            transferVerified=False,
            relinkVerified=False,
        ),
        nextStep=rules.next_step(groups),
    )


def base(mode):
    return dict(
        phase="D5.18",
        mode=mode,
        scope="合成演练，禁止当作真实回件。"
        if mode == "synthetic"
        else "人工脱敏索引核对，不确认回件真实性。",
        status="invalid",
        deliverable=False,
        blocked=rules.BLOCKED.copy(),
        builderRequests=dict.fromkeys(rules.ROLES),
        recipientDraft=dict.fromkeys(rules.RECIPIENT),
        builderMissing=len(rules.ROLES),
        recipientMissing=len(rules.RECIPIENT),
    )


def main(args):
    synthetic = args[:1] == ["--synthetic"]
    mode = "synthetic" if synthetic else "manual"
    report = base(mode)
    context = {"stage": "arguments"}
    try:
        require(len(args) == 1 + int(synthetic) and not args[-1].startswith("-"), "arguments")
        context["stage"] = "baseline"
        rules.baseline()
        result = check_batch(args[-1], mode, context)
    except (OSError, ValueError, RecursionError, OverflowError, KeyError, TypeError) as exc:
        reason = context.pop("stage")
        if isinstance(exc, fs.Rejected) and reason != "baseline":
            reason = exc.args[0]
        return 1, dict(report, failedAt=reason, action=ERRORS[reason], **context)
    return 2, dict(report, status="blocked", **result)


def emit(result):
    code, report = result
    print(json.dumps(report, ensure_ascii=False, separators=(",", ":")))
    return code


if __name__ == "__main__":
    sys.exit(emit(main(sys.argv[1:])))
