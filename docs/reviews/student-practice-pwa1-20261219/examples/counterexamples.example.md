# 四个新反例（各自单独运行，节选每个预设前 6 条差异）

## c1_error_only_when_on

# PWA-1 comparison 2f3b106e -> worktree@2ff0d313

PWA1_COUNTEREXAMPLE_CAUGHT c1_error_only_when_on in F5: compat_probe.c1.blank

## F0 vs F0: 0 scenario(s) differ

## F5 vs F5: 7 scenario(s) differ
- UNEXPECTED `compat_probe.c1.blank`
  - `compat_probe.c1.blank.parent_detail[1].detail.attempt_overview.attempts[0].wrong_count`: 13 -> 14
  - `compat_probe.c1.blank.parent_detail[1].detail.attempt_overview.first_attempt.wrong_count`: 13 -> 14
  - `compat_probe.c1.blank.parent_detail[1].detail.attempt_overview.latest_attempt.wrong_count`: 13 -> 14
  - `compat_probe.c1.blank.teacher_result[1].attempt_history.attempts[0].wrong_count`: 13 -> 14
  - `compat_probe.c1.blank.teacher_result[1].attempt_history.first_attempt.wrong_count`: 13 -> 14
  - `compat_probe.c1.blank.teacher_result[1].attempt_history.latest_attempt.wrong_count`: 13 -> 14
- UNEXPECTED `compat_probe.c1.correct`
  - `compat_probe.c1.correct.parent_detail[1].detail.attempt_overview.attempts[0].wrong_count`: 0 -> 1
  - `compat_probe.c1.correct.parent_detail[1].detail.attempt_overview.first_attempt.wrong_count`: 0 -> 1
  - `compat_probe.c1.correct.parent_detail[1].detail.attempt_overview.latest_attempt.wrong_count`: 0 -> 1
  - `compat_probe.c1.correct.teacher_result[1].attempt_history.attempts[0].wrong_count`: 0 -> 1
  - `compat_probe.c1.correct.teacher_result[1].attempt_history.first_attempt.wrong_count`: 0 -> 1
  - `compat_probe.c1.correct.teacher_result[1].attempt_history.latest_attempt.wrong_count`: 0 -> 1
- UNEXPECTED `compat_probe.c1.listening_mixed`
  - `compat_probe.c1.listening_mixed.parent_detail[1].detail.attempt_overview.attempts[0].wrong_count`: 7 -> 8
  - `compat_probe.c1.listening_mixed.parent_detail[1].detail.attempt_overview.first_attempt.wrong_count`: 7 -> 8
  - `compat_probe.c1.listening_mixed.parent_detail[1].detail.attempt_overview.latest_attempt.wrong_count`: 7 -> 8
  - `compat_probe.c1.listening_mixed.teacher_result[1].attempt_history.attempts[0].wrong_count`: 7 -> 8
  - `compat_probe.c1.listening_mixed.teacher_result[1].attempt_history.first_attempt.wrong_count`: 7 -> 8
  - `compat_probe.c1.listening_mixed.teacher_result[1].attempt_history.latest_attempt.wrong_count`: 7 -> 8
- UNEXPECTED `compat_probe.c1.mixed`
  - `compat_probe.c1.mixed.parent_detail[1].detail.attempt_overview.attempts[0].wrong_count`: 8 -> 9
  - `compat_probe.c1.mixed.parent_detail[1].detail.attempt_overview.first_attempt.wrong_count`: 8 -> 9
  - `compat_probe.c1.mixed.parent_detail[1].detail.attempt_overview.latest_attempt.wrong_count`: 8 -> 9
  - `compat_probe.c1.mixed.teacher_result[1].attempt_history.attempts[0].wrong_count`: 8 -> 9
  - `compat_probe.c1.mixed.teacher_result[1].attempt_history.first_attempt.wrong_count`: 8 -> 9
  - `compat_probe.c1.mixed.teacher_result[1].attempt_history.latest_attempt.wrong_count`: 8 -> 9
- UNEXPECTED `compat_probe.c1.redo`
  - `compat_probe.c1.redo.parent_detail[1].detail.attempt_overview.attempts[0].wrong_count`: 13 -> 14
  - `compat_probe.c1.redo.parent_detail[1].detail.attempt_overview.attempts[1].wrong_count`: 8 -> 9
  - `compat_probe.c1.redo.parent_detail[1].detail.attempt_overview.first_attempt.wrong_count`: 13 -> 14
  - `compat_probe.c1.redo.parent_detail[1].detail.attempt_overview.latest_attempt.wrong_count`: 8 -> 9
  - `compat_probe.c1.redo.teacher_result[1].attempt_history.attempts[0].wrong_count`: 13 -> 14
  - `compat_probe.c1.redo.teacher_result[1].attempt_history.attempts[1].wrong_count`: 8 -> 9
