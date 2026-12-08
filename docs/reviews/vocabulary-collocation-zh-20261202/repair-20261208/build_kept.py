"""Serialize the individually read/reviewed 119 previously-kept entries."""
import json
import re
from collections import Counter
from pathlib import Path

HERE = Path(__file__).resolve().parent
SOURCE = HERE.parent / 'claude-result-20261204/rows.json'
rows = [r for r in json.loads(SOURCE.read_text()) if r['decision'] == '原文可用，仅补中文']

# Each ID below was read with its English, Chinese and previous reasoning.
NOTES = {
356: '三个逗号分隔短语均成立；保留一段，中文完整覆盖可塑黏土、陶器与湿干状态。',
406: '保留两段；English literature可指英语文学，English culture译英格兰文化，不再用括注把英格兰与英国等同。',
676: 'soil erosion、fertile soil正常；rich in nutrients是可独立列出的形容词短语，省略中心名词不构成错误。',
1327: 'economic/population/plant分别与growth组合；中文区分经济与人口的增长、植物的生长。',
1463: '两段均正常；community随语境分别为社区、全球共同体、学术界和商界。',
1703: 'regional与三个名词均可组合；中文按地区差异、经济和政府对应。',
1707: 'take/have/bear responsibility及sense of responsibility均成立；中文保留可选for成分。',
1757: '方括号是机构类型占位；president按国家、公司、大学分别译总统、总裁、校长。',
1910: 'Cambridge收录mixer的聚会、舞会义；social mixer在这里译联谊会，不能与a good mixer所指的善交际者混淆。',
2009: 'heart beats可读作主谓结构；music beats为音乐节拍；beats the record表示打破纪录，词形变化无误。',
2172: 'crop hair中的crop为剪短；crop fields可作作物田地的名词组合，并非必须按动宾结构解析。',
2174: 'culture既可作文化名词也可作培养的动词，culture bacteria语法与意义成立。',
2186: '四个时间表达均可用；one day可指过去或将来的某天，中文不限定时态。',
2239: '三个完整短语分别为吸引注意、得出结论、从井里打水，斜杠不另拆段。',
2278: 'present evidence与circumstantial evidence分别是动宾和偏正结构，均可作为补充；中文明确区分出示与间接证据。',
2316: '三项均成立；中文将sense of fellowship自然表达为伙伴间的情谊，保留fellowship在学术资助/职位语境的区别。',
2364: 'golden opportunity属于正常派生词表达，不因不是词头gold原形而删改。',
2398: '文学语境的heroine可指女主人公或女英雄；两条不需改英文。',
2736: 'refugee camp为相关派生词搭配，正确英语可保留；其余为寻求庇护和避难所。',
2996: '区分购物车、无轨电车和美式trolley有轨电车；get on/off符合乘车语境。',
3410: '三组表达成立；physically impossible指现实条件/身体条件等使之不可能，避免限定成纯物理定律。',
3691: 'as a noun/verb是正确的用法标签；how/what后的省略号是正常占位，不需要补造从句。',
3959: 'contribute to与mitigate可分别支配greenhouse effect，中文按促成/减缓表述；本轮不修改词头hothouse effect。',
4029: '原文out of work不能仅靠可理解性证明为固定解雇表达。依据Cambridge的kick someone out of their job，将work规范为their job，保留非正式语域和原解雇义。词头问题单列、不随之更改。',
4264: 'photocopy office可理解为机构内复印场所，非典型不等于语法错误；按原文译去复印室，不擅换场所名。',
4754: 'responsibility在此可不可数，role则是单数可数名词。补a，使斜杠展开为assume responsibility与assume a role，保留原义。',
4758: 'according to为正确介词短语；原始词头释义中的其他义项不用于推改补充。',
5040: '区别break someone’s neck的字面/威胁用法与break one’s neck的拼命努力；中文改成中性的弄断而非限定扭拧动作。',
5125: '三个场所修饰locker都可理解，locker room locker虽重复但意义明确，不作错误处理。',
5199: 'exchange name cards、give out name cards、hand someone name cards均成立，hand someone something是双宾语结构。',
5369: 'express acknowledgement可有动宾和形容词名词两种读法；中文注明对应读法，不混作唯一固定习语。',
5416: 'Merriam-Webster明确收录in a fume表示愤怒状态；与fume about和toxic fumes一同保留。',
5422: '三种avoidance结构均成立；税务词义译避税，未将avoidance误作evasion。',
5484: '补充使用正确的room service形式；词头复数问题另行记录，不影响该补充逐项翻译。',
5638: '补充使用完整的hot air balloon，ride/fly in都成立；不在本轮修改原词头。',
5859: '三个形容词均可修饰competitors；中文覆盖强劲、强大和国际范围，避免把fierce直译为凶暴。',
5888: 'make/avoid eye contact均正确，with someone为可选补足；英文不需改。',
6094: 'shipping与industry、cost、container均构成正常名词短语；often uncountable是语法说明，可保留。',
6108: 'gravity含重力及严重性义；a matter of gravity是可理解的正式表达，中文区分两义。',
6423: 'be entranced by来自动词entrance，拼写正确；不与名词入口义混淆。',
6497: 'tangible强调具体、实际存在或可感知，不自动保证证据确凿；中文改为实质性的证据，保留英文三项。',
6538: 'inspiring表示鼓舞人心，修饰speech、leader、story及deeply inspiring均正常。',
6550: 'steep一段为陡峭形容词，一段为浸泡动词，均正常；词性变化无需统一。',
6621: 'a genius for music中的genius是特殊天赋，不把该结构同时解释为一个人；删去音乐方面的天才括注。其余两项为神童和艺术天才/天赋。',
7032: 'provide/present/circumstantial evidence虽混合词性，三个展开都有意义，不机械判斜杠错误。',
7253: 'duration of与short/long duration均正常，中文对应持续时间。',
7258: 'fiancé指未婚夫；engaged to one’s fiancé略重复但语法成立，不擅改成未婚妻或其他关系。',
7456: '这是enthusiastic的三种用法压缩列举：about something、修饰response和supporter；中文展开清楚即可。',
8756: 'fierce competitor在竞争语境强调强劲或竞争劲头，中文用劲头十足而非凶猛；英文保持不变。',
8979: 'pursue happiness及true/genuine happiness均正常；两个近义形容词可共享真正的幸福这一译法。',
9041: 'kindly兼有好心的形容词及请求用副词义，三条分别对应，不强行改kindly为kind。',
9430: 'high/low unemployment与unemployment rate、tackle unemployment均成立；中文区分失业情况、失业率及应对行动。',
9525: '这是正确的形容词加名词用法说明；本次补中文不另增例词。',
9545: 'after接名词、代词或动名词及时间顺序说明正确，保持两段。',
9582: 'anyhow与anyway在所列语篇用法上对应；说明接续或撇开话题，不强改成单一字典义。',
9586: 'apparently用于从句和引出间接获知的信息均可，中文保留看来/据说的区别。',
9675: 'ring a bell保留字面和耳熟习语义；教堂钟和门铃正常。',
9955: 'moral courage与physical courage分别为道义勇气和面对身体危险的勇气，中文不作生硬肉体勇气。',
10306: 'father-in-law的复数fathers-in-law正确，保留语法说明与中文亲属关系。',
10355: 'foreign language/country/policy分别译外语、外国、外交政策，英文无改动必要。',
10417: 'govern既可及物治理国家/约束行为，也可不及物施政；by laws作为方式表达可保留。',
10762: '短语表中的measure of和measure against为省略补足项的结构提示；中文区分衡量及针对性的措施，不当成完整句。',
10881: 'occur不带to sb可指发生，带to sb可指被想到；中文明确可选介词带来的义项变化。',
11042: '三个动词可受powerfully修饰，move有运动和感动义，中文保留两种可行解释。',
11184: 'reference在求职语境可指推荐/证明材料，reference book为工具书；三项保持。',
11426: 'somehow可以修饰manage、succeed和find；省略宾语作为用法列表可接受，不强补作者未给的对象。',
11460: '作为学习示范补齐单数可数envelope的an以及stamp one’s feet的物主限定；保留贴邮票与愤怒跺脚的原义。',
11694: 'shopping trolley与trolley bus分别为购物手推车和无轨电车，保持原文。',
11882: '过去分词表达分别为错误地指控、认为、理解；中文完整覆盖三项。',
11941: 'alternate days为隔天，alternate routes可为美式替代/备用路线；名词alternate为候补，三义区分。',
12060: 'continually interrupting表示反复打断，不与continually的反复义矛盾，保留。',
12210: 'extinct用于物种和火山分别为灭绝和死火山；逗号整体不拆条。',
12466: 'naive about是普通用法；naive to用于此前未接触治疗/刺激等专业语境，有实际学术用例。中文补专业语境标注，不让学生误认普通about/to完全等价。',
12469: 'narrow street/escape/margin都成立；margin兼有很小差距或微弱优势义，中文补足，不限定一种比赛结果。',
12736: 'shoes shine为主谓结构鞋子发亮，并非误写shine shoes；shine in/at为表现出色的结构提示。',
12845: '补充中的techno是电子舞曲名词，中文按音乐语境；不因词头释义写技术就改造补充。',
12951: 'elderly walker优先指年长步行者，use a walker为使用助行架；不同义项可以并列。',
13215: 'drift apart/into正常，但current drift缺上下文，不能确定是水流造成的漂移、海流的流速义还是当前趋势。此前海洋学定论未获明确词条支持，不把备选猜义写成确定译文；待原句后整条补译。',
13315: 'goddess of fury可作普通描述，译狂怒女神，不直接认定是专名Furies；另两项为常见愤怒表达。',
13380: 'implicit trust的无保留、agreement的默示、assumption的隐含分别对应，不用单一含蓄义套全组。',
13434: '两项分别表示激发智力思考及思想上的诚实；原文正常。',
13582: 'war orphan、orphaned children、become an orphan均正确，派生分词不作源文错误。',
13635: 'precede表示时间或顺序在前，不限事件发生；中文去掉把所有be preceded by说成以某物开头的过窄解释。',
13639: 'predominantly既可修饰形容词，也可出现在表语名词前表达主要构成；此为结构说明，保持。',
13981: 'useless to do、at doing和in doing可分别表达徒劳、不擅长和不起作用，中文区分。',
14037: '两个展开是强迫型人格与工作狂型人格；不能将二者解释成医学上必然等价，中文按原词分列。',
14081: 'Merriam-Webster确认foss是fosse异体，指壕沟/护城河；dry/wet按无水/有水壕沟语境译，不只译表面潮湿。',
14351: 'into/onto分别是进入和到表面，toss and turn为辗转反侧，中文对应。',
14358: 'painful修饰伤痛、经历和记忆均正常，中文按具体对象区别。',
14449: 'uncover可指发现/揭露，during/in后为省略的时空补足项，保留结构提示而不编造具体对象。',
14521: 'gross income/profit为财务名词，总收入与毛利；行为言论语境则为粗俗/令人厌恶，中文分开。',
14587: 'advocate可作动词提倡/主张反对，也可作名词拥护者，所列展开均成立。',
14591: 'neutral stance/position同指中立立场，neutral color和remain neutral也正常。',
14642: 'attendance at表达出席，high/low attendance为人数多少；中文不误译出勤率固定值。',
15095: 'awake与awaken的相关词形均可用；三条分别为清醒、意识到危险、唤醒。',
15206: 'develop/foster/build team spirit均成立；中文覆盖培养、培育/发扬和建立，不另改英文。',
15209: 'collect/gather/consider学生反馈均正常，保留集合及考虑两种动作。',
15273: 'psychological well-being与mental welfare均可表达心理福祉；保留原文，不触碰词头导入残字和连字符。',
15408: 'balanced reporting强调平衡、兼顾各方，中文改为客观且兼顾各方，避免只用公正概括balanced。',
15616: 'attraction可指吸引力或被吸引的感觉；保持原结构，中文将feel对应感到被吸引，与have/exert的具有/产生吸引力区分。',
15639: 'modest修饰person、achievement、response时义项不同，中文分别为谦虚、不大的成就、适度/平平的回应。',
15733: 'recall that从句及recall doing均正确，doing指记得做过，中文不误成记得要做。',
15734: 'reminisce about接名词表示回忆往事，原括注past experiences与中文一致。',
15772: '该写法把steam-作为共享前缀，分别展开为steam-powered和steam-engine；名词今常作steam engine，但不必仅因连字符判错。',
15773: '共享前缀及末尾vehicle可展开为petrol-driven vehicle与petrol-engine vehicle，中文分别译汽油驱动/汽油发动机车辆。',
15796: 'weakens可作不及物表示减弱，本身并非错误。但fights和supports的对象未给出，上一版中文补病原体、身体康复是推断；需原句确定后翻译，暂不把整段作为已审中文。',
15829: 'alter + (something slightly)是压缩记法，意思为稍微改动某物；不需增加新例句。',
15830: 'appropriate for/to都可用，原文为结构说明，中文不额外限定语境。',
15840: 'barren/infertile land是贫瘠、不肥沃的土地；原词头残留肥沃不应反转补充的正确含义。',
15889: 'needy在这里指贫困、需要物质帮助，不是泛指任何有困难；中文收窄到贫困需帮助的人、社区、家庭。',
16049: '补充正确使用复数rights；原词头right的拼写问题不在本次译文里暗改。',
17120: 'medical treatment及receive/undergo treatment均正常；中文分别为治疗与接受治疗。',
17158: 'gravitational修饰force/field/pull以及waves均为正确术语，中文逐项对应。',
17198: 'carbon/ecological footprint为环境用语；small footprint可字面或指较小环境影响，中文保持两种读法。',
17255: 'gain的四个对象分别对应积累、获取、增重和赢得，不能都机械译获得。',
18210: 'charge someone with something在此指指控罪行；sb/sth是正常占位符，保留。',
18324: 'live/work/be分别与in harmony with搭配，中文区分和睦生活、和谐共事与协调。',
18326: 'in comparison to/with均可表示比较，保留介词变体和名词占位。',
18341: '补充为正确的keep up with与keep abreast of，前者跟上、后者及时掌握信息；不沿词头的with误改补充。',
}

