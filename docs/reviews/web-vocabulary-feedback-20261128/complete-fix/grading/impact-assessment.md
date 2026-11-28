# 完整中文释义规则影响核对（2026-11-28）

用户询问影响大小。本轮只读产品/测试与调用路径，没有再次修改判分或运行大套件。

直接体验风险主要是看英文写中文（en_to_zh）的自由填写：当前标准只有“合理的”时输入“合理”被拒，这是现有test_vocabulary_answer_contracts.py:79明确的预期；词书未列的同义表达也会拒绝。多义词只需一个完整已列义项，不必写全词条，例如“自行车；脚踏车”任一项可通过。原“不可见”冒充“可见”等错误放行已堵住，但不能据此声称中文自由输入体验影响很小。

选择题正确选项、英语拼写与数字不因这条自由中文规则变难。共享后端涉及网页/小程序词汇group、autonomous review、旧mastery和旧dictation_review；没有小程序发版并不意味着共享后端改动不影响小程序。api/dictation的helper调用位于申诉already_accepted检查，已更正student-contract措辞；不据此扩称所有课堂模式。

尚无生产词书释义分布与真实学生答法统计，不能给出受影响人数或比例。建议上线前为合理的中文表达补充受控可接受变体/明确同义别名，并用正反例验证；不要回退任意子串包含，也不能全局随意删除“的/不/无”等字。只增加“完整释义”提示不足以解决语义正确却被拒的体验问题。此为当前风险评价与建议，未宣称变体支持已实现。

核查命令：在实施树rg -n 'is_chinese_answer_correct|normalize_chinese_answer' --glob '*.py' --glob '!docs/reviews/**'；读取tests/test_vocabulary_answer_contracts.py:23-84、api/dictation.py:1540-1580、services/dictation_review.py:362-392及原学生契约。产品19项SHA与source-manifest一致。没有生产访问/学生数据读取/历史改分，没有commit/push/deploy或小程序发布。
