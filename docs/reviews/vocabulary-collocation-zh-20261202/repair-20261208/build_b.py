"""Explicit item-by-item revision of the assigned 127 review records."""
import json
import re
from collections import Counter
from pathlib import Path

HERE = Path(__file__).resolve().parent
rows = json.loads((HERE.parent / "claude-result-20261204/rows.json").read_text())
assigned = [r for r in rows if r["decision"] == "需修正英文及中文"][107:] + [r for r in rows if r["decision"] in ("建议移除补充", "仍无法判断")]
original = {r["word_id"]: r for r in assigned}
out = {}

def add(word_id, decision, en, zh, rationale, confidence, references, kind):
    assert word_id in original and word_id not in out
    phrases = [p.strip() for p in re.split(r"[;；\r\n]+", en or "") if p.strip()]
    if isinstance(zh, str):
        zh = zh.split(" || ")
    assert len(phrases) == len(zh), (word_id, phrases, zh)
    assert all(re.search(r"[\u3400-\u9fff]", s) and len(s) <= 160 and not any(ord(c) < 32 for c in s) for s in zh)
    out[word_id] = dict(word_id=word_id, decision=decision, usage_pattern_after=en,
                        glosses=[dict(en=e, zh=z) for e,z in zip(phrases,zh)],
                        confidence=confidence, rationale=rationale, references=references, change_kind=kind)

def edit(word_id, reason, en=None, zh=None, confidence="高", refs=(), kind="minimal_english_fix"):
    row = original[word_id]
    add(word_id, "需修正英文及中文", en or row["usage_pattern_after"],
        zh if zh is not None else [p["zh"] for p in row["glosses"]], reason, confidence, list(refs), kind)

def keep(word_id, zh, reason, confidence="中", refs=()):
    add(word_id, "原文可用，仅补中文", original[word_id]["usage_pattern_original"], zh, reason, confidence, list(refs), "unchanged_english")

def hold(word_id, reason):
    add(word_id, "仍无法判断", None, [], reason, "低", [], "pending_source")

def remove(word_id, reason):
    add(word_id, "建议移除补充", None, [], reason, "中", [], "remove_proposal")