- UNEXPECTED `compat_probe.c1.wrong`
  - `compat_probe.c1.wrong.parent_detail[1].detail.attempt_overview.attempts[0].wrong_count`: 13 -> 14
  - `compat_probe.c1.wrong.parent_detail[1].detail.attempt_overview.first_attempt.wrong_count`: 13 -> 14
  - `compat_probe.c1.wrong.parent_detail[1].detail.attempt_overview.latest_attempt.wrong_count`: 13 -> 14
  - `compat_probe.c1.wrong.teacher_result[1].attempt_history.attempts[0].wrong_count`: 13 -> 14
  - `compat_probe.c1.wrong.teacher_result[1].attempt_history.first_attempt.wrong_count`: 13 -> 14
  - `compat_probe.c1.wrong.teacher_result[1].attempt_history.latest_attempt.wrong_count`: 13 -> 14
- UNEXPECTED `compat_probe.semantic.teacher`
  - `compat_probe.semantic.teacher.mp.homework_result.attempt_history.first_attempt.wrong_count`: 13 -> 14
  - `compat_probe.semantic.teacher.mp.homework_result.practice_result.wrong_count`: 13 -> 14

## install_flag_leaks

# PWA-1 comparison 2f3b106e -> worktree@2ff0d313

PWA1_COUNTEREXAMPLE_CAUGHT install_flag_leaks in F5: pwa1_probe.c.practice.html_sha256

## F0 vs F0: 0 scenario(s) differ

## F5 vs F5: 25 scenario(s) differ
- UNEXPECTED `compat_probe.anon`
  - `compat_probe.responses.anon.practice.tags`: "2145d2db31fb" -> "1ec57377f536"
- UNEXPECTED `compat_probe.classroom`
  - `compat_probe.responses.classroom.in.practice.tags`: "a5ee4eb00907" -> "1037cd7dbb50"
- UNEXPECTED `compat_probe.desktop`
  - `compat_probe.responses.desktop.web.practice.tags`: "4386ea4354c9" -> "72da212a8a40"
- UNEXPECTED `compat_probe.plain`
  - `compat_probe.responses.plain.web.practice.tags`: "4386ea4354c9" -> "72da212a8a40"
- UNEXPECTED `compat_probe.w5`
  - `compat_probe.responses.w5.web.practice.tags`: "4386ea4354c9" -> "72da212a8a40"
- UNEXPECTED `pwa1_probe.admin.practice.html_sha256`
  - `pwa1_probe.admin.practice.html_sha256`: "91037f61573904841d967d6a52776a571d009af5215c450b1e383dfa51a7bce7" -> "48cb7f1092241ff02155da8c57b01b207ef15a12406193867d82aa958abc4f6b"
- UNEXPECTED `pwa1_probe.admin.practice.markers`
  - `pwa1_probe.admin.practice.markers.manifest_link`: false -> true
- UNEXPECTED `pwa1_probe.admin.practice_classic.html_sha256`
  - `pwa1_probe.admin.practice_classic.html_sha256`: "91037f61573904841d967d6a52776a571d009af5215c450b1e383dfa51a7bce7" -> "48cb7f1092241ff02155da8c57b01b207ef15a12406193867d82aa958abc4f6b"
- UNEXPECTED `pwa1_probe.admin.practice_classic.markers`
  - `pwa1_probe.admin.practice_classic.markers.manifest_link`: false -> true
- UNEXPECTED `pwa1_probe.anonymous.practice.html_sha256`
  - `pwa1_probe.anonymous.practice.html_sha256`: "ab48038bdab9647036fa1286c6ba83c861d8776181a0859a8832942f6e556304" -> "11961e71a125f65aafb7b5dc413f3016e8458e6bdd99ce8e5711ca700ad4cfd8"
- UNEXPECTED `pwa1_probe.anonymous.practice.markers`
  - `pwa1_probe.anonymous.practice.markers.manifest_link`: false -> true
- UNEXPECTED `pwa1_probe.anonymous.practice_classic.html_sha256`
  - `pwa1_probe.anonymous.practice_classic.html_sha256`: "cfbefbdb4f2100491ca7f5e4f5e9048e2cb8e30a06149751a7be6f3a57045deb" -> "3929586c67626277fb3329bd7bc108f4b0e349127c0a3e5f9c3a1992cc96ee11"
- UNEXPECTED `pwa1_probe.anonymous.practice_classic.markers`
  - `pwa1_probe.anonymous.practice_classic.markers.manifest_link`: false -> true
- UNEXPECTED `pwa1_probe.c.practice.html_sha256`
  - `pwa1_probe.c.practice.html_sha256`: "727c6ebfa0f6cd99e72abc1874fbddd65d6ca118968d15e3215293e08b4e5af4" -> "9d2d63c5ef538a0e9253f094cf4d8839bf2330b1ee262397a18b4b01f8e0c506"
- UNEXPECTED `pwa1_probe.c.practice.markers`
  - `pwa1_probe.c.practice.markers.manifest_link`: false -> true
