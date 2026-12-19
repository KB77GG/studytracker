# PWA-1 local check: PWA1_LOCAL_PASS

- mode: worktree, head 2ff0d313947b
- started 2026-12-19T05:31:26+00:00, 943.5 s, exit 0

| step | status | seconds | detail |
|---|---|---|---|
| pwa1_selfcheck | pass | 37.1 | PWA1_SELFCHECK_OK, 24/24 checks true |
| d0_acceptance | pass | 304.8 | 63 PASS, W6_D0_ALL_PASS, 24(9 skipped)/49/119/JS 60, compat rc 0, 4 D0 counterexamples rc 1 |
| pwa1_server_tests | pass | 6.5 | Ran 5 tests, OK, PRIVATE_CONFIG_OK |
| browser_chromium | pass | 271.0 | PWA1_BROWSER_OK, 53/53 declared cases passed, 260.9s |
| browser_webkit | pending |  | 待验: WebKit cannot launch here (Error: browserType.launch: Executable doesn't exist at <browsers>/webkit-2359/pw_run.sh). WebKit is not installed for this Playwright. To prepare it outside the checkout: `npx playwright@<the installed version> install webkit` (Linux also needs `npx playwright install-deps webkit`, root), then point PLAYWRIGHT_BROWSERS_PATH at that browser directory and rerun. A Playwright WebKit pass is still not an iPad Safari pass: that row stays 待验 until DEVICE_CHECK.md is done on a real iPad. |
| compare_clean | pass | 66.8 | PWA1_COMPARE_CLEAN: F0 vs F0 and F5 vs F5, 0 differences over {'responses': 249, 'db': 184, 'c1_cases': 6, 'pwa1_values': 89} |
| counterexample_install_flag_leaks | pass | 58.8 | PWA1_COUNTEREXAMPLE_CAUGHT install_flag_leaks in F5: pwa1_probe.c.practice.html_sha256 |
| counterexample_old_link_wrong_passage | pass | 58.5 | PWA1_COUNTEREXAMPLE_CAUGHT old_link_wrong_passage in F0: pwa1_probe.old_link.reading.after_login |
| counterexample_today_value_changed | pass | 62.1 | PWA1_COUNTEREXAMPLE_CAUGHT today_value_changed in F0: pwa1_probe.a.mp.today |
| counterexample_c1_error_only_when_on | pass | 69.1 | PWA1_COUNTEREXAMPLE_CAUGHT c1_error_only_when_on in F5: compat_probe.c1.blank |
| legacy_cdn_hosts | pass |  | 5 hosts all referenced on 2f3b106e (templates/static); aborted in this run: ['cdn.jsdelivr.net', 'cdnjs.cloudflare.com', 'images.unsplash.com'] |
| https_contract | pass |  | READY for a correct test config, REFUSED for 9 wrong configs, devices still 待验 |
| https_site | pending |  | 待验: no independent HTTPS test site configured (PRACTICE_PWA1_HTTPS_CONFIG unset); the HTTPS device run does not start |
| devices | pending |  | 待验: mac_chrome, windows_chrome_or_edge, ipad_safari, wechat_test_build |

## Cleanup

- temporary_root_removed: True
- no_leftover_processes: True
- no_leftover_browser_homes: True
- checkout_unchanged: True
- evidence_clean: True
- problems: []

## 待验 (never counted as passed)

- browser_webkit
- https_site
- devices