edit(7046, "去掉make/reference之间多余的斜杠，恢复make reference to；其余保留。reference在后两项取推荐信/证明资料义，不强行等同推荐人。", zh="提到，提及 || 提供推荐信（证明资料） || 工作推荐信")
edit(7087, "enjoy与其宾语之间无需斜杠，恢复enjoy a stunning view；山海两种景色保留。")
edit(7118, "face在这里是及物动词，删除与dismissal之间误加的斜杠，保留被解雇及其理由两个学习点。")
edit(7130, "make contact需接with；动词contact直接接人。拆成完整结构，保留电话/邮件及保持联系的原学习点。", zh="与某人取得联系 || 通过电话/电子邮件联系某人 || 与……保持联系")
edit(7183, "realism表务实态度时通常不可数。把adopt a realism规范为adopt a realistic approach，保留原有“采取务实态度”的动作，不换成另一个新例句。", en="literary/artistic realism; political realism; adopt a realistic approach", zh="文学/艺术现实主义 || 政治现实主义 || 采取务实的态度（方法）", confidence="中")
keep(7186, "注意力不足/注意力集中 || 高度集中，也可指高浓度 || 专注于某事", "斜杠可分别展开为lack of attention和concentration of attention，均可理解；不因前一项未含词头就推断原文漏写。high concentration依语境兼有集中程度/浓度义。")
edit(7195, "将含混的public/fountain pen整理成public fountain与fountain pen，明确喷泉和钢笔两个结构；这是对缺失共有词的补全，保留源词，不新增例句。", confidence="中")
edit(7227, "删除use与binoculars之间多余斜杠，保持观鸟和观星两个用途。")
edit(7357, "hold和an exhibition构成动宾结构，删除二者间斜杠；艺术展和科学展保留。")
edit(7362, "按早产儿保温箱语境将baby/incubator连成baby incubator，原有后句提供了明确依据。")
edit(7366, "删除face与extinction之间误加斜杠，保留面临灭绝/濒临灭绝两项。")
edit(7511, "原句把includes、comes in与such as混成不完整结构。依现有“自动变速器类型”释义整理为types of automatic gearbox include，保留类型列举这一用途，不增加具体类型。", confidence="中")
edit(7576, "统一fill/drained的并列词形为fill/drain，给油箱加油/排空的含义保留。")
edit(7587, "将冠词移出斜杠，并把取消动作接到尚可取消的预约；不把cancel改为含义不同的reschedule。", en="have a missed appointment; cancel an appointment", zh="有一次未赴约的记录 || 取消预约", confidence="中")
edit(7594, "根据明确的“电动汽车”释义把electronic改为electric；开、买、研发三种动作不变。词头另存，不在本条改动。")
edit(7626, "把skating boards规范为通常指滑板的skateboards；保留玩滑板和购买两项。")
edit(7689, "保留实施/制定与有效策略的原内容，把effective放在动词选择组之外，消除并列结构不齐。", confidence="中")
edit(7704, "免费照护服务以care作名词更清楚；将free caring规范为free care，保留services/support所指的服务和支持。", confidence="中")
edit(7837, "当前释义明确为国际卫生而非机构专名，调为international health的常见语序；不改词头或另猜机构名称。", confidence="中")
edit(7954, "cathedral不照搬go to church的零冠词习惯，在go to后补the；名词词组historic cathedral和cathedral choir保持。")
edit(7992, "删除会展开为contact contact with的重复变体，保留make/have contact with与及物动词contact的用法。", zh="与……取得/有联系 || 通过电子邮件/电话联系某人")
edit(8008, "把regular customer、customer service、satisfied customer三个结构完整分开，避免斜杠的共同修饰范围不清。")
edit(8061, "trance-like entrance混淆了trance和动词entrance；当前释义已有“使入迷”，规范为be entranced by，保持该义项。", confidence="中")
edit(8082, "eat与fast food组成动宾结构，删除误加斜杠，快餐店词组保留。")
edit(8181, "a tropical nation与an island nation都可成立，不应因前者未含island就换成新词组；只修正island前冠词并明确两种结构。", en="a tropical nation/an island nation; island in the middle of a lake", zh="热带国家/岛国 || 位于湖中央的岛屿", confidence="中")
keep(8242, "在菜单上 || 从菜单中选择 || 数字化选项/菜单选项", "digital options和menu options都可作普通名词短语。缺少上下文，不能仅因digital options未含词头就断言漏了斜杠；保持两个可能的选项类别，不合并成新概念。")
edit(8245, "为午夜钟声相关表达明确动词的受事：strike the midnight bell。保留strike和midnight bell原词，不改成另一个主语发声的例句。", en="at midnight; strike the midnight bell; midnight deadline", zh="在午夜 || 敲响午夜的钟 || 午夜截止时间", confidence="中")
edit(8333, "本轮统一建议与理由。为避免把地区可数用法误当通用范例，采用明确的a bottle of pop，保留喝一份汽水的意思；不再填写与理由矛盾的a soda pop。", en="pop music; a pop sound; drink a bottle of pop", zh="流行音乐 || 砰的一声 || 喝一瓶汽水", confidence="中", refs=["https://dictionary.cambridge.org/dictionary/english-chinese-simplified/pop"])
hold(8345, "computer TV/education program可涉及计算机电视节目、计算机教育项目，也可能漏了分隔。既有“程序；节目”释义不足以确定原意，不直接改成三个独立例句；需源语境确认。")
edit(8366, "原括注明确要示范rend的过去形式；将torn最小替换为rent，保留因悲痛而撕裂的原学习点，不改为布料裂口的新例句。rent作rend过去式/过去分词属较文学的用法。", en="pay rent; rent a car/apartment; rent by grief (rent as past participle of rend)", zh="付租金 || 租车/租公寓 || 被悲痛撕裂（rent为rend的过去分词，文学用法）", confidence="中", refs=["https://www.merriam-webster.com/dictionary/rend"])
edit(8533, "go for a walk是散步的常用搭配，仅把walking改为walk；词形变化合理，无需为保持词头重新造例句。")
hold(8553, "pull on wool可能是拉扯羊毛，也可能省略羊毛衣物，不能证实是欺骗习语的残缺。撤回补成pull the wool over someone's eyes的猜测；需原文或明确编辑意图，暂不提供整条译文。")
edit(8581, "将call/visit的受事和be located near的位置表达分开，避免near错误地套给call/visit。保持消防站及三个原动作关系。", confidence="中")
edit(8816, "保留use/take两个动词，删除public transport之前多余斜杠。")
edit(8880, "study与engineering可直接相接；第二种职业身份改为be an engineer in engineering，仍显重复，因此保留其明确的工程从业含义work in engineering，未增加行业或职位。", confidence="中")
hold(8888, "essay作动词可表尝试，但原essay an attempt的具体句意和搭配依据不足。改为essay a task会更换宾语和例句；不凭同义重复就断言绝对不成立，暂待来源确认。")
edit(8920, "删除fireworks前多余斜杠，保留set off/display两个动词及色彩/声响描述。")
edit(9191, "major作为形容词需要其名词，补出major port并与seaport并列；抵达/离开港口的结构保持。")
keep(9344, "specially + 过去分词（专门……的）/ specially for + 目的（专为……）", "原文是两种合法语法结构的简记，抽象说明本身不等于错误。Cambridge同时示范specially trained与specially for，保留原文，不强制换成designed/made的新例子。", "高", ["https://dictionary.cambridge.org/dictionary/learner-english/specially"])
edit(9449, "把人的紧迫感规范为feel a sense of urgency about，保持原有feel和about的意义关系；前面urgent修饰事物的三项保留。", confidence="中")
keep(9458, "机动车 || 公共车辆（供公众使用或乘坐的车辆） || 表达的媒介（手段）", "public vehicle有官方文本用例，不应一律视为英语错误或改成具有特定法规范围的public service vehicle。此处按普通描述译为公共车辆；不据历史法条推定现行法律分类。", "中", ["https://www.legislation.gov.uk/ukpga/1983/2/part/II/enacted?view=plain"])
edit(9579, "把cause anxiety与anxiety about the future完整写出，避免cause错误地与about the future连接；保留原两种语义。")
hold(9594, "approach a method可能涉及如何理解/着手某种方法，不能仅凭低频就确定为错。Claude改成task并增加a new approach to，已换学习点；缺原句不采取该替换，需语境确认。")
edit(9661, "barely visible中的visible是形容词，把说明从verb补全为verb/adjective，与现有例子一致。")
keep(9830, "律师事务所的客户 || 忠实的支持者群体/客户群", "斜杠可直接展开为loyal base和client base，分别指忠实的支持者群体和客户群；两者均可成立，无需假定漏词并改写成loyal client base。保留原有学习点。")
keep(9974, "电影/文学评论家 || 严厉的/持赞成态度的评论者", "harsh critic与favorable critic分别描述评论者的严厉或赞许态度，原文可用。北得克萨斯大学馆藏论文有Another favorable critic的明确用例。撤回把favorable改为fierce的建议，该改法会反转原来的正面态度。", refs=["https://digital.library.unt.edu/ark:/67531/metadc130596/m2/1/high_res_d/n_03188.pdf"])
hold(10037, "孤立in definition可能省略了更大的结构，未能证明原作者想说by definition。其他两段明确，但不擅自把“在定义上”改成“按定义”；整条待来源确认。")
keep(10065, "计算机辅助出版/桌面出版 || 清理你的电脑桌面", "斜杠可直接展开为computer publishing和desktop publishing，均可按出版方式理解；无需猜测原文漏了分隔符，将其中一项改成computer desktop。clear your desktop按电脑桌面的上下文译。")
edit(10078, "electronic与device应相连，完整列出electronic device和a device for...，保留设备和用途两种表达。", confidence="中")
edit(10171, "补全chief/news所修饰的editor，并把editor-in-chief单列，保留原三类编辑岗位。")
edit(10204, "把bitter enemy和enemy forces分列，避免bitter错误地修饰forces；其余两项保留。")
edit(10272, "明确各宾语：a deadline/an offer/help，避免原冠词a错误共用于offering/help；中文相应区分延长、提出和提供。", confidence="中")
edit(10349, "play a fool on someone混合了几种结构，按现有“愚弄某人”意图规范为make a fool of someone；第一段不变。", confidence="中")
edit(10631, "区分feel joy和be filled with joy，避免feel with joy的不完整结构；喜悦的泪水保留。")
edit(10765, "把win放到奖牌名词组前并补a，保留金银铜三种奖牌。")
edit(10812, "形容词careless与motorist之间不需要斜杠，合并为a careless motorist；后面的高速公路驾车者不变。")
edit(10848, "lose one's nerve和have the nerve to do使用单数nerve表示勇气；仅修正单复数，保留失去勇气/敢于做两种原意义，不更换为镇静和钢铁意志的新例子。", en="get on someone's nerves; lose one's nerve; have the nerve to do", zh="让某人心烦 || 失去勇气 || 有胆量做（常含“竟敢”的语气）", refs=["https://dictionary.cambridge.org/us/dictionary/english/lose-nerve?topic=cowardly", "https://dictionary.cambridge.org/dictionary/english/nerve?topic=anxiety-and-worry-general-words"])
edit(11046, "删除prawn前的斜杠，并用复数prawns泛指食用/烹饪的对虾；捕虾用法保留。")
edit(11058, "well修饰prepared，作为可选副词放入括号，不与prepared并列。")
hold(11100, "on the prompt缺上下文，可能涉及提示内容或提示出现时，也可能误写。改成at the prompt会限定为系统提示符，新语境未获来源支持；前两段明确但整条先待定。")
edit(11122, "保留throw a punch并删去重复而不自然的punch a punch变体；打孔表达不变。")
edit(11154, "若要表示对某人作反应，使用react to someone；最小替换介词，保留原先的someone，不新增愤怒/惊讶情绪。", en="react to something; react to someone", zh="对某事作出反应 || 对某人作出反应", confidence="中")
edit(11347, "把severely明确放到criticized/injured之前，另保留punished severely；只整理修饰范围，没有新增动作。")
edit(11515, "evidence在此不可数，从带a的amount/increase组中分开。substantial evidence译为大量/实质性证据，不夸大为必然确凿。", zh="相当大的数量/大幅增长 || 大量证据（实质性证据）")
edit(11876, "保留would like/would rather，并把过去习惯的说明写清为repeated past actions。would不能在所有过去状态中直接替代used to，中文不再笼统说完全相当于used to。", en="would like / would rather / would + verb (repeated past actions, like used to)", zh="想要 / 宁愿 / would + 动词（表示过去反复发生的动作，类似used to的部分用法）", confidence="中")
edit(11923, "删除adviser前误加的斜杠，使financial/legal共同修饰adviser；担任顾问的表达保留。")
hold(11967, "insurance assurance可能是两个近义概念的并列或误拼，未提供支持替换为life assurance的原意。前两项可理解，但不把第三项自动换成新保险种类，待原文确认。")
edit(12141, "将cause distraction和a distraction from work分开，恢复动词与名词两种结构，原学习点保留。")
edit(12175, "build/expand直接接an empire，collapse作名词时接of an empire，分开写清，不新增内容。")
edit(12191, "删除conduct和an evaluation之间误加的斜杠；under evaluation保留。")
edit(12254, "genetic gene作为孤立学习搭配重复且未给有用区别，删除这一冗余项，保留明确的eye color例子；不增写原文没有的显性/隐性基因知识。", en="a gene for eye color", zh="与眼睛颜色有关的基因", confidence="中")
keep(12294, "原因由此而来 || hence + 名词（可构成省略动词的结果说明）", "hence + 名词可以构成结果性说明，后接reason在适当上下文中可理解；不能仅凭词义相关就断言一律病句。保留原说明，不把reason擅自换成name；完整句仍需依语境使用。", "中", ["https://dictionary.cambridge.org/us/dictionary/english/hence"])
edit(12314, "明确pop idol与idol worship两个原结构，避免斜杠使修饰对象不清；童年偶像保留。", confidence="中")
keep(12373, "研究过/工作过/受到深入研究", "原文可作为三个过去式/分词表达并列，intensively只明确出现在最后一项；不能自动把它补到所有动词上。按原形式翻译，不增加原文未写的修饰关系。", "中")
keep(12411, "民族运动/解放运动 || 从压迫中获得解放", "national movement和liberation movement均可成立，不因前一项未含词头就断言漏分隔；不合并成含义更窄的national liberation movement。")
edit(12421, "long-time修饰多年相识或长期从事的人；影响的持续时间用long-term。只将第二段改为long-term effects，保留长期影响这一原学习点。", en="long-time friend/colleague/user; long-term effects", zh="多年的朋友/同事/用户 || 长期影响", refs=["https://dictionaryblog.cambridge.org/2019/05/29/abiding-memories-and-long-term-effects-words-that-mean-lasting-a-long-time/"])
edit(12472, "补全basic necessity和necessities of life两个名词结构，保留out of necessity；中文区分必需品与必要性。")
edit(13097, "为学习材料去掉同义重复的concede a concession变体，保留make/grant a concession。此为表达精简，不声称任何重复表达在所有语境都不合语法。", confidence="中")
edit(13355, "删除hostility前多余斜杠，保留show/display两个动词和武装敌对表述。")
edit(13587, "将increase放在output/production前，使其修饰两个名词；其余输出/人均产出保留。", zh="提高产出/增加生产 || 能量输出 || 每名工人的产出")
edit(13775, "practice直接接self-discipline，删除二者间斜杠；自律强弱描述保持。")
edit(14008, "choose直接接职业；call to a vocation在此表示被召唤从事某职业，补成be called to。保留选择与使命召唤两个原学习点，不改为另一for结构。", en="choose a vocation; be called to a vocation", zh="选择职业 || 感受到从事某种职业的召唤（使命）", confidence="中")
edit(14045, "回报可用high形容，作物产量用large crops更清楚。保留原有高回报/大量作物含义，不删去产量大小的信息。", en="yield high returns; yield large crops; yield to pressure/demand", zh="带来高回报 || 出产大量作物 || 屈服于压力/顺从要求", confidence="中")
edit(14055, "分别写清grateful for something与grateful to someone for something，避免两个介词共用人和事时误读。")
edit(14060, "telephone/radio共同修饰operator，删除operator前斜杠；machine operator不变。")
edit(14071, "分别保留名词disgust at、被动be disgusted by、feel disgust和及物disgust sb with，补全句架，避免误把feel接人或名词disgust接by。", en="disgust at sth; be disgusted by sth; feel disgust; disgust sb with sth", zh="对某事的厌恶 || 因某事感到厌恶 || 感到厌恶 || 用某事使某人厌恶", confidence="中")
edit(14128, "把合成词leapfrog单列，并让over/into共同接leap；保留take a leap。", zh="跳过/跳进 || 玩跳背游戏，也可比喻越级跃进 || 纵身一跃，也可比喻冒险迈出一步")
keep(14332, "使某人有权得到某物 || 有权…… || 给一本书起名为……", "title本身可作动词表示给作品命名。原补充允许相关词和词形，不因它不是entitle就换成新例句；三段按现有词义翻译。", "高")
edit(14434, "与11122同类，去掉punch a punch重复变体，保留挥拳和打孔表达。")
edit(14548, "bear a resemblance to结构完整；删除导致resemble a resemblance to的重复变体。")
edit(14926, "学习表达采用investigate直接接宾语的常见结构，只删除第二段多余的into，不把动词示例改为名词investigation。", en="investigate a crime/claim/phenomenon; investigate sth", zh="调查犯罪/核查说法/研究现象 || 调查某事", confidence="中")
edit(14949, "hold a minority opinion需完整冠词和名词结构，删除误加斜杠并补a；两项群体用法保留。")
edit(15018, "拆清electric kettle与kettle whistling，后者补成完整句；保留原电水壶及鸣叫两种内容。")
edit(15230, "student作participation的修饰语，删除二者间误加斜杠；鼓励参与的表达不变。")
edit(15231, "将source of distraction、distraction from和cause distraction during三个句架写全，保持分心来源、对象和发生时间的原内容。")
edit(15275, "先把混入的西里尔字母с换为拉丁c，再区分impart knowledge to students与inculcate knowledge in students。后者不能共用to；中文明确灌输具有反复教授的含义。", en="impart knowledge to students; inculcate knowledge in students", zh="向学生传授知识 || 向学生反复灌输知识", refs=["https://dictionary.cambridge.org/dictionary/english/inculcate?topic=saying-again", "https://www.oxfordlearnersdictionaries.com/definition/english/inculcate"])
keep(15332, "发送/接收电报", "Merriam-Webster明确列出telegraph名词义2为telegram，不能把a telegraph一律判错。保留英文；若将来统一采用更常见telegram，应当作为教材用语规范另行编辑。", "高", ["https://www.merriam-webster.com/dictionary/telegraph"])
edit(15438, "enjoy prestige为动宾搭配，删除误加斜杠；国际声望词组保留。")
edit(15515, "conduct接an assessment，删除误加斜杠；student/course evaluation保留并保留学生评价的施事/受事语境开放性。", zh="进行评估 || 学生评价（对学生或由学生作出的评价）/课程评估")
edit(15620, "enjoy someone's company与keep company with someone句架不同，分开保留，中文对应喜欢陪伴与作伴。")
edit(15737, "把cause congestion和congestion leads to delays分开，保留引发拥堵与造成延误两个关系。")
edit(15860, "natural resources组成完整名词组，删除其中斜杠，consume/deplete两个动词不变。")
edit(15916, "promote直接接ecotourism，删除误加斜杠；参与生态旅游的结构保持。")
edit(15917, "backpacking backpacker在此未增加可区分信息，删除冗余变体；保留预算旅行和独立旅行两种类型。此为学习表达精简，不凭重复就推断原来源错误。", confidence="中")
edit(16101, "去掉重复的starve like you're starving变体，保留look like you're starving及两种原有饥饿表达。", confidence="中")
edit(17168, "一般宇宙语境下，膨胀用universe作主语，探索用人作施事；拆开expand/explore，避免误成使宇宙膨胀的指令。", confidence="中")