ZH = {
406: ['说英语', '英语文学/英格兰文化'],
2316: ['学术奖学金（研究员职位） / 伙伴间的情谊 / 研究员（奖学金）项目'],
3410: ['费体力的/现实或身体条件下不可能的', '亲自在场，本人到场', '身体健康，体格健壮'],
3959: ['促成/减缓温室效应'],
5040: ['脖子疼', '弄断某人的脖子（也用作愤怒时的威胁）', '瓶颈（瓶口的细窄部分）'],
6497: ['实质性的证据/切实的好处/具体的成果'],
6621: ['音乐天赋 / 神童 / 艺术天才（艺术天赋）'],
8756: ['强劲的/劲头十足的/主要的竞争对手', '商业竞争对手'],
12466: ['对某事缺乏经验、过于天真（about）；此前未接触过某物（专业语境的to）', '天真的信念/假设'],
12469: ['狭窄的街道/死里逃生/很小的差距（微弱优势）', '缩小选择范围'],
13635: ['A在时间或顺序上先于B', '前面是……；……先发生或出现'],
14081: ['环绕城堡的干壕沟/有水的护城壕'],
15408: ['客观且兼顾各方的报道/报道内容'],
15616: ['有吸引力/感到被吸引/产生吸引力', '旅游景点/自然景观'],
15889: ['贫困的/贫困而需要帮助的 + 人/社区/家庭'],
}
EN = {
4029: ('informal phrase; kick someone out of their job = fire/dismiss', ['非正式说法', '把某人赶出工作岗位，即解雇/开除']),
4754: ('assume (that)…; assume responsibility/a role', ['假定（认为）……', '承担责任/担任角色']),
11460: ("put a stamp on an envelope; stamp one's feet in anger", ['在信封上贴邮票', '气得跺脚']),
}
PENDING = {13215,15796}
REFS = {
1910: ['https://dictionary.cambridge.org/us/dictionary/english/mixer'],
4029: ['https://dictionary.cambridge.org/dictionary/english/kick-out?q=kicked-out'],
5416: ['https://www.merriam-webster.com/dictionary/fume'],
6497: ['https://www.oxfordlearnersdictionaries.com/definition/english/tangible'],
6621: ['https://dictionary.cambridge.org/us/dictionary/english/have-a-genius-for'],
8756: ['https://dictionary.cambridge.org/example/english/fierce-competitor'],
12466: ['https://www.merriam-webster.com/dictionary/naive','https://lumos-pharma.com/clinicaltrials/'],
14081: ['https://www.merriam-webster.com/dictionary/foss'],
}