- UNEXPECTED `pwa1_probe.c.practice_classic.html_sha256`
  - `pwa1_probe.c.practice_classic.html_sha256`: "727c6ebfa0f6cd99e72abc1874fbddd65d6ca118968d15e3215293e08b4e5af4" -> "9d2d63c5ef538a0e9253f094cf4d8839bf2330b1ee262397a18b4b01f8e0c506"
- UNEXPECTED `pwa1_probe.c.practice_classic.markers`
  - `pwa1_probe.c.practice_classic.markers.manifest_link`: false -> true
- UNEXPECTED `pwa1_probe.parent.practice.html_sha256`
  - `pwa1_probe.parent.practice.html_sha256`: "ab48038bdab9647036fa1286c6ba83c861d8776181a0859a8832942f6e556304" -> "11961e71a125f65aafb7b5dc413f3016e8458e6bdd99ce8e5711ca700ad4cfd8"
- UNEXPECTED `pwa1_probe.parent.practice.markers`
  - `pwa1_probe.parent.practice.markers.manifest_link`: false -> true
- UNEXPECTED `pwa1_probe.parent.practice_classic.html_sha256`
  - `pwa1_probe.parent.practice_classic.html_sha256`: "cfbefbdb4f2100491ca7f5e4f5e9048e2cb8e30a06149751a7be6f3a57045deb" -> "3929586c67626277fb3329bd7bc108f4b0e349127c0a3e5f9c3a1992cc96ee11"
- UNEXPECTED `pwa1_probe.parent.practice_classic.markers`
  - `pwa1_probe.parent.practice_classic.markers.manifest_link`: false -> true
- UNEXPECTED `pwa1_probe.teacher.practice.html_sha256`
  - `pwa1_probe.teacher.practice.html_sha256`: "ebfec9419a653c0fc41cf7e7e6ccdbde24f0d5a36586b40b1dbb6b10cb3414aa" -> "9427b4bada0c397e80ad4db8235588020d7558c3c04e86c6aa79b20fe600ada7"
- UNEXPECTED `pwa1_probe.teacher.practice.markers`
  - `pwa1_probe.teacher.practice.markers.manifest_link`: false -> true
- UNEXPECTED `pwa1_probe.teacher.practice_classic.html_sha256`
  - `pwa1_probe.teacher.practice_classic.html_sha256`: "ebfec9419a653c0fc41cf7e7e6ccdbde24f0d5a36586b40b1dbb6b10cb3414aa" -> "9427b4bada0c397e80ad4db8235588020d7558c3c04e86c6aa79b20fe600ada7"
- UNEXPECTED `pwa1_probe.teacher.practice_classic.markers`
  - `pwa1_probe.teacher.practice_classic.markers.manifest_link`: false -> true

## old_link_wrong_passage

# PWA-1 comparison 2f3b106e -> worktree@2ff0d313

PWA1_COUNTEREXAMPLE_CAUGHT old_link_wrong_passage in F0: pwa1_probe.old_link.reading.after_login

## F0 vs F0: 1 scenario(s) differ
- UNEXPECTED `pwa1_probe.old_link.reading.after_login`
  - `pwa1_probe.old_link.reading.after_login.location`: "/reading/test/ielts10_test1_reading?passage=2&task_id=27&token=<token:a.reading>" -> "/reading/test/ielts10_test1_reading?passage=1&task_id=27&token=<token:a.reading>"
  - `pwa1_probe.old_link.reading.after_login.returns_to_link`: true -> false

## F5 vs F5: 1 scenario(s) differ
- UNEXPECTED `pwa1_probe.old_link.reading.after_login`
  - `pwa1_probe.old_link.reading.after_login.location`: "/reading/test/ielts10_test1_reading?passage=2&task_id=27&token=<token:a.reading>" -> "/reading/test/ielts10_test1_reading?passage=1&task_id=27&token=<token:a.reading>"
  - `pwa1_probe.old_link.reading.after_login.returns_to_link`: true -> false

## today_value_changed

# PWA-1 comparison 2f3b106e -> worktree@2ff0d313

PWA1_COUNTEREXAMPLE_CAUGHT today_value_changed in F0: pwa1_probe.a.mp.today

## F0 vs F0: 2 scenario(s) differ
- UNEXPECTED `pwa1_probe.a.mp.today`
  - `pwa1_probe.a.mp.today.json.tasks[0].planned_minutes`: 30 -> 35
- UNEXPECTED `pwa1_probe.c.mp.today`
  - `pwa1_probe.c.mp.today.json.tasks[0].planned_minutes`: 30 -> 35

## F5 vs F5: 2 scenario(s) differ
- UNEXPECTED `pwa1_probe.a.mp.today`
  - `pwa1_probe.a.mp.today.json.tasks[0].planned_minutes`: 30 -> 35
- UNEXPECTED `pwa1_probe.c.mp.today`
  - `pwa1_probe.c.mp.today.json.tasks[0].planned_minutes`: 30 -> 35