hold(3494, "补充明确断言这是书名/文学作品标题，但没有作品出处可核对。不能据字面翻成泥土，也不能证实《炽热的地球》；保留待来源确认。说明性文字本身并非不合格的理由。")
hold(3744, "electronic director可能是专门设备或其他术语；现有导航/自动化说明未提供具体来源，无法核实所指。暂不改成directory或其他词。")
remove(3774, "此补充重复了结构不完整的experimental for construction，并断言其通常修饰材料/方法，却未给出完整被修饰语。建议移除这条学习补充，词头及原材料保留待溯源；本建议不执行删除。")
remove(4237, "原补充把pal group relationship断言为学术社会学术语，但没有出处支持这一强断言。建议移除该说明；不据相似拼写自动替换成peer group relationship，原词条保留。")
remove(4241, "当前补充只笼统断言该短语常见于政策讨论，缺乏具体用法或来源；建议移除这段低信息量说明。词头双重所有格的问题留作独立核查，不由本建议修改。")
hold(4276, "原始Planting Garden可能是场所名称，也可能是普通描述；补充将其用作蔬菜/香草花园未获语境支持。保留待查，不强改为vegetable/herb garden。")
hold(4326, "public skills可能涉及公共表达、公共事务或人际技能，当前词义不足以排除歧义。句架可理解，但中文必须先确定public所指，暂缓。")
hold(4480, "两段可能分别指天空和实体穹顶。缺少出处，无法确认是否有意涵盖两个义项；不把其中一义强行套到整条，暂待语境。")
hold(5639, "票名可能是特定场所产品名，也可能混淆fast-track/fast-lane。无法只凭一般习惯确定正式名称，保留来源待核，不自造新票种。")
hold(5770, "coverage lettering字面可解释，但未给出地图/服务指南上的真实例句，无法确定是覆盖标注还是识别错误。不把它自动改成coverage map/area，待出处确认。")
hold(5994, "community reference可能是社区推荐人/证明资料，也可能是参考信息。现有serve as/local两个框架不能消除歧义，需要原句才能准确译中文。")
hold(6201, "词头、释义和study/research in ethnics之间关系尚不清楚，不能直接在ethnology、ethnic studies或ethics之间选择。ethnic groups虽明确，但整条在词头来源核实前暂缓。")
hold(6836, "carbon mining及storage可能涉及开采、碳移除或特定术语，当前无出处，不能自动换成coal mining或carbon capture and storage。暂缓，避免改变技术概念。")
hold(7043, "现有中文“袭警”与police offence的可能含义不一；没有法域和原句，无法确定是警察违法、治安违法还是袭警。仅做语义待定，不作法律判断。")
hold(7602, "core food discipline可能是文章自定义概念，当前重复式搭配没有提供定义。不能把字面猜测包装成确定的中文释义，待源文。")
remove(7628, "postal by mail service/option未交代postal和by mail的语法关系，不能作为清晰学习表达。建议移除这条补充并保留原词条溯源；不猜成两个表单选项后直接写回。")
hold(7684, "beach liens需要具体法域/出处才能判断所指；现有词条及例句不足以确认真实概念，不断言术语不存在，也不猜成beach lines。")
hold(7749, "an insufficient banknote可能想说支付金额不够、单张面额不足或现金不足，三者译法不同。缺支付场景，暂不把它强改为insufficient cash。")
hold(7846, "pressure heat可能是省略、复合术语或误识别；补充的领域断言不足以确立术语。不能无依据换成heat and pressure，待原文核对。")
hold(12074, "与5770相同，coverage lettering在当前地图/指南语境中缺来源，不自动改成coverage map/area。需原句确认所指。")
hold(15679, "touch不符合此处形容词框架，但tough和touchy分别可对应现有不同释义，不能可靠二选一。需词头来源确认，暂不提供整条建议。")

assert set(out) == set(original), (set(original) - set(out), set(out) - set(original))
result = [out[r["word_id"]] for r in assigned]
for record in result:
    if record["decision"] == "原文可用，仅补中文":
        assert record["usage_pattern_after"] == original[record["word_id"]]["usage_pattern_original"]
HERE.mkdir(parents=True, exist_ok=True)
(HERE / "review-edits-b.json").write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n")
print(json.dumps({"rows":len(result), "counts": dict(Counter(r["decision"] for r in result)), "changed_from_claude":sum((r["decision"],r["usage_pattern_after"],r["glosses"]) != (original[r["word_id"]]["decision"],original[r["word_id"]]["usage_pattern_after"],original[r["word_id"]]["glosses"]) for r in result)}, ensure_ascii=False))
