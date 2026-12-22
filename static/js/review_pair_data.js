// Work exclusively from the released question and its own section transcript.
// A matching word or proximity to the answer does not establish a paraphrase.
(() => {
  'use strict';
  const common = typeof module === 'object' && module.exports;
  const table = common ? require('./practice_table.js') : window.PracticeTable;
  const list = value => Array.isArray(value) ? value : [];
  const text = value => typeof value === 'string' ? value : '';
  const plain = value => table?.plainText(text(value)) || text(value).replace(/\s+/g, ' ').trim();
  const fold = value => value.replace(/[‘’]/g, "'").toLowerCase();

  // SHA-256 of reviewText() per approved relationship, including alternate
  // lines from the reviewed audio sidecar. No question or answer text here.
  // Only add a digest after checking the explanation and both source passages.
  const reviewed = {
    'jfdr6_test1#10': ['f93aef3c482a2d0d0f9d8303efbf629399e6b74ca74eb11375f1a9af15890cd1'],
    'jfdr6_test1#11': ['3c8dbb15e277254366a01bd30ba597fc124119a29dd80274ad535d1382e9a980'],
    'jfdr6_test1#16': ['a8ffd75387740b6399c480cf27078aea26ad5e2f4c60620d2abfa3132fca7c08'],
    'jfdr6_test1#17': ['e6d959f0e58a0f537dda3c19de6b34a47bd7cd0966909fefd97429ad2f58a08d'],
    'jfdr6_test1#19': ['7d13ad3ae30e05a65f4b1e2f28d393cbfbf1fcc9d2e8bf5b8f344ead835b8797'],
    'jfdr6_test1#24': [
      '6f7fa0df3e940115b5e0b5a7c59cf83072658af5554d2bd879a951dc2f578a43',
      '9e36c870e548312ccdc0851e77b91ab6bb97f0183414039ecc618078464c9f9a',
    ],
    'jfdr6_test1#27': ['9e8c59c45415ade70e168578a5441e9e70e18b5d1804c38e798e919f4899ce58'],
    'jfdr6_test1#28': ['999017f424eabe8f76a28e8acadd07a892769c8ea11dd59d18ab44117b611d93'],
    'jfdr6_test1#32': ['3659557592ea5366b3f1d74947600e8bcf3301c8d476ea4928579d47ad81f5e7'],
    'jfdr6_test1#34': ['bce4520ef000e03eddefd60d9065fa6dae96fd594b2f808c1bc2bfeab383c9e8'],
    'jfdr6_test2#21': ['3942ec19ce83610852062ec62bcfea02c96e3953f64a3cd0b5c57965e5078a54'],
    'jfdr6_test2#31': ['18785ee30100ba147a0efef38ff35a25e96b70221f13b3011aab1f11f778022a'],
    'jfdr6_test2#36': ['bdabfe0dfac2eeb767196507b3a8ef47bdd0a1748d47e17b269b2835ffeab2f1'],
    'jfdr6_test2#38': [
      '8765736e65e280c1749a53d2d7e3427c7cf884fc9ac7e229478650c11fd2b4ef',
      '0db4dc2d5b0e65d0f7512606385e42b16419a7d535d03cc709d3660ca5dd4704',
    ],
    'jfdr6_test3#2': ['17ad6f0d3accb108430cd1c1db2b8612d1cb157712ac73496151effb57009e75'],
    'jfdr6_test3#6': ['d8c6cd9664d4fc6fd9f9d817b509c4432573cbc0f731e0945bbe2de6416f2f0a'],
    'jfdr6_test3#10': ['cdc5e4f357213428bc3487a42cfb9304898e08daae29a3ee806a42d770be90b9'],
    'jfdr6_test3#13': ['8f6cd0ba3e711d9374c722b35d548c29bc008a53921d1f3ec3db8074b36c6592'],
    'jfdr6_test3#18': [
      '539f76fbbb45d70d415a3adec6a408aca073aecc250bd3bb32488da9ef2d814a',
      '4aeba7120e4dfa0af46cd6d584132c8ab460196214aff2b0bdf433612abfec65',
    ],
    'jfdr6_test3#19': [
      'ed54efc595ad55903fee4eb1dbbf38b67fa3e6efae186afa0798966a6fe8fcec',
      '907461e2bcabad7bf3c9a5c7dfd0b7bf47c73c63221aa2587a932ec26dc05d4b',
    ],
    'jfdr6_test3#20': [
      'a6f2d59bd169a83adc0842f3f5c6715e6b5ec445a383f5405e267053f7212db4',
      'ff5ef3e72c9eed480545f3177766583a1ab108244e19a51f9c4ea24de700caf2',
    ],
    'jfdr6_test3#23': ['eb101d75fddc3c1df5c9a7211008ce32acf9114ce165ac4039fb0801469800a9'],
    'jfdr6_test3#26': ['8680a06cfd4b652273994ca73417a0bc97497889c9b457798a63d1b85587dd86'],
    'jfdr6_test3#29': ['c71210760b9e6e09c5432045dfe5340b9e5a34fb579c0d649a154b86549b0d44'],
    'jfdr6_test3#30': ['bc2551e80815f8debf53a506fadfa55bad6c352c3aa94b7e6e5fce422222d51a'],
    'jfdr6_test3#31': ['5caa6edb44253720f89b05b6c9d9f8f6a6b46f64e34319be5fb36847425679c7'],
    'jfdr6_test3#35': ['7508599a82079b64d6c1f8b83c65c52cb6e99a67a5fb3c5bed7a2a80e70401e7'],
    'jfdr6_test3#36': [
      '6525e2f9f5ee1d130e78c58254cc4e89fbee80717637bbd315d9c3363812bb0b',
      '759c12a1a9e15e1756ad73315c9fdc055f6e7a9b901e143f39e03d80859b7bd9',
    ],
    'jfdr6_test3#39': ['b2ad907d254cfa375f301199ed8a882ceb8c563447d8dcc0aced1d46c01d3e88'],
    'jfdr6_test3#40': [
      'a719ef5f5128f924bd92ad7b01e75f98b417d6a5a46e14b0007db7596e6d2778',
      'e76f93f0f4447f6f4ae7ec913adee4543b8ff96058bc888eec8a1c4df7c8f204',
    ],
    'jfdr6_test4#4': ['12fdb3fd1fba05a512ca283f5602e6b89eeca93d126e8562a90ef6f5ece32530'],
    'jfdr6_test4#12': ['9e8568426f6c46a4ca716e4a1165253882f676207b96a02ee8ded0f5e8ece18d'],
    'jfdr6_test4#17': ['17512ea8f6a2b280e352f950817dda3e562d4eca9a06cfc092daf8d57eb059db'],
    'jfdr6_test4#20': ['b68b1721eb430c097f0ce7d8f4376d612c5fb1b201196e75142049c9d413e049'],
    'jfdr6_test4#21': [
      'dd41d5763fe49b58cf18287d00cae4296e34bd807a52876969e18c5deed559a9',
      '0282e5826e707f61174ba4e23fd8042f84189c3557d6b08d20f9b49a71ef1286',
      'f5e54a840ea4f5849c05bc361e859163dad13552a3ccdbdb8193ab0b894a56e5',
    ],
    'jfdr6_test4#22': [
      'c8b9fc9b9b2bdfc92fcf192e6805409b1bf4f5637037d64bd8604deddd69ad9a',
      '06b938e723147d450d3121306fdf9bd807278f252096ab916561af19fa85a2b2',
      'e4b834d67f7cebedf3a81d132421ee8e95bfe807ebc66faa1688a0d24a7cf633',
    ],
    'jfdr6_test4#23': ['ae413e32f66652fc5b9e39d07335e4a00b3333e24a3fbec64f306341c3dda857'],
    'jfdr6_test4#24': ['c7938229953e16dd6c1257b3648a1f5c86a49e80e6d39964b11423f6e1f2c499'],
    'jfdr6_test4#25': ['cb22415e1271424cd077310d55384d889a3b09094278f31aece753561bdb6f8b'],
    'jfdr6_test4#26': ['6bc1215bd198a44171eddc97ca9879c056194715ddd0de3c48a8b838068f2960'],
    'jfdr6_test4#30': ['c102880f482cd896d2a384fcfba2c9adf25e63ad0cfc1d30e877e0ed2cfe1dbc'],
    'jfdr6_test4#32': ['2b8436f975e559aaf424d9b019ce3401919565dacd210c0cca88f5bf1fd6589f'],
    'jfdr6_test4#33': [
      'c70e04abf548a0cc46640cc9eb6a63f26212112f2c1a06febcceccd702d6ef2d',
      'bbc4506ec32f6ca7927abcfd6f3b45f4b25efe86f2a2ab41c215fbce4e8d72fc',
    ],
    'jfdr6_test4#34': ['602ec6068530a90bd9e8246ef1bc6095609845a59acdaf2ebce24b835434d349'],
    'jfdr6_test4#36': ['98f575eed854ec3956b216c9f650c917026b9aca39ff77ce9585195360377b2e'],
    'jfdr6_test4#38': ['0237a3c1e3e6a06d8ab6f24cbd596d95dc8c44acd3c8d0bd0380ad6db539cab5'],
    'jfdr6_test4#39': [
      'ec4bfaa36fb5238934720096098f9c91775a9e1c6747ecdac6f1aeb9b95bfa1f',
      '000bf812352024d4a1b28ce228a4502b2d30d85a8ba2de423b859c4293d65272',
    ],
    'jfdr6_test5#4': ['c4d3a29c22e403d208f5d28d4329c6d704089b17f3793c6623102206055450a4'],
    'jfdr6_test5#6': ['1be7b697d360a39cb34c28ba615f6da8adbb5d180ea17d48102f1823979b7cac'],
    'jfdr6_test5#8': ['a1accb57ae62e0149bd63ad83357db8f7e44b524b3cc98eb27c97f09c3db91cc'],
    'jfdr6_test5#11': ['df8fe964416daabaf0999dabe89ec99299d418711f8eead732118ac26cf9afe2'],
    'jfdr6_test5#15': ['11a0a928f037f2f8f3d1dc060b42b9cf2d4b12e93dc6c3a362be2c70def0aef0'],
    'jfdr6_test5#19': ['32171c5372f08caee97f85e79adb3d3a582291d5ff488fbcf574395af1ae06d5'],
    'jfdr6_test5#20': ['a02bddc5238bf77aeb1d69db1326a29dd66ddf215f8d767ed9b07dd0ce665895'],
    'jfdr6_test5#25': [
      '0e355215471a108493757810938e205e46189e00d5279e781f38a4e37fee1059',
      '5ac5dccf612851b632bf16f4de6889872a5e237f8406bfbe4349183ac3696642',
    ],
    'jfdr6_test5#26': [
      '17088aa3aa0a224dab327f24d29ee82ade1d41a88bf611ee58bee12e120a6f8d',
      'ab7d80e88e84886e895ec571a6e3d3b5290c154cf5f338aace28f939a23721f0',
    ],
    'jfdr6_test5#27': ['148ab983f86fbf4e77fc1537bf2f0da22cde3c3ea27cf8a84169b91d8c427b3f'],
    'jfdr6_test5#33': ['13d1c6a5d0725b27f4cae2f71e1550db741acca74614255d0cece6f8096203b8'],
    'jfdr6_test5#34': ['0ad85bd6d5b0483a8e7b73d5464772a14f018fe32e0722e8ecf04490ef6fa6ad'],
    'jfdr6_test5#38': ['9936834685f4c2b3a725f49759db2b7a04367de0bb3079633a8e8bc09b524e71'],
    'jfdr6_test6#6': ['9dea226b77ba22387f79fb9459f6b23237be3c091f89dacc1a6cf7148ff6e09e'],
    'jfdr6_test6#8': ['6cab0940fc01bfde30e22320c27fc6039bb69605da49454744e732fb6b45df3f'],
    'jfdr6_test6#14': ['f2bb18deb6fe74b218da96455d93421235fed7b02577eaeb5415bc8e6909658d'],
    'jfdr6_test6#17': ['cb44c219aed229a9674af980326f78513276802118cd496ebc8e702ce248694d'],
    'jfdr6_test6#18': ['94ff47f0c9b924d7e5a638554d6229af8f667ffa92b77858888483877c01f81c'],
    'jfdr6_test6#21': ['be98fe8b61218b86fff6e9f2152f11fa79a023349d251566027ca84e790b7cab'],
    'jfdr6_test6#24': ['22c6fc53034c5ded13a644f4186a61088a29a0a6ae8d0e0527d0bce04f46ea17'],
    'jfdr6_test6#29': ['2b747882ecec817c6e59295a083a2b5ac5296cac0f6ad3ec4b3b77a5d4778988'],
    'jfdr6_test6#30': ['1d1d02f8660fd24437b90a78b087ab121929688df905eb895ec51704e8fcd30c'],
    'jfdr6_test6#35': ['697efce80b2f3300a61b25a7e8ef878162cf90be28170170ee38b31e93a6fa14'],
    'jfdr6_test6#36': ['38c84b94b76bb21b0fc9a129c60ec53cfd96d815b5659958c877f80ab0c6727e'],
    'jfdr6_test6#38': ['bb7932b4c080416160ed17cccc1c495f480911653e1f76b548eb127613b4d67c'],
    'jfdr6_test6#39': ['538467fca96035eb43546e18301982354b257f71e1b2efddd821f914cc1e20d5'],
    'jfdr6_test6#40': ['8db4a323fbe1b3713bcd7fdf6a8eeecea5c51052e5cc471154ab6a089c9e6c5c'],
    'jfdr7_test1#32': [
      'd143861859ede23b6b2cdc436b32ad471c0f8a6c72455b0667dc52581e40c675',
      '6fe251e594609fcdacd5490cdbb4718611d343efd34f4b1423838f6fa2b39c35',
    ],
    'jfdr7_test3#3': ['8d7beb3691aa35575b06f8bbf39d67a89cbe8c737e09ae9d193980a7358d8881'],
    'jfdr7_test3#4': ['1f72586f52cccb0ca1fab11e543665105d1e2a8624e7b0330e19e1ff3f2dde18'],
    'jfdr7_test3#31': ['be7232b6d5e97702b2f5ca42f47321d5bc67797b983043c8cdae064a3fc49471'],
    'jfdr7_test3#33': ['06fd4e62210ad60a0959fc868913715670e050fb009decb1d093fdd7a52c3ecb'],
    'jfdr7_test3#39': ['c5121758eedaa03e56203d82e63b668e0186441aa0581feb05cdd8ea925c0d89'],
    'jfdr7_test4#11': ['dbb4f4271273c9cb9ba7a0ee86e1054645e8073daccc1079c513e38f5eee238f'],
    'jfdr7_test4#40': ['dedca77aea39801942c968f1f725d8169190caf3e4d59ecd1da2ce022f9ccda3'],
    'jfdr7_test6#3': ['13a48d8353bc387a42dd1ed997920303882aabc319182b09e88e6c64835cc1bb'],
    'jfdr7_test6#34': ['d1adc9434060872c53f974ecf24e07562738168d9f41915f896bdccc3b668008'],
    'jijing_10_test_22_part_2_1664#14': ['bf7f810576059f3fa751dbcaa259ed70fb6c5a69010cfc68e844899d01cf6477'],
    'jijing_10_test_22_part_2_1664#15': ['fd2157e1399c935dacb8a8833ce540dda5da432e65317a089b2960de23a28e89'],
    'jijing_18_test_53_part_3_1729#21': ['cb646338411954a360ebfd7622dfa9d99f93bb38d6d0adc98677f850c03f8fea'],
    'jijing_26_test_91_part_3_1801#22': ['4ff40436f10be6222461002269f7fa436190943cd68f4a14e9bd85f9e41767a1'],
    'jijing_30_test_5_part_2_1596#14': ['bf3de8d5032ae9e27cfab50051caca80c0bc860969c9d511b179a647a4ce275f'],
    'jijing_30_test_5_part_2_1596#17': ['75b3b38bcc5e760148571b5e9d8fc89efc2de8130652b7c6f52f7f8f8751770a'],
    'jijing_31_test_59_part_3_1749#22': ['098e842ee283a2987bb50febd4aff3baf275694d7782bf90fe4d72ae11e03244'],
    'jijing_45_test_55_part_4_1530#37': ['47fa22fb1fe2dc28b975603fdaad1db0f91966ee7d90eb16f4d983ed5fa139de'],
    'jijing_46_test_34_part_2_1708#11': ['ba8387cf9022436fb35fc93f5656470f3c5cf877b4f1334155c0f92371f5b40a'],
    'jijing_46_test_34_part_3_1709#21': [
      '47e9d2f77055a1cad926fe62e4937b42f7b3792b597fafe538caaa57d3e67b7e',
      '7c349c9258c1e66036908b5247a1ca92409ee5b0aee0019d8fc947e35bd49d32',
    ],
    'jijing_46_test_34_part_4_1710#33': ['401c812586c3c2e670b3e8de005cad2c86ee3ad318858e66eafac0fa86dfea34'],
    'jijing_47_test_127_part_1_1358#9': ['ace1e0902cf0c923bf15790c9acfcdc58c840d54bff9cdd6a64a7f65749885ad'],
    'jijing_47_test_127_part_3_1360#22': ['dad30a377496b793b10f1d27aa53fe5353700f372a6f7c5f70ab57fd280f0358'],
    'jijing_48_test_135_part_2_1375#17': ['b41bb312622ae6193ecf0b7b302c5ac4cdc2ddb554cc70862893fb59ed0476b9'],
    'jijing_56_test_106_part_3_1280#26': ['64a8694b691ed7b0d4854391c7957d05157bef1f167ccc36e3c61e701867b6f7'],
    'jijing_5_test_24_part_1_1671#3': ['77628e9f0ea1cb1e2341c7f1570197fc7cdeee19d99112de9cdd682e552350df'],
    'jijing_5_test_24_part_3_1673#28': ['5d2b8af40575615f3e168658ccd33d1c9d4d7c39db6299f08cd48dd1912f5624'],
    'jijing_5_test_24_part_4_1674#32': ['c12cf3af0582eaf1350b174f97fa70314e372962ca2a6569d344cb77962551b3'],
    'jijing_69_test_82_part_4_1962#34': ['5fb72cdcbce66d1482afd0e7f456d502b96f9fc94578f7d24a91ce5fc68c30d1'],
    'jijing_6_test_12_part_4_1626#34': ['f61482577c9b1e663b76ab721d1f964b83bc6c75cd2248caee89139477d62e8f'],
    'jijing_70_test_8_part_4_1610#37': ['f31f86931555be32bfa2268cce168590e01a5d9c51e3efa98aea4ab7e279b82b'],
    'jijing_73_test_131_part_3_1364#27': ['45e05dbeb4d0c7a9ceeabe8ca735352f626c7eecae219e00ea78ea348a9f6ced'],
    'jijing_78_test_69_part_2_1768#13': ['2fd452138a8cc27e1f2badefe0bad0a38adc8d0365128c8967deabaa3b61c990'],
    'jijing_78_test_69_part_3_1769#26': ['867dfe840b6efcf6f1d65a6f4ffd6e716a9dc9bf27ec449a817e08e3524b28f2'],
    'jijing_79_test_130_part_3_1397#26': ['726f8fa56b8eaab5e4a0d18bb99fcdc451d541ef3e9762e01fee7897aef37ae4'],
    'jijing_81_test_108_part_3_1288#25': ['91d1a74a8ae76d8880e8df69b03100120da4c1f4972e65539daf0d4e1668c3ea'],
    'ielts10_test2#8': ['055813ed398af3ca455ec963a5257303ae3c88780040c7eabae44404b756ac69'],
    'ielts10_test2#30': ['4299ceca62a26b145eb76be4115892ed440b5a9709302f61da020cf7dd27597f'],
    'ielts10_test2#33': ['a3749f452aae892ac3d63fa06abcae2381bc6c6660c9fcd4af8237506e0da94b'],
    'ielts10_test3#19': ['fd938975100c2879733e886d4a56918e2b8167b9ae8e1a586707433b1fd1e6bb'],
    'ielts10_test4#37': ['8bb4bef906bb71390c09427fff8922e5ed1a20a1b9ee79cd5a1a4158205375ff'],
    'ielts11_test2#1': ['3fbbde911720e1f6a13a2162d0a80ec3e40be480d5a2e31b6ea1e68b6edaa1ed'],
    'ielts12_test7#17': ['ac1525a0dc770e41a04638b50e1a5d97adf36c43307ba9f6ab2009e0ac22942a'],
    'ielts13_test1#13': ['15b213222ae6df0b9f6602bcfb89f833990bdd58c2a2211c115db9661865adda'],
    'ielts13_test3#14': ['5032de87d7d1a57915556a29cf1bcf02eaddaa24104c279a7577764a36db61cd'],
    'ielts14_test2#24': ['213de4d8c11cc45f748a73cf3c9e93d066dbdb318f20cc9bd2be4fa212cdd114'],
    'ielts14_test3#25': ['045cf8ee42f74c15263dc72f8f4f3fb98d506a97ed11f6f9cd2ab1fd996c9922'],
    'ielts15_test3#9': ['5fcbabe6e655bc747ddead1411b7fdee5c03f9aa72526c2c11c5fdb127126cf4'],
    'ielts16_test1#35': ['82825cd480b4548e627d2d46def03277f43b121df55b753b404aa3bc4296188d'],
    'ielts16_test2#7': ['ed20250efe210b39b6f026fdad3a857678539315efc3191fc3e5edb885584dcf'],
    'ielts17_test1#1': ['6d701f345560ea0337634b99d575b60ba0b27cdd7950edeb40dab461484a4d67'],
    'ielts17_test1#8': ['eed946eddc797331b889dfcc019078dc4b7451b6dc46d88f8c44c097f00e9936'],
    'ielts17_test4#26': ['2f3ea6208ade3b19a70f84419f935b621366a78030cbb693d6466bbb88105fa7'],
    'ielts18_test1#34': ['ea0d594072a4f2c273ad99ffd803e5091b8ef5ca94aff2b306d3b88abab1008c'],
    'ielts18_test1#38': ['9fbcc9464f462408eb8d028ada768b18b7a45c0e73226972c639daa794a1fd9d'],
    'ielts19_test1#7': ['d602601c310a469fe46aca79c609779ea92d24181164e1008a0021874e07207b'],
    'ielts20_test1#6': [
      'edd6a4a4116682bfe2871c9a9834d21a23c6e0cf3d2b40ade568e904ce2ac037',
      '263bf5f542e136186c6597a9ccb1a634352e483f1ee9d754611579b68ecf1396',
    ],
    'ielts20_test1#7': [
      '8bf3a6c6014ffb15a49ff96f918e0fcbb8079fb74088f49223deb940da3d948b',
      'b9dfe030c1489314ff6f92090555811c574af6b7fded9ea1e7a2c1b878ba8de9',
    ],
    'ielts20_test1#15': [
      '727f12a088b274007fed78f911a6b8968a6ab4e5802a933792b000ad72271c7c',
      '85f666dde2322143ce8c78903b8b535a28cd43d2ed965d71030f3837bd3820bc',
    ],
    'ielts20_test1#16': ['2b35d1892965b5e68a28553def225014cbec505a84dd6f37e9bed312feb129d9'],
    'ielts20_test2#2': [
      'd1986064a7d5810c4fc511d48a19bf10fcb1c20bec24f7bfdab2923d2839fdd9',
      'dc3687b3d8a6d4c7ac450cb014c7a8db6875ca774bc8725b782e3cff6e13d2a9',
    ],
    'ielts20_test2#5': ['b0b0d913fad6ec4b6178e7c9424c9b2f368222f48bae7ea04d3e3157da2b4227'],
    'ielts20_test2#7': ['efb5e5a345fb65231bf561f693fcae4ac21377c07e52c2ab1381937fa80b4694'],
    'ielts20_test2#10': ['1816c7125f5f0f79b697707b1afad174b4a98d16fa8a5e154e54b7ce5ab04847'],
    'ielts20_test2#13': ['fcfdb407f13d4ea6809f8e956fe99df7e41d0c7bcd199e9aa9a57bdf88974504'],
    'ielts20_test2#18': [
      'f7b2f21a3d87b7bbdd38261e08ca6fe52f284a6d2d5fb8e34b3f42c86a0ab650',
      '06f8c3fc13478d6efc4eea659c6504b494cfbf44e615e7b256e01cc0f3bbac6a',
    ],
    'ielts20_test2#22': [
      'f670a19784189fb5a3ba8be9d70edd397bf27e4768590ce179cf933baee0d214',
      '78099871fba7b415b16132740b9146c63d794267675571e16443912e46013d96',
    ],
    'ielts20_test2#26': [
      'ab62da4bdc67288224b7492aabc893ea8834ed4b1cafe6779b6fff10b2c89752',
      'c982a18c36ba9664e20e212c083ce38f4ea7bff90314b4f207c9c97ca02fe94b',
    ],
    'ielts20_test2#33': ['d3c82c924fdd592b378b4eee467e4d69705548294f6c8badcefbaf6dd1264111'],
    'ielts20_test3#3': [
      'a53b21a847dfdfa76df694296bee459191671da2ab9511289cf7c106fcca94a2',
      '58ff9d875e056485ff90095c131f16e8f1c90aeabfa96acfc03ac01b4aa58ef3',
    ],
    'ielts20_test3#6': [
      '6e09c2537700ac8393b7fb9f17cacf2eeba3d4124069d85cfe47b964f3e1db7a',
      '6eff4a352761ccfccf90ff13fd6638d036a836a722de4ca26988100f499b523c',
    ],
    'ielts20_test3#23': [
      '95f5b9579620238e3b4bfea0a723466659ad2f061a55362bdc8abe15d7289a25',
      '8c475b0aa3d275bdd1c8b4c1def2a55b2dc532ed3d8e031e817f33328606cae7',
    ],
    'ielts20_test3#32': ['0d4ac3684f793ab0cf4bf5ab014cb619d06f72afce0c896eeec19572f03dd43a'],
    'ielts20_test4#6': [
      '117855497cf8e20439dcbc3e69ef8ba304de295cc0fe929de2c7cfaafd8d1537',
      '56b9ee614beb1fede0d0e7b4bcef18ece83ecf7dcad11fd862833f627230246e',
    ],
    'ielts20_test4#13': [
      'ddb5f9a47153dcfbc6e81219f1db223d3c8bf3a38a5408b88f41243839a72b97',
      'afaf942252148f99dc75f22223d03f68be6adbca2b9cd886d1f9394dfe2fce86',
    ],
    'ielts20_test4#14': [
      'dae95af56443ffcb6edc95663847ea8759c1c1fbd047232b5b09218572ebf1a8',
      '8a4bd3f46913fa110cf1d6c92089a4324269cf7cf3863f0e05200217ed58a973',
    ],
    'ielts20_test4#19': ['19b95891ba0c6dee5783b65510ff4d7625b1458c25dae32537962be6f17b9099'],
    'ielts20_test4#27': [
      '9d9aa462c5d7d935a9a81e7ea7ed3fefaa3cc3f546c520afeac8b7570e4b63f5',
      '44c629e57e5c6301451d80349a7919aa062aa830604ebe88d07eddb856f37a0b',
    ],
    'ielts4_test1#37': ['998be0d07b208eac419394b575dafa44981094ce325588cbb104a8ad828eac09'],
    'ielts4_test2#17': ['fa52403a150bdb4c2ee30f74d47029720dfb00674fd7f0a8cfaab69f0c7103a5'],
    'ielts5_test4#22': ['a5e4246612a7ce30798500d989907fe45c2ff03f0093939845f4fc2a679edaec'],
    'ielts6_test4#36': ['cbe6895ed0522b1cbd44289ca6df8b3f94ea4aebb75ac2d69f84d1aa30d4d822'],
    'ielts7_test3#13': ['7a094ea2ee2928c076883305ba4e79cbd428f951565834b762e31fba41adab45'],
    'ielts8_test2#26': ['891d537e02db59f31d24650cf21a09c44ad035f1e580ae891604cd956c698a85'],
    'ielts8_test3#38': ['d82c2ce384bb1067a9c6991b351d263bf96f1d68b80b42d9ac45316fb9163603'],
    'ielts9_test3#17': ['4fe39185281353321b66c4844ed945dffeb30b924fb020557666e8ae72bc0bb4'],
    'ielts9_test3#37': ['cf4a1d7b9209a708bcc462ba851e334bc66c993f570b8f29e2ec9936e00ea62d'],
  };

  function reviewText(material, q, group, prompt, pair) {
    // Exclude timing, positions and other transport-only fields. The server
    // may split sentences or change audio metadata. Only approved versions
    // of the actual line qualify, never a phrase moved to an unrelated line.
    const choices = bank => list(bank).map(o => [o?.title, o?.key, o?.content, o?.text]);
    return JSON.stringify([
      material, q.number, q.title, q.answer, q.analysis, group.title, group.question_title,
      choices(q.options), choices(group.collect_option?.list), choices(group.collect_options?.list),
      prompt, pair.cue, pair.phrase, pair.line
    ]);
  }

  async function approved(entry, value) {
    const api = common ? require('node:crypto').webcrypto : globalThis.crypto;
    const bytes = await api.subtle.digest('SHA-256', new TextEncoder().encode(value));
    const hex = Array.from(new Uint8Array(bytes), b => b.toString(16).padStart(2, '0')).join('');
    return entry.includes(hex);
  }

  function options(q, group) {
    const bank = list(q.options).length ? q.options : list((group.collect_option || group.collect_options)?.list);
    const codes = text(q.answer).split(/[,，]/).map(s => s.trim());
    const correct = new Map();
    for (const key of codes) {
      if (!/^[A-Z]{1,2}$/.test(key)) continue;
      const matches = bank.filter(o => (o?.title || o?.key) === key);
      if (matches.length !== 1) continue;
      const label = plain(matches[0].content || matches[0].text);
      if (label) correct.set(key, label);
    }
    return correct;
  }

  // Only the line/cell containing this blank, its table headers and correct
  // choices are candidates. Sibling questions and distractors stay out.
  function stem(q, group, correct) {
    const blank = '$' + q.id + '$';
    const pieces = [];
    if (q.id != null && group.table && table) {
      const rows = table.layout(group.table).rows;
      const row = rows.find(cells => cells.some(c => text(c?.text).includes(blank)));
      if (row) {
        const cell = row.find(c => text(c?.text).includes(blank));
        const heading = rows[0].find(c => c.column_index === cell.column_index);
        if (heading?.is_header && heading !== cell) pieces.push(heading.text);
        if (row[0] !== cell && !/\$[^\s$]+\$/.test(row[0].text)) pieces.push(row[0].text);
        pieces.push(cell.text);
      }
    }
    if (!pieces.length && q.title) pieces.push(q.title);
    if (!pieces.length && q.id != null) {
      const line = text(group.collect).split(/\n|<br\s*\/?>/i).find(l => l.includes(blank));
      if (line) pieces.push(line);
    }
    if (!pieces.length) pieces.push(group.question_title || group.title);
    pieces.push(...correct.values());
    const clean = pieces.map(value => plain(value).replace(/\$[^$\s]+\$/g, token =>
      token === blank ? ' 【　】 ' : ' ____ ').replace(/\s+/g, ' ').trim());
    if (!clean.some(label => /[a-z]/i.test(label))) {
      // A bullet or a currency amount alone cannot guide a comparison.
      // Keep the related heading where the source marks it explicitly.
      const rows = text(group.collect).split(/\n|<br\s*\/?>/i);
      const index = rows.findIndex(line => line.includes(blank));
      for (let i = index - 1; i >= 0; i--) {
        const label = plain(rows[i]);
        if (!label || /^[•–-]/.test(label)) continue;
        if (/[a-z]/i.test(label) && !/\$[^$\s]+\$/.test(label) &&
            (/:$/.test(label) || /<\/b>\s*$/i.test(rows[i]))) clean.unshift(label);
        break;
      }
      if (!clean.some(label => /[a-z]/i.test(label))) return [];
    }
    return [...new Set(clean.filter(Boolean))];
  }

  // Each adjacent pair must be *explicitly* described as equivalent in the
  // explanation. Do not infer a relationship from generic “对应” or an answer.
  function* annotations(analysis, correct) {
    const source = analysis.replace(/（[\u3400-\u9fff、， ]{1,20}）/g, '')
      .replace(/选项\s*([A-Z])\s*(?:中|里)?的?/g, (_, code) => correct.has(code) ? '选项' : '排除项');
    const terms = [...source.matchAll(/[A-Za-z]+(?:[-'’][A-Za-z]+)*(?: +[A-Za-z]+(?:[-'’][A-Za-z]+)*)*/g)];
    for (let i = 1; i < terms.length; i++) {
      const a = terms[i - 1], b = terms[i];
      if (a[0].length < 2 || b[0].length < 2) continue;
      const between = source.slice(a.index + a[0].length, b.index).replace(/["“”\s]/g, '');
      const after = source.slice(b.index + b[0].length, b.index + b[0].length + 18).replace(/["“”\s]/g, '');
      const before = source.slice(Math.max(0, a.index - 12), a.index).replace(/["“”\s]/g, '');
      if (/(?:排除项|反义|否定|不表示|不是|没有|并非|并未)$/.test(before)) continue;
      if (/^(?:在(?:录音|原文|文|材料|这里)中?)?(?:也|则)?被?(?:同义)?替换(?:为|成)了?$/.test(between) ||
          /^的同义(?:替换|表达|替换词)(?:是|为)?$/.test(between)) {
        yield [a[0], b[0]];
      } else if (/^替换了(?:题干|提示词|定位词|题目|选项)?(?:中|里)?的?(?:信息)?$/.test(between)) {
        yield [b[0], a[0]];
      } else if (/^(?:和|与|跟|就是|即是|是|为)(?:题干|题目|原文|录音|选项)?(?:中|里)?的?$/.test(between) &&
          /^(?:在这里|在此)?(?:是|也是|都是|为|的|形成|构成)(?:直接)?同义(?:词|表达|替换|改写|转述|关系)/.test(after)) {
        yield [a[0], b[0]];
        yield [b[0], a[0]];
      }
    }
  }

  function literal(line, word) {
    const normalized = fold(line), needle = fold(word);
    const pos = normalized.indexOf(needle);
    if (pos < 0 || /[a-z0-9'-]/.test(normalized[pos - 1] || '') ||
        /[a-z0-9'-]/.test(normalized[pos + needle.length] || '')) return '';
    return line.slice(pos, pos + needle.length);
  }

  function candidates(analysis, correct, pieces, lines) {
    const pairs = [], seen = new Set();
    for (const [left, right] of annotations(analysis, correct)) {
      if (literal(left, right) || literal(right, left)) continue;
      const cue = pieces.map(s => literal(s, left)).find(Boolean);
      if (!cue) continue;
      const matches = list(lines).filter(line => literal(text(line), right));
      if (matches.length !== 1) continue;
      const line = matches[0], phrase = literal(line, right);
      const key = fold(cue + '|' + phrase);
      if (!seen.has(key)) pairs.push({cue, phrase, line});
      seen.add(key);
    }
    return pairs;
  }

  // Rendering a list needs only the prompt. Check versions on demand.
  function build({q = {}, group = {}} = {}) {
    return {prompt: stem(q, group, options(q, group)).join('\n'), pairs: []};
  }

  async function buildVerified({q = {}, group = {}, lines = [], material = ''} = {}) {
    const correct = options(q, group);
    const pieces = stem(q, group, correct);
    const prompt = pieces.join('\n');
    const entry = reviewed[material + '#' + q.number];
    if (entry && prompt && q.analysis) {
      try {
        const pairs = candidates(text(q.analysis), correct, pieces, list(lines));
        const valid = await Promise.all(pairs.map(pair =>
          approved(entry, reviewText(material, q, group, prompt, pair))));
        return {prompt, pairs: pairs.filter((_, i) => valid[i])};
      } catch (_) {
        // A browser without Web Crypto can still offer manual comparison.
      }
    }
    return {prompt, pairs: []};
  }

  if (common) module.exports = {build, buildVerified};
  else window.SagePairData = {build, buildVerified};
})();
