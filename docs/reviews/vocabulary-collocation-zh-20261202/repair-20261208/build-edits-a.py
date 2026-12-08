"""Explicit, individually read adjudications for the first 107 English-edit rows."""
import json
import re
from pathlib import Path

HERE = Path(__file__).resolve().parent
source = json.loads((HERE.parent / "claude-result-20261204/rows.json").read_text())
assigned = [r for r in source if r["decision"] == "需修正英文及中文"][:107]
by_id = {r["word_id"]: r for r in assigned}
C, O = "@claude", "@original"
out = {}

def add(id, en, zh, why, confidence="高", references=()):
    original = by_id[id]
    en = original["usage_pattern_after"] if en == C else original["usage_pattern_original"] if en == O else en
    zh = original["zh_parts"] if zh == C else zh
    parts = [x.strip() for x in re.split(r"[;；\r\n]+", en) if x.strip()]
    assert len(parts) == len(zh), (id, parts, zh)
    keep = en == original["usage_pattern_original"]
    out[id] = dict(word_id=id, decision="原文可用，仅补中文" if keep else "需修正英文及中文",
                   usage_pattern_after=en, glosses=[dict(en=e, zh=z) for e,z in zip(parts,zh)],
                   confidence=confidence, rationale=why, references=list(references),
                   change_kind="unchanged_english" if keep else "minimal_english_fix")

def pending(id, why, references=()):
    out[id] = dict(word_id=id, decision="仍无法判断", usage_pattern_after=None, glosses=[],
                   confidence="低", rationale=why, references=list(references), change_kind="pending_source")