assert len(rows) == len(NOTES) == 119
assert set(NOTES) == {r['word_id'] for r in rows}
output = []
for row in rows:
    word_id = row['word_id']
    en = row['usage_pattern_original']
    zh = ZH.get(word_id, row['zh_parts'])
    decision, kind, confidence = '原文可用，仅补中文', 'unchanged_english', row['confidence']
    if word_id in EN:
        en, zh = EN[word_id]
        decision, kind, confidence = '需修正英文及中文', 'minimal_english_fix', '高'
    if word_id in PENDING:
        en, zh = None, []
        decision, kind, confidence = '仍无法判断', 'pending_source', '低'
    if word_id in {1910,5416,8756,6621,6497,14081}:
        confidence = '高'
    parts = [p.strip() for p in re.split(r'[;；\r\n]+', en or '') if p.strip()]
    assert len(parts) == len(zh), (word_id,parts,zh)
    assert all(re.search(r'[\u3400-\u9fff]',x) and len(x)<=160 and not any(ord(c)<32 for c in x) for x in zh)
    output.append({'word_id':word_id,'decision':decision,'usage_pattern_after':en,'glosses':[{'en':e,'zh':z} for e,z in zip(parts,zh)],'confidence':confidence,'rationale':NOTES[word_id],'references':REFS.get(word_id,[]),'change_kind':kind})
(HERE/'review-kept.json').write_text(json.dumps(output,ensure_ascii=False,indent=2)+'\n')
print(json.dumps({'rows':len(output),'decisions':dict(Counter(r['decision'] for r in output)),'english_changed_ids':list(EN),'pending_ids':sorted(PENDING),'chinese_adjusted_ids':list(ZH)},ensure_ascii=False))
