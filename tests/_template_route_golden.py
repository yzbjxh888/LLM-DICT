"""Ticket 24 compatibility contract: pre-change compose_prompt snapshots.

Captured from the untouched 0.2.59 working tree (before any ticket-24 edit)
using the project venv. ``compose_prompt`` output for every factory intent is
hashed byte-for-byte; the compatibility gate asserts the new template_route
fallback reproduces these exact bytes. This is a baseline snapshot, NOT a value
derived from the implementation the gate is meant to check.

schema-api 刷新：出厂字段卡把"对象数组/短数组"从 text 修正为带 items 的 list，
字段写作要求行里的 name(type) 随之变化；已用改前 spec 反证哈希可回到旧值，
本次只更新受影响的 9 条摘要，query_type/fields 与断言逻辑均未改。
"""

GOLDEN = {
    'general.freeform': ('7be823502eaaf9d93aed2afc834595ebc94cb6f932b8cde9108c5c426dc9deaf', 'freeform', ['anchors', 'answer', 'applications', 'assumptions', 'background', 'behavior', 'bridge', 'caveats', 'chinese_equivalent', 'common_mistakes', 'concepts', 'conclusion', 'core_meaning', 'definition', 'definitions', 'derivation', 'etymology_roots', 'evidence', 'example', 'examples', 'failure_conditions', 'identification', 'io', 'key_points', 'literal_meaning', 'macro', 'meaning', 'memory_tip', 'micro', 'neighbors', 'operations', 'opposite', 'perspectives', 'phonetic', 'phrases', 'pitfalls', 'premises', 'purpose', 'read_aloud', 'relations', 'safety', 'similar', 'structure', 'style', 'subgoals', 'summary', 'symbol', 'symbols', 'thesis', 'title', 'trace', 'type', 'usage', 'usage_criteria', 'uses', 'what_is_it']),

    'chem.legacy': ('8ade26ce719717a66bf0b9cec5caf1bb95ebe3edc8a14c10fae70f2add65c01a', 'chem_substance', ['title', 'symbol', 'micro', 'macro', 'bridge', 'safety', 'uses']),

    'chem.naming': ('f694a6de85afb4d986f39d68002dae031dcbf81a8d06af42856029a542d28bf5', 'chem_substance', ['title', 'symbol', 'micro', 'macro', 'bridge', 'safety', 'uses']),

    'chem.reaction': ('6baf06950a9bbce75da73327f1f12147e2cbf4ec3f082523f47d14a9c324e295', 'chem_substance', ['title', 'symbol', 'micro', 'macro', 'bridge', 'safety', 'uses']),

    'chem.compare': ('290084e7f1c8abbf5a06dfe9dcefb35bd2e16b8189af95b2388948ded86d1673', 'chem_substance', ['title', 'symbol', 'micro', 'macro', 'bridge', 'safety', 'uses']),

    'zh.legacy': ('d1f8ddb821020f98d25aaee7ae5b2e5dbf42434652b147fa2be8e37324381ebe', 'chinese', ['title', 'type', 'identification', 'definition', 'usage_criteria', 'failure_conditions', 'neighbors', 'operations', 'examples', 'anchors']),

    'zh.rewrite': ('d3c8f2ea07d90f7043210f24417c33874809602cd46df11b30a913cd6262b3c4', 'chinese', ['title', 'type', 'identification', 'definition', 'usage_criteria', 'failure_conditions', 'neighbors', 'operations', 'examples', 'anchors']),

    'zh.paragraph': ('e02a26097555ffaa192a08b5588fcf1f412aa73867820d25d71be69cc9681070', 'chinese_paragraph', ['title', 'thesis', 'conclusion', 'structure', 'premises', 'assumptions', 'key_points', 'anchors']),

    'zh.question': ('7bcb903bef3677f38efe1615eb455c2442073122a9037f50edd222557da1d2c3', 'chinese_question', ['title', 'answer', 'evidence', 'key_points', 'caveats']),

    'zh.sentence': ('9d0fff12448c48e95a4e953aa94e3365550865cc6db26523bed36f1f0c04734d', 'chinese_sentence', ['title', 'meaning', 'concepts', 'relations', 'structure', 'style', 'pitfalls']),

    'code.legacy': ('eb51eded9b55c0ab378c4c4c790aa3f0cc33df43ae926a20e5eec34eaedf865d', 'code', ['title', 'purpose', 'io', 'subgoals', 'trace', 'pitfalls', 'example', 'anchors']),

    'code.rewrite': ('912b8311b4f7bb7a912c8b6008762f85ee693d8625b4b191c209924bcb5e24b2', 'code', ['title', 'purpose', 'io', 'subgoals', 'trace', 'pitfalls', 'example', 'anchors']),

    'code.complexity': ('9323e0420c868a69fdc442c098e6607dd7825ee5158bf6608424a78812bb544a', 'code', ['title', 'purpose', 'io', 'subgoals', 'trace', 'pitfalls', 'example', 'anchors']),

    'code.comments': ('32e1eb248ac24f6b536208a13fa8150132aec52943681fa252b9a4fb417e2d30', 'code', ['title', 'purpose', 'io', 'subgoals', 'trace', 'pitfalls', 'example', 'anchors']),

    'code.tests': ('4dc89024aad917b3131779c036097cbea46835e9eb4415aca4cf1409c7e9a19d', 'code', ['title', 'purpose', 'io', 'subgoals', 'trace', 'pitfalls', 'example', 'anchors']),

    'code.security': ('b27b1556e7f13a6b85045a69e32be461eec04da2fa8439ef3bae5ba9585d1548', 'code', ['title', 'purpose', 'io', 'subgoals', 'trace', 'pitfalls', 'example', 'anchors']),

    'en.phrase.legacy': ('23123e4e5f66a1f24bdf1217412a97d4c9ec9263ff228fdab11bacea78fecdd5', 'english_phrase', ['title', 'literal_meaning', 'meaning', 'chinese_equivalent', 'usage', 'similar', 'opposite', 'common_mistakes', 'examples']),

    'en.phrase.register': ('244465e3a8cef628976477c07327a143e93266f84ddf83ede80349faa2ac9f1e', 'english_phrase', ['title', 'literal_meaning', 'meaning', 'chinese_equivalent', 'usage', 'similar', 'opposite', 'common_mistakes', 'examples']),

    'en.phrase.culture': ('a0aaef44c5fdc45a5c522ed0e372d878b486c8249ab7ec8ff1a1f23b69cf61d7', 'english_phrase', ['title', 'literal_meaning', 'meaning', 'chinese_equivalent', 'usage', 'similar', 'opposite', 'common_mistakes', 'examples']),

    'en.phrase.trap': ('6fc4e77d41c6a35e6b81df60af196497a3814c55e442dff38abe07c2ec912d41', 'english_phrase', ['title', 'literal_meaning', 'meaning', 'chinese_equivalent', 'usage', 'similar', 'opposite', 'common_mistakes', 'examples']),

    'en.legacy': ('0b54f5ab6da2cd299ee9146ff5d73e1a919d3eedfb869bd5f13588e1373c3ba8', 'english_word', ['title', 'phonetic', 'definitions', 'etymology_roots', 'phrases', 'examples', 'memory_tip']),

    'en.read': ('3fe007d4f31a90f837fec4239f8a63613d8838fac6195fca78cb1885e89fcadb', 'english_word', ['title', 'phonetic', 'definitions', 'etymology_roots', 'phrases', 'examples', 'memory_tip']),

    'en.synonyms': ('53e730e0b789018e33236a5c20cb2f4e83a962edf5deccf14ebbeb5c0133a987', 'english_word', ['title', 'phonetic', 'definitions', 'etymology_roots', 'phrases', 'examples', 'memory_tip']),

    'en.spelling': ('a0df0ebf8f62668e5c1ca3b2344128c6f236c09c613c7463c8993c85f442308c', 'english_word', ['title', 'phonetic', 'definitions', 'etymology_roots', 'phrases', 'examples', 'memory_tip']),

    'general.explain': ('55798bd30b374e9711ced4451d925fa6f167c19b62249c9b660b241595b926b3', 'general', ['title', 'what_is_it', 'summary', 'perspectives', 'key_points', 'examples', 'caveats']),

    'general.analogy': ('a258e7b63697ed0889caf39a5893846610183a4b66bbe2a61c72b4c9ce1a4e1f', 'general', ['title', 'what_is_it', 'summary', 'perspectives', 'key_points', 'examples', 'caveats']),

    'general.counterintuitive': ('320c56335bc5352232ee8050af9270cd46950fe6f00fa85585540a1856b94089', 'general', ['title', 'what_is_it', 'summary', 'perspectives', 'key_points', 'examples', 'caveats']),

    'image.annotate': ('6e0d71ada1eec7ca015e323d740f15768b0de286546e1b59ef04c6cfc7716d7f', 'image', []),

    'image.explain': ('62b6d90cb66e30b77b5c2fc0ae47800fb51840e5646f0a28587df73be5d149eb', 'image', []),

    'image.ocr': ('0f2b1e222ea30574ea5e5b9de397e1fe99a60db7486de3334b8f2340fed27ad1', 'image', []),

    'image.table': ('86f0f35ea73db7b022d161451b7960cb45a97ed64270580f90e50b7fb0c57f02', 'image', []),

    'math.legacy': ('37890e4729b9d4aa1c835726c837d6957e7ba1a40d62487a6f8ee5c80ff28288', 'latex', ['title', 'read_aloud', 'structure', 'meaning', 'derivation', 'behavior', 'applications', 'symbols']),

    'math.read': ('20bbb120fade03eb4033cc1585c9e122531b3818daf8ab3f461003f710e62792', 'latex', ['title', 'read_aloud', 'structure', 'meaning', 'derivation', 'behavior', 'applications', 'symbols']),

    'math.derive': ('f436b0f183ee36c652aeaf8d5008fb9a55b4072004fe2897d214096a169da335', 'latex', ['title', 'read_aloud', 'structure', 'meaning', 'derivation', 'behavior', 'applications', 'symbols', 'key_points']),

    'math.dimension': ('4e050d4bc36aed36d7a3737a5c8796bf0f7ccaf458a9eb0562d033a4eadf867d', 'latex', ['title', 'read_aloud', 'structure', 'meaning', 'derivation', 'behavior', 'applications', 'symbols']),

    'math.transforms': ('281fd75c28e529ac9f4ffddf5d5ec8768a1c2bfd08e223bea83027db972b5504', 'latex', ['title', 'read_aloud', 'structure', 'meaning', 'derivation', 'behavior', 'applications', 'symbols']),

    'math.numeric': ('b786d50e4900b8f98d28281043059823298c1c5198905d064caadec6e82c2fac', 'latex', ['title', 'read_aloud', 'structure', 'meaning', 'derivation', 'behavior', 'applications', 'symbols']),

    'math.intuition': ('906bc4504b37b16010990e193184818d3944caf0b585deb7ea9e05a0edd2233a', 'latex', ['title', 'read_aloud', 'structure', 'meaning', 'derivation', 'behavior', 'applications', 'symbols']),

    'math.generalize': ('b5918b4882d9872666ffd11e054083622df7a28cd6a6aa6d20c17c899c3b5da7', 'latex', ['title', 'read_aloud', 'structure', 'meaning', 'derivation', 'behavior', 'applications', 'symbols']),

    'physics.distinguish': ('33031c00df2d9e1ede54b38f7c26948b7370e3c47788ad81f25000d923d2b660', 'latex', ['title', 'read_aloud', 'structure', 'meaning', 'derivation', 'behavior', 'applications', 'symbols']),

    'physics.evidence': ('9c9dec4bd13b75e902705ed7eed7497b2a38ce45a630cc4478da0272b0765a5b', 'latex', ['title', 'read_aloud', 'structure', 'meaning', 'derivation', 'behavior', 'applications', 'symbols']),

}
