"""本版固定事实和追问词表。输入索引不能提供核对规则。"""

import hashlib
import json
from pathlib import Path

from isolation import MAX_INDEX, directory, inspect, require, small

ROOT = Path(__file__).resolve().parents[2]
PINS = {
    "desktop/compliance/materials.json": "3a46bcc15f27abb0a1d71542e64f8c509df4246df1c0db902c0cd974d1790e18",
    "desktop/sourcing/inventory.json": "6ffac1f8eb6ef5c40a57d7a374c545f31b6929751e4ba542238c9c1956ee2a5c",
    "docs/reviews/student-practice-w6-20261218/d5-17/README.md": "edc783588b0dbf2025418b9458560ef21c680ecd4d3394ae98aa11ad16175440",
}

SCHEMA = "sage-intake/1"
TARGET = {
    "electron": "45.8.2",
    "platform": "darwin-arm64",
    "zipName": "electron-v45.8.2-darwin-arm64.zip",
    "zipSha256": "4b70082b29acbb746d1a0d4f20290ca7f988f2c07a29a2082b2b3b88bac79b1e",
    "commit": "829b69e8cb3579771a0412e5ba35f46aabc55de8",
    "runId": "50204567296",
    "attempt": "1",
    "attestationId": "83247560",
}

BLOCKED = [
    "upstream-provenance-pending",
    "redistribution-review-pending",
    "no-reviewed-hardened-build",
    "unresolved-helper-sandbox-warning",
    "no-verified-developer-id-release",
    "no-notarization-evidence",
    "no-approved-service",
    "no-second-mac-acceptance",
    "host-strict-signature-failed",
    "host-no-developer-id",
    "bundle-strict-signature-failed",
    "bundle-no-developer-id",
]
RECIPIENT = (
    "sourceArchive",
    "sourceSha256",
    "access",
    "fallbackContact",
    "availability",
    "termsReview",
    "accessTest",
    "relinkTest",
)
ROLES = {
    "buildReceipt": {
        "issuer": "签发责任与时间",
        "job": "任务、提交及目标架构",
        "outputs": "输入到主包、框架与内置库的摘要对应",
    },
    "sources": {
        "tree": "最终可编辑树与生成输入",
        "locks": "实际依赖修订、锁文件及供应目录",
        "patches": "九项补丁原文、顺序及应用结果",
        "changes": "分支差异、额外改动和日期",
    },
    "recipe": {
        "toolchain": "工具链、SDK 与部署目标",
        "configuration": "实际 GN 参数、生成头和 Rust 特性",
        "commands": "编译链接日志及响应文件",
        "packaging": "打包和加载名改写",
    },
    "componentMap": {
        "linkMap": "文件、对象、静动态库到最终目标的映射",
        "dependencies": "外部库及十二个 Rust 包的纳入、变更或排除依据",
        "notices": "逐项许可与声明对应",
    },
    "relinkKit": {
        "frameworkInputs": "框架可构建源码或可重链接对象",
        "interfaces": "接口与头文件",
        "scripts": "生成、链接及打包脚本",
        "instructions": "独立重建说明与样例",
        "terms": "取得条件与可交付范围",
    },
}
QUESTIONS = {
    "buildReceipt": "谁能出具将同一次任务的输入逐段关联到主包、框架和内置库的记录？",
    "sources": "如何从指定修订及全部变更还原实际构建所用的最后一版可编辑树？",
    "recipe": "能否按实际执行顺序提供从配置生成到打包改写的命令和记录？",
    "componentMap": "哪些文件最终进入了哪些目标，纳入和排除分别有什么构建依据？",
    "relinkKit": "接收者如何在保留系统保护且不用发行密钥、内部服务的条件下独立改库并重链接？",
}

ANSWERS = {
    "none": "未答复",
    "partial": "部分答复",
    "offered": "称可提供",
    "unavailable": "称无法提供",
    "conflict": "答复互相冲突",
}
TRANSFER = {
    "unknown": "未说明",
    "allowed": "称允许转交",
    "conditional": "称有条件转交",
    "reviewOnly": "仅供审核",
    "denied": "明确不准转交",
}


def baseline():
    # 先核对固定字节，再使用盘点，任何异常都保留本模块的完整阻断清单。
    for relative, expected in PINS.items():
        path = ROOT / relative
        with directory(str(path.parent)) as fd:
            data = small(fd, path.name, inspect(fd, path.name, MAX_INDEX))
        require(hashlib.sha256(data).hexdigest() == expected, "baseline")
        if relative == "desktop/sourcing/inventory.json":
            inventory = json.loads(data)
    host = inventory["priorStatic"]["host"]
    require(
        inventory["deliverable"] is False
        and inventory["blocked"] == BLOCKED
        and inventory["builderRequests"] == dict.fromkeys(ROLES)
        and inventory["recipientDraft"] == dict.fromkeys(RECIPIENT)
        and all(host[k] == TARGET[k] for k in ("electron", "zipName", "zipSha256")),
        "baseline",
    )


def outcome(answer, transfer, missing):
    if answer == "unavailable" or transfer in ("reviewOnly", "denied"):
        return "stop", "停止沿用原件，确认是否有可转交的替代材料，另行评估受控重建。"
    if answer == "conflict":
        return "conflict", "暂停采信，请发布维护者对同一批材料给出一致的书面答复。"
    if answer == "none":
        return "unanswered", "待答复，不能从沉默推断材料不存在。"
    if missing or answer == "partial":
        return "partial", "逐项补问缺件及未说明的例外，取得后重新核对。"
    if transfer != "allowed":
        return "terms", "待明确转交范围及限制。"
    return "review", "索引覆盖本组，仍须独立核查出处、实际内容和转交依据。"


def describe(group, row):
    files = row["files"]
    roles = {role for item in files for role in item["roles"]}
    missing = [label for role, label in ROLES[group].items() if role not in roles]
    answer, transfer = row["answer"], row["transfer"]
    state, action = outcome(answer, transfer, missing)
    reported = sum(item["basis"] == "reported" for item in files)
    question = QUESTIONS[group]
    if reported < len(files):
        question += "请为只有本机摘要的文件补充上游校验清单。"
    if transfer in ("unknown", "conditional"):
        question += "哪些材料可转交，适用哪些条件？"
    return dict(
        upstream=dict(answer=ANSWERS[answer], transfer=TRANSFER[transfer]),
        byteChecks=dict(reportedMatched=reported, localMatched=len(files) - reported),
        missingInIndex=missing,
        state=state,
        action=action,
        followUp=question,
    )


def next_step(groups):
    states = {item["state"] for item in groups.values()}
    if "stop" in states:
        return "关键材料不可提供或不可转交。停止沿用原件，另评估受控重建。"
    if "conflict" in states:
        return "先澄清冲突，核实答复人的职责及原始出处，暂不采信争议材料。"
    if states == {"unanswered"}:
        return "没有登记答复。先核实能否取得最终可编辑树和可转交的框架重链接材料。"
    if states != {"review"}:
        return "按组追问未答项、缺件和转交条件，核实取得办法、期限及费用。"
    return "逐件独立核查出处、内容、转交条件和取得办法。产品侧另补加工和打包输入。"
