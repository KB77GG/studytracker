"""Record positive checks separately from reasons to stop a trial."""


def review(mode, data):
    issues = []
    if mode == "contracts":
        return issues
    if mode == "roles":
        c = data["cases"]
        assert c["a"]["attempts"] == [200, 404, 404] and c["b"]["attempts"] == [404, 200, 404]
        assert c["t"]["staff"] == 200 and c["p"]["staff"] == 403
        assert not c["off"]["loggedIn"] and not c["revoked"]["student"]
        for key in ("anonymous", "p", "off", "revoked", "deleted"):
            assert c[key]["tasks"][0] == c[key]["history"][0] == 401
        for case, row in c.items():
            allowed = {1, 2} if case in ("a", "mixed") else {5, 6} if case == "b" else set()
            for tid, assigned in row["assigned"].items():
                assert assigned["idWrite"][1] is None and assigned["idRead"][1] is None
                assert (assigned["linkWrite"][1] == tid) == (tid in allowed)
                if tid not in allowed and case != "t":
                    assert assigned["linkRead"] == [403, None] and assigned["linkWrite"] == [
                        403,
                        None,
                    ]
            if case not in ("a", "b", "mixed", "d1", "d2"):
                assert row["writes"] == [] and row["attempts"] == [401, 401, 401]
            if case in ("d1", "d2"):
                assert len(row["scoreProfiles"]) == 2
                assert {p[1] for p in row["scoreProfiles"]} == {row["profile"]}
                assert 7 not in row["tasks"][2]
        assert c["d1"]["attempts"] == [404, 404, 200] and c["d2"]["attempts"] == [404] * 3
        if c["mixed"]["history"][1] != "A":
            issues.append("账号与姓名会话的历史冲突")
        if c["d2"]["scoreProfiles"] and c["d2"]["profile"] != c["d2"]["scoreProfiles"][0][1]:
            issues.append("重名成绩归入另一档案")
        if c["duplicateName"]["history"][0] == 200:
            issues.append("仅重名仍有个人历史")
        if any(
            c[key]["freeWrite"][0][1] for key in ("nameB", "logout", "parentName", "revokedName")
        ):
            issues.append("非正式学生身份可写成绩")
        for key in ("anonymous", "a", "b", "p", "classroom", "t", "revoked", "deleted"):
            assert all(
                v["linkWrite"][0] < 500 and v["idWrite"][0] < 500
                for v in c[key]["assigned"].values()
            )
        if c["anonymous"]["writes"] or c["a"]["assigned"][5]["linkRead"][1]:
            issues.append("旧作业链接跨身份可读写")
        for key in ("anonymous", "p", "nameB", "off", "revoked", "deleted", "logout"):
            assert set(c[key]["resources"].values()) == {403}
        for key in ("a", "t", "classroom"):
            assert c[key]["resources"]["mp3"] == 200
            assert c[key]["resources"]["readingStatic"] == 403
        assert c["a"]["resources"]["readingJson"][3:] == [0, 0]
        return issues

    assert not data["errors"], data["errors"]
    assert sorted(i for i, _, can in data["entry"]["taskList"] if can) == [1, 2, 4]
    if mode == "switch":
        s = data["switch"]
        for view in ("afterLogout", "mixedLogout"):
            assert all(s[view][k] == "-" for k in ("label", "identity", "tasks", "history"))
        for view, role in (
            ("a", "A"),
            ("bLanding", "B"),
            ("bCenter", "B"),
            ("mixedCenter", "A"),
            ("mixedLanding", "A"),
        ):
            assert all(s[view][k] == role for k in ("label", "identity", "tasks", "history"))
        assert not s["bCenter"]["readingOwnDraft"] and not s["bCenter"]["listeningOwnDraft"]
        assert s["oldLinkCodes"] == [403, 403] and s["nameWhileLoggedIn"] == 403
        assert s["nameB"]["history"] == "-"
        return issues
    if mode == "windows":
        assert all(
            data[k]["staleCode"] == 409 and data[k]["roundsDiffer"]
            for k in ("reading", "listening")
        )
        assert all(row["attemptValues"] == ["final"] for row in data["db"]["results"])
        return issues
    if mode == "missing":
        s = data["listening"]
        assert s["playFailure"] and s["before"]["audio"]["error"]
        assert "失败" in s["after"]["audio"]["message"] and s["after"]["targetFilled"]
        return issues
    assert {1, 2, 9}.issubset({i for i, status, _ in data["archive"] if status == "done"})
    for row in data["db"]["results"]:
        if not all(x in ("final", "redo") for x in row["attemptValues"]):
            issues.append(f"任务 {row['task']} 未保留最后编辑")
    if mode == "replay":
        if any(len(r["attempts"]) > 1 for r in data["db"]["results"]):
            issues.append("同一提交重复计尝试")
        return issues
    if mode == "redo":
        assert all(data[k]["cleared"] for k in ("reading", "listening"))
        assert all(r["attemptValues"] == ["final", "final"] for r in data["db"]["results"])
        return issues
    for kind, n, q in (("reading", 13, 6), ("listening", 10, 2)):
        s = data[kind]
        x, y = s["before"], s["after"]
        assert s["route"]["scope"] == "1" and x["current"] == str(q)
        assert x["answered"] == y["answered"] == f"已答1/{n}"
        assert s["review"]["summary"][1:3] == ["错误1", f"未作答{n - 1}"]
        assert s["review"]["cardVisible"] and s["review"]["explanation"]
        if mode == "desktop":
            assert s["lastEdit"][0]["stored"] == "early" and s["lastEdit"][0]["tone"] == "saved"
            if not s["explicit"]:
                issues.append(kind + " 显式保存未验证，单独核对最后编辑")
            (modal,) = [m for m in data["teacherPage"]["modals"] if m["task"] == s["route"]["task"]]
            assert modal["blank"] == n - 1 and modal["attempts"] == 1
            assert not s["review"]["wrongFilter"]["blankInputs"]
            if modal["value"] != "final":
                issues.append(kind + " 教师端未显示最后编辑")
            assert modal["wrong"] == "错 1 题"
        if (
            y["value"] != "final"
            or s["receipt"]["requestValue"] != "final"
            or s["receipt"]["receivedValue"] != "final"
        ):
            issues.append(kind + " 最后编辑丢失")
        if not x["flagged"] or not y["flagged"]:
            issues.append(kind + " 标记未保留")
        if not s["listShowsCount"] or x["current"] != y["current"]:
            issues.append(kind + " 无列表进度或原题续做")
    r, listening = data["reading"], data["listening"]
    if (
        r["after"]["article"] != r["before"]["article"]
        or r["after"]["questions"] != r["before"]["questions"]
        or any(
            d["after"]["timer"] < d["before"]["timer"]
            or abs(d["after"]["page"] - d["before"]["page"]) > 2
            for d in (r, listening)
        )
    ):
        issues.append("阅读位置或计时重置")
    assert (
        listening["review"]["advanced"] and listening["playback"]["playing"]["playingElements"] == 1
    )
    assert listening["after"]["audio"]["paused"]
    if abs(listening["before"]["audio"]["time"] - listening["after"]["audio"]["time"]) > 0.5:
        issues.append("播放位置重置")
    return issues