add(408, "main entrance/exit; entrance fee", ["主入口/主出口", "入场费，门票费"], "将 entrance 与 exit 明确作为备选名词，保留原有入口/出口学习点；不采用无来源的 side entrance 替换。")
add(481, C, C, "拆开 conduct an interview 和 interview someone，补出 conduct 在面试义下所需的名词宾语。be interviewed for 保留搭配占位式省略。")
pending(521, "social coverage 可指社会事务报道，也可能是 social media 或 social media coverage 被错误压缩。没有原句不能断定拆成社交媒体和媒体报道就是原意，暂缓整条而不新增义项。")
add(530, O, ["必要内容/矿物质含量", "富含矿物质"], "essential content 可作普通名词短语表示必要内容，并非语法错误；mineral content 是矿物质含量。不同搭配未必都含词头，不把 essential 擅自补成 essential minerals。", "中")
add(545, C, C, "保留人性、自然界/性质和自然法则三项；去除 natural nature 的非必要重复，不另添加新例句。此为学习材料精简，并不声称所有修辞性重复都不合语法。", "中")
add(549, O, ["社会基础设施/计算机基础设施/网络基础设施", "建立/扩大网络（也可指人脉网）"], "三个修饰语可共享 infrastructure；不因前两项没有 network 就推定原意有误。保留全部原英文，按各自实际词义翻译。", "高", ["https://www.ons.gov.uk/economy/economicoutputandproductivity/productivitymeasures/articles/developingnewmeasuresofinfrastructureinvestment/july2026"])
pending(556, "do numbers 缺上下文，可能是计算相关缩写，也可能是播放量/销量表现的口语。不能用 be good with numbers 的新学习点代替；phone numbers 和 basic numbers 本身可译，首段需出处。")
add(582, "wear perfume; perfume sth with perfume; the perfume of flowers", ["搽（喷）香水", "用香水使某物带上香味", "花香"], "将名词用法和动词用法分开，给 perfume 动词补 sth 宾语，同时保留原有 with perfume；不换成无关例句。")
add(996, C, C, "将武术活动搭配规范为 practice/do judo，保留日本武术说明；普通名词 judo 小写。")
add(1066, C, C, "补齐 distant planet，并将 exoplanet 前冠词改为 an；第二段按太阳系语境理解，未推广为所有系外行星都绕太阳。", "中")
add(1079, C, C, "用括号标出可选副词 well，使 for 前完整保留 prepared；食品/饭菜搭配保留。")
add(1165, C, C, "表示总计达某数时 total 可直接接数额，去掉 to；保留总金额/总费用与 in total。", "高", ["https://dictionary.cambridge.org/dictionary/english/total"])
add(1178, O, ["打字速度", "打字技能", "be typical of：是……的典型（不来自 typing）"], "第三段明确写有 not from typing，可作为词形辨析说明保留；补充区不限固定搭配，不把说明自动删除。词头释义中的典型表现仍需另核，不在本次改写。", "中")
add(1191, C, C, "补出 use/sit in a wheelchair，并将无障碍建筑单列，避免把坐轮椅和建筑混作同一个宾语结构。")
add(1222, C, C, "为 busy 补出共同名词 port，保留 seaport 的独立海港义；并非将 busy seaport 判为重复错误。")
add(1271, O, ["主要城市，大城市", "世界各地的城市", "城市（urban 强调城市属性）"], "urban cities 有语义重复，但不构成必须换成沿海城市的理由。保留并直译，不凭空新增 coastal 所表达的地理信息。", "中")
add(1292, C, C, "将 regular customer、customer service、satisfy customers 明确分开，使常客、客服和使顾客满意各有完整结构；未引入新主题。")
add(1308, C, C, "把引起注意的习语规范为 catch someone's eye，保留其他两项。允许合法词形变化，不为词头复数另换习语。", "高", ["https://dictionary.cambridge.org/us/dictionary/english/catch-eye"])
add(1449, C, C, "去掉把修饰词 math 与 workbook 隔开的斜杠，得到数学练习册；保留完成练习册。")
add(1498, "see a rainbow; a rainbow appears after rain; a symbol of hope", ["看见彩虹", "彩虹在雨后出现", "希望的象征"], "补齐 see 的宾语和 appears 的主语，保持看到彩虹、雨后出现及希望象征三个原学习点。")
add(1575, C, C, "将 tax/purpose 规范为 tax purposes，保留 assessed as/to be 的判定结构；不添加新的评估类型。", "中")
add(1595, C, ["与某人取得联系", "通过电话/电子邮件联系某人", "与……保持联系"], "将 make contact with 和 contact someone 两种结构拆开，保留原来的电话/邮件方式与 be in contact with；与同源7130保持一致。")
add(1640, "a gene for (a trait); genes", ["决定（某种性状）的基因", "基因"], "只移除 genetic genes 中重复的 genetic，保留原学习点；不以新增的显性/隐性基因替换来源。", "中")
add(1693, "highly predictable; the outcome is predictable", ["高度可预测的", "结果是可预料的"], "精简 predictably predictable 的重复并给完整句中的 outcome 补 the，不新增别的搭配。", "中")
add(1729, O, ["发送/接收电报", "用电报发送消息"], "Merriam-Webster 将 telegram 列为 telegraph 名词第二义，原文不必因较少见义项改写；保留字面来源并对应中文。", "高", ["https://www.merriam-webster.com/dictionary/telegraph"])
add(1807, "hire accountants; accountants prepare tax returns; certified/public accountants", ["聘请会计师", "会计师编制纳税申报表", "获认证的会计师/执业会计师"], "拆开 hire 与完整主谓句。certified accountants 与 public accountants 可分别成立，不能仅因CPA常见就强行合并并丢失原来的两种表达。", "中", ["https://dictionary.cambridge.org/dictionary/english/accountant", "https://dictionary.cambridge.org/dictionary/english/certified-public-accountant?topic=accounting"])
add(1933, O, ["花生酱", "咸花生", "为花生着迷（夸张说法）"], "go nuts 的比喻成分不要求整个 go nuts for peanuts 是词典固定习语；可作为对花生非常着迷的组合表达。不能擅自换成少量报酬的 work for peanuts。", "中", ["https://dictionary.cambridge.org/dictionary/english/nuts?topic=excited-interested-and-enthusiastic"])
add(2002, C, C, "将数据库采用当前通行合写 databases；scientific bases 和 military bases 保留，中文不必强行用们标复数。不因词头匹配改成客户群。", "高")
add(2040, "commercial/residential building; under construction", ["商业/住宅建筑", "正在建设中"], "保留建筑类型和在建状态，只去掉不自然的 under building 备选，不添加新例句。")
add(2044, C, C, "把 school bus 与 bus stop 分开，避免 school 被错误地只与 stop 组合；第一组乘车动词保留。")
pending(2086, "under check 可疑，但可能想表达正在检查或受到控制；仅凭当前内容不能选定 keep in check 的克制义。其余检查邮件/入住/旅行支票可理解，先核首段来源再决定，不自动加入控制某事的新义项。")
add(2121, O, ["与同伴一起旅行/与同伴相伴"], "traveling with a companion 和 companionship with a companion 均可组合理解，后者略重复但不是不能成立；不删除相伴内容，也不新增 travel companion。", "中")
add(2129, C, C, "把动词清单统一成原形 hold，与 attend/convene 平行。属于教学列举形式规范，不宣称不同句法语境下 held conferences 本身错误。", "中")
add(2132, C, ["交通拥堵", "鼻塞", "肺部充血或液体淤积"], "将鼻部和肺部的 congestion 分开。按词典身体部位中血液或其他液体过多的含义翻译，不将肺部词义简单等同鼻塞。", "高", ["https://dictionary.cambridge.org/dictionary/english/congestion?topic=colds-and-flu"])
add(2140, C, C, "为 make contact 补 with，并与直接及物的 contact someone 拆开；身体接触和保持联系保留。")
add(2178, O, ["常规服务/客户服务", "吸引新顾客"], "regular service 与 customer service 都是成立的普通短语；不能因为词头customer就把前者猜成regular customer。保留源文两项含义。", "中")
add(2412, C, C, "将名词定语 household 改为单数并去除破坏组合的斜杠，形成平均家庭收入；第二项家庭复数保留。")
add(2672, C, C, "陶器总称用不可数pottery，陶器作坊可用potteries；分别保留两个义项，词头及既有释义问题单独记录，不代为改库。", "高")
add(2747, "pay rent; rental income; tear/rend a garment (past tense of rend: rent)", ["付租金", "租金收入", "撕裂衣物（rend 的过去式为 rent）"], "rent 确为旧式/文学用法rend的过去式，不能断言没有撕裂义。用明确词形说明修复时态混列，保留撕裂衣物的原学习点，不另换布料裂口。", "高", ["https://dictionary.cambridge.org/us/dictionary/english/rent"])
add(2832, C, C, "将catch与宾语shoplifters连成完整抓捕表达，保留商店偷窃说明。")
add(2853, "during sleep; sleeping bag/pill; light/deep sleep", ["睡眠期间", "睡袋/安眠药", "浅睡眠/深睡眠"], "修正during后的名词形式，并把浅/深睡眠整理成通常表达；保留睡眠深浅内容，不换成新的睡眠习惯主题。")
add(2874, "a true sportsman; amateur sportsman; sporting spirit", ["真正有体育道德的人", "业余运动员", "体育精神"], "将sportsman spirit整理为sporting spirit，保持体育精神的原义；不为词头原形限制合法派生形式。")
pending(2889, "under pressure and steam 的关系不清，可能是蒸汽压力表达残缺，不能推定为释放情绪的 let off steam。前两项正常，第三项需出处后再修。")
add(3021, "in my view; scenic view; view from the window; view sth as evidence", ["依我看", "优美的景色", "从窗口看到的景色", "把某物视为证据"], "补齐scenic view并把窗外景色单列；用sth明确view作动词的宾语位置，未改变各义项。")
add(3124, C, C, "将名词常识规范分写common sense，形容词commonsense保留；属于词形规范，不改动词头记录。", "高", ["https://www.collinsdictionary.com/dictionary/english/common-sense"])
add(3243, "mid-20th century / mid-term / in the middle of", ["20世纪中叶 / 期中 / 在……中间"], "原注释已给出in the middle of，将错误的in the mid of直接改为该表达并去除误导注释；不新造七月中旬的例句，也消除括号内分号切断问题。")
add(3263, "optic nerve, optic fiber, optical illusion", ["视神经，光纤，视错觉"], "将illusion的修饰词规范为optical，保留视觉错觉学习点；不同派生词形可并存，不因此删除整项。")
add(3335, C, C, "只将括号内分号改逗号，防止系统按分号拆断同一段；保留英美常见用法区别，不把US: ill误判为错误。")
add(3433, C, C, "分开聘请会计师的动宾结构和会计师编制财务报表的完整句。")
add(3569, O, ["使用盒式录音机/开动盒式录音机播放", "老式盒式录音机"], "play可表示使发声/图像设备运转，不能一概说宾语不得是录音机。原结构可理解，保留并在中文区分使用与播放，不额外插入磁带宾语。", "中", ["https://dictionary.cambridge.org/dictionary/english/play"])
add(3724, C, C, "把解决争端、国际争端、法律纠纷、资源争端分为完整组；修复legal与后半名词短语的错误连接。不是因词性混列本身判错。")
add(3751, C, C, "将提示语明确为需要有效电子邮件地址，合并valid与email address以避免孤立提示；保留提供/分享地址。", "中")
add(3777, C, C, "去掉冠词an前多余斜杠，让take/catch共同支配an express train。")
add(3786, C, C, "眼神接触采用通常不可数eye contact，去除可选复数标记，保持make/avoid两种行为；词头复数未改。")
pending(3954, "school可能指某所学校，也可能泛指学校教育制度。原文没有足够语境选择the school或schools/schooling，不擅自缩为某一所学校的历史；请查出处。")
add(3975, "keep something in view", ["让某物保持在视线内"], "仅去除visible的重复修饰，用in view直接表达可见范围；不额外添加plain所强调的显眼程度。")
add(3978, C, C, "按地点而非课程名称处理化学实验室，在lab前补the；保留工作/做实验的两种用法。", "中")
add(3997, C, C, "将手册中的说明规范为instructions in the handbook，修复单复数、介词和限定词；不改词头。")
add(4206, C, C, "书摆在书架上用on shelves，修正in为on，保留开架浏览图书的含义。")
add(4208, C, C, "在当前视力检查语境下采用标准eye examination，保留undergo/have；仅修补充英文，词头optic examination另核。", "中")
add(4245, C, C, "服饰总称wear通常不可数，去掉party wears的复数s；保持穿/买派对服装的原义。")
add(4494, O, ["提供社工人员/为社工提供咨询/支持社工", "担任社会工作者"], "provide、counsel、support都可把social workers作宾语，各有实际含义。没有上下文不能推定社工必须是施事并倒转主宾；按原结构译出，不替换成社工提供服务。", "中")
add(4580, C, C, "按当前防晒霜释义将非通常称呼suntan block规范为sunblock，保留涂用及高防晒系数两个学习点。", "中")
add(4587, C, ["去瀑布水域游泳"], "将单数可数名词waterfall补a，不把中文擅自限定成源文没有提到的瀑布下水潭。", "中")
add(4645, "in a ... tone; change one's tone", ["用……的语气", "改变语气（态度）"], "改变某人的语气采用单数tone，保留原两项；不为了复数词头新增低声说话例句。")
add(4763, C, C, "去掉study与accountancy之间的斜杠，明确学习会计的动宾结构。")
add(4887, O, ["在笔记本上记笔记", "电子纸/笔记本用纸"], "digital paper和notebook paper均可成立；前者没出现词头不是改写依据。保留原英文，未将电子纸擅自换成电子笔记本。", "中")
add(4888, O, ["订阅/收到简讯", "公司动态/简讯更新"], "company updates与newsletter updates都是可理解的名词短语；没有证据证明原意只是company newsletter，保留更新信息的内容。", "中")
add(4892, O, ["音乐厅/市政厅", "入口的门/大厅的门"], "entrance door与hall door均为可组合理解的门，不应因不常见或不含词头就改成房间意义的entrance hall。", "中")
add(5006, C, C, "把支付邮资与邮票两个结构分开，保留邮资不足，不将pay直接与stamps相连。")
add(5046, O, ["影评人/文学评论家/艺术评论家", "严厉的/态度积极的评论者"], "positive可修饰人的态度；positive critic不是必须收录的固定搭配才成立。不能把积极态度擅自变成激烈的fierce，保留一般组合义。", "中", ["https://dictionary.cambridge.org/dictionary/english/positive?topic=disease-and-illness-general-words"])
add(5279, C, C, "高尔夫球场采用golf course，去掉错误court备选，不改目标场所和打球行为。")
add(5463, C, C, "将finance直接修饰subcommittee，去掉中间斜杠，保留董事会所属关系及汇报用法。")
add(5491, C, C, "区分联系检疫部门与通过检疫，避免把机构service当作通过的检疫过程；联系机构时补the。", "中")
pending(5595, "experience skills 的含义尚不清楚，可能是经验和技能并列，也可能想指实践技能；将through practice换成through experience并不能证明原意。等待原文，不生成貌似确定的新句。")
add(5598, C, C, "将enjoy与a stunning view连成动宾结构，保留景色所属位置的省略和with表达。")
add(5789, C, C, "修复use与connectives间多余斜杠，保留衔接观点及逻辑/衔接性连接词两项。")
add(5797, C, C, "将dry firewood和firewood for cooking整理为独立名词短语，保留干燥属性及做饭用途，没有改换主题。", "中")
add(5811, C, C, "分别补齐a complete novice和novice driver/player，避免把complete直接错套给司机；保留in/at占位结构。")
add(5817, "a blood sample/specimen; museum specimen", ["血液样本/标本", "博物馆标本"], "把血样与血液标本并列，保留全部现有名词并消除specimen sample的重复；此为表达规范，不声称所有取样语境都禁止样本再取样。", "中")
add(5829, "public profile on social media; low/high profile; build a professional profile", ["社交媒体上公开的个人资料（主页）", "低调/高调（不引人注目/引人注目）", "打造职业形象（职业档案）"], "将public作为profile的修饰语，保留on social media，去掉多余斜杠；其他两项不变。", "中")
add(5871, C, C, "把middle term规范为期中的midterm，保留参加及准备期中考试两个学习点。")
add(5877, "the secretary of the department; contact the secretary of the department", ["该部门（系）的秘书", "联系该部门（系）的秘书"], "只在第二段department前补the，与第一段一致；没有为避免重复另换表达，也不擅自解释成部长。")
add(5902, C, C, "在of结构中将动词fail改为名词failure，保留车辆类型与效能内容。")
add(6049, C, C, "恢复have a wide range of完整结构，使宽泛商业用途的意思明确；只补冠词和整理分隔。")
pending(6053, "destination desert可能是作为目的地的特定沙漠，也可能源于表格Destination: desert或应为desert destination；两种中心词不同。缺原文不能确定，暂不将其倒置成沙漠旅游目的地。")
add(6056, "cause unexpected noise; disturb someone with unexpected noise", ["引起意外的噪音", "用突如其来的噪音打扰某人"], "分别补齐cause的宾语和disturb的受事，保留原主动施事方向；不改为被噪音打扰，也不把cause擅自替换成make。")
add(6145, "wear a fragrance; perfume sth with a fragrance; floral/citrus perfumes", ["使用香水", "用香氛使某物带上香味", "花香型/柑橘香型香水"], "拆开wear a fragrance与perfume sth with a fragrance并补宾语，保留原香型；不新增玫瑰使空气生香的句子。")
add(6187, "see a rainbow; a rainbow appears after rain; symbol of hope", ["看见彩虹", "彩虹在雨后出现", "希望的象征"], "同1498，补出see宾语和出现事件的主语，保留雨后出现及希望象征。")
add(6200, C, C, "将完整名词exoplanet独立并用an；distant与terrestrial仍可共同修饰planet，不把前缀当作自由形容词。")
add(6249, O, ["技术要求/文档要求", "提供文档（证明材料）"], "technical requirements与documentation requirements都成立，不能因前者不含词头就断定应为technical documentation；保留要求的原义。", "中")
add(6263, O, ["影评人/文学评论家/艺术评论家", "严厉的/态度积极的评论者"], "同5046，positive可以修饰人的态度；未得到原文证据前不换成fierce而反转态度色彩。", "中", ["https://dictionary.cambridge.org/dictionary/english/positive?topic=disease-and-illness-general-words"])
add(6293, C, C, "仅删去use与disinfectant spray之间的多余斜杠，使消毒剂语境下的动作完整清楚；这是学习表述规范，不是断言动宾结构与名词短语不能混列。", "中")
pending(6442, "collect hobbies可以是不断尝试、积累爱好的比喻，但无来源不能判断是有意表达还是把collect与hobby list混写；不能武断说collect只接具体物品。暂缓首段，未强换take up/pursue。")
add(6472, C, ["相当大的数量/大幅增长", "大量证据（实质性证据）"], "amount/increase为可数，evidence通常不可数，分开以避免a修饰evidence；不把substantial误译成已经确凿，与同源11515一致。")
add(6638, C, C, "将event/project共同修饰coordinator，移除coordinator前斜杠，保留担任协调员。")
add(6671, "a strong/competitive swimmer; a swimming instructor", ["游泳能手/竞技游泳运动员", "游泳教练"], "把游泳者与教练分开以明确修饰关系，保留原来确实存在的instructor，不因词头是swimmer就删除教练学习点。", "中")
add(6680, C, ["让人分心的根源", "造成分心", "让人转移注意力、暂时忘却某事的事物"], "拆开cause distraction与a distraction from；最后一项可为消遣或一般转移注意力的事物，中文不限定为娱乐。")
add(6799, C, C, "仅删去use与video cameras之间的多余斜杠，保留全部原词并明确用摄像机录像的动作；这是学习表述规范，不因混合词性本身判错。", "中")
add(6833, C, C, "采用通行合写shipbuilding，保留造船业及从事造船的原义；这是书写规范，不把分写历史形式一概判为语法错误。", "高")
add(6875, C, C, "当前释义是限制性法规，使用restrictive而不是表示受到限制的restricted，保留实施/遵守行为。")
add(6886, C, C, "第一项已明确fibre-rich，第二项按相同高纤维意思补high-，不另猜饮食类型。")
add(6973, C, C, "仅删去respond to与emergency situations之间的多余斜杠，使应对紧急情况的动作完整；不把机械展开后的一般情况另列为新学习点，也不声称所有混合结构均非法。", "中")
add(7004, "main entrance; gain entrance to; be in a trance-like state", ["主入口，正门", "获准进入……", "处于恍惚般的状态"], "将不成立的trance-like entrance中的名词改为state，保留原来的状态说明；不替换为需要外部对象的be entranced by。", "中")
add(7015, "a sense of romance; historical romance; fall in love", ["浪漫的感觉", "历史爱情小说", "坠入爱河"], "将fall in romance规范为表示开始相爱的fall in love，保留原动作意义；不换成度假恋情的新内容。")
add(7029, C, ["家庭暴力受害者", "报告家暴案件"], "仅删去report与domestic violence cases之间的多余斜杠，使家庭暴力语境下的报告动作完整；保留全部原词，不额外拓展为一般暴力案件，亦不因混合词性本身判错。", "中")
add(7040, "have/exert influence on; influence someone to do something", ["对……有/施加影响", "影响某人去做某事"], "移除influence前多余斜杠，使have/exert共同支配influence on；influence可作不可数，无须强加an。")

assert set(out) == set(by_id), (set(by_id)-set(out), set(out)-set(by_id))
result = [out[r["word_id"]] for r in assigned]
for r in result:
    for p in r["glosses"]:
        assert re.search(r"[\u3400-\u9fff]", p["zh"]) and len(p["zh"]) <= 160
        assert not any(ord(c) < 32 for c in p["zh"])
(HERE / "review-edits-a.json").write_text(json.dumps(result, ensure_ascii=False, indent=2)+"\n")
from collections import Counter
print(json.dumps({"rows":len(result),"decisions":dict(Counter(r["decision"] for r in result)),"pending_ids":[r["word_id"] for r in result if r["decision"]=="仍无法判断"]},ensure_ascii=False))
